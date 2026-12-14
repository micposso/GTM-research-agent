# Market research and GTM project checklist

The capstone requires **two independent implementations**, CrewAI and n8n, evaluated on the same business briefs. A checked item means that specific deliverable or check is complete. See [architecture](docs/architecture.md) and [validation](docs/validation.md).

See the [Windows and macOS commands](README.md#start-here-on-windows-or-macos) and [export checks](docs/validation.md#9-verify-google-docs-and-pdf).

## Submission priorities

Use the [five submission artifacts and KPI table](README.md#capstone-submission-status)
as the acceptance checklist. The phases below track engineering work.

1. Pick a fixed brief, expected facts and an API spending cap. Resolve the SerpAPI provider requirement.
2. Review the exported Google Doc and PDF for visual layout, source quality and missing evidence. Capture a chatbot interaction.
3. Build the equivalent n8n workflow on Ubuntu, verify MCP with curl where supported, test each node and export the workflow JSON.
4. Mock Docs and tool calls, record costs, latency, retries and failures, repeat the same scenario in both systems, collect human scores and publish the comparison in README.

## Phase I | Requirements and architecture

- [x] Define objectives, requirements, four roles, sequential handoffs and success criteria.
- [x] Document the workflow in Mermaid and identify open decisions.
- [ ] Agree on the per-run budget, approved publishers and reviewers.

## Phase II | CrewAI foundation

- [x] Set up the Python 3.12 uv project, agent definitions, task placeholders and model configuration.
- [x] Keep local credentials out of Git and provide example settings.

## Phase III | Execution profiles

- [x] Default to local Ollama TEST and support per-agent Foundry DEV deployments.
- [x] Verify all four local connections, offline model selection and paid-call approval prompts.
- [ ] Validate each live Foundry deployment after approval.

## Phase IV | Head Planner

- [x] Convert a brief into validated JSON with objectives, questions, market and constraints.
- [x] Test the standalone planner with Ollama and document expected output.
- [ ] Review final evidence and assemble the report once the downstream agents exist.

## Phase V | Research Agent

- [x] Read a saved plan independently and return dated evidence IDs, links, source excerpts and unanswered questions.
- [x] Implement a local MCP page reader and SerpAPI discovery with optional workflow approvals and standalone spending prompts.
- [x] Test MCP and SerpAPI separately with mocked external responses.
- [x] Verify a public page through MCP and local Ollama, including an unanswered question.
- [ ] Validate a live SerpAPI search after configuring the key and approving charges.
- [ ] Review relevance, citation accuracy and missing answers on representative business briefs.

## Phase VI | Analyst Agent

- [x] Analyze saved research independently with cited comparisons, pricing, SWOT, 4P and 7P.
- [x] Test the standalone Analyst with synthetic data and local Ollama.
- [ ] Review analytical quality and pricing comparability on representative business research.

## Phase VII | Strategy Agent

- [x] Generate a standalone GTM draft with customer profile, positioning, messaging, channels, launch steps, metrics and assumptions.
- [x] Run offline tests and verify structured output with synthetic analysis and local Ollama.
- [ ] Review feasibility, differentiation, evidence and adherence to constraints on representative briefs.

## Phase VII-B | Strategy guardrails

- [x] Check declared USD spend, week or month coverage and supported channels.
- [x] Reject invalid drafts, bound retries and repeat three synthetic scenarios locally.
- [ ] Review actual costs, actions and feasibility on representative briefs.

## Phase VIII | Agent orchestration

- [x] Connect the four agents with a sequential CrewAI Flow and preserve the original brief.
- [x] Save stage JSON, validate handoffs and offer optional review with `--approvals`.
- [x] Retain partial reports and label strategies based on incomplete evidence.
- [x] Test offline handoffs, citations, empty evidence and declined approvals.
- [x] Complete one direct-page GPT-5.5 run through strategy JSON.
- [ ] Validate a single command from brief through Drive export. The saved-run export was tested separately.

## Phase IX | External search MCP integration

- [x] Verify STDIO initialization and tool discovery with the separate search server.
- [x] Route standalone and workflow research through bounded MCP searches.
- [x] Test mocked search responses, page reads, caching and cancellation.
- [x] Verify SearchApi.io returns results via MCP and inspect the two eligible pages. No qualifying price was found.
- [ ] Validate the required SerpAPI path separately from the SearchApi.io MCP run.
- [ ] Run a multi-competitor brief through the four agents and review citation coverage.

## Remaining CrewAI work

- [x] Retain local Markdown and HTML reports with cited tables and proposed actions.
- [x] Add optional Google Docs import, post-write checks and PDF export with mocked tests.
- [ ] Retain timestamped source snapshots where permitted.
- [ ] Add bounded retries, caching, safe logs, latency and cost tracking, token limits and budget enforcement.
- [x] Export a saved DignityCare run to GTM Research Reports and verify Doc sections, tables, source links and PDF content.
- [ ] Review page breaks, table layout, source accuracy and sharing before submission.
- [ ] Run end-to-end tests and capture the CrewAI chatbot demo.

## Independent n8n implementation

- [ ] Prepare the Ubuntu VM with Node.js, n8n, Python and the MCP server.
- [ ] Expose the research tools over an n8n-compatible MCP transport and verify with curl.
- [ ] Build trigger, planner, research, analysis, strategy and Docs writer stages with SerpAPI.
- [ ] Add equivalent monitoring, retries and budget controls. Test each node and export sanitized workflow JSON.

## Acceptance and submission

- [ ] Run mocked tool tests, fixed briefs with expected outputs and repeated trials for both implementations.
- [ ] Verify at least 90% of questions have linked answers, at least 80% of citations are primary or authoritative, and zero links are broken.
- [ ] Verify brief-to-draft time under 15 minutes, at least 80% factual consistency and spend within the agreed cap.
- [ ] Obtain human scores of at least 4/5 for strategy quality using clarity, feasibility and differentiation.
- [ ] Compare n8n and CrewAI cost, latency and reliability. Document setup, tests, errors, resolutions and results in the README.
- [ ] Submit the uv project, n8n JSON, sample Google Doc, chatbot screenshots and README after checking for secrets.
