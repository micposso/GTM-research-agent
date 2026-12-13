# Foundry Crew

Four CrewAI agents support market research and go-to-market planning.
Agent definitions live in `src/foundry_crew/config/agents.yaml`. The [Head Planner](docs/validation.md#4-run-the-head-planner) accepts a brief and returns a JSON research plan.
Other tasks remain placeholders. No workflow or external research tools run yet.

## Setup

Use Python 3.12 and run `uv sync --locked` from the repository root.
Keep your existing `.env`. For a new setup, copy `.env.example` to `.env`
and fill in only the settings needed for your profile. Shell values take precedence.

## Choose a profile

Run commands from the repository root. Omitting `--env` selects TEST.

| Command | What it does |
|---|---|
| `run_crew` | Lists the four agents and their assigned models. The status `not tested` is expected. |
| `test-connection` | Sends one short prompt per agent. Look for four rows marked `connected`. |

## Run TEST with local Ollama (default)

Start Ollama and use `ollama list` to check installed models. All agents use
`OLLAMA_MODEL` (default `llama3.2:1b`) at the local `OLLAMA_BASE_URL`.
Use a locally installed model. A failed request never switches to Foundry.

```sh
uv run run_crew --env TEST
uv run test-connection --env TEST
```

If a check fails, confirm Ollama is running and set `OLLAMA_MODEL` to an exact
name from `ollama list`. Retry the TEST check. No Foundry key is needed.

## Run DEV with Microsoft Foundry

Set `FOUNDRY_BASE_URL`, `FOUNDRY_API_KEY` and `FOUNDRY_MODEL_DEPLOYMENT`.
Use the OpenAI-compatible URL ending in `/openai/v1/`. Override deployments
individually with `HEAD_PLANNER_MODEL`, `RESEARCH_AGENT_MODEL`,
`ANALYST_AGENT_MODEL` and `STRATEGY_AGENT_MODEL`. For example,
`ANALYST_AGENT_MODEL=foundry/analysis` selects the deployment named
`analysis`. Blank overrides use the shared deployment.

```sh
uv run run_crew --env DEV
uv run test-connection --env DEV
```

Check the deployment names printed by the first command. The second command
asks for approval before sending four potentially billable requests. Type `y`
and press Enter to proceed, or press Enter alone to cancel. If one agent fails,
check its deployment override and the shared Foundry settings in `.env`.

## Tests

See the [validation guide](docs/validation.md) for pass criteria, example output
and troubleshooting. To verify the default locally, run `uv run test-connection`
without a profile. To check DEV without spending money, run
`uv run run_crew --env DEV` to inspect assignments only.

Run `uv run python -m unittest discover -s tests` for offline tests with mocked
connections. Running `uv run python tests/test_models.py --env TEST` directly
performs the same live checks as `test-connection`. Both accept TEST or DEV
and default to TEST. Each result shows the agent, model and status.
Exit codes are 0 for all connected, 1 for any failed check and 2 for cancellation
or invalid arguments.
