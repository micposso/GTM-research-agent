import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from foundry_crew.google_docs import publish, validate_document
from foundry_crew.report import export, render

ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        for name in ("analysis.json", "strategy.json"):
            copyfile(ROOT / name, self.directory / name)
        self.doc = render(self.directory)

    def test_report(self) -> None:
        html = (self.directory / "report.html").read_text(encoding="utf-8")
        self.assertIn("SampleBox", html)
        self.assertIn("SWOT", html)
        self.assertIn("Launch plan", html)
        self.assertIn("USD 300", html)
        self.assertIn('href="https://samplebox.invalid/menu"', html)
        self.assertTrue((self.directory / "report.md").exists())

    def test_mismatched_citation(self) -> None:
        path = self.directory / "strategy.json"
        data = json.loads(path.read_bytes())
        data["citations"][0]["quote"] = "Invented."
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            render(self.directory)

    @patch("foundry_crew.google_docs.request")
    def test_native_upload_validation_and_pdf(self, request) -> None:
        runs = [{"textRun": {"content": "Competitor offers and pricing Proposed strategy "
                                         "Launch plan Sources and evidence",
                             "textStyle": {"link": {"url": url}}}} for url in self.doc.links]
        body = [{"table": {}}] * 5 + [{"paragraph": {"elements": runs}}]
        doc = json.dumps({"body": {"content": body}}).encode()
        request.side_effect = [b'{"id":"example"}', doc, b"%PDF-test", doc]
        link = publish(self.directory, self.doc.links, "dummy", True)
        self.assertIn("application/vnd.google-apps.document",
                      request.call_args_list[0].args[3].decode())
        self.assertEqual(link, "https://docs.google.com/document/d/example/edit")
        self.assertTrue((self.directory / "report.pdf").exists())
        self.assertEqual(publish(self.directory, self.doc.links, "dummy", False), link)
        self.assertEqual(request.call_count, 4)
        with self.assertRaises(ValueError):
            validate_document(json.loads(doc), {"https://missing.invalid"})

    @patch("foundry_crew.google_docs.request")
    def test_no_upload_when_declined(self, request) -> None:
        with (patch("foundry_crew.settings.google_access_token", return_value="dummy"),
              patch("foundry_crew.report.approve", return_value=False)):
            self.assertEqual(export(self.directory, self.doc, False), 2)
        request.assert_not_called()
