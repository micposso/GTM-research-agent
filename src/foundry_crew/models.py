from crewai import LLM

from .settings import FoundrySettings, model_selection


def model_for(agent_name: str) -> LLM:
    """Use each provider's OpenAI-compatible endpoint with separate credentials."""
    provider, model, endpoint = model_selection(agent_name)
    if provider == "ollama":
        return LLM(model=model, custom_openai=True, base_url=endpoint, api_key="ollama")

    settings = FoundrySettings.load()
    return LLM(
        model=model or settings.deployment,
        custom_openai=True,
        base_url=settings.base_url,
        api_key=settings.api_key,
    )
