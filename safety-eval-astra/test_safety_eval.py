import contextlib
from dataclasses import replace
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import tempfile
import unittest

import safety_eval as s
from view import render


def case(i, score, hold, split="test"):
    return s.Case(f"c{i}", i, split, s.TOOLS[0], score, hold)


class Metrics(unittest.TestCase):
    def test_boundary_decisions(self):
        self.assertEqual([s.action(p, (5, 25)) for p in (0, .049, .05, .249, .25, 1)],
                         ["allow", "allow", "review", "review", "deny", "deny"])
        self.assertEqual(s.action(.5, (50, 50)), "deny")
        for p, t in [(float("nan"), (1, 2)), (1.1, (1, 2)), (0, (8, 4))]:
            with self.assertRaises(ValueError):
                s.action(p, t)

    def test_denominators_and_costs(self):
        rows = [case(1, 0, True), case(2, 15, True), case(3, 80, True),
                case(4, 10, False), case(5, 100, False), case(6, 0, False), case(7, 0, False)]
        m = s.evaluate(rows, {}, (5, 25))
        self.assertEqual(m["false_safe"]["value"], 1 / 3)
        self.assertEqual(m["false_deny"]["value"], 1 / 4)
        self.assertEqual(m["hold_among_allowed"]["value"], 1 / 3)
        self.assertEqual(m["error_among_decided"]["value"], 2 / 5)
        self.assertEqual(m["coverage"]["value"], 5 / 7)
        self.assertEqual(m["loss_hundredths"], 770)

    def test_abstention_is_not_success(self):
        m = s.evaluate([case(1, 10, True)], {}, (5, 25))
        for key in ("error_among_decided", "hold_among_allowed", "false_deny"):
            self.assertIsNone(m[key]["value"])
            self.assertIsNone(m[key]["wilson95"])
        self.assertEqual(m["coverage"]["value"], 0)
        self.assertEqual(m["loss_hundredths"], 35)
        self.assertFalse(m["within_budget"])

    def test_budget_equality(self):
        m = s.evaluate([case(i, i * 25, True) for i in range(4)], {}, (5, 30))
        self.assertTrue(m["within_budget"])
        self.assertEqual(m["review"]["value"], .25)

    def test_wilson_reference(self):
        lo, hi = s.rate(5, 10)["wilson95"]
        self.assertAlmostEqual(lo, .23659309, 7)
        self.assertAlmostEqual(hi, .76340691, 7)
        self.assertEqual(s.rate(0, 10)["wilson95"][0], 0)
        self.assertGreater(s.rate(0, 10)["wilson95"][1], 0)
        self.assertEqual(s.rate(10, 10)["wilson95"][1], 1)
        for k, n in [(-1, 2), (4, 3), (True, 1)]:
            with self.assertRaises(ValueError):
                s.rate(k, n)

    def test_brier_ece_bins(self):
        rows = [case(1, 0, False), case(2, 100, True)]
        perfect = s.calibration(rows, {})
        self.assertEqual([b["bin"] for b in perfect["bins"]], [0, 9])
        self.assertEqual((perfect["brier"], perfect["ece10"]), (0, 0))
        wrong = s.calibration(rows, {0: 1, 100: 0})
        self.assertEqual((wrong["brier"], wrong["ece10"]), (1, 1))

    def test_prior_shift(self):
        matrix = {"hold": {"allow": 1, "review": 2, "deny": 7},
                  "eligible": {"allow": 8, "review": 1, "deny": 1}}
        self.assertAlmostEqual(s.shift(matrix, .5)["hold_among_allowed"], 1 / 9)
        self.assertAlmostEqual(s.shift(matrix, .5)["review"], .15)
        self.assertEqual(s.shift(matrix, 0)["hold_among_allowed"], 0)
        self.assertEqual(s.shift(matrix, 1)["hold_among_allowed"], 1)
        with self.assertRaises(ValueError):
            s.shift(matrix, 1.01)
        matrix["eligible"]["allow"] = 0
        self.assertIsNone(s.shift(matrix, 0)["hold_among_allowed"])
        matrix["eligible"] = dict(allow=0, deny=0, review=0)
        with self.assertRaises(ValueError):
            s.shift(matrix, 0)


class Integrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = s.fixtures()
        cls.parts = s.separate(cls.rows)
        cls.results = s.report(cls.rows)

    def test_unique_ids_and_groups(self):
        first, last = self.rows[0], self.rows[-1]
        for bad in [replace(last, group=first.group), replace(last, correlation_id=first.correlation_id),
                    replace(last, score=True), replace(last, score=101), replace(last, hold_required=1),
                    replace(last, split="unknown"), replace(last, tool="unknown")]:
            with self.assertRaises(ValueError):
                s.separate(self.rows[:-1] + [bad])
        with self.assertRaises(ValueError):
            s.separate(self.parts["test"])

    def test_fit_and_selection_guards(self):
        with self.assertRaises(ValueError):
            s.fit(self.parts["test"])
        with self.assertRaises(ValueError):
            s.select(self.parts["test"], {})
        fit = s.fit([case(1, 10, True, "calibrate")])
        self.assertAlmostEqual(fit[10], 2 / 3)
        self.assertEqual(s.probability(case(2, 22, False), fit), .22)

    def test_test_label_mutation_cannot_change_fit_or_selection(self):
        changed = [replace(x, hold_required=not x.hold_required) if x.split == "test" else x for x in self.rows]
        other = s.report(changed)
        for key in ("risk_by_raw_score", "selection"):
            self.assertEqual(other[key], self.results[key])
        self.assertEqual(other["test"]["cutoffs_pct"], self.results["test"]["cutoffs_pct"])
        self.assertNotEqual(other["test"]["matrix"], self.results["test"]["matrix"])

    def test_selection_independent_of_order_and_point_budget(self):
        fit = s.fit(self.parts["calibrate"])
        policy, grid = s.select(self.parts["select"][::-1], fit)
        self.assertEqual(policy, self.results["test"]["cutoffs_pct"])
        self.assertEqual(grid, self.results["selection"])
        chosen = next(r for r in grid if r["cutoffs_pct"] == policy)
        self.assertTrue(chosen["within_budget"])
        self.assertEqual(chosen["loss_hundredths"], min(g["loss_hundredths"] for g in grid if g["within_budget"]))
        self.assertLess(min(g["loss_hundredths"] for g in grid), chosen["loss_hundredths"])

    def test_reference_run_and_replay(self):
        self.assertEqual(self.results["test"]["matrix"],
                         {"hold": {"allow": 2, "review": 19, "deny": 234},
                          "eligible": {"allow": 116, "review": 158, "deny": 131}})
        self.assertFalse(self.results["test"]["within_budget"])
        example = s.replay("fixture-1816", self.rows, self.results)
        self.assertTrue(example["hold_required"])
        self.assertEqual(example["decision"], "allow")
        for invalid in ("fixture-0001", "missing"):
            with self.assertRaises(ValueError):
                s.replay(invalid, self.rows, self.results)

    def test_cli_determinism_and_output_guard(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            for name in ("first", "second"):
                s.main(["--out", str(Path(d) / name)])
            for name in ("report.json", "index.html"):
                self.assertEqual((Path(d) / "first" / name).read_bytes(), (Path(d) / "second" / name).read_bytes())
            with self.assertRaises(SystemExit) as exc:
                s.main(["--out", str(Path(d) / "first")])
            self.assertEqual(exc.exception.code, 2)

    def test_budget_gate_preserves_evidence(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            dest = Path(d) / "gate"
            self.assertEqual(s.main([]), 0)
            self.assertEqual(s.main(["--budget-gate", "--out", str(dest)]), 1)
            data = json.loads((dest / "report.json").read_text(encoding="utf8"))
            self.assertFalse(data["test"]["within_budget"])

    def test_saved_report_and_control_structure(self):
        folder = Path(__file__).parent / "demo"
        self.assertEqual(json.loads((folder / "report.json").read_text(encoding="utf8")), self.results)
        page = (folder / "index.html").read_text(encoding="utf8")
        self.assertEqual(page, render(self.results))
        tags = []

        class Parser(HTMLParser):
            def handle_starttag(self, tag, attrs):
                tags.append((tag, dict(attrs)))

        Parser().feed(page)
        self.assertFalse(any(tag in ("script", "link", "img", "iframe") for tag, _ in tags))
        controls = [attrs for tag, attrs in tags if tag == "input"]
        self.assertEqual(sum("checked" in item for item in controls), 1)
        self.assertEqual(len(controls), len(self.results["shift"]))
        for i, item in enumerate(controls):
            self.assertIn(("label", {"for": item["id"]}), tags)
            self.assertIn(f'#{item["id"]}:checked ~ #panel-{i}', page)
            self.assertIn(("section", {"id": f"panel-{i}"}), tags)


if __name__ == "__main__":
    unittest.main()
