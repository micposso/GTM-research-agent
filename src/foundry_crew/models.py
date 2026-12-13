from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .settings import FoundrySettings, ollama_settings
from .metrics import current

DEFAULT_ENV = "TEST"
PROFILES = (DEFAULT_ENV, "DEV")

if TYPE_CHECKING:
    from crewai import LLM


@dataclass(frozen=True)
class ModelConfig:
    model: str
    base_url: str
    api_key: str = field(repr=False)


def model_config(agent_name: str, env: str = DEFAULT_ENV) -> ModelConfig:
    if env == "TEST":
        model, endpoint = ollama_settings()
        return ModelConfig(model, endpoint, "ollama")
    if env == "DEV":
        settings = FoundrySettings.load(agent_name)
        return ModelConfig(settings.deployment, settings.base_url, settings.api_key)
    raise ValueError("Choose TEST or DEV.")


def model_for(agent_name: str, env: str = DEFAULT_ENV) -> "LLM":
    from crewai import LLM

    config = model_config(agent_name, env)
    llm = LLM(
        model=config.model,
        custom_openai=True,
        base_url=config.base_url,
        api_key=config.api_key,
    )
    if stage := current.get():
        stage.models.append((config.model, llm))
    return llm
