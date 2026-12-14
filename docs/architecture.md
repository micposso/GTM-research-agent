# Market research and go-to-market planning

## 1. Project Overview

**Problem.** Product teams spend days gathering market information, comparing prices and drafting launch plans. When evidence is scattered, reviewers struggle to check claims or explain why a recommendation changed.

**Current implementation.** Four CrewAI agents use local Ollama or Microsoft Foundry. The Flow saves JSON for planning, research, analysis and strategy. The report writer generates local HTML and Markdown and can export a Google Doc and PDF. See the [Windows and macOS run instructions](../README.md#start-here-on-windows-or-macos). The independent n8n implementation needs separate validation.

**Business value.** A consistent report helps decision-makers compare options, challenge assumptions and decide where to invest their launch budget.

**Objectives.** Reduce research time, make claims easy to verify and recommend who to target, what to offer and how to reach buyers.

## 2. Functional Requirements

| Step | What the system should do |
|---|---|
| Accept a brief | Capture the product, target market, region, business goal and constraints. Ask for missing essentials. |
| Research the market | Answer agreed questions using public sources. Record the publisher, link and date checked for each claim. |
| Compare competitors | Show features and prices side by side using comparable units, currencies and billing periods. Mark unavailable prices as unknown. |
| Develop a GTM strategy | Recommend a customer profile, value proposition, message, channels, launch steps and ways to measure results. |
| Export the report | Create a Google Doc with findings, tables, recommendations, open questions and linked citations. Return the verified document link. |

## 3. Agent Architecture

| Agent | Responsibilities | Inputs | Expected outputs |
|---|---|---|---|
| Head Planner | Set scope, objectives, constraints and search queries | Business brief | Structured research plan |
| Research Agent | Find relevant information, verify claims and flag gaps | Brief and research questions | Answers with dated sources and unresolved questions |
| Analyst Agent | Compare competitors, assess pricing and identify opportunities and risks | Brief and sourced answers | Competitor table, pricing comparison and market findings |
| Strategy Agent | Turn findings into a practical launch proposal | Business goals, constraints and analysis | GTM plan with actions, timing, success measures and assumptions |

## 4. Workflow Design

Use a **sequential workflow**. Each agent needs the previous agent's work. Reviewing the evidence before drafting the strategy helps prevent unsupported claims from shaping the launch plan.

```mermaid
flowchart TD
    B[Business brief] --> P[Head Planner]
    P -->|Research questions| R[Research Agent]
    R -->|Answers and sources| A[Analyst Agent]
    A -->|Comparisons and findings| S[Strategy Agent]
    S --> J[Strategy JSON]
    J --> H[Local HTML and Markdown reports]
    H -->|Optional export| D[Google Docs and PDF]
```

The Head Planner starts the workflow. By default the Flow continues through
research gaps and labels the proposal provisional. The optional `--approvals`
flag restores human review. With no sourced findings the Flow skips strategy.
The report writer assembles completed stages into a local report without
another model call, including when a run stops early.

## 5. Tools and Integrations

| Technology | Purpose |
|---|---|
| CrewAI | Assign work, control the sequence and pass results between agents. |
| Microsoft Foundry | Provide the language model agents use to interpret information and draft content. |
| MCP (Model Context Protocol) | Connect the Research Agent to approved tools that read public web pages. |
| Search | Direct domain searches use SerpAPI. The separate STDIO search server uses SearchApi.io. Both routes read original pages before citing them. |
| Google Drive API | Import HTML as a native Google Doc in the configured folder. Optionally export the PDF to the same folder and the local run directory. |
| Google Docs API | Check section titles, table count and source hyperlinks after upload. |
| Desktop OAuth | Use `uv run google-login` once per setup. Refresh access automatically while consent is valid. |

## 6. Non-Functional Requirements

| Area | Requirement |
|---|---|
| Reliability | Retry temporary failures a limited number of times. Save completed work and avoid duplicate reports. |
| Source quality and accuracy | Prefer original or authoritative sources. Check that each link works and supports the claim beside it. |
| Observability and logging | Record each step's status, duration, errors and cost. Keep credentials and confidential brief details out of logs. |
| Cost efficiency | Avoid repeated searches and stop before the next request would exceed the spending limit. |
| Performance | Track elapsed time from brief submission through verified export. |
| Reproducibility | Retain the questions, dated evidence and model version so teams can explain differences between runs. |

## 7. Success Criteria

| Measure | Target |
|---|---|
| Research coverage | At least 90% of the original questions have answers supported by linked evidence. |
| Source quality | At least 80% of cited sources are primary or authoritative. |
| Citation links | Zero broken links in the final report. |
| Execution time | Under 15 minutes from brief to verified Google Doc. |
| Human evaluation | Average at least 4/5 for clarity, feasibility and differentiation. |
| Factual consistency | At least 80% of key facts agree across repeated runs with the same brief and evidence. |
| Cost | Total model and external service charges stay within the configurable budget for each run. |

## 8. Assumptions and Open Questions

The design assumes the existing Foundry configuration remains available and the research uses public information.

Before implementation, agree on the following decisions.

- Which markets and competitors should the first release cover?
- Which publishers qualify as authoritative, and how recent must pricing evidence be?
- Which MCP research tools are available, and what is the spending limit per run?
- Which reviewers should receive access to the configured Drive folder? Export preserves existing sharing settings.
- Who reviews the strategy, selects key facts for repeat testing and resolves evidence gaps?
