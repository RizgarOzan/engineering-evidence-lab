from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from dataforge import connect
from demo import generate, run
from render import render


class Experiment(unittest.TestCase):
    def test_fixture_and_html(self):
        events = list(generate(80,37))
        self.assertEqual(events,list(generate(80,37)))
        with tempfile.TemporaryDirectory() as temp, closing(connect(":memory:")) as db:
            path = Path(temp)/"small.jsonl"
            path.write_text("".join(events),encoding="utf-8")
            result = run(db,path,80,37)
            self.assertEqual(result["reconciliation"]["canonical_records"],64)
            self.assertEqual(result["reconciliation"]["reasons"],
                             {"invalid_payload":2,"schema_drift":2,"version_conflict":4})
            result["environment"]["os"] = "<script>"
            html = render(result)
            self.assertIn("64</strong>",html)
            self.assertIn("&lt;script&gt;",html)
            self.assertNotIn("<script>",html)

    def test_partial_group_refused(self):
        with self.assertRaises(ValueError):
            list(generate(41,37))
