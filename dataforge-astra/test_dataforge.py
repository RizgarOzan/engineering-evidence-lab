import concurrent.futures
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from dataforge import connect, ingest, reconcile


def event(pos, key="page", version=1, size=42, source="a", fetched=100):
    return json.dumps({"source":source,"offset":pos,"event_id":key,"version":version,
                       "fetched":fetched,"payload":{"status":200,"bytes":size}})


class Pipeline(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name)/"test.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)

    def test_gap_late_delivery_and_independent_sources(self):
        ingest(self.db,[event(3),event(1),event(1,source="b")])
        a,b = reconcile(self.db)["streams"]
        self.assertEqual((a["checkpoint"],a["gaps"],b["checkpoint"]),(1,1,1))
        ingest(self.db,[event(2)])
        report = reconcile(self.db)
        self.assertEqual(report["streams"][0]["checkpoint"],3)
        self.assertEqual(report["canonical_records"],2)

    def test_version_conflicts_and_old_timestamp(self):
        counts = ingest(self.db,[event(1,version=3,fetched=1),event(2,version=2),event(3),
                                 event(4,size=99),event(5)])
        self.assertEqual(counts,{"accepted":3,"conflict":1,"duplicate":1})
        self.assertEqual(self.db.execute("SELECT version,fetched FROM canonical").fetchone(),(3,1))
        self.assertEqual(reconcile(self.db)["reasons"],{"version_conflict":1})

    def test_full_replay_keeps_all_durable_state(self):
        batch = [event(1),event(2),event(1,size=12),event(3,size=-1),"{",event(4,version=2)]
        ingest(self.db,batch,2)
        before = list(self.db.iterdump())
        self.assertEqual(ingest(self.db,batch,1),{"replay":6})
        self.assertEqual(before,list(self.db.iterdump()))
        self.assertEqual(reconcile(self.db)["quarantined"],3)

    def test_schema_drift_and_poison_rows(self):
        data = json.loads(event(2))
        data["extra"] = "changed schema"
        batch = [event(1,size=True),json.dumps(data),event(3,version=0),event(4),
                 "null", "bad", event(2**63), '{"offset":1,"offset":2}', "NaN"]
        ingest(self.db,batch)
        report = reconcile(self.db)
        self.assertEqual(report["unique_inputs"],9)
        self.assertEqual(report["quarantined"],8)
        self.assertEqual(report["streams"][0]["checkpoint"],4)
        self.assertEqual(report["canonical_records"],1)
        self.assertTrue(report["consistent"])

    def test_changed_offset_preserves_original(self):
        ingest(self.db,[event(1),event(1,key="changed")])
        self.assertEqual(self.db.execute("SELECT event_id FROM canonical").fetchone(),("page",))
        self.assertEqual(reconcile(self.db)["reasons"],{"offset_conflict":1})

    def test_abort_rolls_back_receipts_cursor_and_quarantine(self):
        def fail(db):
            raise RuntimeError("injected")
        with self.assertRaises(RuntimeError):
            ingest(self.db,[event(1),"bad"],before_commit=fail)
        self.assertEqual(reconcile(self.db)["unique_inputs"],0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM checkpoints").fetchone()[0],0)

    def test_subprocess_death_after_checkpoint_before_commit(self):
        ingest(self.db,[event(1)])
        cmd = """import sys,os
from dataforge import connect,ingest
db=connect(sys.argv[1])
ingest(db,sys.argv[2:],before_commit=lambda conn: os._exit(53))"""
        backlog = [event(2,key="new"),event(3,size=-2),"bad"]
        result = subprocess.run([sys.executable,"-B","-c",cmd,str(self.path),*backlog],
                                cwd=Path(__file__).resolve().parent,timeout=10)
        self.assertEqual(result.returncode,53)
        self.assertEqual(reconcile(self.db)["unique_inputs"],1)
        self.assertEqual(reconcile(self.db)["streams"][0]["checkpoint"],1)
        ingest(self.db,backlog)
        report = reconcile(self.db)
        self.assertTrue(report["consistent"])
        self.assertEqual((report["unique_inputs"],report["canonical_records"]),(4,2))

    def test_two_connections_serialized_writers(self):
        def worker(_):
            db = connect(self.path)
            try:
                return ingest(db,(event(p,key=f"page{p}") for p in range(1,121)),batch_size=7)
            finally:
                db.close()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(worker,range(2)))
        self.assertEqual(sum(x.get("accepted",0) for x in results),120)
        self.assertEqual(sum(x.get("replay",0) for x in results),120)
        self.assertTrue(reconcile(self.db)["consistent"])

    def test_detect_tampering(self):
        ingest(self.db,[event(1)])
        self.db.execute("UPDATE canonical SET size=7")
        self.db.execute("UPDATE checkpoints SET contiguous=9")
        report = reconcile(self.db)
        self.assertFalse(report["consistent"])
        self.assertEqual((report["canonical_row_diff"],report["checkpoint_errors"]),(2,1))

    def test_missing_projected_record(self):
        ingest(self.db,[event(1)])
        self.db.execute("DELETE FROM canonical")
        self.assertEqual(reconcile(self.db)["canonical_row_diff"],1)

    def test_migration_rollback_on_ddl_error(self):
        broken = self.path.parent / "legacy.sqlite"
        db = sqlite3.connect(broken)
        try:
            # An incompatible legacy index blocks CREATE TABLE canonical.
            db.executescript("CREATE TABLE legacy(x); CREATE INDEX canonical ON legacy(x);")
            with self.assertRaises(sqlite3.OperationalError):
                connect(broken)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(),(0,))
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall(),
                             [("legacy",)])
        finally:
            db.close()

    def test_readonly_check_never_initializes_or_writes(self):
        new = self.path.parent / "empty.sqlite"
        new.touch()
        with self.assertRaises(ValueError):
            connect(new,readonly=True)
        self.assertEqual(new.stat().st_size,0)
        db = connect(self.path,readonly=True)
        try:
            self.assertTrue(reconcile(db)["consistent"])
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM canonical")
        finally:
            db.close()

    def test_empty_and_invalid_batch_size(self):
        self.assertIsNone(reconcile(self.db)["valid_percent"])
        with self.assertRaises(ValueError):
            ingest(self.db,[event(1)],0)


if __name__ == "__main__":
    unittest.main()
