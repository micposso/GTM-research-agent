from contextlib import ExitStack, chdir, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from foundry_crew import workflow
from foundry_crew.crew import agent_definitions, workflow_console
from foundry_crew.analyst import Analysis, Draft, Offer, analyze
from foundry_crew.planner import ResearchPlan, generate_plan
from foundry_crew.research import Findings, Passage, research
from foundry_crew.strategy import Strategy, StrategyDraft, strategize

ROOT = Path(__file__).resolve().parents[1]


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(chdir(stack.enter_context(TemporaryDirectory())))
        self.out = stack.enter_context(redirect_stdout(io.StringIO()))
        self.err = stack.enter_context(redirect_stderr(io.StringIO()))
        for name in ("generate_plan", "collect", "research", "analyze", "strategize",
                     "approve", "search_key"):
            setattr(self, name, stack.enter_context(patch.object(workflow, name)))
        self.generate_plan.return_value = ResearchPlan(
            target_market="Boston", constraints=[], research_objectives=["Compare"],
            questions=["What does SampleBox offer?"],
        )
        self.collect.return_value = {}
        self.research.return_value = Findings.model_validate_json(
            (ROOT / "tests/fixtures/sample_research.json").read_bytes()
        )
        self.analyze.return_value = Analysis.model_validate_json(
            (ROOT / "analysis.json").read_text(encoding="utf-8-sig")
        )
        self.strategize.return_value = Strategy.model_validate_json(
            (ROOT / "strategy.json").read_bytes()
        )
        self.approve.return_value = True
        self.args = ["workflow", "--brief", self.strategize.return_value.brief,
                     "--source", "https://samplebox.invalid/menu"]

    def execute(self) -> int:
        with patch("sys.argv", self.args):
            return workflow.main()

    def test_flow(self) -> None:
        self.assertEqual(self.execute(), 0, self.err.getvalue())
        metrics = json.loads(next(Path("runs").glob("*/metrics.json")).read_bytes())
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["search_requests"], 0)
        self.assertEqual(len(metrics["stages"]), 4)
        self.assertEqual(Strategy.model_validate_json(self.out.getvalue()),
                         self.strategize.return_value)
        self.assertEqual({p.name for p in Path("runs").glob("*/*")},
                         {"plan.json", "research.json", "analysis.json", "strategy.json",
                          "report.html", "report.md",
                          "metrics.json"})
        self.collect.assert_awaited_once_with(self.generate_plan.return_value,
                                             {"samplebox.invalid"}, self.args[-1], "")
        self.assertEqual(self.strategize.call_args.args[0].brief, self.args[2])
        self.assertEqual(self.strategize.call_args.args[1], "TEST")
        self.search_key.assert_not_called()

    def test_terminal_handoffs_and_json(self) -> None:
        with patch.object(self.err, "isatty", return_value=True):
            self.assertEqual(self.execute(), 0, self.err.getvalue())
        display = self.err.getvalue()
        order = [display.index(stage) for stage in (
            "[1/4] Head Planner", "Head Planner -> Research Agent",
            "Research Agent -> Analyst", "Analyst -> Strategy Agent",
            "Strategy Agent -> Report Writer",
        )]
        self.assertEqual(order, sorted(order))
        Strategy.model_validate_json(self.out.getvalue())
        self.approve.assert_not_called()

    def test_quiet_terminal(self) -> None:
        self.args.append("--quiet")
        with patch.object(self.err, "isatty", return_value=True):
            self.assertEqual(self.execute(), 0)
        self.assertNotIn("[1/4]", self.err.getvalue())
        self.assertIn("report.html", self.err.getvalue())
        Strategy.model_validate_json(self.out.getvalue())

    def test_native_task_panels_with_offline_model(self) -> None:
        from crewai import BaseLLM

        plan = self.generate_plan.return_value

        class OfflineModel(BaseLLM):
            def call(self, *args, **kwargs) -> str:
                return plan.model_dump_json()

        with (workflow_console(True),
              patch("foundry_crew.planner.model_for", return_value=OfflineModel(model="fake")),
              patch("crewai.events.utils.console_formatter.should_suppress_console_output",
                    return_value=False)):
            self.assertTrue(all(a["verbose"] for a in agent_definitions().values()))
            self.assertEqual(generate_plan("Sample lunch brief", "TEST"), plan)
        self.assertNotIn("verbose", agent_definitions()["head_planner"])
        self.assertIn("Agent Started", self.err.getvalue())
        self.assertIn("Final Answer", self.err.getvalue())
        self.assertEqual(self.out.getvalue(), "")

    @patch("foundry_crew.workflow.export", return_value=0)
    def test_optional_export_after_report(self, export) -> None:
        def save_links(directory: Path, *args, **kwargs) -> int:
            (directory / "google-folder.txt").write_text("https://drive.google.com/drive/folders/run1")
            (directory / "google-doc.txt").write_text("https://docs.google.com/document/d/example/edit")
            (directory / "google-pdf.txt").write_text("https://drive.google.com/file/d/pdf/view")
            return 0

        export.side_effect = save_links
        self.args.append("--pdf")
        self.assertEqual(self.execute(), 0, self.err.getvalue())
        display = self.err.getvalue()
        self.assertIn("Google Drive export verified", display)
        self.assertIn("Folder: https://drive.google.com/drive/folders/run1", display)
        self.assertIn("PDF: https://drive.google.com/file/d/pdf/view", display)
        self.assertTrue(display.strip().endswith("Google Doc: https://docs.google.com/document/d/example/edit"))
        Strategy.model_validate_json(self.out.getvalue())
        directory, report, pdf = export.call_args.args
        self.assertTrue(pdf)
        self.assertFalse(export.call_args.kwargs["approvals"])
        self.assertTrue((directory / "report.html").exists())
        self.assertIn("https://samplebox.invalid/menu", report.links)

    def test_decline_gaps(self) -> None:
        self.args.append("--approvals")
        self.approve.return_value = False
        self.assertEqual(self.execute(), 2, self.err.getvalue())
        metrics = json.loads(next(Path("runs").glob("*/metrics.json")).read_bytes())
        self.assertEqual(metrics["status"], "declined")
        self.strategize.assert_not_called()
        self.assertEqual(self.out.getvalue(), "")
        self.assertTrue(list(Path("runs").glob("*/analysis.json")))
        self.assertIn("Stopped at a review prompt", self.report_text())

    def test_interactive_export_declined(self) -> None:
        self.args.extend(["--google-doc", "--approvals"])
        with (patch("foundry_crew.settings.google_access_token", return_value="dummy"),
              patch("foundry_crew.report.approve", return_value=False) as confirm,
              patch("foundry_crew.google_docs.publish") as publish):
            self.assertEqual(self.execute(), 2)
            confirm.assert_called_once()
            self.assertNotIn("Google Drive export verified", self.err.getvalue())
            publish.assert_not_called()
        self.assertIn("Launch plan", self.report_text())

    def report_text(self) -> str:
        return next(Path("runs").glob("*/report.html")).read_text(encoding="utf-8")

    def test_citation_through_real_handoffs(self) -> None:
        item = self.research.return_value.findings[0]
        self.args.extend(["--seller", "SampleBox"])
        item.question = "What do vegetarian lunches cost?"
        self.generate_plan.return_value.questions = [item.question]
        item.quote = "Vegetarian lunches cost USD 12 per meal."
        self.collect.return_value = {
            item.question: [(item.source_url, "SampleBox menu. " + item.quote, item.retrieved_at)]
        }
        self.research.side_effect = research
        self.analyze.side_effect = analyze
        self.strategize.side_effect = strategize
        offer = Offer(evidence_id="E001", competitor="SampleBox",
                      product="Vegetarian lunches", price="USD 12 per meal",
                      place="website", promotion="", people="", process="",
                      physical_evidence="")
        fields = self.strategize.return_value.model_dump(include=set(StrategyDraft.model_fields))
        fields["evidence_ids"] = ["E001"]
        fields["differentiation"] = "Test group orders against SampleBox (E001)."
        selection = Passage(sentence_ids=[1], organizations=[])
        with (patch("foundry_crew.research.select_quote", return_value=selection),
              patch("foundry_crew.analyst.generate_draft", return_value=Draft(offers=[offer])),
              patch("foundry_crew.strategy.generate_draft", return_value=StrategyDraft(**fields))):
            self.assertEqual(self.execute(), 0, self.err.getvalue())
        result = Strategy.model_validate_json(self.out.getvalue())
        self.assertEqual(result.citations, [item.model_copy(update={"page_seller": "SampleBox"})])
        self.assertEqual(result.brief, self.args[2])
        self.assertIn("Missing evidence for promotion.", result.research_gaps)

    def test_unverified_seller_stops_analysis(self) -> None:
        self.args.extend(["--seller", "Unknown Seller"])
        item = self.research.return_value.findings[0]
        self.research.return_value.findings = [item]
        self.collect.return_value = {
            item.question: [(item.source_url, item.quote, item.retrieved_at)]
        }
        self.assertEqual(self.execute(), 1)
        self.analyze.assert_not_called()

    def test_seller_cannot_label_search_results(self) -> None:
        self.args[-2:] = ["--domain", "samplebox.invalid", "--seller", "SampleBox"]
        with self.assertRaises(SystemExit):
            self.execute()
        self.generate_plan.assert_not_called()

    def test_no_verified_offers_uses_provisional_strategy(self) -> None:
        from foundry_crew.analyst import Draft, Insight

        self.analyze.side_effect = analyze
        self.strategize.side_effect = strategize
        fields = self.strategize.return_value.model_dump(include=set(StrategyDraft.model_fields))
        fields["differentiation"] = "Test a flexible menu."
        draft = Draft(offers=[], market_findings=[
            Insight(observation="Assess demand for vegetarian lunches.", evidence_ids=["E001"])
        ])
        with (patch("foundry_crew.analyst.generate_draft", return_value=draft),
              patch("foundry_crew.strategy.generate_draft", return_value=StrategyDraft(**fields))):
            self.assertEqual(self.execute(), 0, self.err.getvalue())
        self.assertTrue(Strategy.model_validate_json(self.out.getvalue()).provisional)
        self.assertIn("Provisional strategy", self.report_text())
        self.assertIn("Assess demand for vegetarian lunches.", self.report_text())
        self.approve.assert_not_called()

    def test_failure_keeps_report(self) -> None:
        self.strategize.side_effect = RuntimeError("private provider details")
        self.assertEqual(self.execute(), 1)
        report = self.report_text()
        self.assertIn("Partial research report", report)
        self.assertIn("SampleBox", report)
        self.assertNotIn("private provider details", report)

    def test_error_during_planning(self) -> None:
        self.generate_plan.side_effect = RuntimeError("private provider details")
        self.assertEqual(self.execute(), 1)
        self.assertIn("Planning did not complete", self.report_text())
        self.assertFalse(self.out.getvalue())

    @patch("foundry_crew.workflow.search_mcp_dir", return_value=Path("server"))
    @patch("foundry_crew.workflow.research_mcp")
    def test_mcp_route(self, discover, directory) -> None:
        self.args[-2:] = ["--mcp-search"]
        discover.return_value = self.research.return_value
        self.assertEqual(self.execute(), 0, self.err.getvalue())
        discover.assert_awaited_once_with(self.generate_plan.return_value, directory.return_value,
                                          "TEST", 5, 0, approvals=False)
        self.collect.assert_not_called()
        self.search_key.assert_not_called()

    def test_decline_search(self) -> None:
        self.args[-2:] = ["--domain", "samplebox.invalid", "--approvals"]
        self.approve.return_value = False
        self.assertEqual(self.execute(), 2, self.err.getvalue())
        self.collect.assert_not_called()

    def test_ambiguous_budget_explains_correction_before_approval(self) -> None:
        self.args[2] = "$100 or $200"
        with self.assertRaises(SystemExit):
            self.execute()
        self.assertIn("marketing budget", self.err.getvalue())
        self.approve.assert_not_called()
        self.generate_plan.assert_not_called()

    def test_brief_file(self) -> None:
        text = "Launch in Queens.\n$5,000 marketing budget."
        Path("my brief.txt").write_text(text, encoding="utf-8-sig")
        self.args[1:3] = ["--brief-file", "my brief.txt"]
        self.assertEqual(self.execute(), 0, self.err.getvalue())
        self.generate_plan.assert_called_once_with(text, "TEST")

    def test_missing_brief_file(self) -> None:
        self.args[1:3] = ["--brief-file", "missing.txt"]
        with self.assertRaises(SystemExit):
            self.execute()
        self.approve.assert_not_called()
        self.generate_plan.assert_not_called()

    def test_interactive_brief(self) -> None:
        del self.args[1:3]
        with patch("sys.stdin", io.StringIO("Boston lunches\n$500 over four weeks\n\n")):
            self.assertEqual(self.execute(), 0, self.err.getvalue())
        self.generate_plan.assert_called_once_with("Boston lunches $500 over four weeks", "TEST")
        self.assertIn("Head Planner", self.err.getvalue())
        Strategy.model_validate_json(self.out.getvalue())

    def test_empty_interactive_brief_cancels(self) -> None:
        del self.args[1:3]
        with patch("sys.stdin", io.StringIO("\n")):
            self.assertEqual(self.execute(), 2)
        self.approve.assert_not_called()
        self.generate_plan.assert_not_called()

    def test_unattended_dev_and_domain(self) -> None:
        self.args[-2:] = ["--domain", "samplebox.invalid", "--env", "DEV"]
        self.approve.side_effect = AssertionError("Unexpected prompt")
        self.assertEqual(self.execute(), 0, self.err.getvalue())
        self.approve.assert_not_called()
        self.strategize.assert_called_once()

    def test_decline_dev(self) -> None:
        self.args.extend(["--env", "DEV", "--approvals"])
        self.approve.return_value = False
        self.assertEqual(self.execute(), 2)
        self.generate_plan.assert_not_called()

    def test_empty_evidence(self) -> None:
        self.args.append("--verbose")
        self.research.return_value.findings.clear()
        self.assertEqual(self.execute(), 1)
        self.assertIn("Strategy Agent skipped", self.err.getvalue())
        self.assertNotIn("Research Agent -> Analyst", self.err.getvalue())
        metrics = json.loads(next(Path("runs").glob("*/metrics.json")).read_bytes())
        self.assertEqual(metrics["status"], "failed")
        self.analyze.assert_not_called()
        self.strategize.assert_not_called()
        self.assertTrue(list(Path("runs").glob("*/research.json")))
        self.assertIn("No sourced findings", self.report_text())
