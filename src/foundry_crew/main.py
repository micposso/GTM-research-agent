import argparse

from .crew import create_agents
from .models import DEFAULT_ENV, PROFILES


def parse_env() -> str:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV,
                        help="TEST uses local Ollama (default). DEV uses Microsoft Foundry.")
    return parser.parse_args().env


def main() -> None:
    env = parse_env()
    try:
        agents = create_agents(env)
    except ValueError:
        raise SystemExit("Invalid model configuration. Check .env.example.") from None

    for agent in agents.values():
        print(f"{agent.role} | {env} | {agent.llm.model} | not tested")


if __name__ == "__main__":
    main()
