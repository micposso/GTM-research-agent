"""Analyze a saved Research Agent report without searching or running other agents."""

import argparse
from contextlib import redirect_stdout
import os
import re
from pathlib import Path
import sys
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator
import yaml

from .crew import agent_definitions
from .models import DEFAULT_ENV, PROFILES, model_for
from .research import Finding, Findings


class ResearchInput(Findings):
    @model_validator(mode="after")
    def validate_sources(self) -> "ResearchInput":
        seen = set()
        for item in self.findings:
            url = urlsplit(item.source_url)
            if not item.evidence_id.strip() or item.evidence_id in seen:
                raise ValueError("Missing or duplicate evidence ID")
            if (not item.quote.strip() or url.scheme != "https" or not url.hostname
                    or url.hostname != item.publisher_domain or url.username is not None
                    or item.retrieved_at.tzinfo is None):
                raise ValueError("Invalid evidence")
            seen.add(item.evidence_id)
            if item.organization is not None and (
                not item.organization.strip() or item.organization not in item.quote
            ):
                raise ValueError("Organization missing from excerpt.")
        return self


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Offer(Record):
    evidence_id: str
    competitor: str
    product: str
    price: str
    place: str
    promotion: str
    people: str
    process: str
    physical_evidence: str


class Insight(Record):
    observation: str
    evidence_ids: list[str]


class Draft(Record):
    offers: list[Offer] = Field(max_length=12)
    market_findings: list[Insight] = Field(default_factory=list, max_length=12)


class SWOT(Record):
    strengths: list[Insight]
    weaknesses: list[Insight]
    opportunities: list[Insight]
    threats: list[Insight]


class FourPs(Record):
    product: list[Insight]
    price: list[Insight]
    place: list[Insight]
    promotion: list[Insight]


class SevenPs(FourPs):
    people: list[Insight]
    process: list[Insight]
    physical_evidence: list[Insight]


class Comparison(Record):
    competitor: str
    offer: str
    evidence_id: str


class Price(Record):
    competitor: str
    price_terms: str | None
    evidence_id: str


class Analysis(Record):
    market_findings: list[Insight] = Field(default_factory=list)
    competitor_comparison: list[Comparison]
    pricing_matrix: list[Price]
    swot: SWOT
    four_ps: FourPs
    seven_ps: SevenPs
    market_opportunities: list[Insight]
    risks: list[Insight]
    research_gaps: list[str]
    citations: list[Finding]

    @property
    def limitations(self) -> list[str]:
        gaps = list(self.research_gaps)
        no_offers = "No verified competitor offers available."
        if not self.competitor_comparison and no_offers not in gaps:
            gaps.append(no_offers)
        return gaps


def generate_draft(data: ResearchInput, env: str) -> Draft:
    from crewai import Agent, Task

    path = Path(__file__).parent / "config" / "tasks.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["analyze_competitors"]
    name = spec["agent"]
    llm = model_for(name, env)
    if env == "TEST":
        llm.temperature = 0
        llm.max_tokens = 1800
    agent = Agent(**agent_definitions()[name], llm=llm, allow_delegation=False,
                  max_retry_limit=0, max_iter=1)
    context = data.model_dump_json(exclude={"findings": {"__all__": {
        "source_url", "publisher_domain", "retrieved_at"
    }}})
    task = Task(name="Analyst - compare offers and market evidence",
                agent=agent, description=spec["description"] + "\n" + context,
                expected_output=spec["expected_output"], response_model=Draft)
    return Draft.model_validate_json(task.execute_sync().raw)


def analyze(data: ResearchInput, env: str = DEFAULT_ENV) -> Analysis:
    sources = {item.evidence_id: item for item in data.findings if not item.organization}
    gaps = list(data.unanswered_questions)
    comparisons = []
    prices = []
    swot = SWOT(**{key: [] for key in SWOT.model_fields})
    mix = SevenPs(**{key: [] for key in SevenPs.model_fields})
    seen = set()
    offer_data = data.model_copy(update={"findings": list(sources.values())})
    draft = generate_draft(offer_data, env) if sources else Draft(offers=[])
    findings = []
    for insight in draft.market_findings:
        if (insight.observation and insight.evidence_ids
                and set(insight.evidence_ids) <= sources.keys()):
            findings.append(insight)
        else:
            gaps.append("Review unsupported market observations.")
    for row in draft.offers:
        source = sources.get(row.evidence_id)
        if not source or not source.supports_name(row.competitor):
            gaps.append("Verify competitor names against the supplied sources.")
            continue
        key = (row.competitor, row.evidence_id)
        if key in seen:
            continue
        seen.add(key)
        comparisons.append(Comparison(competitor=row.competitor, offer=source.quote,
                                      evidence_id=row.evidence_id))
        # Reject invented details and prices copied from another competitor.
        fields = {key: value for key in SevenPs.model_fields
                  if (value := getattr(row, key)) and value in source.quote}
        terms = fields.get("price")
        if terms and not re.search(r"\d|\bfree\b", terms, re.I):
            fields.pop("price")
            terms = None
        prices.append(Price(competitor=row.competitor, price_terms=terms,
                            evidence_id=row.evidence_id))

        def point(text: str) -> Insight:
            return Insight(observation=text, evidence_ids=[row.evidence_id])

        for dimension, phrase in fields.items():
            getattr(mix, dimension).append(point(f"{row.competitor}: {phrase}"))
        if not terms:
            gaps.append(f"Confirm pricing for {row.competitor}.")
            swot.weaknesses.append(point(
                f"Pricing for {row.competitor} cannot be established from this excerpt."
            ))
        product = fields.get("product")
        if product:
            swot.strengths.append(point(f"{row.competitor} offers {product}."))
            swot.opportunities.append(point(
                f"Test demand for a differentiated alternative to {row.competitor}'s {product}."
            ))
            swot.threats.append(point(
                f"Buyers seeking {product} may choose {row.competitor} over a new entrant."
            ))
        if fields.get("people") and fields.get("process"):
            swot.threats.append(point(
                f"Test whether buyers expect {fields['people']} alongside "
                f"{fields['process']} before launching a self-service alternative."
            ))
        if terms and product:
            swot.opportunities.append(point(
                f"Use {row.competitor}'s {terms} for {product} as a benchmark "
                "in willingness-to-pay interviews."
            ))
    if any(row.price_terms is None for row in prices) and len(prices) > 1:
        swot.threats.append(Insight(
            observation="Incomplete price coverage could lead to an incorrect price ranking.",
            evidence_ids=list(dict.fromkeys(row.evidence_id for row in prices)),
        ))
    if len({row.competitor for row in comparisons}) < 2:
        gaps.append("More competitor evidence is needed for a side-by-side comparison.")
    covered = {row.evidence_id for row in comparisons}
    covered.update(key for item in findings for key in item.evidence_ids)
    for missing in sorted(sources.keys() - covered):
        gaps.append(f"Review {missing}: no supported observation or offer extracted.")
    if not comparisons:
        gaps.append("No verified competitor offers available.")
    for section in (swot, mix):
        for key, items in section:
            if not items:
                gaps.append(f"Missing evidence for {key.replace('_', ' ')}.")
    return Analysis(
        market_findings=findings,
        competitor_comparison=comparisons, pricing_matrix=prices, swot=swot,
        four_ps=FourPs(**mix.model_dump(include=set(FourPs.model_fields))),
        seven_ps=mix, market_opportunities=swot.opportunities, risks=swot.threats,
        research_gaps=list(dict.fromkeys(gaps)), citations=data.findings,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research", required=True, type=Path)
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV)
    args = parser.parse_args()
    try:
        data = ResearchInput.model_validate_json(args.research.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        parser.error("Provide valid research JSON with unique, dated HTTPS evidence.")
    if args.env == "DEV" and data.findings:
        print("Send research excerpts to Foundry for paid analysis? [y/N]", file=sys.stderr)
        if sys.stdin.readline().strip().lower() not in {"y", "yes"}:
            return 2
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
            report = analyze(data, args.env)
    except Exception:
        print("Analysis failed. Check model connectivity and structured output.", file=sys.stderr)
        return 1
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
