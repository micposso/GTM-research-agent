# Repository Guidelines

## Project Structure

The Python 3.12 package lives in `src/foundry_crew/`. Use `crew.py` for CrewAI orchestration, `settings.py` for configuration loading, and `connection.py` for the Microsoft Foundry connectivity check. The console commands are registered in `pyproject.toml`. Keep `uv.lock` in sync with dependency changes.

Read `docs/architecture.md` for the four-agent market research and go-to-market workflow. Keep documentation clear about which features are available and which are planned.

## Development Commands

Run these commands from the repository root with uv installed. Use the [Windows PowerShell, Windows CMD and macOS Terminal setup](README.md#setup). Label each new example with its purpose, shell, potential charges and outputs. Keep shared commands on one line.

- `uv sync --locked` prepares the local environment using the committed lockfile.
- `uv build` builds the source distribution and wheel in `dist/`.
- `uv run run_crew --env DEV` lists the configured Foundry deployments without calling them.
- `uv run test-connection --env TEST` checks local Ollama connections.
- `uv run test-connection --env DEV` requests approval for four potentially billable Foundry calls. Run only when authorized.
- `uv run python -m foundry_crew.mcp_client` checks the search server without sending a query.
- `uv run google-login` opens browser consent and saves local credentials. See [Google sign-in](README.md#google-sign-in).

## Run the full workflow

For an authorized live run with local output only, use the following command from the repository root. Foundry and MCP searches may incur charges.

```text
uv run python -m foundry_crew.workflow --env DEV --mcp-search --search-limit 22 --retry-searches 2
```

Paste the brief and press Enter twice. Keep the full workflow unattended by default after brief entry. Append `--approvals` to enable human review. For an authorized upload, append `--google-doc` for a native Doc or `--google-doc --pdf` for both files. Check the destination before running. The workflow uploads without confirmation by default. [Re-export a saved run](README.md#reuse-a-saved-run) to avoid repeating paid calls. The standalone writer prompts for upload.

Open `runs/<run-id>/report.html` or `report.md` in the same folder. Keep evidence validation active, label strategies based on incomplete evidence as provisional, and save a partial report if a run stops before strategy generation.

## Coding Style and Naming

Follow PEP 8 with four spaces per indentation level. Use `snake_case` for modules, functions and variables, and `PascalCase` for classes such as `FoundrySettings`. Add type hints to function signatures. Keep configuration access centralized in `settings.py`. No formatter or linter is configured.

## Testing

For new offline tests, use Python’s built-in `unittest` and name files `tests/test_<module>.py`. Mock Foundry requests and cover missing settings, successful responses and provider errors. Run `uv run python -m unittest discover -s tests`.

## Commits and Pull Requests

Follow the short, lowercase imperative style in Git history, such as `lock dependencies`. Keep each commit focused. In pull requests, describe the change, link related issues and list checks performed. Flag any live checks skipped and explain changes to configuration or dependencies.

## Configuration and Secrets

Preserve existing local `.env` values and the ignored `.google/` folder. Keep OAuth client JSON, tokens and private report URLs out of tracked docs. Use placeholders in `.env.example`. Keep credentials out of commits, logs, screenshots and test fixtures.
