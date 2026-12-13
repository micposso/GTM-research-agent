from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from foundry_crew.analyst import Analysis, Draft, Insight, Offer, ResearchInput, analyze, main


SAMPLE = Path(__file__).parent / "fixtures" / "sample_research.json"


class AnalystTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = ResearchInput.model_validate_json(SAMPLE.read_bytes())
        self.first = Offer(
            competitor="SampleBox", evidence_id="E001", product="vegetarian lunches",
            price="USD 12 per meal", place="website", promotion="discount", people="",
            process="", physical_evidence="",
        )
        self.second = self.first.model_copy(update={
            "competitor": "DemoKitchen", "evidence_id": "E002", "product": "office catering",
            "process": "online booking", "people": "dedicated coordinator",
        })
        self.draft = self.enterContext(patch("foundry_crew.analyst.generate_draft"))
        self.draft.return_value = Draft(offers=[self.first, self.second, self.first])

    def test_evidence_and_unknown_price(self) -> None:
        report = analyze(self.data)
        self.draft.assert_called_once_with(self.data, "TEST")
        self.assertEqual(report.citations, self.data.findings)
        self.assertEqual(len(report.competitor_comparison), 2)
        self.assertEqual([r.price_terms for r in report.pricing_matrix], ["USD 12 per meal", None])
        self.assertFalse(report.four_ps.promotion)
        self.assertEqual(report.four_ps.product, report.seven_ps.product)
        self.assertEqual(report.seven_ps.people[0].evidence_ids, ["E002"])
        self.assertTrue(report.swot.strengths and report.swot.weaknesses)
        self.assertTrue(report.market_opportunities and report.risks)
        self.assertIn(self.data.unanswered_questions[0], report.research_gaps)
        self.assertEqual(Analysis.model_validate_json(report.model_dump_json()), report)

    def test_only_linked_market_findings_survive(self) -> None:
        supported = Insight(observation="A vegetarian offer exists.", evidence_ids=["E001"])
        self.draft.return_value = Draft(offers=[], market_findings=[
            supported, Insight(observation="No source", evidence_ids=[]),
            Insight(observation="Wrong source", evidence_ids=["missing"]),
        ])
        result = analyze(self.data)
        self.assertEqual(result.market_findings, [supported])
        self.assertIn("Review unsupported market observations.", result.limitations)

    def test_unknown_reference(self) -> None:
        self.first.evidence_id = "unknown"
        report = analyze(self.data)
        self.assertEqual([row.evidence_id for row in report.pricing_matrix], ["E002"])

    def test_page_seller_does_not_authorize_other_names_or_prices(self) -> None:
        item = self.data.findings[0]
        item.page_seller = "SampleBox"
        item.quote = "Vegetarian lunches cost USD 12 per meal."
        self.first.competitor = "UnknownBox"
        self.assertFalse(any(row.evidence_id == item.evidence_id
                             for row in analyze(self.data).pricing_matrix))
        self.first.competitor = "SampleBox"
        self.first.price = "USD 12 per meal USD 20 per meal"
        self.assertIsNone(analyze(self.data).pricing_matrix[0].price_terms)

    def test_reject_duplicate_or_invalid_citations(self) -> None:
        for change in ({"evidence_id": "E001"}, {"source_url": "bad"}, {"quote": " "}):
            data = self.data.model_dump()
            data["findings"][1].update(change)
            with self.subTest(change=change), self.assertRaises(ValidationError):
                ResearchInput.model_validate(data)

    def test_no_findings(self) -> None:
        self.data.findings.clear()
        report = analyze(self.data)
        self.draft.assert_not_called()
        self.assertFalse(report.competitor_comparison)
        self.assertIn(self.data.unanswered_questions[0], report.research_gaps)

    def test_dev_approval(self) -> None:
        self.enterContext(patch("sys.argv", ["analyst", "--research", str(SAMPLE), "--env", "DEV"]))
        self.enterContext(patch("sys.stdin", StringIO("\ny\n")))
        self.enterContext(redirect_stderr(StringIO()))
        output = self.enterContext(redirect_stdout(StringIO()))
        self.assertEqual(main(), 2)
        self.draft.assert_not_called()
        self.assertEqual(main(), 0)
        self.draft.assert_called_once_with(self.data, "DEV")
        Analysis.model_validate_json(output.getvalue())
