"""Draft a go-to-market strategy from a brief and a saved Analyst report."""

import argparse
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys

from pydantic import Field, model_validator
import yaml

from .analyst import Analysis, Record, ResearchInput
from .crew import agent_definitions
from .guardrails import Limits
from .models import DEFAULT_ENV, PROFILES, model_for
from .research import Finding


class StrategyInput(Record):
    brief: str = Field(min_length=1)
    analysis: Analysis

    @model_validator(mode="after")
    def check_evidence(self) -> "StrategyInput":
        Limits.from_brief(self.brief)
        data = self.analysis
        ResearchInput(findings=data.citations, unanswered_questions=data.research_gaps)
        sources = {item.evidence_id: item for item in data.citations}
        if not sources:
            raise ValueError("At least one sourced finding is required.")
        for row in data.competitor_comparison:
            source = sources.get(row.evidence_id)
            if (not source or row.offer != source.quote
                    or not source.supports_name(row.competitor)):
                raise ValueError("Offer does not match its source.")
        for price in data.pricing_matrix:
            source = sources.get(price.evidence_id)
            if (not source or not source.supports_name(price.competitor)
                    or (price.price_terms is not None and price.price_terms not in source.quote)):
                raise ValueError("Unverified price.")
        for item in data.market_findings + data.market_opportunities + data.risks:
            if not item.evidence_ids or set(item.evidence_ids) - sources.keys():
                raise ValueError("Unknown insight source.")
        return self


class LaunchStep(Record, str_min_length=1):
    planned_spend: str = Field(description="Proposed incremental cost with currency, or zero")
    timing: str
    channel: str
    action: str
    success_metric: str


class StrategyDraft(Record, str_min_length=1):
    ideal_customer_profile: str
    value_proposition: str
    differentiation: str
    messaging: str
    launch_plan: list[LaunchStep] = Field(min_length=1, max_length=6)
    assumptions: list[str] = Field(min_length=1)
    risks_and_mitigations: list[str] = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class Strategy(StrategyDraft):
    provisional: bool = False
    brief: str
    research_gaps: list[str]
    citations: list[Finding]


def generate_draft(data: StrategyInput, env: str, feedback: str = "") -> StrategyDraft:
    from crewai import Agent, Task

    path = Path(__file__).parent / "config" / "tasks.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["draft_strategy"]
    name = spec["agent"]
    llm = model_for(name, env)
    if env == "TEST":
        llm.temperature = 0
        llm.max_tokens = 1800
    agent = Agent(**agent_definitions()[name], llm=llm, allow_delegation=False,
                  max_retry_limit=0, max_iter=1)
    context = data.model_dump_json(exclude={"analysis": {
        "citations": {"__all__": {"source_url", "retrieved_at"}},
        "four_ps": True, "seven_ps": True, "swot": True,
    }})
    description = spec["description"] + "\n" + context + "\nBusiness brief: " + data.brief
    description += "\n" + Limits.from_brief(data.brief).instructions() + "\n" + feedback
    task = Task(name="Strategy Agent - draft the launch plan",
                agent=agent, description=description,
                expected_output=spec["expected_output"], response_model=StrategyDraft)
    return StrategyDraft.model_validate_json(task.execute_sync().raw)


def strategize(data: StrategyInput, env: str = DEFAULT_ENV) -> Strategy:
    limits = Limits.from_brief(data.brief)
    sources = {item.evidence_id: item for item in data.analysis.citations}
    feedback = ""
    for attempt in range(3):
        draft = generate_draft(data, env, feedback) if attempt else generate_draft(data, env)
        ids = list(dict.fromkeys(draft.evidence_ids))
        errors = limits.errors(draft.launch_plan)
        if set(ids) - sources.keys():
            errors.append("Unknown strategy source.")
        if not errors:
            break
        feedback = f"Revise attempt {attempt + 1}: " + " ".join(errors)
        print(f"Attempt {attempt + 1} rejected: {' '.join(errors)}", file=sys.stderr)
    else:
        raise GuardrailError(feedback)
    gaps = data.analysis.limitations
    return Strategy(**draft.model_dump(exclude={"evidence_ids"}), evidence_ids=ids,
                    brief=data.brief, research_gaps=gaps, provisional=bool(gaps),
                    citations=[sources[key] for key in ids])


class GuardrailError(ValueError):
    """No acceptable draft within the attempt limit."""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", required=True, type=Path)
    parser.add_argument("--brief", required=True)
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV)
    args = parser.parse_args()
    try:
        report = Analysis.model_validate_json(args.analysis.read_text(encoding="utf-8-sig"))
        data = StrategyInput(brief=args.brief, analysis=report)
    except (ValueError, OSError):
        parser.error("Check analysis and brief. Use one USD cap, duration and channel family.")
    if args.env == "DEV":
        print("Allow up to 3 paid Foundry strategy drafts? [y/N]", file=sys.stderr)
        if sys.stdin.readline().strip().lower() not in {"y", "yes"}:
            return 2
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
            result = strategize(data, args.env)
    except GuardrailError:
        print("No valid strategy after three attempts.", file=sys.stderr)
        return 1
    except Exception:
        print("Strategy failed. Check connectivity, output and evidence IDs.", file=sys.stderr)
        return 1
    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
