"""Select complementary searches and rank source passages without another model call."""

import re

from .planner import ResearchPlan

DIRECTORY = re.compile(
    r"\b(?:agencies|organizations|businesses|companies|prospects|providers|partners)\b", re.I
)
COUNT = re.compile(r"\b([1-9]\d{0,2})\s+(?:[\w-]+\s+){0,6}" + DIRECTORY.pattern, re.I)
STOP = set("the and for are what which where who how why that this these those their have "
           "with from would could should most about there among into when does each find "
           "other than also such across through within many more real least "
           "assess market size demographic trends potential become prospective "
           "operating serving competitors comparable charge nearby markets".split())


def directory_target(question: str) -> int:
    match = COUNT.search(question)
    return int(match[1]) if match else 0


def category(question: str) -> str:
    text = question.lower()
    if directory_target(question) or "directory" in text:
        return "directory"
    if re.search(r"\b(prices?|pricing|costs?|rates?|fees?)\b", text):
        return "pricing"
    if re.search(r"competitor|competing|alternative|substitute|seller", text):
        return "competitors"
    if re.search(r"demographic|population|statistics|market size", text):
        return "statistics"
    return "other"


def prioritize(questions: list[str]) -> list[str]:
    first = []
    for topic in ("directory", "competitors", "pricing", "statistics"):
        match = next((q for q in questions if category(q) == topic), None)
        if match:
            first.append(match)
    return first + [q for q in questions if q not in first]


def keywords(text: str) -> list[str]:
    return list(dict.fromkeys(w for w in re.findall(r"\b[\w-]{3,}\b", text.lower())
                              if w not in STOP and not w.isdigit()))


def query_for(plan: ResearchPlan, question: str, alternate: bool = False) -> str:
    if not alternate and len(plan.search_queries) == len(plan.questions):
        query = plan.search_queries[plan.questions.index(question)].strip()
        if query:
            return " ".join(query.split()[:14])
    market = plan.target_market
    if not alternate and len(market) + len(question) < 100 and not directory_target(question):
        return f"{market} {question}"
    location = re.search(r"(?:launch in|based in|located in| in )\s*([^,.;]+)", market, re.I)
    place = (location[1] if location else market).split(" and ")[0].split()[:4]
    topic = category(question)
    hint = {"pricing": "price list", "directory": "directory",
            "statistics": "population data", "competitors": "services"}.get(topic, "")
    terms = keywords(question)
    if topic == "directory" and (match := COUNT.search(question)):
        terms = keywords(match.group())
    elif topic == "statistics":
        years = re.findall(r"\b20\d{2}\b", question)
        audience = [w for w in keywords(market + " " + plan.research_objectives[0])
                    if w in {"elderly", "senior", "seniors", "children", "adults", "families"}]
        terms = (audience or terms[:4]) + years
    elif topic == "competitors":
        terms = [w for w in terms if w not in {
            "competitors", "direct", "indirect", "substitute", "providers", "expansion"
        }]
        terms += keywords(plan.research_objectives[0])[:7]
    if alternate:
        hint = "official directory" if topic == "directory" else "published " + hint
    return " ".join(dict.fromkeys([s.lower() for s in place] + terms[:8] + hint.split()))


def passages(text: str, question: str) -> dict[int, str]:
    """Preserve exact substrings, including rows after the first 6,000 characters."""
    terms = set(keywords(question))
    chunks = []
    for line in re.split(r"\n+|(?<=[.!?])\s+", text):
        line = line.strip()
        if not line:
            continue
        for start in range(0, len(line), 700):
            chunks.append(line[start:start + 800])
    pricing = category(question) == "pricing"

    def score(chunk: str) -> int:
        matches = len(terms.intersection(keywords(chunk)))
        numeric = pricing and re.search(r"\$\s*\d|\bUSD\b", chunk)
        return matches + (3 if numeric else 0)

    ranked = sorted(dict.fromkeys(chunks), key=score, reverse=True)
    limit = 14000 if category(question) == "directory" else 7500
    selected = []
    for chunk in ranked:
        if len(chunk) <= limit:
            selected.append(chunk)
            limit -= len(chunk)
        if limit <= 0 or len(selected) == 120:
            break
    return dict(enumerate(selected, 1))
