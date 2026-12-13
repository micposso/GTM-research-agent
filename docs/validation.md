# Validate the execution profiles

Run these commands from the repository root after the [README setup](../README.md#setup).
The checks cover model selection and connectivity only. They do not run research tasks.

## 1. Check configuration offline

```sh
uv run python -m unittest discover -s tests -v
uv run run_crew
uv run run_crew --env DEV
```

- **Offline tests pass** when the suite ends with `OK`. It mocks requests and checks profile selection, independent assignments, invalid settings, refusal of paid calls and local failure without fallback.
- **TEST passes** when the default listing shows four agents using TEST and the same local model. Setting `--env TEST` explicitly gives the same assignments.
- **DEV passes** when each agent shows DEV and its intended Foundry deployment. Check against the four overrides in `.env.example`. Blank overrides use `FOUNDRY_MODEL_DEPLOYMENT`. Use distinct configured deployments to check independent selection.
- Both listings should say `not tested`. A missing agent, incorrect model or unexpected provider fails that check. Listing alone cannot confirm connectivity.

## 2. Check local Ollama connectivity

Start Ollama and confirm the chosen model appears in `ollama list`. Run either command once.

```sh
uv run test-connection --env TEST
uv run python tests/test_models.py --env TEST
```

Both commands send one short request per agent. Example output with the default model follows.

```text
Head Planner | llama3.2:1b | connected
Research Agent | llama3.2:1b | connected
Analyst Agent | llama3.2:1b | connected
Strategy Agent | llama3.2:1b | connected
```

## 3. Check the DEV approval prompt

Run `uv run test-connection --env DEV` and press Enter without typing anything.
The approval check passes if it prints `Cancelled. No requests sent.` and exits
with code 2. This leaves live DEV connectivity unverified.

Only with approval for four potentially billable calls, repeat the command and
enter `y`. Compare each returned deployment name to the DEV listing.

## Interpret live results

A live check passes when all four expected agents show the correct model and
`connected` with exit code 0. Each must return nonempty text. Any failed
agent gives exit code 1, even if the others succeed. Exit code 2 indicates
cancellation or invalid command arguments. Inspect `$LASTEXITCODE` in PowerShell.

| Symptom | Action |
|---|---|
| Invalid configuration | Check the variable names in `.env.example` and shell overrides. TEST requires a local endpoint. DEV requires a valid HTTPS resource URL ending in `/openai/v1/`. |
| TEST connection failed | Check Ollama is running, the port matches and the exact model tag is installed. Stay on TEST while troubleshooting. |
| DEV connection failed | Verify the resource, deployment name, access and quota. Obtain approval before retrying. |
| Empty reply | Check that the model supports chat completions and returns text. |
| Wrong assignment | Check the selected profile and shell variables, which take precedence over `.env`. |

Record only the profile, agent, model, status and exit code. Keep credentials and raw responses private.
