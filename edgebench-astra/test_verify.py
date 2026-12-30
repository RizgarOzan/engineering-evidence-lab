"""Negative cases for the independent evidence verifier."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from verify import verify


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.report = Path(self.temp.name) / "calibration"
        shutil.copytree(Path(__file__).with_name("calibration"), self.report)

    def test_saved_evidence(self):
        self.assertEqual(verify(self.report), 10)

    def test_modified_meter_rejected(self):
        path = self.report / "index.html"
        text = path.read_text()
        value = json.loads((self.report / "report.json").read_text())["samples"][0]["elapsed_ms"]
        path.write_text(text.replace(f'value="{value}"', 'value="0"', 1))
        with self.assertRaisesRegex(ValueError, "chart"):
            verify(self.report)

    def test_modified_summary_rejected(self):
        path = self.report / "index.html"
        text = path.read_text()
        value = json.loads((self.report / "report.json").read_text())["summary"]["elapsed_ms"]["p50"]
        path.write_text(text.replace(f"<td>{value:.3f}</td>", "<td>0.000</td>", 1))
        with self.assertRaisesRegex(ValueError, "visual summary"):
            verify(self.report)

    def test_modified_workload_rejected(self):
        path = self.report / "report.json"
        data = json.loads(path.read_text())
        data["workload"]["level"] = 9
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "workload"):
            verify(self.report)
