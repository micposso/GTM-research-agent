"""Explicit, independent connectivity checks. No task execution."""

from openai import APIError, OpenAI

from .crew import agent_definitions
from .main import parse_env
from .models import ModelConfig, model_config


def probe(config: ModelConfig) -> bool:
    with OpenAI(
        base_url=config.base_url, api_key=config.api_key, timeout=45, max_retries=0
    ) as client:
        response = client.chat.completions.create(
            model=config.model,
            messages=[{"role": "user", "content": "Reply with only OK."}],
        )
    return bool(response.choices and (response.choices[0].message.content or "").strip())


def check_models(env: str) -> int:
    agents = agent_definitions()
    if env == "DEV":
        try:
            answer = input(f"Approve {len(agents)} potentially paid Foundry requests? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in {"y", "yes"}:
            print("Cancelled. No requests sent.")
            return 2

    failed = False
    for name, details in agents.items():
        model = "unconfigured"
        try:
            config = model_config(name, env)
            model = config.model
            status = "connected" if probe(config) else "empty reply"
        except ValueError:
            status = "invalid configuration"
        except APIError:
            status = "connection failed"
        print(f"{details['role']} | {model} | {status}")
        failed |= status != "connected"
    return int(failed)


def main() -> int:
    return check_models(parse_env())


if __name__ == "__main__":
    raise SystemExit(main())
