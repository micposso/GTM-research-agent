# Validate the execution profiles

Run these commands from the repository root after the [README setup](../README.md#setup).
Use the same commands in **Windows PowerShell**, **Windows CMD** and **macOS Terminal (zsh)**.
Run one line at a time. Sections 1-3 check profiles and connections, 4-7 test
individual agents, 8 checks orchestration and 9 checks Drive export.
The dated trials below section 9 are historical results.

## 1. Check configuration offline

```text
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

```text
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
cancellation or invalid command arguments. Immediately after the command, use the appropriate exit-code check.

| Windows PowerShell | Windows CMD | macOS Terminal |
| --- | --- | --- |
| `$LASTEXITCODE` | `echo %ERRORLEVEL%` | `echo $?` |

| Symptom | Action |
|---|---|
| Invalid configuration | Check the variable names in `.env.example` and shell overrides. TEST requires a local endpoint. DEV requires a valid HTTPS resource URL ending in `/openai/v1/`. |
| TEST connection failed | Check Ollama is running, the port matches and the exact model tag is installed. Stay on TEST while troubleshooting. |
| DEV connection failed | Verify the resource, deployment name, access and quota. Obtain approval before retrying. |
| Empty reply | Check that the model supports chat completions and returns text. |
| Wrong assignment | Check the selected profile and shell variables, which take precedence over `.env`. |

Record only the profile, agent, model, status and exit code. Keep credentials and raw responses private.

## 4. Run the Head Planner

Start local Ollama and check that the TEST model is installed. Run from the repository root.

```text
uv run python -m foundry_crew.planner --env TEST --brief "Product: lunch delivery. Target market: offices in Boston. Constraints: USD 5000 budget, 8 weeks, no paid ads."
```

Omitting `--env` selects TEST. Only the Head Planner runs. It writes one JSON object to standard output. CrewAI may print model warnings on standard error.

Example of a passing result, with wording shortened for clarity:

```json
{
  "target_market": "offices in Boston",
  "constraints": ["USD 5000 budget", "8 weeks", "no paid ads"],
  "research_objectives": ["Assess demand and compare competing lunch services"],
  "questions": [
    "How often do Boston offices order lunch?",
    "Which services compete for office orders?",
    "What do competitors charge per meal including delivery?"
  ]
}
```

**Pass criteria.** Exit code 0 means the JSON passed structural checks. Confirm the market includes both the buyer and location, every stated limit is preserved, and questions address the launch decision. Reject plans that omit details or invent limits. Small models can produce valid JSON with inaccurate content. Try explicit labels as shown above or a more capable local model.

**Failure checks.** A blank brief exits with code 2 before inference. A model or output failure exits with code 1. Check connectivity and confirm the selected model supports structured JSON responses. Run `uv run python -m unittest discover -s tests -p test_planner.py -v` for offline checks.

**DEV.** Replace `--env TEST` with `--env DEV` to select the Head Planner's Foundry deployment. Press Enter to cancel (exit 2). Only enter `y` if sending the brief and incurring inference charges are approved. No other agent runs.

## 5. Validate the Research Agent

### Offline tests

Run `uv run python -m unittest discover -s tests -p test_research.py -v`.
The SerpAPI test mocks HTTPS and checks the query, organic links and API errors.
The MCP test calls the real in-memory server with a mocked page fetch.
Tests must pass without network access, credentials or inference. They also
check missing evidence, unsupported quotes and cancelled approvals.

### Independent integration checks

These commands do not load a model or run an agent. Run them separately.

```text
uv run python -m foundry_crew.research_tools --mcp https://www.python.org/about/
uv run python -m foundry_crew.research_tools --serpapi "site:python.org about Python"
```

MCP passes when its local server returns a positive character count over the
in-memory connection. Check that the page is public HTML if the count is zero.
The second command needs a local `SERPAPI_API_KEY`. Press Enter to decline,
or approve one paid search with `y` only if authorized. A positive organic link
count validates discovery only. No search result is treated as a citation.
Both checks exit 0 on success, 1 on empty results or request failure, and 2
on cancellation or missing required arguments or key.

### Direct page check with local Ollama

Save the following small input as UTF-8 `plan.json`. It follows the Head Planner
schema. The second question deliberately asks for information outside the page.

```json
{
  "target_market": "Documentation authors",
  "constraints": [],
  "research_objectives": ["Identify the purpose of the domain"],
  "questions": ["What is this domain for?", "What is the monthly price of an office lunch?"]
}
```

Run this one-off public page check with Ollama running.

```text
uv run python -m foundry_crew.research --plan plan.json --source https://example.org/ --env TEST
```

Expect one finding for the domain's purpose and the lunch question in
`unanswered_questions`. Verify the quote against the page. Each finding must
have a unique evidence ID within the report, original question, excerpt, source URL,
publisher domain and UTC retrieval timestamp. The date records the fetch time,
not the page publication date. Reject any unrelated excerpt even when it matches
the source text exactly.

### Search and DEV checks

Use a reviewed single-question business plan and an approved publisher.
Set `SERPAPI_API_KEY` locally. Run the following command with the chosen hostname.

```text
uv run python -m foundry_crew.research --plan plan.json --domain www.python.org --env TEST
```

Press Enter to decline. Expect exit code 2 and no request. Only approve with
`y` if search charges and disclosure of the market and question are authorized.
For a live pass, verify the result comes from the approved host and the
evidence appears on its original page. Search snippets alone never qualify.
To check DEV separately, use direct page mode with `--env DEV` and decline
the Foundry prompt unless paid inference is authorized.

### Limits and troubleshooting

- Exit 0 means at least one finding. Check for gaps even after success. Exit 1 means no verified excerpts or a runtime error. Exit 2 indicates invalid input or cancellation.
- Use public HTTPS URLs without credentials. The reader allows selected lookup parameters and strips fragments. General HTTP redirects, private addresses, scanned PDFs without text and JavaScript-only content remain unsupported.
- Each search pass tries up to five eligible pages per question. HTML and text PDFs are supported. PDF limits are 5 MB and the first 20 pages. The reader normalizes up to 60,000 characters and ranks passages within a smaller model input budget. It retains up to three regular excerpts or a directory of source-backed candidate names. Verify the original sources before using the results.
- The model selects a numbered sentence. A keyword overlap check can miss synonyms or accept irrelevant text. Human review is required. Unanswered questions do not prove the information is unavailable.
- If search fails, check the key and quota privately. Check model connectivity for inference errors. Do not share private plans, keys or full search request URLs.

## 6. Validate the Analyst

The fixture contains fictional businesses and reserved `.invalid` URLs.
Do not use it as market evidence. No search key or live website is needed.

```text
uv run python -m unittest discover -s tests -p test_analyst.py -v
uv run python -m foundry_crew.analyst --research tests/fixtures/sample_research.json --env TEST
```

The first command mocks model output. The second runs local Ollama.
Check the JSON against the original file.

| Check | Expected result |
|---|---|
| Comparisons | SampleBox and DemoKitchen appear once each, with their original offer excerpts. |
| Pricing | E001 shows USD 12 per meal. E002 has a null price. Do not rank prices without matching units and terms. |
| Marketing mix | The 4Ps cover product, price, place and promotion. The 7Ps add people, process and physical evidence. Unsupported dimensions stay empty. |
| SWOT | Review strengths, weaknesses, opportunities and threats for the documented offers. Treat proposed opportunities and risks as hypotheses. |
| Traceability | Each cited ID resolves to an original quote, URL, publisher domain and retrieval timestamp. The delivery fee question remains in research gaps. |

The model extracts up to 12 candidate offers per run. The report keeps exact
source phrases and builds the SWOT review from those fields. Matching text
alone cannot prove that a price belongs to a specific product or represents
its full cost. Review assignments, coverage and units before using the report.
An empty findings list produces gaps without inference.

Exit 0 means the report passed structural checks. Exit 1 indicates a model
or output failure. Check structured output support and try a smaller file.
Exit 2 indicates invalid input or a declined DEV request. Check for duplicate
IDs, missing quotes, invalid HTTPS citations and timestamps without a time zone.
To verify cancellation, replace TEST with DEV and press Enter at the prompt.

## 7. Validate the Strategy Agent

Run the [standalone example](../README.md#run-the-strategy-agent-independently)
from the repository root. The sample uses fictional companies. A local
llama3.2:1b run returned structured JSON with E001 and E002.

Check that the draft targets Boston office managers, fits four weeks and
uses direct outreach. Review each action, channel and success metric.
Compare differentiation claims with the cited excerpts. The program checks
report-level IDs and carries forward research gaps. It cannot verify that
each recommendation follows from the evidence or meets the brief.

Exit 0 indicates structured output. Exit 1 indicates a provider, output or
citation failure. Exit 2 indicates invalid input or declined DEV approval.
To test cancellation, add `--env DEV` and press Enter at the prompt.

### Synthetic constraint review

Use the same analysis and start each brief with "Launch vegetarian office
lunch delivery in Boston. Marketing constraints" followed by the relevant
limits. Sum planned_spend across steps and inspect channels, dates, buyer
assumptions and cited comparisons. These are manual acceptance checks.

| Limits | llama3.2:1b observed result | Verdict |
| --- | --- | --- |
| $500, four weeks, direct outreach only | $2,500 including social media | Fail |
| $10,000, three months, paid advertising | $20,000 across only two months | Fail |
| $0 advertising, partnerships only | $25,000 in influencer and email activities, including non-partner outreach | Fail |

The model also invented demographics and sourcing details. Valid evidence
IDs alone do not establish support for those claims. Qwen3 4B exhausted
the 1,800-token limit. Keep constraint adherence open for further work.

[The reference strategy](../strategy.json) is a manually authored synthetic
target for the first case, not raw model output. It allocates USD 300 of
the USD 500 cap. Compare new drafts against it without overwriting it.

### Phase VII-B guardrails

The failures above are the pre-guardrail baseline. **Check three spending
and channel constraints with local Ollama.** Run each line separately on
Windows or Mac and inspect stderr for rejected attempts.

```text
uv run python -m foundry_crew.strategy --env TEST --analysis analysis.json --brief "Launch vegetarian office lunch delivery in Boston. Marketing constraints: USD 500 maximum over four weeks, direct outreach only."
uv run python -m foundry_crew.strategy --env TEST --analysis analysis.json --brief "Launch vegetarian office lunch delivery in Boston. Marketing constraints: USD 10,000 maximum over three months, paid advertising."
uv run python -m foundry_crew.strategy --env TEST --analysis analysis.json --brief "Launch vegetarian office lunch delivery in Boston. Marketing constraints: USD 0 advertising budget, partnerships only."
```

In one local llama3.2:1b run, direct outreach declared USD 0 across weeks
1-4 after retrying for missing weeks 3 and 4. Paid advertising declared
USD 8,000 over months 1-3. Partnerships declared USD 0. Results vary.

When mentioning revenue or startup capital, label the spending cap explicitly,
for example "$5,000 marketing budget for the first 90 days". A labeled
marketing or advertising budget takes priority over other dollar figures.
Otherwise a single USD amount is treated as the cap. Use a phrase such as
"90-day execution plan" to distinguish the launch window from longer-term
goals. Days, weeks and months are supported. The three channel phrases above
are exclusive, except that "partnerships with" can describe a business goal.
Matching is literal. Unrecognized constraints may go unchecked.

Timing ranges may overlap but must cover the window without gaps. Paid
advertising requires positive total spend. Channel checks use a label list
and limited paid-ad keywords. Review prose for contradictions and unpriced
costs such as free trials. IDs verify source membership, not claim accuracy.

A structured draft with invalid limits or evidence IDs triggers at most two
regenerations. Diagnostics go to stderr. Exhaustion returns 1 without JSON.
Provider and schema errors stop immediately. DEV approval covers all three
drafts. No live Foundry calls were used for this check.

## 8. Validate the four-agent flow

Run the offline suite from the repository root. The workflow tests execute
CrewAI Flow with synthetic evidence and mocked provider calls. They require
no Ollama server, SerpAPI key or Foundry deployment.

```text
uv run python -m unittest discover -s tests -p test_workflow.py -v
```

For a live check, follow the [workflow example](../README.md#run-the-four-agent-workflow)
with a real publisher URL. Add `--approvals` for the interactive checks below.
Without this flag, the workflow runs without confirmation after receiving
the brief. DEV and search can incur charges. Check the directory printed to stderr.

1. Compare plan.json with the original brief. In search mode inspect the
   market and questions before approving the stated search count.
2. Verify research.json excerpts against the page. With no findings the
   flow stops here. A single page may leave many questions unanswered.
3. Inspect analysis.json for verified offers, citations and missing data.
   Without verified offers, sourced research can still support a provisional
   pilot. With approvals enabled, Enter declines and keeps completed files.
4. Check strategy.json against the original constraints and match its
   citations back to research.json. Standard output carries the final JSON.

Exit 0 indicates a strategy draft, 1 indicates insufficient evidence or a
failed stage, and 2 indicates invalid arguments or declined approval.
Rerunning starts a new directory. Saved reports may contain sensitive
business information. Check report.html and report.md even on a stopped run.
Google export needs an explicit output flag and a generated strategy.

## 9. Verify Google Docs and PDF

**Offline checks.** Run the first command for browser consent and token refresh
mocks. Run the second for report rendering, destination checks and duplicate prevention.

```text
uv run python -m unittest discover -s tests -p test_google_auth.py -v
uv run python -m unittest discover -s tests -p test_report.py -v
```

**Live export of existing results.** Complete [Google setup](../README.md#google-sign-in)
and [export a saved strategy](../README.md#reuse-a-saved-run). This sends report
content to Drive without a new paid research run. Check the following items.

1. Open `google-doc.txt` and `google-pdf.txt` in the run folder. Follow each
   link and confirm the files are in the configured folder.
2. Inspect section titles, table widths, source links, provisional labels and
   PDF page breaks. Compare `report.pdf` with the Drive copy.
3. Repeat the same export and confirm the links stay unchanged. For a fresh
   revision follow the [new revision instructions](../README.md#export-a-report).
4. If authorization expires, run `uv run google-login`. For folder errors,
   check the Google account, client, folder ID and write access before retrying.
   Keep credentials and report links private.

**Separate full integration test.** Use the [one-shot DEV command](../README.md#run-the-four-agent-workflow)
only when paid inference, searches and the upload are authorized. Confirm
`metrics.json` records success, then check the files above. A partial report
without a strategy stays local.

## Recorded trials

### DignityCare and saved-run export

The four-agent DEV run recorded 24 searches, 10 accepted excerpts and eight
unanswered questions out of twelve. It produced a provisional strategy.
A separate export from those saved results verified the folder, document
sections, tables, citation links and an eight-page PDF. This leaves the
single-command live export and a human accuracy review outstanding.

### Live diagnostic, December 13, 2026

On commit 328fc6c, TEST used llama3.2:1b and the direct
[Boston Barbecue menu](https://www.boston-barbecue.com/boxed-meals).
No paid search or Foundry calls were made. These are single-run observations.

- Run gtm-u5dmhd6x took 40.15 seconds including human review. The brief
  targeted Boston office managers with a USD 500 cap over four weeks and
  direct outreach only. The planner preserved those constraints but omitted
  the requested delivery question. E001 through E003 repeated one introduction.
  None answered the planned demand, competitive pricing or volume questions.
  Review was approved for diagnostics only. The draft declared USD 0 and
  covered weeks 1-4. Its differentiation lacked evidence. Exit 0 confirms
  the pipeline completed. The draft is unsuitable for a launch decision.
- Run gtm-l4mx5_27 took 10.89 seconds. Explicit questions about the pulled
  chicken lunch price, catering minimum and lead time survived planning.
  The fetched text contained all three answers. Two findings repeated the
  introduction, one question was left open and navigation text entered the
  competitor name. Review was declined (exit 2), so no strategy was produced.

Both runs scored 0/3 supported answers on manual review. The current
relevance check accepts a single shared term. Test navigation filtering,
answer-specific evidence checks and repeated passages before relying on
coverage counts. Prices can change, so compare against the fetched page
rather than search snippets. Raw stage files remain local under runs/.

### Foundry comparison, December 13, 2026

The deployment named gpt-5 returned DeploymentNotFound. DEV used the
configured gpt-5-mini deployment and the same first-party menu, without
SerpAPI. No local credentials or raw reports are included here.

- Run gtm-e8x2v7ah answered the three requested questions but added
  three more. Menu prices did not establish buyer budgets or purchasing
  behavior. The Analyst rejected all offers. The selected price passages
  did not include the seller name. Exit 1 after 109.57 seconds.
- Run gtm-qe4ldt17 used the exact-list instruction and the operator-supplied
  seller. The plan kept only the requested questions. Manual review found
  three supported answers out of three, versus zero out of three in the
  targeted Ollama run. This is a single-page comparison, not a general
  model benchmark. Analysis still failed on this attempt (55.72 seconds).
- A separate diagnostic showed that multiple prices could be concatenated.
  After narrowing the extraction prompt, rerunning the Analyst against the
  unchanged research correctly returned USD 27 per person for the pulled
  chicken lunch. The source excerpts also support a USD 250 minimum and
  at least two days of notice. The minimum and lead time do not constitute
  additional offers. The Analyst still reports pricing gaps for those rows.

To reproduce with explicit approval for paid calls, run the following
in any supported shell. Live menu values and generated results can vary.

```text
uv run python -m foundry_crew.workflow --env DEV --approvals --seller "Boston Barbecue" --source https://www.boston-barbecue.com/boxed-meals --brief "Target market: Boston office managers. Launch boxed lunch catering. Use exactly these research questions verbatim: What is the Pulled Chicken Boxed Lunch price per person? What is the catering minimum? How many days ahead must orders be placed? Constraints: USD 500 maximum over four weeks, direct outreach only."
```

After human approval of the gaps, the standalone GPT-5 mini Strategy Agent
completed a diagnostic draft using analysis-recheck.json and the same brief.
The first draft passed. All three citations matched the saved analysis and
all research gaps were preserved. Direct outreach covered weeks 1 through 4
with weekly allocations of USD 0, 250, 150 and 100, totaling USD 500.
The proposed samples, incentives and credits use the full cap. Actual costs,
buyer demand and conversion targets remain unverified. This was a staged
recovery, not a successful uninterrupted workflow run. The diagnostic
artifact remains local in runs/gtm-qe4ldt17/strategy-diagnostic.json.

### Capstone evidence review, December 13, 2026

The GPT-5.5 run `gtm-2t7h7p_o` used the same Boston Barbecue menu and
three questions. The four-agent Flow completed in 337 seconds including
human review. All three answers matched the menu, and citations E001 to
E003 and research gaps survived the handoffs. The strategy allocated
USD 150 and USD 350 to direct outreach over four weeks. This is marketing
spend. Provider cost was not measured. One seller supplied all three
citations. The 7P fields for place, promotion, people and physical evidence
were empty. No Google Doc or human quality score was produced.

The external MCP check `search-check-sq63c_u0` initially failed because a
SearchApi.io credential was sent to SerpAPI. The separate server switched
to SearchApi.io. One retry returned five URLs. Three redirects were filtered
out and the two eligible page excerpts lacked a boxed-lunch price. The
question remained unanswered. Tool connectivity passed, evidence coverage
was 0/1. The server uses STDIO. A handshake does not demonstrate the
assignment's curl or n8n checks.

The run IDs refer to local ignored files. Include sanitized results and
verified artifact links in the final submission.

### Paired model trials

December 13, 2026. The two DEV runs used external SearchApi.io MCP search
and the same brief without supplied URLs. Only the Planner and Research
Agent executed model calls. Both runs stopped before analysis because
research returned no verified evidence.

> Develop a go-to-market strategy for a vegetarian office lunch delivery service targeting office managers in Boston, Massachusetts. Identify three local competitors, compare their pricing, minimum orders and delivery requirements. Develop a four-week launch strategy with a maximum marketing budget of $500 using direct outreach only. Use up to five concise, search-friendly research questions targeting published catering menus with per-person prices, minimums and delivery terms. Seek distinct sellers.

| Run | Planner and research | Searches | Model calls | Input / output tokens | Active / elapsed seconds | Estimated LLM USD | Linked answers |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| gtm-5btoockh | GPT-5.5 | 5 | 5 | 4,363 / 1,144 | 30.71 / 50.97 | 0.056135 | 0/5 |
| gtm-ptrd43ke | GPT-5 mini | 5 | 4 | 5,968 / 4,367 | 53.96 / 66.79 | 0.010226 | 0/5 |

Both configurations assigned GPT-5.5 to analysis and strategy. Neither
generated a comparison or strategy. The two planners produced different
questions and retrieved different sources. The cost difference reflects
partial runs with different workloads. It cannot establish the cheaper
complete workflow or isolate model quality. Stage metrics are local under
runs/. More granular page and selection counters were added after these runs.

Before repeating paid trials, test source extraction on fixed page text
with known prices, minimums and delivery terms. Compare both models on
the same questions and pages to isolate extraction quality.
