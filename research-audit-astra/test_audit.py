from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from audit import Invalid, canonical, compare, fingerprint, manifest, parse, record, verify
from toy import measure

ROOT = Path(__file__).resolve().parent


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.run = measure()
        self.policy = parse((ROOT/"policy.json").read_bytes())
        self.key = record(self.store,self.run)

    def against(self, candidate):
        return compare(self.store,self.key,record(self.store,candidate),self.policy)

    def test_two_measurements_and_key_order(self):
        self.assertEqual(measure(),self.run)
        reordered = dict(reversed(list(self.run.items())))
        self.assertEqual(record(self.store,reordered),self.key)
        self.assertEqual(verify(self.store,self.key)["run"],self.run)
        self.assertEqual(self.against(measure())["status"],"pass")
        self.assertEqual(len(list(self.store.iterdir())),1)

    def test_simultaneous_duplicate_writers(self):
        with ThreadPoolExecutor(max_workers=4) as workers:
            writes = list(workers.map(lambda _:record(self.store,measure(88)),range(16)))
        self.assertEqual(len(set(writes)),1)
        self.assertEqual(verify(self.store,writes[0])["run"]["seed"],88)
        self.assertEqual(len(list(self.store.iterdir())),2)

    def test_mutated_object_detected_and_never_overwritten(self):
        path = self.store/(self.key+".json")
        path.write_bytes(b"untrusted")
        with self.assertRaisesRegex(Invalid,"digest mismatch"):
            verify(self.store,self.key)
        with self.assertRaisesRegex(Invalid,"existing object"):
            record(self.store,self.run)
        self.assertEqual(path.read_bytes(),b"untrusted")

    def test_wrong_metadata_even_with_new_address(self):
        bad = manifest(self.run)
        bad["data_sha256"] = "0"*64
        digest = fingerprint(bad)
        (self.store/(digest+".json")).write_bytes(canonical(bad))
        with self.assertRaisesRegex(Invalid,"metadata"):
            verify(self.store,digest)

    def test_invalid_path_and_missing(self):
        for bad in ("../report", "a"*63, "a"*64):
            with self.assertRaises(Invalid):
                verify(self.store,bad)

    def test_input_and_policy_version_and_numeric_types(self):
        for value in (2,True,"1",None):
            with self.assertRaisesRegex(Invalid,"schema"):
                manifest(dict(self.run,schema=value))
            with self.assertRaisesRegex(Invalid,"schema"):
                compare(self.store,self.key,self.key,dict(self.policy,schema=value))
        with self.assertRaisesRegex(Invalid,"invalid seed"):
            manifest(dict(self.run,seed=True))

    def test_exact_feature_leakage_and_duplicate(self):
        for index, message in [(-1,"split leakage"),(1,"duplicate input")]:
            changed = measure()
            changed["data"][index]["features"] = self.run["data"][0]["features"]
            changed["data"][index]["target"] = 9999
            with self.assertRaisesRegex(Invalid,message):
                manifest(changed)
        changed = measure()
        changed["data"][-1]["id"] = self.run["data"][0]["id"]
        with self.assertRaisesRegex(Invalid,"duplicate sample ID"):
            manifest(changed)
        with self.assertRaisesRegex(Invalid,"both train and test"):
            manifest(dict(self.run,data=self.run["data"][:8]))

    def test_duplicate_json_keys_and_non_decimal_inputs(self):
        for bad in (b'{"k":1,"k":2}', b'{"x":1.2}', b'{"x":NaN}'):
            with self.assertRaises(ValueError):
                parse(bad)
        for bad in ("NaN","1e5","+1","0.0000000000001", 1.2):
            self.run["metrics"][0]["value"] = bad
            with self.assertRaisesRegex(Invalid,"decimal"):
                manifest(self.run)

    def test_duplicate_metrics_or_rules_blocked(self):
        for obj in (self.run, self.policy):
            obj["metrics"].append(dict(obj["metrics"][0]))
            with self.assertRaisesRegex(Invalid,"duplicate metric"):
                if obj is self.run:
                    manifest(obj)
                else:
                    compare(self.store,self.key,self.key,obj)
            obj["metrics"].pop()

    def test_mismatched_provenance_blocks_even_equal_scores(self):
        altered = measure()
        altered["data"].reverse()
        altered["config"]["sensor"] = "edited"
        altered["source_sha256"] = "f"*64
        altered["seed"] = 10
        report = self.against(altered)
        self.assertEqual(report["status"],"incompatible")
        self.assertEqual(set(report["mismatches"]),{"config_sha256","source_sha256","data_sha256","seed"})
        self.assertEqual(report["checks"],[])

    def test_metric_compatibility_is_bidirectional(self):
        candidate = measure()
        candidate["metrics"][0]["unit"] = "USD"
        candidate["metrics"][1]["name"] = "max_other"
        result = self.against(candidate)
        self.assertEqual(result["status"],"incompatible")
        self.assertEqual(set(result["mismatches"]),{"candidate.unit.mae","candidate.missing.max_error",
                                                   "candidate.unexpected.max_other"})
        candidate["metrics"].pop()
        key = record(self.store,candidate)
        reverse = compare(self.store,key,self.key,self.policy)
        self.assertIn("baseline.missing.max_error",reverse["mismatches"])

    def test_boundary_negative_and_zero_baselines(self):
        for x, y, verdict in (("1.50","1.520","pass"),("1.50","1.520000000001","drift"),
                              ("-1.50","-1.48","pass"),("0","0.005","pass"),("0","0.006","drift")):
            a, b = measure(), measure()
            a["metrics"][0]["value"] = x
            b["metrics"][0]["value"] = y
            result = compare(self.store,record(self.store,a),record(self.store,b),self.policy)
            self.assertEqual(result["status"],verdict,(x,y))
        self.policy["metrics"][0]["rtol"] = "-0.01"
        with self.assertRaisesRegex(Invalid,"negative tolerance"):
            self.against(measure())

    def test_strict_policy_and_fingerprint(self):
        candidate = measure()
        candidate["metrics"][1]["value"] = "2.0001"
        strict = self.against(candidate)
        self.assertEqual(strict["status"],"drift")
        self.policy["metrics"][1]["atol"] = "0.001"
        loose = self.against(candidate)
        self.assertEqual(loose["status"],"pass")
        self.assertNotEqual(strict["policy_sha256"],loose["policy_sha256"])

    def test_cli_checks_supplied_source(self):
        for name, code in [("toy.py",0),("policy.json",3)]:
            proc = subprocess.run([sys.executable,"-B",str(ROOT/"audit.py"),"--store",str(self.store),
                                   "verify",self.key,"--source",str(ROOT/name)],
                                  capture_output=True, text=True, timeout=5)
            self.assertEqual(proc.returncode,code)
            body = json.loads(proc.stdout)
            if code == 0:
                self.assertTrue(body["source_checked"])
            else:
                self.assertEqual(body["reason"],"source file digest mismatch")

    def test_cli_demo_reproduces_evidence(self):
        new = self.store/"new"
        subprocess.run([sys.executable,"-B",str(ROOT/"demo.py"),"--out",str(new)],
                       capture_output=True,timeout=30,check=True)
        for name in ("cases.json","cli.jsonl","baseline.json","report.html"):
            self.assertEqual((ROOT/"evidence"/name).read_bytes(),(new/name).read_bytes(),name)
        logs = [json.loads(s) for s in (new/"cli.jsonl").read_text().splitlines()]
        self.assertEqual({r["exit"] for r in logs},{0,1,2,3})


if __name__ == "__main__":
    unittest.main()
