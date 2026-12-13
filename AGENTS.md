# Repository Guidelines

## Project Structure

The Python 3.12 package lives in `src/foundry_crew/`. Use `crew.py` for CrewAI orchestration, `settings.py` for configuration loading, and `connection.py` for the Microsoft Foundry connectivity check. The console commands are registered in `pyproject.toml`. Keep `uv.lock` in sync with dependency changes.

Read `docs/architecture.md` for the proposed four-agent market research and go-to-market workflow. The current package is a starter crew. Keep documentation clear about which features are available and which are planned.

## Development Commands

Run these commands from the repository root with uv installed.

- `uv sync --locked` prepares the local environment using the committed lockfile.
- `uv build` builds the source distribution and wheel in `dist/`.
- `uv run test-connection` checks the configured Foundry deployment.
- `uv run run_crew "office lunch delivery"` runs the starter crew with a sample topic.

The last two commands contact Foundry and may incur charges. Use them only when live testing is authorized.

## Coding Style and Naming

Follow PEP 8 with four spaces per indentation level. Use `snake_case` for modules, functions and variables, and `PascalCase` for classes such as `FoundrySettings`. Add type hints to function signatures. Keep configuration access centralized in `settings.py`. No formatter or linter is configured.

## Testing

The repository has no automated test suite or coverage threshold yet. For new offline tests, use Python’s built-in `unittest` and name files `tests/test_<module>.py`. Mock Foundry requests and cover missing settings, successful responses and provider errors. Once tests exist, run `uv run python -m unittest discover -s tests`.

## Commits and Pull Requests

Follow the short, lowercase imperative style in Git history, such as `lock dependencies`. Keep each commit focused. In pull requests, describe the change, link related issues and list checks performed. Flag any live checks skipped and explain changes to configuration or dependencies.

## Configuration and Secrets

Preserve existing local `.env` values. Use placeholders in `.env.example`. Keep credentials out of commits, logs, screenshots and test fixtures.