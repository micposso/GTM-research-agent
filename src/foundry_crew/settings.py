from dataclasses import dataclass, field
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class FoundrySettings:
    base_url: str
    deployment: str
    api_key: str = field(repr=False)

    @classmethod
    def load(cls) -> "FoundrySettings":
        load_dotenv(Path.cwd() / ".env")
        names = ("FOUNDRY_BASE_URL", "FOUNDRY_MODEL_DEPLOYMENT", "FOUNDRY_API_KEY")
        values = {name: os.getenv(name, "").strip() for name in names}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ValueError(f"Set {', '.join(missing)} in .env or the environment.")

        base_url = values["FOUNDRY_BASE_URL"].rstrip("/")
        url = urlsplit(base_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.hostname.startswith("your-resource.")
            or not url.path.endswith("/openai/v1")
            or url.query
            or url.fragment
        ):
            raise ValueError("Set FOUNDRY_BASE_URL to your HTTPS Foundry URL ending in /openai/v1/.")
        return cls(base_url + "/", values["FOUNDRY_MODEL_DEPLOYMENT"], values["FOUNDRY_API_KEY"])


def model_selection(agent_name: str) -> tuple[str, str, str]:
    """Return provider, optional model override and Ollama endpoint."""
    load_dotenv(Path.cwd() / ".env")
    key = f"{agent_name.upper()}_MODEL"
    value = os.getenv(key, "").strip()
    provider, _, model = value.partition("/")
    if value and (provider not in {"foundry", "ollama"} or not model.strip()):
        raise ValueError(f"Set {key} to foundry/<deployment> or ollama/<model>.")
    endpoint = os.getenv("OLLAMA_BASE_URL", "").strip() or "http://localhost:11434/v1"
    return provider or "foundry", model.strip(), endpoint
