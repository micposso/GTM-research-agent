from contextlib import ExitStack, chdir, redirect_stderr, redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from foundry_crew import workflow
from foundry_crew.analyst import Analysis, Draft, Offer, analyze
from foundry_crew.planner import ResearchPlan
from foundry_crew.research import Findings, research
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
        self.assertEqual(Strategy.model_validate_json(self.out.getvalue()),
                         self.strategize.return_value)
        self.assertEqual({p.name for p in Path("runs").glob("*/*.json")},
                         {"plan.json", "research.json", "analysis.json", "strategy.json"})
        self.collect.assert_awaited_once_with(self.generate_plan.return_value,
                                             {"samplebox.invalid"}, self.args[-1], "")
        self.assertEqual(self.strategize.call_args.args[0].brief, self.args[2])
        self.assertEqual(self.strategize.call_args.args[1], "TEST")
        self.search_key.assert_not_called()

    def test_decline_gaps(self) -> None:
        self.approve.return_value = False
        self.assertEqual(self.execute(), 2, self.err.getvalue())
        self.strategize.assert_not_called()
        self.assertEqual(self.out.getvalue(), "")
        self.assertTrue(list(Path("runs").glob("*/analysis.json")))

    def test_citation_through_real_handoffs(self) -> None:
        item = self.research.return_value.findings[0]
        self.collect.return_value = {
            item.question: [(item.source_url, item.quote, item.retrieved_at)]
        }
        self.research.side_effect = research
        self.analyze.side_effect = analyze
        self.strategize.side_effect = strategize
        offer = Offer(evidence_id="E001", competitor="SampleBox",
                      product="vegetarian lunches", price="USD 12 per meal",
                      place="website", promotion="", people="", process="",
                      physical_evidence="")
        fields = self.strategize.return_value.model_dump(include=set(StrategyDraft.model_fields))
        fields["evidence_ids"] = ["E001"]
        fields["differentiation"] = "Test group orders against SampleBox (E001)."
        with (patch("foundry_crew.research.select_quote", return_value=item.quote),
              patch("foundry_crew.analyst.generate_draft", return_value=Draft(offers=[offer])),
              patch("foundry_crew.strategy.generate_draft", return_value=StrategyDraft(**fields))):
            self.assertEqual(self.execute(), 0, self.err.getvalue())
        result = Strategy.model_validate_json(self.out.getvalue())
        self.assertEqual(result.citations, [item])
        self.assertEqual(result.brief, self.args[2])
        self.assertIn("Missing evidence for promotion.", result.research_gaps)

    def test_no_verified_offers(self) -> None:
        self.analyze.return_value.competitor_comparison.clear()
        self.assertEqual(self.execute(), 1)
        self.strategize.assert_not_called()
        self.assertTrue(list(Path("runs").glob("*/analysis.json")))

    def test_decline_search(self) -> None:
        self.args[-2:] = ["--domain", "samplebox.invalid"]
        self.approve.return_value = False
        self.assertEqual(self.execute(), 2, self.err.getvalue())
        self.collect.assert_not_called()

    def test_decline_dev(self) -> None:
        self.args.extend(["--env", "DEV"])
        self.approve.return_value = False
        self.assertEqual(self.execute(), 2)
        self.generate_plan.assert_not_called()

    def test_empty_evidence(self) -> None:
        self.research.return_value.findings.clear()
        self.assertEqual(self.execute(), 1)
        self.analyze.assert_not_called()
        self.strategize.assert_not_called()
        self.assertTrue(list(Path("runs").glob("*/research.json")))
