from collections.abc import Iterator
from contextlib import contextmanager, nullcontext, redirect_stdout
from contextvars import ContextVar
import os
from pathlib import Path
import sys
from typing import TYPE_CHECKING

import yaml

from .models import DEFAULT_ENV, model_for

if TYPE_CHECKING:
    from crewai import Agent


_verbose = ContextVar("workflow_verbose", default=False)


@contextmanager
def workflow_console(verbose: bool) -> Iterator[None]:
    """Route CrewAI's console away from the CLI's JSON output."""
    from crewai.events.event_bus import crewai_event_bus

    token = _verbose.set(verbose)
    output = nullcontext(sys.stderr) if verbose else open(os.devnull, "w", encoding="utf-8")
    try:
        with output as stream, redirect_stdout(stream):
            try:
                yield
            finally:
                crewai_event_bus.flush()
    finally:
        _verbose.reset(token)


def progress(message: str) -> None:
    if _verbose.get():
        print(message, file=sys.stderr, flush=True)


def agent_definitions() -> dict[str, dict[str, str | bool]]:
    path = Path(__file__).parent / "config" / "agents.yaml"
    definitions = yaml.safe_load(path.read_text(encoding="utf-8"))
    if _verbose.get():
        for details in definitions.values():
            details["verbose"] = True
    return definitions


def create_agents(env: str = DEFAULT_ENV) -> dict[str, "Agent"]:
    from crewai import Agent

    return {
        name: Agent(**details, llm=model_for(name, env), allow_delegation=False)
        for name, details in agent_definitions().items()
    }
