"""Per-workflow metrics. Never serialize prompts, credentials or model objects."""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
import json
from pathlib import Path
from time import perf_counter
from typing import Any

# Approximate USD per million standard tokens: input, cached input, output.
RATES = {"gpt-5.5": (5, 0.50, 30), "gpt-5-mini": (0.25, 0.025, 2)}


@dataclass
class Stage:
    seconds: float = 0
    approval_seconds: float = 0
    searches: int = 0
    research_counts: dict[str, int] = field(default_factory=dict)
    question_counts: dict[int, dict[str, int]] = field(default_factory=dict)
    models: list[tuple[str, Any]] = field(default_factory=list, repr=False)

    def summary(self, env: str) -> dict:
        names = {name for name, _ in self.models}
        name = next(iter(names)) if len(names) == 1 else None
        inputs = cached = outputs = requests = 0
        complete = True
        for _, llm in self.models:
            usage = llm.get_token_usage_summary()
            inputs += usage.prompt_tokens
            cached += usage.cached_prompt_tokens
            outputs += usage.completion_tokens
            requests += usage.successful_requests
            complete &= usage.total_tokens > 0
        cost = 0.0
        if env == "DEV" and self.models:
            if not complete or name not in RATES:
                cost = None
            else:
                prompt, cache, completion = RATES[name]
                cost = round(((inputs - cached) * prompt + cached * cache
                              + outputs * completion) / 1_000_000, 9)
        return dict(model=name, seconds=round(self.seconds, 3),
                    approval_seconds=round(self.approval_seconds, 3),
                    searches=self.searches, research_counts=self.research_counts,
                    question_counts=self.question_counts,
                    successful_requests=requests,
                    input_tokens=inputs, cached_input_tokens=cached,
                    output_tokens=outputs, usage_complete=complete, estimated_llm_usd=cost)


current: ContextVar[Stage | None] = ContextVar("current_stage", default=None)


def count_search() -> None:
    if stage := current.get():
        stage.searches += 1


def count_research(event: str, number: int = 1) -> None:
    if stage := current.get():
        counts = stage.research_counts
        counts[event] = counts.get(event, 0) + number


def count_question(index: int, **counts: int) -> None:
    """Use the one-based plan position instead of saving prompts or source URLs."""
    if stage := current.get():
        row = stage.question_counts.setdefault(index, {})
        for key, number in counts.items():
            row[key] = row.get(key, 0) + number


class RunMetrics:
    def __init__(self, directory: Path, env: str) -> None:
        self.path = directory / "metrics.json"
        self.env = env
        self.started = perf_counter()
        self.stages: dict[str, Stage] = {}

    def save(self, status: str) -> None:
        rows = {name: stage.summary(self.env) for name, stage in self.stages.items()}
        costs = [row["estimated_llm_usd"] for row in rows.values()]
        elapsed = perf_counter() - self.started
        wait = sum(stage.approval_seconds for stage in self.stages.values())
        report = dict(status=status, profile=self.env, stages=rows,
                      elapsed_seconds=round(elapsed, 3),
                      active_seconds=round(elapsed - wait, 3),
                      search_requests=sum(s.searches for s in self.stages.values()),
                      estimated_llm_usd=None if None in costs else round(sum(costs), 9))
        self.path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def measure(name: str) -> Callable:
    def decorate(method: Callable[..., Awaitable[None]]) -> Callable:
        @wraps(method)
        async def wrapped(flow: Any) -> None:
            stage = Stage()
            token = current.set(stage)
            start = perf_counter()
            try:
                await method(flow)
            finally:
                current.reset(token)
                stage.seconds = perf_counter() - start
                flow.metrics.stages[name] = stage
                flow.metrics.save("running")
        return wrapped
    return decorate
