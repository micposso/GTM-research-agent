"""Research one saved planner JSON file, independently of other agents."""

import argparse
import asyncio
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.client import HTTPException
import json
import os
import re
from pathlib import Path
import sys
from urllib.parse import urlsplit

from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import BaseModel, Field
import yaml

from .crew import agent_definitions, progress
from .discovery import category, directory_target, passages, prioritize, query_for
from .metrics import count_question, count_research, count_search
from .mcp_client import MAX_SEARCHES, SearchToolError, search_session, web_search
from .models import DEFAULT_ENV, PROFILES, model_for
from .planner import ResearchPlan
from .research_tools import allowed, approve, page_server, public_url, read_page, search
from .settings import search_key, search_mcp_dir


class Organization(BaseModel):
    name: str
    sentence_id: int


class Passage(BaseModel):
    sentence_ids: list[int] = Field(max_length=3)
    organizations: list[Organization] = Field(max_length=50)


class Finding(BaseModel):
    evidence_id: str
    question: str
    quote: str
    source_url: str
    publisher_domain: str
    retrieved_at: datetime
    page_seller: str | None = None
    organization: str | None = None

    def supports_name(self, name: str) -> bool:
        return bool(name.strip()) and (name in self.quote or name == self.page_seller)


class Findings(BaseModel):
    findings: list[Finding]
    unanswered_questions: list[str]


def select_quote(plan: ResearchPlan, question: str, candidates: dict[int, str], env: str) -> Passage:
    from crewai import Agent, Task

    path = Path(__file__).parent / "config" / "tasks.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["research_market"]
    name = spec["agent"]
    llm = model_for(name, env)
    if env == "TEST":
        llm.temperature = 0
    agent = Agent(**agent_definitions()[name], llm=llm,
                  allow_delegation=False, max_retry_limit=0, max_iter=1)
    context = json.dumps({"market": plan.target_market, "sentences": candidates,
                          "question": question})
    task = Task(name="Research Agent - select evidence from a source",
                agent=agent, description=spec["description"] + "\n" + context,
                expected_output=spec["expected_output"], response_model=Passage)
    return Passage.model_validate_json(task.execute_sync().raw)


Pages = dict[str, list[tuple[str, str, datetime]]]


async def read_candidates(candidates: dict[str, list[str]], hosts: set[str]) -> Pages:
    pages = {}
    cache = {}
    if not any(candidates.values()):
        return pages
    async with create_connected_server_and_client_session(page_server(hosts)) as client:
        for question, links in candidates.items():
            for url in [link for link in dict.fromkeys(links) if allowed(link, hosts)][:5]:
                if url not in cache:
                    text = await read_page(client, url)
                    count_research("readable_pages" if text else "empty_pages")
                    cache[url] = (url, text, datetime.now(timezone.utc))
                if cache[url][1]:
                    pages.setdefault(question, []).append(cache[url])
    return pages


async def collect(plan: ResearchPlan, hosts: set[str], source: str | None, key: str) -> Pages:
    candidates = {}
    scope = " OR ".join(f"site:{host}" for host in sorted(hosts))
    for question in dict.fromkeys(plan.questions):
        if source:
            candidates[question] = [source]
        else:
            try:
                count_search()
                links = search(f"{query_for(plan, question)} ({scope})", key)
                candidates[question] = [url for raw in links if (url := public_url(raw, unwrap=True))]
            except (OSError, HTTPException, ValueError):
                print("Search failed. Question left unanswered.", file=sys.stderr)
    return await read_candidates(candidates, hosts)


@dataclass
class SearchHistory:
    queries: set[str] = field(default_factory=set)
    links: set[tuple[str, str]] = field(default_factory=set)
    stopped: bool = False


async def collect_mcp(plan: ResearchPlan, directory: Path, limit: int = MAX_SEARCHES,
                      retry: list[str] | None = None, *, approvals: bool = True,
                      history: SearchHistory | None = None) -> Pages | None:
    history = history or SearchHistory()
    questions = prioritize(list(dict.fromkeys(plan.questions if retry is None else retry)))
    if len(questions) > limit:
        print(f"Searching only {limit} prioritized questions. "
              "The remainder will be marked unanswered.", file=sys.stderr)
    queries = {}
    for q in questions:
        query = query_for(plan, q, alternate=retry is not None)
        if query in history.queries:
            official = category(q) in {"directory", "statistics", "spending"}
            query = " ".join(query.split()[:10]) + (" site:gov" if official else " filetype:pdf")
        if query not in history.queries:
            queries[q] = query
        if len(queries) == limit:
            break
    if not queries:
        return {}
    if approvals:
        print(json.dumps(list(queries.values()), indent=2), file=sys.stderr)
        if not approve(f"Send queries to SearchApi.io via MCP for up to {len(queries)} paid searches?"):
            return None
    else:
        print(f"Searching via MCP for up to {len(queries)} queries.", file=sys.stderr)
    candidates = {}
    hosts = set()
    results = {}
    async with search_session(directory) as client:
        for question, query in queries.items():
            try:
                if query not in results:
                    progress(f"  MCP search {len(results) + 1}/{len(queries)}  |  "
                             f"question {plan.questions.index(question) + 1}")
                    history.queries.add(query)
                    count_search()
                    results[query] = await web_search(client, query)
                    count_research("returned_links", len(results[query]))
                links = results[query]
            except SearchToolError as exc:
                history.stopped = True
                count_research("provider_stop")
                print(f"{exc} Stopping further searches.", file=sys.stderr)
                break
            except (ValueError, TimeoutError):
                count_research("search_errors")
                print("MCP search failed. Question left unanswered.", file=sys.stderr)
                continue
            selected = []
            for raw in links:
                link = public_url(raw, unwrap=True)
                if not link:
                    continue
                if (question, link) in history.links:
                    count_research("duplicate_links")
                    continue
                history.links.add((question, link))
                if host := urlsplit(link).hostname:
                    hosts.add(host)
                    selected.append(link)
                if len(selected) == 5:
                    break
            count_research("selected_links", len(selected))
            count_question(plan.questions.index(question) + 1, returned=len(links),
                           selected=len(selected))
            candidates[question] = selected
    if not hosts:
        print("No eligible HTTPS results returned by search MCP.", file=sys.stderr)
        return {}
    if approvals and not approve(f"Read public HTTPS pages from {', '.join(sorted(hosts))}?"):
        return None
    return await read_candidates(candidates, hosts)


def relevant(question: str, quote: str) -> bool:
    if category(question) == "pricing":
        return bool(re.search(
            r"[$\u20ac\u00a3]\s*\d|\bUSD\s*\d|\d\s*(?:USD|dollars|per person)\b|"
            r"\bfree\b|contact for pricing", quote, re.I))
    # Conservative filter for small models that select unrelated sentences.
    common = set("what which where when does this that their they with from have will "
                 "would could should about much many there these those into your most".split())
    terms = set(re.findall(r"\w{4,}", question.lower())) - common
    return bool(terms.intersection(re.findall(r"\w+", quote.lower())))


def research(plan: ResearchPlan, pages: Pages, env: str,
             previous: Findings | None = None) -> Findings:
    report = Findings(findings=list(previous.findings) if previous else [], unanswered_questions=[])
    for question in dict.fromkeys(plan.questions):
        position = plan.questions.index(question) + 1
        if pages.get(question):
            progress(f"  Research Agent  |  question {position}/{len(plan.questions)}  |  "
                     f"{len(pages[question])} readable pages")
        count_question(position, readable=len(pages.get(question, [])))
        existing = [f for f in report.findings if f.question == question]
        names = {f.organization.casefold() for f in existing if f.organization}
        quotes = {f.quote for f in existing}
        directory = category(question) == "directory"
        requested = directory_target(question)
        target = requested or 1
        for url, text, retrieved in pages.get(question, []):
            candidates = passages(text, question)
            if not candidates:
                continue
            picked = select_quote(plan, question, candidates, env)
            rows = ([(org.sentence_id, org.name.strip()) for org in picked.organizations]
                    if directory else [(index, None) for index in picked.sentence_ids])
            if not rows:
                count_research("no_selection")
                count_question(position, no_selection=1)
            for index, name in rows:
                if directory and requested and len(names) >= target:
                    break
                if not directory and len(quotes) >= 3:
                    break
                quote = candidates.get(index, "")
                if not quote or quote not in text:
                    count_research("rejected_excerpts")
                    continue
                if directory:
                    if not name or name not in quote or name.casefold() in names:
                        count_research("rejected_excerpts")
                        continue
                    names.add(name.casefold())
                elif quote in quotes or not relevant(question, quote):
                    count_research("rejected_excerpts")
                    continue
                quotes.add(quote)
                count_research("accepted_excerpts")
                count_question(position, accepted=1)
                report.findings.append(Finding(
                    evidence_id=f"E{len(report.findings) + 1:03d}", question=question,
                    quote=quote, source_url=url, publisher_domain=urlsplit(url).hostname,
                    retrieved_at=retrieved, organization=name,
                ))
            if (directory and len(names) >= target) or (not directory and len(quotes) >= 3):
                break
        if not quotes or (directory and len(names) < target):
            report.unanswered_questions.append(question)
    if previous is None:
        count_research("unanswered_questions", len(report.unanswered_questions))
    else:
        count_research("unanswered_questions",
                       len(report.unanswered_questions) - len(previous.unanswered_questions))
    return report


def search_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--search-limit", type=int, default=MAX_SEARCHES,
                        choices=range(1, 26), metavar="1-25", help="Initial MCP search cap.")
    parser.add_argument("--retry-searches", type=int, choices=range(6), default=0,
                        help="Additional MCP query allowance for one recovery pass.")


async def research_mcp(plan: ResearchPlan, directory: Path, env: str, limit: int,
                       retries: int, *, approvals: bool = True) -> Findings | None:
    history = SearchHistory()
    pages = await collect_mcp(plan, directory, limit, approvals=approvals, history=history)
    if pages is None:
        return None
    report = await asyncio.to_thread(research, plan, pages, env)
    spare = max(0, limit - len(set(plan.questions)))
    for allowance in (spare, retries):
        if not allowance or history.stopped or not report.unanswered_questions:
            continue
        retry = await collect_mcp(plan, directory, allowance, report.unanswered_questions,
                                  approvals=approvals, history=history)
        if retry is None:
            break
        if retry:
            report = await asyncio.to_thread(research, plan, retry, env, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    search_options(parser)
    parser.add_argument("--env", type=str.upper, choices=PROFILES, default=DEFAULT_ENV)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source", help="Read one public HTTPS page without search.")
    mode.add_argument("--mcp-search", action="store_true", help="Discover pages via external MCP.")
    mode.add_argument("--domain", action="append", help="Approved search host. Repeat as needed.")
    args = parser.parse_args()
    try:
        plan = ResearchPlan.model_validate_json(args.plan.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        parser.error("Provide a readable UTF-8 Head Planner JSON file.")
    key = ""
    if args.mcp_search:
        try:
            directory = search_mcp_dir()
        except ValueError as exc:
            parser.error(str(exc))
    elif args.source is not None:
        args.source = public_url(args.source)
        try:
            hosts = {urlsplit(args.source).hostname}
        except ValueError:
            parser.error("Invalid source URL.")
        if not all(hosts) or not allowed(args.source, hosts):
            parser.error("Use public HTTPS with supported lookup fields and no credentials.")
    else:
        hosts = {host.lower() for host in args.domain}
        key = search_key()
        if not key:
            parser.error("Set SERPAPI_API_KEY for search mode.")
        if not approve(f"Send market and questions to SerpAPI for up to {len(plan.questions)} paid searches?"):
            return 2
    if args.env == "DEV" and not approve("Send plan context and page excerpts to paid Foundry inference?"):
        return 2
    try:
        with open(os.devnull, "w", encoding="utf-8") as sink, redirect_stdout(sink):
            if args.mcp_search:
                report = asyncio.run(research_mcp(plan, directory, args.env, args.search_limit,
                                                  args.retry_searches))
                if report is None:
                    return 2
            else:
                pages = asyncio.run(collect(plan, hosts, args.source, key))
                report = research(plan, pages, args.env)
    except Exception:
        print("Research failed. Check MCP, model connectivity and structured output.", file=sys.stderr)
        return 1
    print(report.model_dump_json(indent=2))
    return 0 if report.findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
