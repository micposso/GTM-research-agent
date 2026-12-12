import argparse

from crewai import LLM, Agent, Crew, Task

from .settings import FoundrySettings


def main() -> None:
    parser = argparse.ArgumentParser(description="Explain a topic with a Foundry-backed crew.")
    parser.add_argument("topic", nargs="?", default="how a CrewAI crew works")
    args = parser.parse_args()
    try:
        settings = FoundrySettings.load()
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")

    llm = LLM(
        model=settings.deployment,
        custom_openai=True,
        base_url=settings.base_url,
        api_key=settings.api_key,
    )
    writer = Agent(
        role="Technical writer",
        goal="Explain technical topics to someone encountering them for the first time.",
        backstory="You write short explanations using concrete examples.",
        llm=llm,
    )
    explanation = Task(
        description="Explain {topic} in plain language and include one example.",
        expected_output="One short paragraph followed by a concrete example.",
        agent=writer,
    )
    result = Crew(agents=[writer], tasks=[explanation]).kickoff(inputs={"topic": args.topic})
    print(result.raw)
