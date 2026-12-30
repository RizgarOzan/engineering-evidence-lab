"""Single-host, offline redrive model. Timestamps are integer seconds from one clock."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3
from typing import Literal


@dataclass(frozen=True)
class Failure:
    source: str
    channel: Literal["sms", "email", "push"]
    payload_ref: str
    status: str = "failed"

    def __post_init__(self):
        if self.status != "failed" or self.channel not in ("sms", "email", "push"):
            raise ValueError("only failed notifications from supported channels")
        if not all(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", s)
                   for s in (self.source, self.payload_ref)):
            raise ValueError("expected opaque source and payload identifiers")


@dataclass(frozen=True)
class Lease:
    job: Failure
    generation: int


class StaleLease(Exception):
    """A newer worker owns the job, or this grant has already expired."""


@contextmanager
def write(path):
    conn = sqlite3.connect(path, isolation_level=None, timeout=10)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    finally:
        # Closing an uncommitted transaction rolls it back.
        conn.close()


class Queue:
    LEASE = 10
    MAX_ATTEMPTS = 3

    def __init__(self, path: Path):
        self.path = path
        with write(path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    source TEXT PRIMARY KEY, channel TEXT NOT NULL, payload_ref TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('ready','running','succeeded','dead')),
                    generation INTEGER NOT NULL DEFAULT 0,
                    due INTEGER NOT NULL
                )""")
            db.execute("""CREATE INDEX IF NOT EXISTS due_jobs ON jobs(due,source)
                          WHERE state IN ('ready','running')""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY, source TEXT, at INTEGER, event TEXT, generation INTEGER
                )""")

    @staticmethod
    def _audit(db, source, now, event, generation):
        db.execute("INSERT INTO history(source,at,event,generation) VALUES(?,?,?,?)",
                   (source, now, event, generation))

    def approve(self, job: Failure, now: int) -> bool:
        """Explicit operator action. A replay cannot reset a finished job."""
        with write(self.path) as db:
            old = db.execute("SELECT * FROM jobs WHERE source=?", (job.source,)).fetchone()
            if old is not None:
                if (old["channel"], old["payload_ref"]) != (job.channel, job.payload_ref):
                    raise ValueError("source already approved with different metadata")
                return False
            db.execute("INSERT INTO jobs(source,channel,payload_ref,state,due) VALUES(?,?,?,'ready',?)",
                       (job.source, job.channel, job.payload_ref, now))
            self._audit(db, job.source, now, "approved", 0)
            return True

    def claim(self, now: int) -> Lease | None:
        """Claim one due job. Reclaim expired grants, even across process restart."""
        with write(self.path) as db:
            while True:
                row = db.execute("""SELECT * FROM jobs WHERE state IN ('ready','running')
                                    AND due<=? ORDER BY due,source LIMIT 1""", (now,)).fetchone()
                if row is None:
                    return None
                source, n = row["source"], row["generation"]
                if row["state"] == "running":
                    self._audit(db, source, now, "lease_expired", n)
                if n >= self.MAX_ATTEMPTS:
                    db.execute("UPDATE jobs SET state='dead' WHERE source=?", (source,))
                    self._audit(db, source, now, "exhausted", n)
                    continue
                db.execute("""UPDATE jobs SET state='running',generation=?,due=? WHERE source=?""",
                           (n + 1, now + self.LEASE, source))
                self._audit(db, source, now, "claimed", n + 1)
                return Lease(Failure(source, row["channel"], row["payload_ref"]), n + 1)

    def record(self, lease: Lease, now: int,
               event: Literal["heartbeat", "success", "transient", "permanent"]):
        """Compare-and-set both generation and unexpired ownership."""
        n = lease.generation
        if event == "heartbeat":
            state, due = "running", now + self.LEASE
        elif event == "success":
            state, due = "succeeded", now
        elif event == "transient" and n < self.MAX_ATTEMPTS:
            state, due = "ready", now + 2**n
        elif event in ("permanent", "transient"):
            state, due = "dead", now
        else:
            raise ValueError("invalid worker event")
        with write(self.path) as db:
            changed = db.execute("""UPDATE jobs SET state=?,due=?
                                    WHERE source=? AND state='running' AND generation=? AND due>?""",
                                 (state, due, lease.job.source, n, now))
            if not changed.rowcount:
                raise StaleLease(lease.job.source)
            self._audit(db, lease.job.source, now, event, n)
            if event == "transient" and state == "dead":
                self._audit(db, lease.job.source, now, "exhausted", n)

    def inspect(self, source: str):
        with write(self.path) as db:
            row = db.execute("SELECT * FROM jobs WHERE source=?", (source,)).fetchone()
            if row is None:
                raise KeyError(source)
            events = db.execute("""SELECT at,event,generation FROM history
                                   WHERE source=? ORDER BY id""", (source,))
            return dict(row) | {"events": [dict(e) for e in events]}


class Provider:
    """Durable stand-in for a provider with an independent idempotency ledger."""

    def __init__(self, path: Path):
        self.path = path
        with write(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS receipts (
                          source TEXT PRIMARY KEY, channel TEXT, payload_ref TEXT)""")

    def deliver(self, job: Failure) -> bool:
        """True for a new simulated effect, False for a known receipt."""
        with write(self.path) as db:
            old = db.execute("SELECT * FROM receipts WHERE source=?", (job.source,)).fetchone()
            if old is not None:
                if (old["channel"], old["payload_ref"]) != (job.channel, job.payload_ref):
                    raise ValueError("provider key reused with different metadata")
                return False
            db.execute("INSERT INTO receipts VALUES(?,?,?)", (job.source, job.channel, job.payload_ref))
            return True

    def count(self):
        with write(self.path) as db:
            return db.execute("SELECT count(*) FROM receipts").fetchone()[0]
