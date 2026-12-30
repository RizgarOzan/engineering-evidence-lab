"""One end-to-end three-worker rehearsal, three independent checks of its trace."""
import os
import signal
import unittest

from process_recovery import run


class ProcessRecoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace = run()

    def test_observed_lock_and_rolled_back_ack(self):
        t = self.trace
        self.assertNotEqual(t["pending"]["pid"], t["contention"]["pid"])
        self.assertTrue(t["pending"]["new_receipt"])
        self.assertEqual("succeeded", t["pending"]["uncommitted_state"])
        self.assertEqual("SQLITE_BUSY", t["contention"]["busy"])
        self.assertEqual(1, t["contention"]["receipts_before_crash"])
        if os.name == "posix":
            self.assertEqual(-signal.SIGKILL, t["origin_exit"])
        recovered = t["recovery"]["after_crash"]
        self.assertEqual("running", recovered["state"])
        self.assertEqual(["approved", "claimed"], [e["event"] for e in recovered["events"]])
        self.assertFalse(t["recovery"]["early_claim"])

    def test_live_stale_worker_fenced_after_takeover(self):
        t = self.trace
        self.assertEqual(t["contention"]["pid"], t["recovery"]["pid"])
        self.assertEqual(t["recovery"]["pid"], t["stale_write"]["pid"])
        self.assertNotEqual(t["recovery"]["pid"], t["takeover"]["pid"])
        self.assertEqual([1, 2, 3], [t[k]["generation"] for k in ("pending", "recovery", "takeover")])
        self.assertTrue(t["stale_write"]["rejected"])
        self.assertEqual((0, 0), (t["delayed_exit"], t["successor_exit"]))

    def test_one_receiver_effect_one_committed_success(self):
        t = self.trace
        self.assertFalse(t["takeover"]["new_receipt"])
        self.assertEqual(1, t["receipts"])
        self.assertEqual("succeeded", t["final"]["state"])
        self.assertEqual(
            [("approved", 0), ("claimed", 1), ("lease_expired", 1), ("claimed", 2),
             ("lease_expired", 2), ("claimed", 3), ("success", 3)],
            [(e["event"], e["generation"]) for e in t["final"]["events"]])
