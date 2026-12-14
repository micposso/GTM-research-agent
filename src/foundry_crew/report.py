"""Render a saved GTM run locally, optionally exporting a Google Doc and PDF."""

import argparse
from html import escape
from pathlib import Path
import sys
from urllib.parse import quote

from .analyst import Analysis, ResearchInput
from .planner import ResearchPlan
from .research import Finding
from .guardrails import Limits
from .research_tools import approve
from .strategy import Strategy, StrategyInput


class Report:
    def __init__(self) -> None:
        self.html = ['<!doctype html><html><head><meta charset="utf-8">',
                     '<style>body{font:16px/1.5 Arial;color:#183044;max-width:960px;'
                     'margin:3em auto;padding:0 1em}h2{color:#12645e}table{width:100%;'
                     'border-collapse:collapse}th,td{border:1px solid #bccbd4;text-align:left;'
                     'vertical-align:top;padding:8px}th{background:#e4f0ef}</style></head><body>']
        self.md = []
        self.links: set[str] = set()

    def text(self, value: str, tag: str = "p") -> None:
        self.html.append(f"<{tag}>{escape(value)}</{tag}>")
        prefix = {"h1": "# ", "h2": "## ", "h3": "### "}.get(tag, "")
        self.md.append(prefix + escape(value))

    def table(self, headers: list[str], rows: list[list[str]]) -> None:
        if not rows:
            self.text("No supporting evidence recorded.")
            return
        self.html.append("<table>")
        lines = []
        for index, row in enumerate([headers, *rows]):
            tag = "th" if index == 0 else "td"
            cells = [escape(" ".join(cell.split())) for cell in row]
            self.html.append("<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>")
            lines.append("| " + " | ".join(c.replace("|", "&#124;") for c in cells) + " |")
            if index == 0:
                lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        self.html.append("</table>")
        self.md.append("\n".join(lines))

    def save(self, directory: Path) -> None:
        (directory / "report.html").write_text("\n".join(self.html + ["</body></html>"]),
                                               encoding="utf-8")
        (directory / "report.md").write_text("\n\n".join(self.md) + "\n", encoding="utf-8")


def render(directory: Path) -> Report:
    if not (directory / "strategy.json").is_file():
        return partial_report(directory)
    analysis = Analysis.model_validate_json(
        (directory / "analysis.json").read_text(encoding="utf-8-sig"))
    strategy = Strategy.model_validate_json(
        (directory / "strategy.json").read_text(encoding="utf-8-sig"))
    StrategyInput(brief=strategy.brief, analysis=analysis)
    sources = {item.evidence_id: item for item in analysis.citations}
    if ([sources.get(key) for key in strategy.evidence_ids] != strategy.citations
            or strategy.research_gaps != analysis.limitations
            or Limits.from_brief(strategy.brief).errors(strategy.launch_plan)):
        raise ValueError("Mismatched or invalid strategy.")
    doc = Report()
    doc.text("Market research and go-to-market plan", "h1")
    if strategy.provisional or strategy.research_gaps:
        doc.text("Provisional strategy", "h2")
        doc.text("Review the research gaps before committing funds or relying on projections.")
        if not analysis.competitor_comparison:
            doc.text("No verified competitor offers. Treat differentiation as a hypothesis.")
    doc.text(strategy.value_proposition)
    doc.text("Business brief", "h2")
    doc.text(strategy.brief)
    add_analysis(doc, analysis)
    add_strategy(doc, strategy)
    add_sources(doc, analysis.citations)
    doc.save(directory)
    return doc


def add_analysis(doc: Report, analysis: Analysis) -> None:
    sources = {item.evidence_id for item in analysis.citations}
    if analysis.market_findings:
        doc.text("Market observations", "h2")
        for item in analysis.market_findings:
            if not item.evidence_ids or set(item.evidence_ids) - sources:
                raise ValueError("Unsupported market observation.")
            doc.text(f"{item.observation} [{', '.join(item.evidence_ids)}]")
    doc.text("Competitor offers and pricing", "h2")
    prices = {(p.competitor, p.evidence_id): p.price_terms for p in analysis.pricing_matrix}
    doc.table(["Seller", "Published offer", "Price", "Source"], [
        [r.competitor, r.offer, prices.get((r.competitor, r.evidence_id)) or "Unknown",
         r.evidence_id] for r in analysis.competitor_comparison] or [
            ["Unverified", "No documented competitor offers", "Unknown", "None"]])
    leads = [[s.organization, s.quote, s.evidence_id] for s in analysis.citations if s.organization]
    if leads:
        doc.text("Potential partners for verification", "h2")
        doc.table(["Organization", "Directory excerpt", "Source"], leads)
    for title, section in [("SWOT", analysis.swot), ("4P", analysis.four_ps),
                           ("7P", analysis.seven_ps)]:
        doc.text(title, "h2")
        rows = []
        for field, items in section:
            label = field.replace("_", " ").capitalize()
            if not items:
                rows.append([label, "Unknown", ""])
            for item in items:
                if not item.evidence_ids or set(item.evidence_ids) - sources:
                    raise ValueError("Unsupported analysis reference.")
                rows.append([label, item.observation, ", ".join(item.evidence_ids)])
        doc.table(["Dimension", "Assessment", "Sources"], rows)


def add_strategy(doc: Report, strategy: Strategy) -> None:
    doc.text("Proposed strategy", "h2")
    for title, value in [("Target buyers", strategy.ideal_customer_profile),
                         ("Differentiation", strategy.differentiation),
                         ("Messaging", strategy.messaging)]:
        doc.text(title, "h3")
        doc.text(value)
    doc.text("Supporting evidence: " + ", ".join(strategy.evidence_ids))
    doc.text("Launch plan", "h2")
    doc.table(["Timing", "Channel", "Action", "Spend", "Target"], [
        [s.timing, s.channel, s.action, s.planned_spend, s.success_metric]
        for s in strategy.launch_plan])
    for title, notes in [("Assumptions", strategy.assumptions),
                         ("Risks and mitigations", strategy.risks_and_mitigations),
                         ("Research gaps", strategy.research_gaps)]:
        doc.text(title, "h2")
        for note in notes or ["None recorded."]:
            doc.text(note)


def add_sources(doc: Report, citations: list[Finding]) -> None:
    doc.text("Sources and evidence", "h2")
    for item in citations:
        url = item.source_url
        if any(ord(char) < 33 for char in url) or "\\" in url:
            raise ValueError("Invalid citation URL.")
        label = f"{item.evidence_id} | {item.publisher_domain} | {item.retrieved_at.date()}"
        doc.links.add(url)
        doc.html.append(f'<p><a href="{escape(url)}">{escape(label)}</a></p>')
        doc.md.append("[" + escape(label) + "](" + quote(url, safe=":/%?&=#") + ")")
        doc.text(item.question)
        doc.text(item.quote)


def partial_report(directory: Path, reason: str = "", brief: str = "") -> Report:
    """Read only completed stage artifacts. Never invent missing recommendations."""
    if not reason and not any((directory / f"{key}.json").is_file()
                              for key in ("plan", "research", "analysis")):
        raise ValueError("No run data.")
    doc = Report()
    doc.text("Partial research report", "h1")
    doc.text(reason or "No completed strategy was saved. Review the available evidence.")
    if brief:
        doc.text("Business brief", "h2")
        doc.text(brief)
    try:
        if (directory / "plan.json").exists():
            plan = ResearchPlan.model_validate_json((directory / "plan.json").read_bytes())
            doc.text("Target market", "h2")
            doc.text(plan.target_market)
            doc.text("Research questions", "h2")
            for question in plan.questions:
                doc.text(question)
        citations = []
        gaps = []
        if (directory / "research.json").exists():
            research = ResearchInput.model_validate_json((directory / "research.json").read_bytes())
            citations = research.findings
            gaps = research.unanswered_questions
        if (directory / "analysis.json").exists():
            analysis = Analysis.model_validate_json((directory / "analysis.json").read_bytes())
            ResearchInput(findings=analysis.citations, unanswered_questions=analysis.research_gaps)
            if citations and analysis.citations != citations:
                raise ValueError("Mismatched analysis.")
            citations = analysis.citations
            gaps = analysis.limitations
            add_analysis(doc, analysis)
        doc.text("Research gaps", "h2")
        for gap in gaps or ["No completed gap assessment available."]:
            doc.text(gap)
        if citations:
            add_sources(doc, citations)
        else:
            doc.text("No validated evidence available.")
    except (OSError, ValueError):
        doc.text("A saved stage was unreadable or failed validation. Check the original files.")
    doc.save(directory)
    return doc


def export(directory: Path, doc: Report, pdf: bool, *, approvals: bool = True) -> int:
    from .google_docs import publish
    from .settings import google_access_token, google_folder_id

    try:
        token = google_access_token()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    if approvals and not approve("Upload the brief, analysis, evidence and plan to your Google Drive?"):
        return 2
    try:
        publish(directory, doc.links, token, pdf, google_folder_id())
    except ValueError as exc:
        print(f"Google export failed. {exc}", file=sys.stderr)
        return 1
    except Exception:
        print("Google export failed. Check OAuth, permissions and document validation. "
              "If google-doc.txt exists, inspect that document before retrying.", file=sys.stderr)
        return 1
    return 0


def confirm_export(directory: Path, pdf: bool) -> None:
    """Show links after all other terminal output, only for a verified export."""
    print("\nGoogle Drive export verified", file=sys.stderr)
    for label, filename in (("Folder", "google-folder.txt"), ("PDF", "google-pdf.txt"),
                            ("Google Doc", "google-doc.txt")):
        path = directory / filename
        if path.is_file() and (label != "PDF" or pdf):
            print(f"{label}: {path.read_text(encoding='utf-8').strip()}", file=sys.stderr, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--google-doc", action="store_true")
    parser.add_argument("--pdf", action="store_true", help="Export PDF through Google Drive.")
    args = parser.parse_args()
    try:
        doc = render(args.run)
    except (ValueError, OSError):
        parser.error("Choose a run with readable, matching stage files.")
    print(args.run / "report.html", flush=True)
    if (args.google_doc or args.pdf) and not (args.run / "strategy.json").is_file():
        print("Partial research saved locally. Export requires a strategy.", file=sys.stderr)
        return 1
    if not (args.google_doc or args.pdf):
        return 0
    status = export(args.run, doc, args.pdf)
    if status == 0:
        confirm_export(args.run, args.pdf)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
