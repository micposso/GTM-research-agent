# Foundry Crew

Four CrewAI agents support market research and go-to-market planning.
Agent definitions live in `src/foundry_crew/config/agents.yaml`. The [Head Planner](docs/validation.md#4-run-the-head-planner) accepts a brief and returns a JSON research plan.
The Research Agent reads a saved plan. The Analyst reads saved research findings.
The Strategy Agent reads a brief and saved analysis. Run the agents independently
or together through the sequential CrewAI Flow. Completed runs include local
reports and support opt-in Google Docs export. See the [project checklist](TODO.md).

## Start here on Windows or macOS

**First time?** Follow [Setup](#setup), then [Google sign-in](#google-sign-in)
if you want Drive exports. **Already configured?** Open the project folder in
Windows PowerShell, Windows Command Prompt (CMD) or macOS Terminal (zsh).
All commands marked `text` work in all three shells. Copy one command at a time.

| Goal | What runs | What gets saved |
| --- | --- | --- |
| [Full run with Google export](#run-the-four-agent-workflow) | All four agents, paid Foundry and MCP search | Local reports, Google Doc and PDF when strategy succeeds |
| [Local reports only](#run-without-google-export) | Same paid agents and search | Local reports only |
| [Reuse an existing run](#reuse-a-saved-run) | Report writer only, no searches or model calls | Regenerate local files or export to Drive |
| [Check configuration](#choose-a-profile) | List assignments or test connections | Terminal output |
| [Test offline](#tests) | Mocked tests | Pass or failure summary |

## Run the four-agent workflow

**Full run with Google Doc and PDF.** This sends your brief and research to
Foundry, searches via MCP and uploads the report to your configured Drive folder.
On the original setup the destination is **My Drive / GTM Research Reports**.

```text
uv run python -m foundry_crew.workflow --env DEV --mcp-search --search-limit 22 --retry-searches 2 --google-doc --pdf
```

Paste your brief directly when prompted. Press **Enter twice** (Return twice
on Mac). Avoid blank lines inside the brief. Dollar amounts are safe here.
Do not enter a shell variable such as `$brief`. No prompt file is needed.

| Option | Effect |
| --- | --- |
| `--env DEV` | Use the configured Microsoft Foundry deployments. Omitting it selects local Ollama TEST. |
| `--mcp-search` | Start the sibling search server. Searches may incur charges in either profile. |
| `--search-limit 22` | Allow up to 22 initial and alternate searches combined. Default 5. |
| `--retry-searches 2` | Allow up to two more searches for gaps. Default 0. |
| `--google-doc` | Upload a native Google Doc. Without `--pdf`, skip the PDF. |
| `--pdf` | Include the Google Doc and save a PDF locally and on Drive. |
| `--approvals` | Pause for human review before paid calls, discovered hosts, gaps and uploads. Omit for unattended execution. |
| `--quiet` | Hide native CrewAI panels and handoff messages. Keep file paths, warnings and approval prompts. |
| `--verbose` | Request the native panels and handoffs even when redirecting standard error. |

### Watch the agents work

In Windows PowerShell, CMD and macOS Terminal the full workflow shows
CrewAI Flow, task, agent and final answer panels automatically when standard
error is a terminal. The workflow adds handoff summaries between stages.
For example, a successful run might include these lines.

```text
[1/4] Head Planner  |  Building research questions
[2/4] Head Planner -> Research Agent  |  plan.json  |  12 questions
[3/4] Research Agent -> Analyst  |  research.json  |  10 findings, 8 unanswered questions
[4/4] Analyst -> Strategy Agent  |  analysis.json  |  0 offers, 8 gaps
Strategy Agent -> Report Writer  |  strategy.json  |  HTML and Markdown
Report Writer -> Google Drive  |  Google Doc and PDF
```

The Research Agent may run a task for each readable page. Watch the question
and search counters during long searches. The report writer is a workflow step.
The Drive step appears only for requested exports. Check the final report path
and status after the Flow ends, since export runs after the agent steps.

**Classroom demos.** Use a fictional brief. Native panels can display task
inputs, source excerpts and answers. Standard error carries progress. Redirecting
it to a file disables panels by default. Standard output still carries the final
strategy JSON, which can include the brief even with `--quiet`. Neither display
flag changes spending approvals.

### Run without Google export

**Same research budget, local output.** Omit both upload flags.

```text
uv run python -m foundry_crew.workflow --env DEV --mcp-search --search-limit 22 --retry-searches 2
```

**Shorter run with default search limits.**


```text
uv run python -m foundry_crew.workflow --env DEV --mcp-search
```

The workflow runs unattended after brief entry. Both search modes can incur
charges even in TEST. Standalone commands retain their own prompts. The
terminal prints the run directory and local HTML report path.

**Scripted input.** You can still pass `--brief` for scripted runs.
To load a saved UTF-8 brief in any supported shell, use
`uv run python -m foundry_crew.workflow --env DEV --mcp-search --brief-file "runs/my brief.txt"`.

**Single-page TEST run without paid search.** After setup, start Ollama and replace the example URL with a relevant public
HTTPS page containing competitor offers. Use double quotes and write amounts as USD for portable inline examples.

```text
uv run python -m foundry_crew.workflow --source https://example.com/menu --brief "Launch vegetarian office lunch delivery in Boston. USD 500 maximum over four weeks, direct outreach only."
```

TEST uses local models and fetches the supplied page over the network.
For a seller's own menu, optionally add `--seller "Business Name"` to
`--source`. Confirm the publisher yourself. The flow checks that the exact
name and each quote occur on the page, then keeps the name separately as
`page_seller`. This text check cannot establish ownership. Use trusted
saved reports, as downstream stages do not refetch pages. Search mode
does not allow a shared seller label.
For paid search, replace `--source URL` with one or more `--domain publisher.example`
options. SerpAPI requires a key even in TEST.

Each run writes JSON to its own ignored `runs/gtm-*/` directory. Review
the saved evidence before acting on the plan. A strategy with gaps is labeled
provisional. Without any evidence the run skips strategy and saves a partial
report. See [workflow validation](docs/validation.md#8-validate-the-four-agent-flow).

### What each output contains

| File inside `runs/gtm-*/` | Purpose |
| --- | --- |
| `plan.json` | Planner questions, objectives, constraints and proposed queries |
| `research.json` | Source URLs, excerpts, organizations and unanswered questions |
| `analysis.json` | Analyst comparisons, market findings and evidence gaps |
| `strategy.json` | GTM recommendations, launch actions and provisional status |
| `report.html`, `report.md` | Local readable reports, including partial results |
| `metrics.json` | Run status, timings, search counts and estimated model cost |
| `google-doc.txt` | Link to the exported Google Doc |
| `google-folder.txt` | Link to this run's dated Google Drive subfolder for new exports |
| `report.pdf`, `google-pdf.txt` | Local PDF snapshot and link to its Drive copy |

Skipped stages and unrequested exports have no corresponding files.

### Workflow metrics

`metrics.json` records the outcome, stage durations, model deployment names,
reported input and output tokens, search attempts and estimated model spend.
Elapsed time starts at flow construction after any initial DEV consent. Active
time subtracts subsequent approvals. A skipped model has no deployment name.
Research counts distinguish links selected per query, distinct readable or
empty pages, missing selections, rejected excerpts and unanswered questions.

Rates in `metrics.py` are USD estimates per million input, cached input
and output tokens. GPT-5.5 uses 5 / 0.50 / 30 from the
[OpenAI price reference](https://developers.openai.com/api/docs/models/gpt-5.5).
GPT-5 mini uses 0.25 / 0.025 / 2 from
[Microsoft's Global pricing](https://devblogs.microsoft.com/foundry/whats-new-in-azure-ai-foundry-august-2025/).
Check your Azure billing tier before budgeting. Cached tokens are part of
input. An unknown DEV rate or missing usage returns a null estimate.
Search fees and infrastructure are excluded. Tracking does not enforce
a spending cap. See the [paired trials](docs/validation.md#paired-model-trials).

## Run from self-hosted n8n

Import [gtm-research.json](n8n/gtm-research.json) from file in n8n.
This workflow calls the existing Python pipeline in one command. It requires
a trusted self-hosted worker with [Execute Command](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.executecommand/)
enabled. This node is disabled by default in n8n 2 and unavailable on n8n Cloud.
Restrict workflow editing to trusted operators who may run shell commands.

1. Complete the project and MCP setup below under the worker account.
   Ensure uv is on its PATH. For Docker, install the dependencies and mount
   the project, search server, configuration and persistent runs directory
   inside the worker container.
2. In **Run four agents and report writer**, adjust the Windows CMD checkout
   path. For Ubuntu or another POSIX shell replace the part before `&&`
   with `cd "/path/to/GTM-research-agent"` in expression mode.
3. Save the UTF-8 brief as `runs/brief.txt` in that checkout. Create the
   directory if needed. Keep the file unchanged until the run starts.
4. Review **Run settings**. DEV uses Foundry, TEST uses Ollama. Both send
   searches to the external MCP server. Foundry and searches can incur
   charges. Defaults allow 22 searches plus 2 recovery searches. Output
   defaults to `local`. For `doc` or `pdf` (both Doc and PDF), finish
   Google sign-in and check the destination first. Uploads are unattended.
5. Click **Execute workflow**. **Report and strategy** returns the strategy,
   report paths on the worker and any verified export links. Manual node
   output may contain the brief and private links. On failure inspect the
   run directory for partial reports before repeating paid steps.

## Discover sources using the external search MCP

Run commands from the GTM repository root. The client starts a trusted
local STDIO server via `uv --directory ../search-MCP run --locked --env-file .env python server.py`.
Set `SEARCH_MCP_DIR` in this project's local environment for a different
checkout. The current external server uses SearchApi.io and reads
`SEARCHAPI_API_KEY` from its own .env. The assignment names SerpAPI.
Use the direct SerpAPI route for that requirement in CrewAI and configure
SerpAPI in n8n unless the instructor accepts the alternative.
Check the handshake and tool schema without paying for a search.

```text
uv run python -m foundry_crew.mcp_client
```

**Research only.** Use a saved plan with local Ollama and paid MCP search.

```text
uv run python -m foundry_crew.research --mcp-search --plan plan.json
```

**Full TEST workflow.** Use local Ollama and paid MCP search with an inline brief.

```text
uv run python -m foundry_crew.workflow --mcp-search --brief "Compare boxed lunch catering for Boston office managers. Ask a separate pricing question per competitor. Plan four weeks of direct outreach with a USD 500 cap."
```

The client selects up to five queries by default and calls
`web_search` once per query with a limit of five results. Extra questions stay
unanswered. With approvals enabled, review proposed hosts before page reads. Declining
at this point stops the run but cannot undo searches. The page reader tries
up to five eligible URLs per question and caches each page within a pass.
Discovery strips tracking parameters and fragments, validates Google result
destinations and permits common public lookup fields such as county, page and
year. Unknown query fields are rejected. The reader supports HTML tables and
text PDFs up to 5 MB (first 20 pages, 60,000 characters, no OCR).
The Research Agent retains up to three distinct excerpts per ordinary question.
Directory questions can return multiple named organizations with source IDs.
Review their location, eligibility and licensing independently. Search
snippets are never used as citations. The server is closed after discovery.
Use `--domain` separately for direct, domain-restricted SerpAPI queries or
`--source` for a single page without search.

### Search coverage and recovery

Both research commands accept `--search-limit 1` through `--search-limit 25`
in MCP mode. Directory, competitor, pricing and demographic questions get
priority. When the limit exceeds the number of distinct questions, the agent
can spend the remaining slots on one alternate search per unresolved question.
The optional `--retry-searches 2` allows up to two more queries in a final
pass (default zero, maximum five). An incomplete directory remains unresolved. Declining
the retry keeps initial findings. More pages may increase model charges.

With the [full command](#run-the-four-agent-workflow), 11 questions can
trigger 11 initial searches, up to 11 alternate searches and two extra searches.

For diagnostics, open `metrics.json` and inspect `stages.research_agent`.
`research_counts` tracks rejection reasons and the final unanswered count.
`question_counts` uses one-based positions in `plan.json` and totals returned
links, selected links, readable pages, empty model selections and accepted
excerpts across passes. Missing counters mean zero.

## Reuse a saved run

**Find the latest run.** Use the folder printed by the workflow or list the
folders below, newest first. Replace `gtm-EXAMPLE` with that folder name in
every example. The earlier DignityCare run was `gtm-bt5ihrmn` on the original machine.

| Action | Windows PowerShell | Windows CMD | macOS Terminal |
| --- | --- | --- | --- |
| List runs | `Get-ChildItem runs -Directory \| Sort-Object LastWriteTime -Descending` | `dir runs /ad /o-d /b` | `ls -td runs/gtm-*/` |
| Open HTML | `Invoke-Item runs/gtm-EXAMPLE/report.html` | `start "" "runs\gtm-EXAMPLE\report.html"` | `open runs/gtm-EXAMPLE/report.html` |

**Export a saved strategy to Google Docs and PDF.** Requires [Google setup](#google-sign-in).
Confirm the standalone upload with `y`. This does not repeat research or inference.

```text
uv run python -m foundry_crew.report --run runs/gtm-EXAMPLE --google-doc --pdf
```

**Rebuild local reports only.**

Workflows save `report.md` and `report.html` beside the JSON. Runs that stop
before strategy generation keep a local partial report with available stages
and gaps. To regenerate reports from saved stages without calling models or search:

```text
uv run python -m foundry_crew.report --run runs/gtm-EXAMPLE
```

Replace the example path with the actual run folder. Review the brief,
quotes, proposed actions and gaps locally first. For Google export:

### Google sign-in

1. In the same Google Cloud project, enable the [Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com)
   and [Docs API](https://console.cloud.google.com/apis/library/docs.googleapis.com).
   Configure Google Auth Platform branding and audience. For an external
   app in testing, add your Google account as a test user.
2. Under [Clients](https://console.cloud.google.com/auth/clients), create a
   **Desktop app** client. Download its JSON to `.google/client.json` in
   the repository root. Create the folder if needed.
3. **Authorize this computer.** Run the following from the repository root.

   ```text
   uv run google-login
   ```

   Choose the account that should own the reports and approve the browser prompt. This requests
   [drive.file](https://developers.google.com/workspace/drive/api/guides/api-specific-auth).
   Sign-in alone uploads nothing.

The exporter refreshes access using `.google/token.json` without opening a
browser. Keep both files private. Repeat login if consent expires or is revoked.
Leave `GOOGLE_ACCESS_TOKEN` unset unless supplying a short-lived manual override.
To disconnect locally, remove the cached token and any override.

### Export a report

Set the destination in `.google/folder-id` (plain folder ID) or override it
with `GOOGLE_DRIVE_FOLDER_ID` in `.env`. Use just the ID after `/folders/` in the Drive URL. On a new machine, sign in with the same account and Desktop client and configure the destination again. Keep the client and token files out of Git. Use a writable folder accessible to this OAuth
client under `drive.file`. The exporter checks the folder before uploading
and never falls back to My Drive's root.

Each new export creates one subfolder under the configured destination,
for example `2026-12-13 20-24-14 -0500 - gtm-example`. The date and time
use the exporting computer's local clock and UTC offset at first upload.
Retries reuse that folder. Earlier exports stay in their original location.
After verification, the terminal prints the folder link if available, the
requested PDF link and the Google Doc link last. Check these lines after the JSON.

1. Use an existing run to test export without repeating research.

   ```text
   uv run python -m foundry_crew.report --run runs/gtm-EXAMPLE --google-doc
   ```

   Substitute your run folder for `runs/gtm-EXAMPLE`.
2. Append `--google-doc` to either the workflow or report command. Add
   `--pdf` for a Drive PDF export. A strategy is required for upload.
   The standalone report command prompts before upload. The workflow
   uploads automatically unless you also pass `--approvals`.
3. The writer imports HTML as a native Google Doc in the authorized user's
   Drive. It records the link in `google-doc.txt`, checks headings, tables
   and source hyperlinks through the Docs API and optionally saves
   `report.pdf` locally and in the same Drive folder. The PDF link is saved
   in `google-pdf.txt`. The exporter leaves folder sharing unchanged.

Subsequent exports from the same run validate the recorded Doc and reuse
the saved PDF snapshot if present. They do not update either file. For a new revision, copy
the matching analysis and strategy JSON files to a fresh folder.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and use Python 3.12.
Choose your shell below. Adjust the example checkout path. Run one row at a time.
The copy commands preserve existing settings. The Google folder is optional for local runs.

| Task | Windows PowerShell | Windows CMD | macOS Terminal (zsh) |
| --- | --- | --- | --- |
| Open project | `Set-Location "C:\dev\SIMPLI\GTM-research-agent"` | `cd /d "C:\dev\SIMPLI\GTM-research-agent"` | `cd "$HOME/dev/SIMPLI/GTM-research-agent"` |
| Create settings if missing | `if (!(Test-Path .env)) { Copy-Item .env.example .env }` | `if not exist .env copy .env.example .env` | `cp -n .env.example .env` |
| Edit local settings | `notepad .env` | `notepad .env` | `nano .env` |
| Prepare private Google folder | `New-Item -ItemType Directory -Force .google` | `if not exist .google mkdir .google` | `mkdir -p -m 700 .google` |

**Install the locked project dependencies** from the project directory in any shell.

```text
uv sync --locked
```

Choose [local Ollama](#run-test-with-local-ollama-default) or [Microsoft Foundry](#run-dev-with-microsoft-foundry).
Shell values override `.env`. For [MCP search](#discover-sources-using-the-external-search-mcp),
place `search-MCP` alongside this repository and set `SEARCHAPI_API_KEY` in
that project's own `.env`. For a different checkout, set `SEARCH_MCP_DIR`
in this project's `.env` to an absolute path such as `C:/dev/SIMPLI/search-MCP`
or `/Users/yourname/dev/SIMPLI/search-MCP`. Run the handshake before a paid search.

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

**List assigned models without inference.**

```text
uv run run_crew --env TEST
```

**Check connectivity.** Send one local Ollama request per agent.

```text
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

**List assigned models without inference.**

```text
uv run run_crew --env DEV
```

**Check connectivity.** Approving this sends four paid requests to Foundry.

```text
uv run test-connection --env DEV
```

Check the deployment names printed by the first command. The second command
asks for approval before sending four potentially billable requests. Type `y`
and press Enter to proceed, or press Enter alone to cancel. If one agent fails,
check its deployment override and the shared Foundry settings in `.env`.

## Tests

**Run all offline tests with mocked services.**

```text
uv run python -m unittest discover -s tests
```

See the [validation guide](docs/validation.md) for pass criteria, example output
and troubleshooting. To verify the default locally, run `uv run test-connection`
without a profile. To check DEV without spending money, run
`uv run run_crew --env DEV` to inspect assignments only.

Running `uv run python tests/test_models.py --env TEST` directly
performs the same live checks as `test-connection`. Both accept TEST or DEV
and default to TEST. Each result shows the agent, model and status.
Exit codes are 0 for all connected, 1 for any failed check and 2 for cancellation
or invalid arguments.

## Run the Head Planner independently

**Generate a research plan with local Ollama.** Copy the JSON output into
a UTF-8 `plan.json` for the standalone Research Agent. Full workflow runs
save this file automatically.

```text
uv run python -m foundry_crew.planner --env TEST --brief "Launch office lunch delivery in Boston with a USD 500 marketing budget for four weeks."
```

## Run the Research Agent independently

To [check MCP or SerpAPI separately](docs/validation.md#independent-integration-checks), use the standalone tool checks. Neither runs a model.

Save the Head Planner's JSON as a UTF-8 file named `plan.json`. Review the plan
before sharing any content with an external service. Run one of these commands
from the repository root with your chosen public URL or publisher hostname.

**Read one public page with local inference and no search charge.**

```text
uv run python -m foundry_crew.research --plan plan.json --source https://www.python.org/about/ --env TEST
```

**Search one domain using paid SerpAPI and local inference.**

```text
uv run python -m foundry_crew.research --plan plan.json --domain www.python.org --env TEST
```

- **Direct page** reads one approved page through the bundled in-process MCP server. Choose a page relevant to your questions. This option needs no search key.
- **Search** requires `SERPAPI_API_KEY` in your local environment. Repeat `--domain` to allow additional exact hostnames. Each unique question can use one paid Google search via SerpAPI. The command asks for approval first, even in TEST.
- **Model** defaults to local Ollama. Use `--env DEV` for the Research Agent's Foundry deployment. This requires separate approval before sending the plan context and page text.

Inspect the JSON findings and unanswered questions. Review excerpts in context before relying on them. See [research validation](docs/validation.md#5-validate-the-research-agent) for limits and pass criteria.

## Run the Analyst independently

Start Ollama and try the fictional sample first.

```text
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

```text
uv run python -m foundry_crew.strategy --analysis analysis.json --brief "Pilot vegetarian lunch delivery for office managers in Boston over four weeks using direct outreach."
```

TEST uses local Ollama. DEV asks before sending the brief and analysis to
Foundry for a paid call. See [strategy validation](docs/validation.md#7-validate-the-strategy-agent).

See the [manually authored example](strategy.json) and [constraint review](docs/validation.md#synthetic-constraint-review).
Review spending, timing, and channel choices before using a generated plan.
The Strategy Agent checks declared spend, timing and channel fields for
[supported brief formats](docs/validation.md#phase-vii-b-guardrails).
It can request two corrections. DEV approval covers up to three paid drafts.

## Capstone submission status

Reviewed December 13, 2026. The assignment requires independent CrewAI and
n8n implementations. See the [architecture](docs/architecture.md) and
[test runs and debugging notes](docs/validation.md).

| Required submission | Evidence in this repository | Work remaining |
| --- | --- | --- |
| CrewAI uv project | Python package, uv.lock, four agents, Flow, tests, reports and metrics | Review evidence coverage and test a combined run with export |
| Exported n8n workflow JSON | [Self-hosted Python wrapper](n8n/gtm-research.json) | Verify live import and execution. Independent n8n implementation still pending |
| Sample Google Doc | DignityCare Doc and PDF exported from a saved run, links stored locally | Review layout and sharing before submission |
| CrewAI chatbot screenshots | No screenshots found | Capture a real interaction showing the brief, results and document link |
| README | Setup, architecture links, test instructions and known failures | Add Ubuntu/n8n setup, artifact links and measured comparison results |

### Results against the rubric

The GPT-5.5 direct-page run and the external search check tested different
paths. Neither establishes final acceptance for both implementations.

| Measure | Target | Evidence so far |
| --- | --- | --- |
| Linked answers | At least 90% | Direct menu 3/3. DignityCare MCP 4/12 marked answered. Review whether each cited passage answers its question. |
| Source quality | At least 80% primary or top-tier, zero broken links | The three direct answers share one first-party URL. Check all final document links and classify sources. |
| Latency | Under 15 minutes | 337 seconds to strategy JSON including review. Time through document creation is unknown. |
| Strategy | Human rating at least 4/5 | Score clarity, feasibility and differentiation. Approval to continue is not a score. |
| Reproducibility | At least 80% consistent facts | Repeat the same fixed brief and compare agreed facts against expected answers. |
| Cost | Within agreed per-run cap | Set the API cap and record actual usage. The $500 marketing budget is separate. |

For comparison, run the same brief and expected facts on both systems.
Record linked answers, source checks, elapsed time, spend, successful
runs out of attempts, repeated facts and human scores. Keep failures in
the comparison. No n8n measurements are available here yet.
