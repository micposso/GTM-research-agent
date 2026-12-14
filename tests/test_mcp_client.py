import asyncio
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

from mcp.types import CallToolResult, TextContent

from foundry_crew.mcp_client import MAX_SEARCHES, RESULT_LIMIT, web_search
from foundry_crew.planner import ResearchPlan
from foundry_crew.metrics import Stage, current
from foundry_crew.research import Passage, collect_mcp, main, research_mcp


def response(*urls: str) -> CallToolResult:
    return CallToolResult(content=[], structuredContent={"result": [
        {"url": url, "title": "Listing", "snippet": "Not verified."} for url in urls
    ]})


class DiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = ResearchPlan(target_market="Boston", constraints=[],
                                 research_objectives=["Compare"], questions=["What price?"])
        self.session = self.enterContext(patch("foundry_crew.research.search_session"))
        self.client = AsyncMock()
        self.session.return_value.__aenter__.return_value = self.client
        self.approve = self.enterContext(patch("foundry_crew.research.approve", return_value=True))
        self.fetch = self.enterContext(patch("foundry_crew.research_tools.fetch_page",
                                             return_value="Actual page text."))
        self.err = self.enterContext(redirect_stderr(StringIO()))
        self.url = "https://menu.invalid/lunch"

    def test_reader_uses_pages_and_caches_across_queries(self) -> None:
        self.plan.questions += ["What price?", "Where?"]
        self.client.call_tool.return_value = response(
            "http://unsafe.invalid", self.url, self.url, self.url + "?token=x",
            "https://second.invalid/",
        )
        pages = asyncio.run(collect_mcp(self.plan, Path("server")))
        self.assertEqual(self.client.call_tool.call_count, 2)
        self.client.call_tool.assert_any_await(
            "web_search", {"query": "Boston What price?", "limit": RESULT_LIMIT}
        )
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(pages["Where?"][0][1], "Actual page text.")
        self.assertEqual(self.approve.call_count, 2)
        self.session.return_value.__aexit__.assert_awaited_once()

    def test_cap_and_errors(self) -> None:
        self.plan.questions = [f"Question {i}" for i in range(MAX_SEARCHES + 2)]
        self.client.call_tool.side_effect = [
            CallToolResult(content=[], isError=True),
            CallToolResult(content=[], structuredContent={"result": [{}]}),
            TimeoutError(), response(), response(self.url),
        ]
        pages = asyncio.run(collect_mcp(self.plan, Path("server")))
        self.assertEqual(self.client.call_tool.call_count, MAX_SEARCHES)
        self.assertEqual(list(pages), ["Question 4"])

    def test_auth_failure_stops_and_redacts(self) -> None:
        self.plan.questions.append("Where?")
        detail = TextContent(type="text", text="SerpApi returned HTTP 401. private details")
        self.client.call_tool.return_value = CallToolResult(content=[detail], isError=True)
        self.assertEqual(asyncio.run(collect_mcp(self.plan, Path("server"))), {})
        self.assertEqual(self.client.call_tool.call_count, 1)
        self.assertIn("401", self.err.getvalue())
        self.assertNotIn("private details", self.err.getvalue())
        self.fetch.assert_not_called()

    def test_reject_excess_results(self) -> None:
        self.client.call_tool.return_value = response(*([self.url] * (RESULT_LIMIT + 1)))
        with self.assertRaises(ValueError):
            asyncio.run(web_search(self.client, "Boston"))

    def test_decline_search(self) -> None:
        self.approve.return_value = False
        with (patch("sys.argv", ["research", "--plan", "plan.json", "--mcp-search"]),
              patch("pathlib.Path.read_text", return_value=self.plan.model_dump_json()),
              patch("foundry_crew.research.search_mcp_dir", return_value=Path("server")),
              patch("foundry_crew.research.search_key") as key):
            self.assertEqual(main(), 2)
            key.assert_not_called()
        self.session.assert_not_called()

    def test_no_prompts_on_unattended_retry(self) -> None:
        self.client.call_tool.return_value = response(self.url)
        pages = asyncio.run(collect_mcp(self.plan, Path("server"), 1,
                                        self.plan.questions, approvals=False))
        self.approve.assert_not_called()
        self.assertIn(self.plan.questions[0], pages)

    def test_decline_hosts(self) -> None:
        self.approve.side_effect = [True, False]
        self.client.call_tool.return_value = response(self.url)
        self.assertIsNone(asyncio.run(collect_mcp(self.plan, Path("server"))))
        self.fetch.assert_not_called()

    @patch("foundry_crew.research.select_quote")
    def test_spare_capacity_then_retry(self, select) -> None:
        stage = Stage()
        token = current.set(stage)
        self.addCleanup(current.reset, token)
        self.client.call_tool.side_effect = [
            response(self.url + "?token=x", self.url + "#cost"),
            response(self.url + "?utm_source=test", self.url + "?page=2"),
            response(self.url + "?page=3"),
        ]
        self.fetch.side_effect = ["No prices.", "", "Lunch $12."]
        select.side_effect = [Passage(sentence_ids=ids, organizations=[]) for ids in ([], [1])]
        result = asyncio.run(research_mcp(self.plan, Path("."), "DEV", 2, 1, approvals=False))
        self.assertEqual(result.findings[0].source_url, self.url + "?page=3")
        self.assertEqual(self.fetch.call_count, 3)
        self.assertEqual(stage.searches, 3)
        self.assertEqual(stage.research_counts["restricted_query"], 1)
        self.assertEqual(stage.research_counts["duplicate_links"], 1)
        self.assertEqual(stage.research_counts["unanswered_questions"], 0)
        self.assertEqual(stage.question_counts[1], dict(returned=5, selected=3, readable=2,
                                                        no_selection=1, accepted=1))
        self.approve.assert_not_called()

    def test_provider_stop_prevents_recovery_calls(self) -> None:
        detail = TextContent(type="text", text="SerpApi returned HTTP 401.")
        self.client.call_tool.return_value = CallToolResult(content=[detail], isError=True)
        result = asyncio.run(research_mcp(self.plan, Path("."), "DEV", 22, 2, approvals=False))
        self.assertFalse(result.findings)
        self.assertEqual(self.client.call_tool.call_count, 1)
