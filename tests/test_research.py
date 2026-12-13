import asyncio
from contextlib import redirect_stderr
from io import StringIO
import unittest
from unittest.mock import patch

from foundry_crew.planner import ResearchPlan
from foundry_crew.research import Passage, collect, main, research
from foundry_crew.research_tools import allowed, search


class ResearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = ResearchPlan(
            target_market="Test market", constraints=[], research_objectives=["Test"],
            questions=["What is the sample label?", "What is the monthly price?"],
        )
        self.url = "https://example.invalid/test"
        self.hosts = {"example.invalid"}

    @patch("foundry_crew.research_tools.connection")
    def test_serpapi(self, connection) -> None:
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"organic_results":[{"link":"https://example.invalid/test"}]}'
        self.assertEqual(search("sample label", "dummy"), [self.url])
        connection.assert_called_once_with("serpapi.com")
        self.assertIn("q=sample+label", connection.return_value.request.call_args.args[1])
        response.read.return_value = b'{"error":"unavailable"}'
        with self.assertRaises(ValueError):
            search("sample", "dummy")

    @patch("foundry_crew.research_tools.fetch_page", return_value="Sample label.")
    def test_mcp_and_provenance(self, fetch) -> None:
        pages = asyncio.run(collect(self.plan, self.hosts, self.url, ""))
        fetch.assert_called_once_with(self.url)
        with patch("foundry_crew.research.select_quote", return_value=Passage(sentence_ids=[1], organizations=[])):
            report = research(self.plan, pages, "TEST")
        self.assertEqual(report.unanswered_questions, self.plan.questions[1:])
        finding, = report.findings
        self.assertEqual((finding.evidence_id, finding.source_url), ("E001", self.url))
        self.assertEqual(finding.quote, "Sample label.")
        self.assertIsNotNone(finding.retrieved_at.tzinfo)
        with patch("foundry_crew.research.select_quote", return_value=Passage(sentence_ids=[999], organizations=[])):
            self.assertFalse(research(self.plan, pages, "TEST").findings)

    @patch("foundry_crew.research.search", return_value=[])
    def test_no_sources(self, mock_search) -> None:
        pages = asyncio.run(collect(self.plan, self.hosts, None, "dummy"))
        self.assertEqual(mock_search.call_count, 2)
        self.assertEqual(research(self.plan, pages, "TEST").unanswered_questions,
                         self.plan.questions)
        self.assertFalse(allowed("https://elsewhere.invalid/", self.hosts))
        self.assertFalse(allowed(self.url + "?secret=1", self.hosts))

    def test_decline_paid_requests(self) -> None:
        for options in (["--domain", "example.invalid"], ["--source", self.url, "--env", "DEV"]):
            with self.subTest(options=options), patch("sys.argv", ["research", "--plan", "test", *options]), \
                    patch("pathlib.Path.read_text", return_value=self.plan.model_dump_json()), \
                    patch("foundry_crew.research.search_key", return_value="dummy"), \
                    patch("sys.stdin", StringIO("\n")), redirect_stderr(StringIO()), \
                    patch("foundry_crew.research.collect") as collect_pages:
                self.assertEqual(main(), 2)
                collect_pages.assert_not_called()


    @patch("foundry_crew.research.select_quote")
    @patch("foundry_crew.research_tools.fetch_page")
    @patch("foundry_crew.research.search")
    def test_second_source_when_first_lacks_evidence(self, search_mock, fetch, select) -> None:
        second = self.url + "/second"
        search_mock.return_value = [self.url, self.url, second]
        fetch.side_effect = ["Unrelated.", "Sample label."]
        select.side_effect = [Passage(sentence_ids=ids, organizations=[]) for ids in ([], [1], [], [])]
        pages = asyncio.run(collect(self.plan, self.hosts, None, "dummy"))
        report = research(self.plan, pages, "DEV")
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(report.findings[0].source_url, second)
        self.assertEqual(report.unanswered_questions, self.plan.questions[1:])
        self.assertTrue(all(call.args[-1] == "DEV" for call in select.call_args_list))

    @patch("foundry_crew.research_tools.search")
    @patch("foundry_crew.research_tools.search_key", return_value="dummy")
    def test_standalone_search_approval(self, key, search_mock) -> None:
        from foundry_crew.research_tools import main as check_tool

        self.enterContext(patch("sys.argv", ["tools", "--serpapi", "sample"]))
        self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(patch("sys.stdin", StringIO("\nyes\n")))
        self.assertEqual(check_tool(), 2)
        search_mock.assert_not_called()
        search_mock.return_value = [self.url]
        with patch("builtins.print"):
            self.assertEqual(check_tool(), 0)
        search_mock.assert_called_once_with("sample", "dummy")
