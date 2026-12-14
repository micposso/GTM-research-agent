"""Run only the Head Planner with a product or business brief."""

import argparse
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys

from pydantic import BaseModel, ConfigDict, Field
import yaml

from .crew import agent_definitions
from .models import DEFAULT_ENV, PROFILES, model_for


class ResearchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)

    target_market: str = Field(description="Customer segment and location copied from the brief")
    constraints: list[str] = Field(description="All stated limits including exclusions")
    research_objectives: list[str] = Field(min_length=1)
    questions: list[str] = Field(min_length=1)
    search_queries: list[str] = Field(default_factory=list)


def generate_plan(brief: str, env: str = DEFAULT_ENV) -> ResearchPlan:
    from crewai import Agent, Task

    path = Path(__file__).parent / "config" / "tasks.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["plan_research"]
    name = spec["agent"]
    llm = model_for(name, env)
    if env == "TEST":
        llm.temperature = 0
    planner = Agent(
        **agent_definitions()[name],
        llm=llm,
        allow_delegation=False,
        max_retry_limit=0,
        max_iter=1,
    )
    task = Task(
        name="Head Planner - build the research plan",
        agent=planner,
        description=f"{spec['description']}\nBrief: {brief}",
        expected_output=spec["expected_output"],
        response_model=ResearchPlan,
    )
    return ResearchPlan.model_validate_json(task.execute_sync().raw)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV)
    parser.add_argument("--brief", required=True, type=str.strip)
    args = parser.parse_args()
    if not args.brief:
        parser.error("Provide a nonempty business brief.")
    if args.env == "DEV":
        print("Send this brief to Foundry for paid inference? [y/N] ", file=sys.stderr)
        if sys.stdin.readline().strip().lower() not in {"y", "yes"}:
            return 2
    try:
        # Keep CrewAI progress messages out of the JSON stream.
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
            plan = generate_plan(args.brief, args.env)
    except Exception:
        print("Planning failed. Check model connectivity and structured output support.", file=sys.stderr)
        return 1
    print(plan.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
