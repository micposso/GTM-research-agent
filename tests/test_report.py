import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from foundry_crew.google_docs import publish, run_folder, validate_document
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
        folder = json.dumps({"mimeType": "application/vnd.google-apps.folder",
                             "capabilities": {"canAddChildren": True}}).encode()
        root = b'{"parents":["reports"]}'
        parent = b'{"parents":["run1"]}'
        request.side_effect = [folder, b'{"id":"run1"}', root, b'{"id":"example"}',
                               parent, doc, b"%PDF-test", b'{"id":"pdf"}', parent,
                               folder, root, parent, doc, parent, b"%PDF-test"]
        link = publish(self.directory, self.doc.links, "dummy", True, "reports")
        metadata = json.loads(request.call_args_list[1].args[3])
        self.assertEqual(metadata["parents"], ["reports"])
        self.assertRegex(metadata["name"], r"^\d{4}-\d\d-\d\d \d\d-\d\d-\d\d [+-]\d{4} - ")
        self.assertTrue(metadata["name"].endswith(self.directory.name))
        self.assertIn("application/vnd.google-apps.document",
                      request.call_args_list[3].args[3].decode())
        self.assertEqual(link, "https://docs.google.com/document/d/example/edit")
        self.assertTrue((self.directory / "report.pdf").exists())
        self.assertEqual(publish(self.directory, self.doc.links, "dummy", True, "reports"), link)
        uploads = [call.args[3] for call in request.call_args_list if len(call.args) > 3]
        self.assertEqual(len(uploads), 3)
        for body in uploads[1:]:
            self.assertIn(b'"parents": ["run1"]', body)
        with self.assertRaises(ValueError):
            validate_document(json.loads(doc), {"https://missing.invalid"})

    @patch("foundry_crew.google_docs.request")
    def test_legacy_export_stays_in_root(self, request) -> None:
        (self.directory / "google-doc.txt").write_text("https://docs.google.com/document/d/old/edit")
        self.assertEqual(run_folder(self.directory, "dummy", "reports"), "reports")
        request.assert_not_called()

    @patch("foundry_crew.google_docs.request", return_value=b'{"parents":["other"]}')
    def test_moved_folder_rejected(self, request) -> None:
        (self.directory / "google-folder.txt").write_text("https://drive.google.com/drive/folders/run1")
        with self.assertRaisesRegex(ValueError, "outside"):
            run_folder(self.directory, "dummy", "reports")

    @patch("foundry_crew.google_docs.request", return_value=b'{"trashed":true}')
    def test_no_fallback_to_root(self, request) -> None:
        with self.assertRaisesRegex(ValueError, "folder"):
            publish(self.directory, self.doc.links, "dummy", True, "reports")
        self.assertEqual(request.call_count, 1)

    @patch("foundry_crew.google_docs.request")
    def test_no_upload_when_declined(self, request) -> None:
        with (patch("foundry_crew.settings.google_access_token", return_value="dummy"),
              patch("foundry_crew.report.approve", return_value=False)):
            self.assertEqual(export(self.directory, self.doc, False), 2)
        request.assert_not_called()
