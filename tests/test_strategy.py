import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from foundry_crew.strategy import (
    Analysis, Strategy, StrategyDraft, StrategyInput, main, strategize,
)

SAMPLE = Path(__file__).resolve().parents[1] / "analysis.json"


class StrategyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = Analysis.model_validate_json(SAMPLE.read_text(encoding="utf-8-sig"))
        self.data = StrategyInput(brief="Pilot office lunches", analysis=self.report)
        self.draft = StrategyDraft(
            ideal_customer_profile="Office managers",
            value_proposition="Simplify lunch orders",
            differentiation="Flexible group sizes",
            messaging="Order for any team size",
            launch_plan=[dict(timing="Week one", channel="Email", planned_spend="$0",
                              action="Invite managers", success_metric="5 replies")],
            assumptions=["Managers place orders"],
            risks_and_mitigations=["Test demand before hiring"],
            evidence_ids=["E002", "E002"],
        )

    def test_reference_matches_analyst(self) -> None:
        sample = Strategy.model_validate_json(SAMPLE.with_name("strategy.json").read_bytes())
        sources = {item.evidence_id: item for item in self.report.citations}
        self.assertEqual(sample.citations, [sources[key] for key in sample.evidence_ids])
        self.assertEqual(sample.research_gaps, self.report.research_gaps)

    def test_invalid_input(self) -> None:
        with self.assertRaises(ValueError):
            StrategyInput(brief=" ", analysis=self.report)
        self.report.competitor_comparison[0].offer = "Unsupported"
        with self.assertRaises(ValueError):
            StrategyInput(brief="Pilot", analysis=self.report)

    @patch("foundry_crew.strategy.generate_draft")
    def test_retry_feedback(self, generate) -> None:
        data = StrategyInput(brief="$10 direct outreach only", analysis=self.report)
        invalid = self.draft.model_copy(deep=True)
        invalid.launch_plan[0].planned_spend = "$11"
        generate.side_effect = [invalid, self.draft]
        with patch("sys.stderr", io.StringIO()):
            result = strategize(data)
        self.assertEqual(result.launch_plan, self.draft.launch_plan)
        self.assertEqual(generate.call_count, 2)
        self.assertIn("exceeds", generate.call_args.args[2])

    @patch("foundry_crew.strategy.generate_draft")
    def test_retry_limit_withholds_invalid_output(self, generate) -> None:
        generate.return_value = self.draft
        args = ["strategy", "--analysis", str(SAMPLE), "--brief", "partnerships only"]
        with (patch("sys.argv", args), patch("sys.stderr", io.StringIO()),
              patch("sys.stdout", io.StringIO()) as output):
            self.assertEqual(main(), 1)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(generate.call_count, 3)

    def test_unknown_citation(self) -> None:
        self.draft.evidence_ids = ["unknown"]
        with patch("foundry_crew.strategy.generate_draft", return_value=self.draft):
            with self.assertRaises(ValueError):
                strategize(self.data)

    def test_missing_actions(self) -> None:
        with self.assertRaises(ValueError):
            StrategyDraft(**{**self.draft.model_dump(), "launch_plan": []})

    @patch("foundry_crew.strategy.generate_draft")
    def test_invalid_cli_inputs_skip_model(self, generate) -> None:
        with tempfile.TemporaryDirectory() as folder:
            invalid = Path(folder) / "invalid.json"
            invalid.write_text("{", encoding="utf-8")
            for path, brief in [(invalid, "Pilot"), (SAMPLE, " "),
                                (Path(folder) / "missing.json", "Pilot")]:
                args = ["strategy", "--analysis", str(path), "--brief", brief]
                with (self.subTest(path=path), patch("sys.argv", args),
                      patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as ex):
                    main()
                self.assertEqual(ex.exception.code, 2)
        generate.assert_not_called()

    @patch("foundry_crew.strategy.generate_draft", side_effect=ConnectionError)
    def test_ollama_unavailable(self, generate) -> None:
        args = ["strategy", "--analysis", str(SAMPLE), "--brief", "Pilot"]
        with (patch("sys.argv", args), patch("sys.stderr", io.StringIO()),
              patch("sys.stdout", io.StringIO()) as output):
            self.assertEqual(main(), 1)
            self.assertEqual(output.getvalue(), "")
            self.assertEqual(generate.call_args.args[1], "TEST")

    @patch("foundry_crew.strategy.generate_draft")
    def test_cli(self, generate) -> None:
        args = ["strategy", "--analysis", str(SAMPLE), "--brief", self.data.brief]
        generate.return_value = self.draft
        with patch("sys.argv", args), patch("sys.stdout", io.StringIO()) as output:
            self.assertEqual(main(), 0)
            result = Strategy.model_validate_json(output.getvalue())
            self.assertEqual(result.citations, [self.report.citations[1]])
            self.assertEqual(result.evidence_ids, ["E002"])
            self.assertEqual(result.research_gaps, self.report.research_gaps)
            generate.assert_called_once_with(self.data, "TEST")

    @patch("foundry_crew.strategy.generate_draft")
    def test_paid_consent_and_error(self, generate) -> None:
        args = ["strategy", "--analysis", str(SAMPLE), "--brief", "Pilot", "--env", "DEV"]
        generate.side_effect = RuntimeError("private provider details")
        with (patch("sys.argv", args), patch("sys.stdin", io.StringIO("\nyes\n")),
              patch("sys.stderr", io.StringIO()) as errors):
            self.assertEqual(main(), 2)
            generate.assert_not_called()
            self.assertEqual(main(), 1)
            self.assertEqual(generate.call_args.args[1], "DEV")
            self.assertNotIn("private provider details", errors.getvalue())
