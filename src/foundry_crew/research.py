"""Research one saved planner JSON file, independently of other agents."""

import argparse
import asyncio
from contextlib import redirect_stdout
from datetime import datetime, timezone
from http.client import HTTPException
import json
import os
import re
from pathlib import Path
import sys
from urllib.parse import urlsplit

from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import BaseModel
import yaml

from .crew import agent_definitions
from .mcp_client import MAX_SEARCHES, SearchToolError, search_session, web_search
from .models import DEFAULT_ENV, PROFILES, model_for
from .planner import ResearchPlan
from .research_tools import allowed, approve, page_server, read_page, search
from .settings import search_key, search_mcp_dir


class Passage(BaseModel):
    sentence_id: int


class Finding(BaseModel):
    evidence_id: str
    question: str
    quote: str
    source_url: str
    publisher_domain: str
    retrieved_at: datetime
    page_seller: str | None = None

    def supports_name(self, name: str) -> bool:
        return bool(name.strip()) and (name in self.quote or name == self.page_seller)


class Findings(BaseModel):
    findings: list[Finding]
    unanswered_questions: list[str]


def select_quote(plan: ResearchPlan, question: str, text: str, env: str) -> str:
    from crewai import Agent, Task

    path = Path(__file__).parent / "config" / "tasks.yaml"
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))["research_market"]
    name = spec["agent"]
    llm = model_for(name, env)
    if env == "TEST":
        llm.temperature = 0
    agent = Agent(**agent_definitions()[name], llm=llm,
                  allow_delegation=False, max_retry_limit=0, max_iter=1)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    candidates = dict(enumerate(sentences, 1))
    context = json.dumps({"market": plan.target_market, "objectives": plan.research_objectives,
                          "constraints": plan.constraints, "sentences": candidates, "question": question})
    task = Task(agent=agent, description=spec["description"] + "\n" + context,
                expected_output=spec["expected_output"], response_model=Passage)
    passage = Passage.model_validate_json(task.execute_sync().raw)
    return candidates.get(passage.sentence_id, "")


Pages = dict[str, list[tuple[str, str, datetime]]]


async def read_candidates(candidates: dict[str, list[str]], hosts: set[str]) -> Pages:
    pages = {}
    cache = {}
    if not any(candidates.values()):
        return pages
    async with create_connected_server_and_client_session(page_server(hosts)) as client:
        for question, links in candidates.items():
            for url in [link for link in dict.fromkeys(links) if allowed(link, hosts)][:2]:
                if url not in cache:
                    text = await read_page(client, url)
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
                candidates[question] = search(f"{plan.target_market} {question} ({scope})", key)
            except (OSError, HTTPException, ValueError):
                print("Search failed. Question left unanswered.", file=sys.stderr)
    return await read_candidates(candidates, hosts)


async def collect_mcp(plan: ResearchPlan, directory: Path) -> Pages | None:
    questions = list(dict.fromkeys(plan.questions))
    if len(questions) > MAX_SEARCHES:
        print(f"Searching only the first {MAX_SEARCHES} distinct questions. "
              "The remainder will be marked unanswered.", file=sys.stderr)
    queries = {q: f"{plan.target_market} {q}" for q in questions[:MAX_SEARCHES]}
    print(json.dumps(list(queries.values()), indent=2), file=sys.stderr)
    if not approve(f"Send these queries to SerpAPI via MCP for up to {len(queries)} paid searches?"):
        return None
    candidates = {}
    hosts = set()
    async with search_session(directory) as client:
        for question, query in queries.items():
            try:
                links = await web_search(client, query)
            except SearchToolError as exc:
                print(f"{exc} Stopping further searches.", file=sys.stderr)
                break
            except (ValueError, TimeoutError):
                print("MCP search failed. Question left unanswered.", file=sys.stderr)
                continue
            selected = []
            for link in dict.fromkeys(links):
                if not link.isascii() or not link.isprintable() or " " in link:
                    continue
                try:
                    host = urlsplit(link).hostname
                except ValueError:
                    continue
                if host and allowed(link, {host}):
                    hosts.add(host)
                    selected.append(link)
                if len(selected) == 2:
                    break
            candidates[question] = selected
    if not hosts:
        print("No eligible HTTPS results returned by search MCP.", file=sys.stderr)
        return {}
    if not approve(f"Read public HTTPS pages from {', '.join(sorted(hosts))}?"):
        return None
    return await read_candidates(candidates, hosts)


def relevant(question: str, quote: str) -> bool:
    # Conservative filter for small models that select unrelated sentences.
    common = set("what which where when does this that their they with from have will "
                 "would could should about much many there these those into your most".split())
    terms = set(re.findall(r"\w{4,}", question.lower())) - common
    return bool(terms.intersection(re.findall(r"\w+", quote.lower())))


def research(plan: ResearchPlan, pages: Pages, env: str) -> Findings:
    report = Findings(findings=[], unanswered_questions=[])
    for question in dict.fromkeys(plan.questions):
        for url, text, retrieved in pages.get(question, []):
            quote = select_quote(plan, question, text, env)
            if quote and quote in text and relevant(question, quote):
                report.findings.append(Finding(
                    evidence_id=f"E{len(report.findings) + 1:03d}", question=question,
                    quote=quote, source_url=url, publisher_domain=urlsplit(url).hostname,
                    retrieved_at=retrieved,
                ))
                break
        else:
            report.unanswered_questions.append(question)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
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
        try:
            hosts = {urlsplit(args.source).hostname}
        except ValueError:
            parser.error("Invalid source URL.")
        if not all(hosts) or not allowed(args.source, hosts):
            parser.error("Use a public HTTPS URL without credentials, query or fragment.")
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
                pages = asyncio.run(collect_mcp(plan, directory))
                if pages is None:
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
