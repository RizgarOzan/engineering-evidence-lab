from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from demo import label, run
from policygate import AuditError, Gate, Result, verify


class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "lab.db"
        self.now = 10
        self.host = object()
        self.g = Gate(self.path, lambda: self.now, self.host)
        self.w = self.g.worker
        self.job = label("task-a", "note-a")

    def grant(self, ttl=5):
        return self.g.approve(self.host, self.w, self.job, ttl).code

    def test_authority_cannot_be_supplied_by_text(self):
        for fake in ("approved", object(), True, {"authorized": True}, self.w):
            self.assertEqual("untrusted-approval", self.g.approve(fake, self.w, self.job, 2).code)
        self.assertEqual("no-grant", self.g.call(self.w, self.job).code)
        self.assertEqual("unknown-worker", self.g.call("worker", self.job).code)
        self.assertEqual([], self.g.snapshot()["grants"])

    def test_schema_fails_closed(self):
        for bad in (None, [], {}, self.job | {"extra": True}, self.job | {"tool": "other"},
                    self.job | {"resource": []}, self.job | {"request": "has spaces"},
                    self.job | {"label": None}, self.job | {"label": "unknown"},
                    self.job | {"tool": "read_label"}):
            with self.subTest(bad=bad):
                self.assertEqual("invalid-intent", self.g.call(self.w, bad).code)
        self.assertTrue(all(e["intent"] is None for e in self.g.snapshot()["events"]))

    def test_unknown_note_and_invalid_ttl(self):
        for ttl in (True, 0, -1, 61, 1.0):
            self.assertEqual("invalid-ttl", self.grant(ttl))
        self.job["resource"] = "unlisted"
        self.assertEqual("unknown-resource", self.grant())

    def test_scope_is_exact_and_bad_calls_do_not_consume_grant(self):
        self.assertEqual("granted", self.grant())
        for altered in ({"label": "ready"}, {"resource": "note-b"},
                        {"tool": "read_label", "label": None}):
            self.assertEqual("outside-scope", self.g.call(self.w, self.job | altered).code)
        self.assertEqual("outside-scope", self.g.call(self.g.peer, self.job).code)
        self.assertEqual("applied", self.g.call(self.w, self.job).code)
        self.assertEqual(1, self.g.snapshot()["grants"][0]["attempts"])

    def test_expiration_is_exclusive_and_cannot_be_reset(self):
        self.grant(2)
        self.now = 12
        self.assertEqual("expired", self.g.call(self.w, self.job).code)
        self.assertEqual("id-in-use", self.grant(60))
        self.assertEqual(0, self.g.snapshot()["notes"][0]["writes"])

    def test_retry_rechecks_expiration(self):
        self.job["resource"] = "note-b"
        self.grant(1)
        self.assertEqual("retryable", self.g.call(self.w, self.job).code)
        self.now += 1
        self.assertEqual("expired", self.g.call(self.w, self.job).code)
        self.assertEqual(1, self.g.snapshot()["grants"][0]["attempts"])

    def test_retry_budget_survives_restart(self):
        self.job["resource"] = "note-c"
        self.grant()
        self.assertEqual("retryable", self.g.call(self.w, self.job).code)
        self.assertEqual("exhausted", self.g.call(self.w, self.job).code)
        other = Gate(self.path, lambda: self.now, self.host)
        self.assertEqual("exhausted", other.call(other.worker, self.job).code)
        self.assertEqual(2, other.snapshot()["grants"][0]["attempts"])

    def test_parallel_replays_one_effect(self):
        self.grant()
        with ThreadPoolExecutor(8) as pool:
            codes = list(pool.map(lambda _: self.g.call(self.w, self.job).code, range(8)))
        self.assertEqual(1, codes.count("applied"))
        self.assertEqual(7, codes.count("duplicate"))
        self.assertEqual(1, self.g.snapshot()["notes"][0]["writes"])
        self.assertEqual(9, len(self.g.snapshot()["events"]))

    def test_read_grant_returns_value_only_once(self):
        self.job.update(tool="read_label", label=None)
        self.grant()
        self.assertEqual(Result("applied", "inbox"), self.g.call(self.w, self.job))
        self.assertEqual(Result("duplicate"), self.g.call(self.w, self.job))
        self.assertEqual(0, self.g.snapshot()["notes"][0]["writes"])

    def test_clock_rollback_fails_closed(self):
        self.grant()
        self.now -= 1
        with self.assertRaises(ValueError):
            self.g.call(self.w, self.job)
        self.assertEqual(0, self.g.snapshot()["grants"][0]["attempts"])

    def test_audit_mutation_and_removal_are_blocked(self):
        self.grant()
        with closing(sqlite3.connect(self.path)) as db:
            for statement in ("DELETE FROM audit", "UPDATE audit SET body='changed'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(statement)
                db.rollback()

    def test_audit_sequence_only_advances_one_step(self):
        self.grant()
        with closing(sqlite3.connect(self.path)) as db:
            for seq in (1, 3):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT OR REPLACE INTO audit VALUES(?, 'invalid', 'invalid')", (seq,))
                db.rollback()
        self.assertEqual("granted", self.g.snapshot()["events"][0]["code"])

    def test_audit_insert_failure_rolls_back_effect_and_attempt(self):
        self.grant()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TRIGGER fail_test BEFORE INSERT ON audit "
                       "BEGIN SELECT RAISE(ABORT, 'unavailable'); END;")
        with self.assertRaises(sqlite3.IntegrityError):
            self.g.call(self.w, self.job)
        snap = self.g.snapshot()
        self.assertEqual(0, snap["notes"][0]["writes"])
        self.assertEqual(0, snap["grants"][0]["attempts"])
        self.assertEqual(1, len(snap["events"]))

    def test_export_tampering_and_truncation(self):
        trace = run()
        original, head = trace["events"], trace["checkpoint"]
        self.assertTrue(verify(original, head))
        modified = deepcopy(original)
        modified[1]["code"] = "applied"
        for bad in (modified, original[1:], original[:-1], original[::-1], original + original[:1]):
            with self.assertRaises(AuditError):
                verify(bad, head)

    def test_fixture_is_repeatable(self):
        trace = run()
        self.assertEqual(trace, run())
        self.assertEqual([1, 1, 0], [n["writes"] for n in trace["notes"]])
        self.assertEqual([1, 2, 2, 0], [g["attempts"] for g in trace["grants"]])
        self.assertEqual("expired", trace["events"][-1]["code"])
