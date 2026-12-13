import asyncio
from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import patch

from foundry_crew.analyst import ResearchInput, analyze
from foundry_crew.discovery import passages, prioritize, query_for
from foundry_crew.planner import ResearchPlan
from foundry_crew.research import Passage, research, research_mcp
from foundry_crew.research_tools import PageText


def page(text: str, path: str = "one") -> tuple[str, str, datetime]:
    return f"https://sample.invalid/{path}", text, datetime.now(timezone.utc)


class DiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.q = "Identify 25 real home care agencies operating in Queens."
        self.plan = ResearchPlan(
            target_market="Families with an initial launch in Queens and expansion into Brooklyn",
            constraints=[], research_objectives=["Assess discreet cleaning for elderly people"],
            questions=[self.q],
        )

    def test_short_queries(self) -> None:
        questions = ["What is demand?"] * 8 + ["Which competitors?", "Prices?", self.q]
        self.assertEqual(prioritize(questions)[:3], [self.q, "Which competitors?", "Prices?"])
        self.assertEqual(query_for(self.plan, self.q), "queens home care agencies directory")
        self.plan.search_queries = ["Queens NY home care registry"]
        self.assertEqual(query_for(self.plan, self.q), self.plan.search_queries[0])
        self.assertNotEqual(query_for(self.plan, self.q, True), self.plan.search_queries[0])

    def test_page_text_and_late_price(self) -> None:
        parser = PageText()
        parser.feed("<nav>Buy <script>junk</script> now</nav><p>Lunch <b>$12</b></p>")
        self.assertEqual(" ".join(" ".join(parser.parts).split()), "Lunch $12")
        text = "".join(f"Unrelated sentence {i}. " for i in range(1000)) + "Lunch $12."
        picks = passages(text, "What is the lunch price?")
        self.assertEqual(picks[1], "Lunch $12.")
        self.assertLessEqual(sum(map(len, picks.values())), 7500)

    @patch("foundry_crew.research.select_quote")
    def test_directory_keeps_only_sourced_distinct_names(self, select) -> None:
        select.return_value = Passage(sentence_ids=[], organizations=[
            {"name": name, "sentence_id": 1}
            for name in ("Acme Care", "Maple Health", "Made Up", "Acme Care")
        ])
        pages = {self.q: [page("Queens home care agencies include Acme Care and Maple Health.")]}
        result = research(self.plan, pages, "TEST")
        self.assertEqual([f.organization for f in result.findings], ["Acme Care", "Maple Health"])
        self.assertEqual(result.unanswered_questions, [self.q])
        with patch("foundry_crew.analyst.generate_draft") as generate:
            analysis = analyze(ResearchInput(**result.model_dump()))
            generate.assert_not_called()
            self.assertFalse(analysis.competitor_comparison)

    @patch("foundry_crew.research.select_quote")
    def test_directory_can_retain_25_names(self, select) -> None:
        names = [f"Sample Agency {i:02}" for i in range(25)]
        select.return_value = Passage(sentence_ids=[], organizations=[
            {"name": name, "sentence_id": 1} for name in names
        ])
        result = research(self.plan, {self.q: [page("Queens: " + ", ".join(names))]}, "TEST")
        self.assertEqual(len(result.findings), 25)
        self.assertFalse(result.unanswered_questions)

    @patch("foundry_crew.research.collect_mcp")
    @patch("foundry_crew.research.select_quote")
    def test_retry_only_missing_and_deduplicate(self, select, collect) -> None:
        first, second = "Which prices?", "What delivery options?"
        self.plan.questions = [first, second]
        pages = [page("Lunch $14. Dinner $17."), page("Lunch $14.", "copy")]
        collect.side_effect = [{first: pages}, {second: [page("Free delivery.", "other")]}]
        select.return_value = Passage(sentence_ids=[1, 2, 99], organizations=[])
        result = asyncio.run(research_mcp(self.plan, Path("."), "TEST", 5, 1))
        self.assertEqual(collect.call_args.args[-1], [second])
        self.assertEqual([f.evidence_id for f in result.findings], ["E001", "E002", "E003"])
        self.assertFalse(result.unanswered_questions)
