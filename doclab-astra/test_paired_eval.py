"""Tests for grouping, missing predictions and joint bootstrap behavior."""
import hashlib
import json
from pathlib import Path
import unittest

from paired_eval import CONDITIONS, analyze, bootstrap, pair

ROOT = Path(__file__).resolve().parent
SOURCE = (ROOT / "evidence/report.json").read_bytes()


def fake_pairs():
    records = []
    for i in (0, 1):
        group = f"test-{i}"
        truth = dict(receipt=str(i), date="2025-01-01", subtotal="1.00", tax="0.10", total="1.10")
        for cond in CONDITIONS:
            records.append(dict(case=f"{group}-{cond}", group=group, split="heldout",
                                condition=cond, truth=truth.copy(),
                                raw={"fields":truth.copy()}, prepared={"fields":truth.copy()}))
    return records


class Pairing(unittest.TestCase):
    def test_missing_ocr_field_is_a_miss(self):
        rows = fake_pairs()
        del rows[0]["raw"]["fields"]["tax"]
        self.assertEqual(pair(rows)["test-0"]["clean"], (4, 5))

    def test_missing_method_is_not_a_miss(self):
        rows = fake_pairs()
        del rows[0]["prepared"]
        with self.assertRaisesRegex(ValueError, "prepared prediction"):
            pair(rows)

    def test_missing_and_duplicate_variant(self):
        rows = fake_pairs()
        with self.assertRaisesRegex(ValueError, "Incomplete condition"):
            pair(rows[:-1])
        with self.assertRaisesRegex(ValueError, "Duplicate original"):
            pair(rows + [rows[1]])

    def test_mismatched_truth_and_case(self):
        rows = fake_pairs()
        rows[1]["truth"]["date"] = "2024-01-05"
        with self.assertRaisesRegex(ValueError, "ground truth"):
            pair(rows)
        rows = fake_pairs()
        rows[0]["case"] = rows[1]["case"]
        with self.assertRaisesRegex(ValueError, "case ID"):
            pair(rows)

    def test_split_or_receipt_leakage(self):
        rows = fake_pairs()
        rows[0]["split"] = "dev"
        with self.assertRaisesRegex(ValueError, "crosses splits"):
            pair(rows)
        rows = fake_pairs()
        rows[4]["truth"]["receipt"] = rows[0]["truth"]["receipt"]
        with self.assertRaisesRegex(ValueError, "different originals"):
            pair(rows)

    def test_saved_counts_must_agree(self):
        report = json.loads(SOURCE)
        report["scores"]["heldout"]["clean"]["prepared"]["exact_fields"] -= 1
        with self.assertRaisesRegex(ValueError, "Recorded score disagrees"):
            analyze(report, repeats=100)


class Bootstrap(unittest.TestCase):
    def test_identical_methods_have_zero_difference(self):
        results = bootstrap(pair(fake_pairs()), repeats=100)
        for row in results["comparisons"].values():
            self.assertEqual(row["effect_pp"], 0)
            self.assertEqual(row["percentile_95_pp"], [0, 0])

    def test_opposing_conditions_cancel_only_when_sampled_together(self):
        rows = fake_pairs()
        # Within each original clean and skew changes cancel. Independent
        # resampling of conditions would spuriously widen the overall interval.
        rows[0]["prepared"]["fields"] = {}
        rows[1]["raw"]["fields"] = {}
        rows[4]["raw"]["fields"] = {}
        rows[5]["prepared"]["fields"] = {}
        scores = bootstrap(pair(rows), repeats=1000)["comparisons"]
        self.assertEqual(scores["all"]["percentile_95_pp"], [0, 0])
        self.assertEqual(scores["clean"]["percentile_95_pp"], [-100, 100])
        self.assertEqual(scores["skew"]["percentile_95_pp"], [-100, 100])

    def test_negative_effect_and_denominator(self):
        rows = fake_pairs()
        for row in rows:
            del row["prepared"]["fields"]["receipt"]
        scores = bootstrap(pair(rows), repeats=100)["comparisons"]
        self.assertEqual(scores["all"]["fields"], 40)
        self.assertEqual(scores["without_sideways"]["fields"], 30)
        self.assertEqual(scores["all"]["percentile_95_pp"], [-20, -20])

    def test_seed_and_row_order_invariance(self):
        report = json.loads(SOURCE)
        forward = analyze(report, repeats=300, seed=33)
        report["records"].reverse()
        self.assertEqual(analyze(report, repeats=300, seed=33), forward)
        self.assertEqual(len(forward["originals"]), 12)
        scores = forward["comparisons"]
        self.assertEqual(scores["all"]["effect_pp"], 33.333333)
        self.assertEqual(scores["without_sideways"]["effect_pp"], 11.111111)

    def test_reproduce_checked_in_results(self):
        saved = json.loads((ROOT/"paired_evidence/comparison.json").read_bytes())
        actual = analyze(json.loads(SOURCE), saved["repeats"], saved["seed"])
        actual["source_sha256"] = hashlib.sha256(SOURCE).hexdigest()
        self.assertEqual(json.loads(json.dumps(actual)), saved)


if __name__ == "__main__":
    unittest.main()
