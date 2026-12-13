from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from .models import DEFAULT_ENV, model_for

if TYPE_CHECKING:
    from crewai import Agent


def agent_definitions() -> dict[str, dict[str, str]]:
    path = Path(__file__).parent / "config" / "agents.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def create_agents(env: str = DEFAULT_ENV) -> dict[str, "Agent"]:
    from crewai import Agent

    return {
        name: Agent(**details, llm=model_for(name, env), allow_delegation=False)
        for name, details in agent_definitions().items()
    }
