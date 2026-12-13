"""Run the four-agent GTM flow with a review gate before strategy."""

import argparse
import asyncio
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
from tempfile import mkdtemp
from urllib.parse import urlsplit

from crewai.flow.flow import Flow, listen, start
from pydantic import BaseModel

from .analyst import ResearchInput, analyze
from .guardrails import Limits
from .models import DEFAULT_ENV, PROFILES
from .planner import generate_plan
from .research import collect, collect_mcp, research
from .research_tools import allowed, approve
from .settings import search_key, search_mcp_dir
from .strategy import StrategyInput, strategize


class GTMFlow(Flow):
    def __init__(self, brief: str, env: str, hosts: set[str], source: str | None,
                 directory: Path, seller: str | None = None,
                 mcp_dir: Path | None = None) -> None:
        super().__init__()
        self.brief = brief
        self.env = env
        self.hosts = hosts
        self.source = source
        self.seller = seller
        self.mcp_dir = mcp_dir
        self.directory = directory
        self.status = 1
        self.context: StrategyInput | None = None

    def save(self, name: str, value: BaseModel) -> None:
        path = self.directory / name
        path.write_text(value.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"Saved {path}", file=sys.stderr)

    @start()
    async def plan_market(self) -> None:
        self.plan = await asyncio.to_thread(generate_plan, self.brief, self.env)
        self.save("plan.json", self.plan)

    @listen(plan_market)
    async def gather(self) -> None:
        if self.mcp_dir:
            pages = await collect_mcp(self.plan, self.mcp_dir)
            if pages is None:
                self.status = 2
                return
        elif self.source:
            pages = await collect(self.plan, self.hosts, self.source, "")
        else:
            count = len(self.plan.questions)
            print(self.plan.model_dump_json(indent=2), file=sys.stderr)
            if not approve(f"Send market and questions to SerpAPI for up to {count} paid searches?"):
                self.status = 2
                return
            key = search_key()
            if not key:
                raise ValueError("Missing search configuration.")
            pages = await collect(self.plan, self.hosts, self.source, key)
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
    async def compare(self) -> None:
        if self.status == 2:
            return
        if not self.evidence.findings:
            print("No evidence. Review research.json.", file=sys.stderr)
            return
        self.analysis = await asyncio.to_thread(analyze, self.evidence, self.env)
        self.save("analysis.json", self.analysis)
        if not self.analysis.competitor_comparison:
            print("No verified offers. Review analysis.json.", file=sys.stderr)
            return
        self.context = StrategyInput(brief=self.brief, analysis=self.analysis)

    @listen(compare)
    async def launch(self) -> None:
        if self.context is None:
            return
        gaps = self.context.analysis.research_gaps
        if gaps:
            for gap in gaps:
                print(f"Gap: {gap}", file=sys.stderr)
            if not approve("Continue to strategy despite these gaps?"):
                self.status = 2
                return
        result = await asyncio.to_thread(strategize, self.context, self.env)
        self.save("strategy.json", result)
        self.status = 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", required=True, type=str.strip)
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source")
    mode.add_argument("--mcp-search", action="store_true", help="Discover pages via external MCP.")
    mode.add_argument("--domain", action="append")
    parser.add_argument("--seller", type=str.strip, help="Seller on a first-party --source page.")
    args = parser.parse_args()
    if args.seller is not None and (not args.source or not args.seller):
        parser.error("--seller requires a name and a first-party --source page.")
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
        if args.mcp_search:
            hosts = set()
        elif args.source is not None:
            host = urlsplit(args.source).hostname
            if not host or not allowed(args.source, {host}):
                parser.error("Use one public HTTPS page without credentials, query or fragment.")
            hosts = {host}
        else:
            hosts = {domain.strip().lower() for domain in args.domain}
            if not all(host and urlsplit("https://" + host).hostname == host for host in hosts):
                parser.error("Use bare publisher domains.")
            if not search_key():
                parser.error("Set SERPAPI_API_KEY for search mode.")
    except ValueError:
        parser.error("Check the brief constraints and source.")
    if args.env == "DEV" and not approve(
        "Allow paid Foundry planning, page analysis, comparison and up to 3 strategy drafts?"
    ):
        return 2
    try:
        Path("runs").mkdir(exist_ok=True)
        directory = Path(mkdtemp(prefix="gtm-", dir="runs"))
        print(f"Run directory: {directory}", file=sys.stderr)
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
            flow = GTMFlow(args.brief, args.env, hosts, args.source, directory, args.seller, mcp_dir)
            flow.kickoff()
        if flow.status == 0:
            print((directory / "strategy.json").read_text(encoding="utf-8"), end="")
        return flow.status
    except Exception:
        print("Workflow failed. Check the last saved stage and provider settings.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
