from pathlib import Path

from crewai import Agent
import yaml

from .models import model_for


def create_agents() -> dict[str, Agent]:
    path = Path(__file__).parent / "config" / "agents.yaml"
    definitions = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        name: Agent(**details, llm=model_for(name), allow_delegation=False)
        for name, details in definitions.items()
    }


def main() -> None:
    try:
        agents = create_agents()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    for agent in agents.values():
        print(agent.role)
