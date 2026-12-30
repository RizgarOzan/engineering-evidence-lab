import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import signallens as sl
from view import render

CASES = {case.slug: case for case in sl.fixtures()}


class TestSignalLens(unittest.TestCase):
    def test_oracle_is_stable_and_unique(self):
        self.assertEqual(len(CASES), 24)
        self.assertEqual(sl.compare("stable")["regressions"], 0)
        self.assertEqual(sl.compare("regressed"), sl.compare("regressed"))

    def test_baseline_ids_distinct_from_candidate(self):
        for pair in sl.compare("stable")["pairs"]:
            self.assertNotEqual(pair["baseline"]["run_id"], pair["candidate"]["run_id"])
            self.assertEqual(pair["baseline"]["correlation_id"], pair["candidate"]["correlation_id"])

    def test_regression_detection(self):
        flagged = {pair["case"] for pair in sl.compare()["pairs"] if pair["violations"]}
        self.assertEqual(flagged, {"throttle", "two-throttles", "mixed-recovery"})

    def test_one_case_replay_keeps_original_correlation(self):
        isolated = sl.compare(slug="two-throttles")["pairs"][0]
        self.assertIn(isolated, sl.compare()["pairs"])
        self.assertEqual(isolated["baseline"]["correlation_id"], isolated["candidate"]["correlation_id"])

    def test_bounded_latency_and_span_links(self):
        for profile in ("stable", "regressed"):
            seen = set()
            for pair in sl.compare(profile)["pairs"]:
                trace = pair["candidate"]
                self.assertLessEqual(trace["elapsed_ms"], sl.RUN_BUDGET)
                self.assertEqual(trace["retries"], len(trace["spans"]) - 1)
                previous = 0
                for n, span in enumerate(trace["spans"], start=1):
                    self.assertEqual(span["parent_id"], trace["root_span_id"])
                    self.assertEqual(span["attempt"], n)
                    self.assertNotIn(span["span_id"], seen)
                    seen.add(span["span_id"])
                    self.assertEqual(span["start_ms"], previous)
                    previous = span["end_ms"] + span["backoff_ms"]
                self.assertEqual(previous, trace["elapsed_ms"])

    def test_exact_retry_delays(self):
        trace = sl.replay(CASES["two-throttles"], "stable", 1)
        self.assertEqual([s["backoff_ms"] for s in trace["spans"]], [20, 40, 0])
        self.assertEqual(trace["elapsed_ms"], 74)

    def test_permission_denial_terminal(self):
        trace = sl.replay(CASES["refused"], "stable", 1)
        self.assertEqual((trace["status"], trace["retries"]), ("denied", 0))

    def test_deadline_and_budget(self):
        for name, expected in (("deadline-equal", 100), ("deadline-exceeded", 140),
                               ("time-budget", 220), ("partial-budget", 250)):
            self.assertEqual(sl.replay(CASES[name], "stable", 1)["elapsed_ms"], expected)
        self.assertEqual(sl.replay(CASES["retry-cap"], "stable", 1)["retries"], 2)

    def test_json_error_classification(self):
        for raw in ('{"state":', '{"state": NaN}', '{"state":"ready","state":"ready"}', "[" * 1300):
            self.assertEqual(sl.classify(raw), "bad_json")
        for raw in ('{}', '{"state":42}', '{"state":"private"}', '[]', ' ' * 4097, '{"state":{}}'):
            self.assertEqual(sl.classify(raw), "bad_schema")

    def test_payload_omitted_from_all_outputs(self):
        secret = "PRIVATE-SYNTHETIC-MARKER"
        raw = json.dumps({"state": "ready", "notes": {"email": secret}})
        with patch.dict(sl.PAYLOADS, extra=raw):
            report = sl.compare()
            self.assertNotIn(secret, json.dumps(report))
            self.assertNotIn(secret, render(report))
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                sl.main(["--case", "extra"])
            self.assertNotIn(secret, stdout.getvalue())

    def test_baseline_must_satisfy_oracle(self):
        with patch.dict(sl.PAYLOADS, ok='{"state":"missing"}'):
            with self.assertRaisesRegex(RuntimeError, "baseline failed"):
                sl.compare("stable")

    def test_bad_input_fails_closed(self):
        for tool, steps in [("not-a-tool", (("ok", 0),)), ("ticket.read", (("ok", -1),)),
                            ("inventory.read", (("ok", True),)), ("ticket.read", (("unknown", 1),))]:
            with self.assertRaises(ValueError):
                sl.replay(sl.Case("bad", tool, steps, (), ""), "stable", 1)

    def test_report_escapes_case_label(self):
        report = sl.compare(slug="clean")
        report["pairs"][0]["case"] = "<script>alert(0)</script>"
        self.assertNotIn("<script>", render(report))

    def test_cli_exit_and_artifacts(self):
        with tempfile.TemporaryDirectory() as path:
            trace, view = Path(path)/"trace.json", Path(path)/"view.html"
            for profile, code in (("stable", 0), ("regressed", 1)):
                result = subprocess.run([sys.executable, "-B", str(Path(sl.__file__)),
                                         "--profile", profile, "--json", trace, "--html", view],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(json.loads(trace.read_text())["profile"], profile)
                self.assertEqual(view.read_text().count("<details "), 24)


if __name__ == "__main__":
    unittest.main()
