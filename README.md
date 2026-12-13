# Foundry Crew

Four CrewAI agents support market research and GTM planning. Their roles live in
`src/foundry_crew/config/agents.yaml`. Tasks and workflow execution are pending.

## Setup

Use Python 3.12 and `uv sync --locked`. Copy `.env.example` to `.env` only if
you do not already have one. Shell variables take precedence.

Agents use the configured Foundry deployment by default. Set an individual
override such as `ANALYST_AGENT_MODEL=foundry/analysis` or
`RESEARCH_AGENT_MODEL=ollama/llama3.2:3b`. Ollama uses its OpenAI-compatible
endpoint. If all four agents use Ollama, Foundry settings are optional.

## List the agents

`uv run run_crew` creates the agents and prints their roles without running tasks.

## Test the connection

```sh
uv run test-connection
```

The check sends one short chat request and exits with status 0 when the deployment returns text. Status 2 indicates a configuration error. Status 1 indicates a failed request or empty reply.
