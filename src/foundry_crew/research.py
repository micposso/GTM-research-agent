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
from .models import DEFAULT_ENV, PROFILES, model_for
from .planner import ResearchPlan
from .research_tools import allowed, approve, page_server, read_page, search
from .settings import search_key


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


async def collect(plan: ResearchPlan, hosts: set[str], source: str | None, key: str) -> Pages:
    pages = {}
    cache = {}
    async with create_connected_server_and_client_session(page_server(hosts)) as client:
        for question in dict.fromkeys(plan.questions):
            if source:
                links = [source]
            else:
                scope = " OR ".join(f"site:{host}" for host in sorted(hosts))
                try:
                    links = search(f"{plan.target_market} {question} ({scope})", key)
                except (OSError, HTTPException, ValueError):
                    print("Search failed. Question left unanswered.", file=sys.stderr)
                    continue
            for url in [link for link in dict.fromkeys(links) if allowed(link, hosts)][:2]:
                if url not in cache:
                    text = await read_page(client, url)
                    cache[url] = (url, text, datetime.now(timezone.utc))
                if cache[url][1]:
                    pages.setdefault(question, []).append(cache[url])
    return pages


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
    mode.add_argument("--domain", action="append", help="Approved search host. Repeat as needed.")
    args = parser.parse_args()
    try:
        plan = ResearchPlan.model_validate_json(args.plan.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        parser.error("Provide a readable UTF-8 Head Planner JSON file.")
    key = ""
    if args.source:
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
            pages = asyncio.run(collect(plan, hosts, args.source, key))
            report = research(plan, pages, args.env)
    except Exception:
        print("Research failed. Check MCP, model connectivity and structured output.", file=sys.stderr)
        return 1
    print(report.model_dump_json(indent=2))
    return 0 if report.findings else 1


if __name__ == "__main__":
    raise SystemExit(main())
