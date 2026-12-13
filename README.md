# Foundry Crew

Four CrewAI agents support market research and go-to-market planning.
Agent definitions live in `src/foundry_crew/config/agents.yaml`. The [Head Planner](docs/validation.md#4-run-the-head-planner) accepts a brief and returns a JSON research plan.
The Research Agent reads a saved plan. The Analyst reads saved research findings.
The Strategy Agent reads a brief and saved analysis. Run the agents independently
or together through the sequential CrewAI Flow. Final report assembly and
Google Docs export are pending. See the [project checklist](TODO.md).

## Capstone submission status

Reviewed December 13, 2026. The assignment requires independent CrewAI and
n8n implementations. See the [architecture](docs/architecture.md) and
[test runs and debugging notes](docs/validation.md).

| Required submission | Evidence in this repository | Work remaining |
| --- | --- | --- |
| CrewAI uv project | Python package, pyproject.toml, uv.lock, four agents, Flow, tests | Finish report assembly, tables and Markdown, Docs/PDF export and run metrics |
| Exported n8n workflow JSON | No export found | Verify Ubuntu setup, connect MCP, execute each node through Docs Writer, remove credentials and export |
| Sample Google Doc | No document link found | Generate a linked GTM report, check formatting and citations, test the PDF option |
| CrewAI chatbot screenshots | No screenshots found | Capture a real interaction showing the brief, results and document link |
| README | Setup, architecture links, test instructions and known failures | Add Ubuntu/n8n setup, artifact links and measured comparison results |

### Results against the rubric

The GPT-5.5 direct-page run and the external search check tested different
paths. Neither establishes final acceptance for both implementations.

| Measure | Target | Evidence so far |
| --- | --- | --- |
| Linked answers | At least 90% | Direct menu 3/3. External search 0/1. Review whether each cited passage answers its question. |
| Source quality | At least 80% primary or top-tier, zero broken links | The three direct answers share one first-party URL. Check all final document links and classify sources. |
| Latency | Under 15 minutes | 337 seconds to strategy JSON including review. Time through document creation is unknown. |
| Strategy | Human rating at least 4/5 | Score clarity, feasibility and differentiation. Approval to continue is not a score. |
| Reproducibility | At least 80% consistent facts | Repeat the same fixed brief and compare agreed facts against expected answers. |
| Cost | Within agreed per-run cap | Set the API cap and record actual usage. The $500 marketing budget is separate. |

For comparison, run the same brief and expected facts on both systems.
Record linked answers, source checks, elapsed time, spend, successful
runs out of attempts, repeated facts and human scores. Keep failures in
the comparison. No n8n measurements are available here yet.

## Run the four-agent workflow

After setup, start Ollama and replace the example URL with a relevant public
HTTPS page containing competitor offers. In PowerShell, use single quotes
around the brief to preserve dollar amounts.

```powershell
uv run python -m foundry_crew.workflow --source https://example.com/menu --brief 'Launch vegetarian office lunch delivery in Boston. $500 maximum over four weeks, direct outreach only.'
```

TEST uses local models and fetches the supplied page over the network.
For a seller's own menu, optionally add `--seller 'Business Name'` to
`--source`. Confirm the publisher yourself. The flow checks that the exact
name and each quote occur on the page, then keeps the name separately as
`page_seller`. This text check cannot establish ownership. Use trusted
saved reports, as downstream stages do not refetch pages. Search mode
does not allow a shared seller label.
For paid search, replace `--source URL` with one or more `--domain publisher.example`
options. SerpAPI requires a key and separate approval even in TEST.
DEV requires approval before paid Foundry inference.

Each run writes JSON to its own ignored `runs/gtm-*/` directory. Review
the saved evidence before accepting gaps. See [workflow validation](docs/validation.md#8-validate-the-four-agent-flow).

## Discover sources using the external search MCP

Run commands from the GTM repository root. The client starts a trusted
local STDIO server via `uv --directory ../search-MCP run --locked --env-file .env python server.py`.
Set `SEARCH_MCP_DIR` in this project's local environment for a different
checkout. The current external server uses SearchApi.io and reads
`SEARCHAPI_API_KEY` from its own .env. The assignment names SerpAPI.
Use the direct SerpAPI route for that requirement in CrewAI and configure
SerpAPI in n8n unless the instructor accepts the alternative.
Check the handshake and tool schema without paying for a search.

```powershell
uv run python -m foundry_crew.mcp_client
```

Choose one of these examples. Each requires separate approval before
spending search credits, including when using local Ollama.

```powershell
uv run python -m foundry_crew.research --mcp-search --plan plan.json
uv run python -m foundry_crew.workflow --mcp-search --brief 'Compare boxed lunch catering for Boston office managers. Ask a separate pricing question per competitor. Plan four weeks of direct outreach with a $500 cap.'
```

The client previews queries for up to five distinct questions and calls
`web_search` once per query with a limit of five results. Extra questions stay
unanswered. Review the proposed hosts before allowing page reads. Declining
at this point stops the run but cannot undo searches. The page reader tries
up to two eligible URLs per question and caches each page within the run.
The Research Agent keeps at most one verified excerpt per question. Search
snippets are never used as citations. The server is closed after discovery.
Use `--domain` separately for direct, domain-restricted SerpAPI queries or
`--source` for a single page without search.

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

## Run the Research Agent independently

To [check MCP or SerpAPI separately](docs/validation.md#independent-integration-checks), use the standalone tool checks. Neither runs a model.

Save the Head Planner's JSON as a UTF-8 file named `plan.json`. Review the plan
before sharing any content with an external service. Run one of these commands
from the repository root with your chosen public URL or publisher hostname.

```powershell
uv run python -m foundry_crew.research --plan plan.json --source https://www.python.org/about/ --env TEST
uv run python -m foundry_crew.research --plan plan.json --domain www.python.org --env TEST
```

- **Direct page** reads one approved page through the bundled in-process MCP server. Choose a page relevant to your questions. This option needs no search key.
- **Search** requires `SERPAPI_API_KEY` in your local environment. Repeat `--domain` to allow additional exact hostnames. Each unique question can use one paid Google search via SerpAPI. The command asks for approval first, even in TEST.
- **Model** defaults to local Ollama. Use `--env DEV` for the Research Agent's Foundry deployment. This requires separate approval before sending the plan context and page text.

Inspect the JSON findings and unanswered questions. Review excerpts in context before relying on them. See [research validation](docs/validation.md#5-validate-the-research-agent) for limits and pass criteria.

## Run the Analyst independently

Start Ollama and try the fictional sample first.

```powershell
uv run python -m foundry_crew.analyst --env TEST --research tests/fixtures/sample_research.json
```

Replace the sample path with the Research Agent's saved UTF-8 JSON output.
The Analyst returns JSON with competitor and pricing tables, SWOT, the 4P and
7P marketing mix, opportunities, risks, research gaps and original citations.
It performs no searches and runs no other agent. TEST is the default.
Use `--env DEV` only with approval to send research excerpts to the configured
Foundry deployment. See [Analyst validation](docs/validation.md#6-validate-the-analyst).

## Run the Strategy Agent independently

Use the synthetic Analyst report at the repository root. Supply the original
business goal and constraints separately because the report omits the brief.

```powershell
uv run python -m foundry_crew.strategy --analysis analysis.json --brief "Pilot vegetarian lunch delivery for office managers in Boston over four weeks using direct outreach."
```

TEST uses local Ollama. DEV asks before sending the brief and analysis to
Foundry for a paid call. See [strategy validation](docs/validation.md#7-validate-the-strategy-agent).

See the [manually authored example](strategy.json) and [constraint review](docs/validation.md#synthetic-constraint-review).
Review spending, timing, and channel choices before using a generated plan.
The Strategy Agent checks declared spend, timing and channel fields for
[supported brief formats](docs/validation.md#phase-vii-b-guardrails).
It can request two corrections. DEV approval covers up to three paid drafts.
