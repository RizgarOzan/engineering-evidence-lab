from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from demo import run
from queuefoundry import Failure, Provider, Queue, StaleLease

A = Failure("a", "email", "v1")
B = Failure("b", "push", "v2")


def race(action, participants=8):
    gate = Barrier(participants, timeout=10)
    def worker(_):
        gate.wait()
        return action()
    with ThreadPoolExecutor(participants) as pool:
        return list(pool.map(worker, range(participants)))


class RedriveTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.q = Queue(self.folder / "jobs.db")

    def test_child_crash_after_provider_commit(self):
        result = run(self.folder)
        self.assertEqual(42, result["worker_exit"])
        self.assertFalse(result["duplicate_approved"])
        self.assertTrue(result["stale_fenced"])
        self.assertFalse(result["replay_created_new_effect"])
        self.assertEqual(1, result["simulated_receipts"])
        self.assertEqual("succeeded", result["job"]["state"])
        self.assertEqual(["approved", "claimed", "transient", "claimed",
                          "lease_expired", "claimed", "success"],
                         [e["event"] for e in result["job"]["events"]])

    def test_parallel_approvals_claims_and_receipts(self):
        self.assertEqual(1, sum(race(lambda: self.q.approve(A, 0))))
        winners = list(filter(None, race(lambda: self.q.claim(1))))
        self.assertEqual(1, len(winners))
        provider = Provider(self.folder / "receipts.db")
        self.assertEqual(1, sum(race(lambda: provider.deliver(A))))
        self.assertEqual(1, provider.count())
        self.q.record(winners[0], 2, "success")
        self.assertFalse(self.q.approve(A, 3))
        self.assertIsNone(self.q.claim(30))

    def test_invalid_inputs_and_changed_payload(self):
        for args in [("a", "sms", "v1", "sent"), ("a", "x", "v1"), ("", "sms", "v1")]:
            with self.assertRaises(ValueError):
                Failure(*args)
        self.q.approve(A, 0)
        provider = Provider(self.folder / "p.db")
        provider.deliver(A)
        changed = Failure("a", "email", "v9")
        with self.assertRaises(ValueError):
            self.q.approve(changed, 1)
        with self.assertRaises(ValueError):
            provider.deliver(changed)
        self.assertEqual(A, self.q.claim(2).job)

    def test_lease_boundary_heartbeat_and_fence(self):
        self.q.approve(A, 0)
        old = self.q.claim(0)
        self.q.record(old, 8, "heartbeat")
        self.assertIsNone(self.q.claim(17))
        with self.assertRaises(StaleLease):
            self.q.record(old, 18, "heartbeat")
        fresh = self.q.claim(18)
        self.assertEqual(2, fresh.generation)
        with self.assertRaises(StaleLease):
            self.q.record(old, 19, "success")
        self.q.record(fresh, 19, "success")
        with self.assertRaises(StaleLease):
            self.q.record(fresh, 19, "transient")

    def test_retry_delays_and_budget(self):
        self.q.approve(A, 0)
        for n, now in enumerate([0, 2, 6], start=1):
            lease = self.q.claim(now)
            self.assertEqual(n, lease.generation)
            self.q.record(lease, now, "transient")
            self.assertIsNone(self.q.claim(now + 1))
        self.assertIsNone(self.q.claim(100))
        self.assertEqual("dead", self.q.inspect("a")["state"])
        self.assertFalse(self.q.approve(A, 101))

    def test_last_crash_does_not_block_next_job(self):
        self.q.approve(A, 0)
        for now in (0, 10, 20):
            self.assertEqual(A, self.q.claim(now).job)
        self.q.approve(B, 30)
        self.assertEqual(B, self.q.claim(30).job)
        self.assertEqual("dead", self.q.inspect("a")["state"])

    def test_permanent_failure_stops_retries(self):
        self.q.approve(A, 0)
        self.q.record(self.q.claim(0), 1, "permanent")
        self.assertEqual("dead", self.q.inspect("a")["state"])
        self.assertIsNone(self.q.claim(100))

    def test_audit_failure_rolls_back_grant(self):
        self.q.approve(A, 0)
        with patch.object(self.q, "_audit", side_effect=RuntimeError("simulated error")):
            with self.assertRaises(RuntimeError):
                self.q.claim(0)
        self.assertEqual(1, self.q.claim(0).generation)


if __name__ == "__main__":
    unittest.main()
