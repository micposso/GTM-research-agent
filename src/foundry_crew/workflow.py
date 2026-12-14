"""Run the GTM flow unattended. DEV and search may incur charges. Use --approvals to pause."""

import argparse
import asyncio
from pathlib import Path
import sys
from tempfile import mkdtemp
from urllib.parse import urlsplit

from crewai.flow.flow import Flow, listen, start
from pydantic import BaseModel

from .analyst import ResearchInput, analyze
from .crew import progress, workflow_console
from .guardrails import Limits
from .metrics import RunMetrics, measure
from .models import DEFAULT_ENV, PROFILES
from .planner import generate_plan
from .report import confirm_export, export, partial_report, render
from .research import collect, research, research_mcp, search_options
from .research_tools import allowed, approve, public_url
from .settings import search_key, search_mcp_dir
from .strategy import StrategyInput, strategize


class GTMFlow(Flow):
    def __init__(self, brief: str, env: str, hosts: set[str], source: str | None,
                 directory: Path, seller: str | None = None,
                 mcp_dir: Path | None = None, search_limit: int = 5,
                 retry_searches: int = 0, approvals: bool = False) -> None:
        super().__init__()
        self.brief = brief
        self.env = env
        self.hosts = hosts
        self.source = source
        self.seller = seller
        self.mcp_dir = mcp_dir
        self.search_limit = search_limit
        self.retry_searches = retry_searches
        self.approvals = approvals
        self.reason = "Planning did not complete."
        self.directory = directory
        self.metrics = RunMetrics(directory, env)
        self.status = 1
        self.context: StrategyInput | None = None

    def save(self, name: str, value: BaseModel) -> None:
        path = self.directory / name
        path.write_text(value.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"Saved {path}", file=sys.stderr)

    @start()
    @measure("head_planner")
    async def plan_market(self) -> None:
        progress("[1/4] Head Planner  |  Building research questions")
        self.plan = await asyncio.to_thread(generate_plan, self.brief, self.env)
        self.save("plan.json", self.plan)

    @listen(plan_market)
    @measure("research_agent")
    async def gather(self) -> None:
        self.reason = "Research did not complete."
        progress(f"[2/4] Head Planner -> Research Agent  |  plan.json  |  "
                 f"{len(self.plan.questions)} questions")
        if self.mcp_dir:
            result = await research_mcp(self.plan, self.mcp_dir, self.env,
                                        self.search_limit, self.retry_searches,
                                        approvals=self.approvals)
            if result is None:
                self.status = 2
                return
        elif self.source:
            pages = await collect(self.plan, self.hosts, self.source, "")
        else:
            count = len(self.plan.questions)
            if self.approvals:
                print(self.plan.model_dump_json(indent=2), file=sys.stderr)
                if not approve(f"Send market and questions to SerpAPI for up to {count} paid searches?"):
                    self.status = 2
                    return
            key = search_key()
            if not key:
                raise ValueError("Missing search configuration.")
            pages = await collect(self.plan, self.hosts, self.source, key)
        if not self.mcp_dir:
            result = await asyncio.to_thread(research, self.plan, pages, self.env)
        if self.seller:
            for item in result.findings:
                if not any(url == self.source == item.source_url and self.seller in text
                           and item.quote in text for url, text, _ in pages[item.question]):
                    raise ValueError("Seller not found on the supplied page.")
                item.page_seller = self.seller
        self.evidence = ResearchInput.model_validate(result.model_dump())
        self.save("research.json", self.evidence)

    @listen(gather)
    @measure("analyst_agent")
    async def compare(self) -> None:
        if self.status == 2:
            return
        if not self.evidence.findings:
            self.reason = "No sourced findings. Analysis and strategy were skipped."
            print("No evidence. Review research.json.", file=sys.stderr)
            progress("Stopped: no evidence. Analyst and Strategy Agent skipped.")
            return
        self.reason = "Analysis did not complete."
        progress(f"[3/4] Research Agent -> Analyst  |  research.json  |  "
                 f"{len(self.evidence.findings)} findings, "
                 f"{len(self.evidence.unanswered_questions)} unanswered questions")
        self.analysis = await asyncio.to_thread(analyze, self.evidence, self.env)
        self.save("analysis.json", self.analysis)
        if not self.analysis.competitor_comparison:
            print("No verified competitor offers. Preparing a provisional strategy.", file=sys.stderr)
        self.context = StrategyInput(brief=self.brief, analysis=self.analysis)

    @listen(compare)
    @measure("strategy_agent")
    async def launch(self) -> None:
        if self.context is None:
            return
        self.reason = "Strategy generation or validation did not complete."
        gaps = self.context.analysis.limitations
        if gaps:
            for gap in gaps:
                print(f"Gap: {gap}", file=sys.stderr)
            if self.approvals and not approve("Continue to strategy despite these gaps?"):
                self.status = 2
                return
        progress(f"[4/4] Analyst -> Strategy Agent  |  analysis.json  |  "
                 f"{len(self.analysis.competitor_comparison)} offers, {len(gaps)} gaps")
        result = await asyncio.to_thread(strategize, self.context, self.env)
        self.save("strategy.json", result)
        self.status = 0


def prompt_brief() -> str:
    print("Head Planner | Type or paste your business brief.", file=sys.stderr)
    print("Finish with a blank line. An empty brief cancels.", file=sys.stderr, flush=True)
    lines = []
    for line in sys.stdin:
        if not line.strip():
            break
        lines.append(line.strip())
    return " ".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--verbose", action="store_true", default=None,
                         help="Show CrewAI tasks, answers and handoffs even in redirected logs.")
    display.add_argument("--quiet", dest="verbose", action="store_false",
                         help="Hide CrewAI panels and handoffs. Keep warnings and file paths.")
    parser.add_argument("--approvals", action="store_true",
                        help="Ask before paid calls, discovered hosts, gap review and uploads.")
    search_options(parser)
    parser.add_argument("--google-doc", action="store_true", help="Upload the report to Google Drive.")
    parser.add_argument("--pdf", action="store_true", help="Create a Google Doc and export its PDF.")
    brief = parser.add_mutually_exclusive_group()
    brief.add_argument("--brief", type=str.strip, help="Business brief as text.")
    brief.add_argument("--brief-file", type=Path, help="Read a UTF-8 text file.")
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source")
    mode.add_argument("--mcp-search", action="store_true", help="Discover pages via external MCP.")
    mode.add_argument("--domain", action="append")
    parser.add_argument("--seller", type=str.strip, help="Seller on a first-party --source page.")
    args = parser.parse_args()
    if args.seller is not None and (not args.source or not args.seller):
        parser.error("--seller requires a name and a first-party --source page.")
    if args.brief_file is not None:
        try:
            args.brief = args.brief_file.read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeError):
            parser.error("Provide a readable UTF-8 text file with --brief-file.")
    elif args.brief is None:
        args.brief = prompt_brief()
        if not args.brief:
            return 2
    if args.brief == "$brief":
        parser.error("Received literal $brief. Use --brief-file with the path to your brief.")
    if not args.brief:
        parser.error("Provide a business brief.")
    mcp_dir = None
    if args.mcp_search:
        try:
            mcp_dir = search_mcp_dir()
        except ValueError as exc:
            parser.error(str(exc))
    try:
        Limits.from_brief(args.brief)
    except ValueError as exc:
        parser.error(f"Business brief: {exc}")
    try:
        if args.mcp_search:
            hosts = set()
        elif args.source is not None:
            args.source = public_url(args.source)
            host = urlsplit(args.source).hostname
            if not host or not allowed(args.source, {host}):
                parser.error("Use public HTTPS with supported lookup fields and no credentials.")
            hosts = {host}
        else:
            hosts = {domain.strip().lower() for domain in args.domain}
            if not all(host and urlsplit("https://" + host).hostname == host for host in hosts):
                parser.error("Use bare publisher domains.")
            if not search_key():
                parser.error("Set SERPAPI_API_KEY for search mode.")
    except ValueError:
        parser.error("Check the source URL or publisher domains.")
    if args.approvals and args.env == "DEV" and not approve(
        "Allow paid Foundry planning, page analysis, comparison and up to 3 strategy drafts?"
    ):
        return 2
    try:
        Path("runs").mkdir(exist_ok=True)
        directory = Path(mkdtemp(prefix="gtm-", dir="runs"))
        print(f"Run directory: {directory}", file=sys.stderr)
        if not args.approvals:
            print("Running unattended. DEV and search can incur charges.", file=sys.stderr)
        with workflow_console(sys.stderr.isatty() if args.verbose is None else args.verbose):
            flow = GTMFlow(args.brief, args.env, hosts, args.source, directory, args.seller,
                           mcp_dir, args.search_limit, args.retry_searches, args.approvals)
            try:
                flow.kickoff()
                if flow.status == 0:
                    progress("Strategy Agent -> Report Writer  |  strategy.json  |  HTML and Markdown")
                    flow.status = 1
                    flow.reason = "Report validation failed. Check the saved strategy and analysis."
                    doc = render(directory)
                    if args.google_doc or args.pdf:
                        progress("Report Writer -> Google Drive  |  "
                                 + ("Google Doc and PDF" if args.pdf else "Google Doc"))
                    flow.status = (export(directory, doc, args.pdf, approvals=args.approvals)
                                   if args.google_doc or args.pdf else 0)
            finally:
                if not (directory / "report.html").exists():
                    reason = "Stopped at a review prompt." if flow.status == 2 else flow.reason
                    partial_report(directory, reason, args.brief)
                flow.metrics.save({0: "success", 2: "declined"}.get(flow.status, "failed"))
                if flow.status != 0:
                    print(f"Report: {directory / 'report.html'}", file=sys.stderr)
        if flow.status == 0:
            print((directory / "strategy.json").read_text(encoding="utf-8"), end="", flush=True)
            print(f"Report: {directory / 'report.html'}", file=sys.stderr)
            if args.google_doc or args.pdf:
                confirm_export(directory, args.pdf)
        return flow.status
    except Exception:
        print("Workflow failed. Check the last saved stage and provider settings.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
