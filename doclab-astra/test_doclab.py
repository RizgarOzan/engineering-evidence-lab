import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from pydantic import ValidationError

from benchmark import evaluate, summarize
from dashboard import build
from extract import extract, issues, parse_tsv
from fixtures import originals, receipt, variants
from review import apply

ROOT = Path(__file__).resolve().parent
SAMPLE = {"receipt":"123456", "date":"2024-02-29", "subtotal":"0.10", "tax":"0.20", "total":"0.30"}


class Validation(unittest.TestCase):
    def test_money_is_exact(self):
        self.assertEqual(issues(SAMPLE), [])
        self.assertEqual(issues(dict(SAMPLE,total="0.31")),["unbalanced"])

    def test_bad_date_and_bad_shape(self):
        for key, value in [("date","2025-02-29"),("tax",0.20),("tax","-0.30"),
                           ("subtotal","0.1"),("receipt","A12345"),("other","X")]:
            with self.subTest(key=key, value=value):
                self.assertTrue(issues({**SAMPLE,key:value}))

    def test_low_confidence_and_duplicate_key(self):
        tsv = ("level\tpage_num\tblock_num\tpar_num\tline_num\ttext\tconf\n"
               "5\t1\t1\t1\t1\tTOTAL\t99\n5\t1\t1\t1\t1\t5.00\t60\n"
               "5\t1\t1\t1\t2\tTOTAL\t99\n5\t1\t1\t1\t2\t6.00\t92\n")
        out = parse_tsv(tsv)
        self.assertEqual(out["fields"]["total"],"5.00")
        self.assertIn("total:ambiguous", out["review"])
        self.assertIn("total:uncertain", out["review"])

    def test_malformed_image_fails_cli(self):
        with tempfile.TemporaryDirectory() as t:
            scan = Path(t)/"broken.png"
            scan.write_bytes(b"not a scan")
            proc = subprocess.run([sys.executable,"-B",str(ROOT/"extract.py"),str(scan)],
                                  capture_output=True,text=True,timeout=10)
            self.assertEqual(proc.returncode,2)
            self.assertIn("cannot identify image file",proc.stderr)


class Experiment(unittest.TestCase):
    def test_disjoint_groups_and_ids(self):
        pool = list(originals())
        self.assertEqual(pool,list(originals()))
        self.assertEqual(len(pool),16)
        self.assertEqual(len({truth["receipt"] for _, _, truth in pool}),len(pool))
        self.assertTrue(all(not issues(t) for _, _, t in pool))

    def test_determinism_and_perturbations(self):
        image = receipt("dev", SAMPLE)
        generated = dict(variants(image, 9))
        self.assertEqual(generated["sideways"].size,image.size[::-1])
        self.assertNotEqual(generated["faded"].tobytes(),image.tobytes())
        self.assertEqual(generated["skew"].tobytes(),dict(variants(image,9))["skew"].tobytes())

    def test_tesseract_live_dev_clean_and_sideways(self):
        split, _, truth = next(originals())
        scans = dict(variants(receipt(split, truth),57))
        for key in ("clean","sideways"):
            result = extract(scans[key])
            self.assertEqual(result["fields"],truth)
            self.assertEqual(result["review"],[])

    def test_micro_f1_and_missed_error(self):
        prediction = dict(SAMPLE,total="0.00")
        del prediction["receipt"]
        row = {"truth": SAMPLE, "raw":{"fields":prediction,"ms":50,"review":[]}}
        stats = evaluate([row],"raw")
        self.assertEqual(stats["errors"],{"missing":1,"wrong":1})
        self.assertAlmostEqual(stats["micro_f1"],6/9,places=5)
        self.assertEqual(stats["wrong_auto_accepted"],1)
        with self.assertRaises(ValueError):
            evaluate([],"raw")

    def test_recorded_results_recompute(self):
        report = json.loads((ROOT/"evidence/report.json").read_text())
        self.assertEqual(summarize(report["records"]),report["scores"])
        records = report["records"]
        self.assertEqual(len(records),64)
        self.assertEqual(len({r["case"] for r in records}),64)
        self.assertEqual(len({(r["group"],r["split"]) for r in records}),16)
        self.assertEqual(len({r["group"] for r in records}),16)
        # The public checkout intentionally omits generated PNGs. Reconstruct
        # the fixture identities and truth instead of requiring ignored files.
        generated = {}
        for index, (split, group, truth) in enumerate(originals(report["seed"])):
            for condition, image in variants(receipt(split, truth), report["seed"] + index):
                generated[f"{group}-{condition}"] = (group, split, condition, truth)
                self.assertGreater(image.width * image.height, 0)
        self.assertEqual(set(generated), {r["case"] for r in records})
        for r in records:
            self.assertEqual(generated[r["case"]],
                             (r["group"], r["split"], r["condition"], r["truth"]))


    def test_public_dashboard_from_clean_checkout(self):
        with tempfile.TemporaryDirectory() as t:
            target = Path(t) / "public.html"
            build(ROOT / "evidence/report.json", sample=True, output=target)
            page = target.read_text()
            payload = json.loads(page.split("const data=", 1)[1].split(";\nconst get", 1)[0])
            stored = json.loads((ROOT / "evidence/report.json").read_text())
            self.assertEqual(payload["scores"], stored["scores"]["heldout"])
            self.assertEqual({r["case"] for r in payload["rows"]},
                             {f"heldout-00-{cond}" for cond in ("clean", "skew", "sideways", "faded")})
            self.assertTrue(all(r["image"] for r in payload["rows"]))
            self.assertIn("four variants of one original", page)

    def test_public_dashboard_rejects_wrong_truth(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            data = json.loads((ROOT / "evidence/report.json").read_text())
            next(r for r in data["records"] if r["case"] == "heldout-00-clean")["truth"]["total"] = "0.00"
            source = root / "report.json"
            source.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "truth does not match"):
                build(source, sample=True)
            self.assertFalse(source.with_suffix(".html").exists())


class Review(unittest.TestCase):
    def setUp(self):
        self.before = dict(SAMPLE,total="1.30")
        self.report = {"records":[{"case":"demo", "prepared":{"fields":self.before,
                                                              "review":["unbalanced"]}}]}
        self.patch = dict(case="demo",before=self.before,after=SAMPLE,note="Confirmed by original.")

    def test_patch_separate_from_prediction(self):
        out = apply(self.report,self.patch)
        self.assertEqual(out["changed"],["total"])
        self.assertEqual(self.report["records"][0]["prepared"]["fields"]["total"],"1.30")

    def test_invalid_or_stale_change_refused(self):
        for change in [dict(before=SAMPLE),dict(case="unknown"),dict(note="    "),
                       dict(after=self.before),dict(after=dict(SAMPLE,extra="x"))]:
            with self.assertRaises((ValueError,ValidationError)):
                apply(self.report,{**self.patch,**change})


if __name__ == "__main__":
    unittest.main()
