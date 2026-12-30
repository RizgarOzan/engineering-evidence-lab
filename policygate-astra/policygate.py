"""A local authorization model. Its only tool target is a synthetic SQLite table."""
from contextlib import closing
from dataclasses import asdict, dataclass
from enum import StrEnum
import hashlib
import json
import re
import sqlite3
from typing import Callable

GENESIS = "0" * 64
MAX_TTL = 60
MAX_ATTEMPTS = 2


class Tool(StrEnum):
    READ = "read_label"
    SET = "set_label"


@dataclass(frozen=True)
class Intent:
    request: str
    tool: Tool
    resource: str
    label: str | None

    @classmethod
    def parse(cls, raw):
        if type(raw) is not dict or raw.keys() != {"request", "tool", "resource", "label"}:
            raise ValueError("invalid schema")
        for field in ("request", "resource"):
            value = raw[field]
            if type(value) is not str or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", value):
                raise ValueError("invalid ID")
        if type(raw["tool"]) is not str:
            raise ValueError("invalid tool")
        tool, label = Tool(raw["tool"]), raw["label"]
        if tool == Tool.READ and label is not None:
            raise ValueError("read takes no label")
        if tool == Tool.SET and (type(label) is not str or label not in ("review", "ready")):
            raise ValueError("invalid label")
        return cls(raw["request"], tool, raw["resource"], label)


@dataclass(frozen=True)
class Result:
    code: str
    value: str | None = None


class AuditError(Exception):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def digest(event):
    return hashlib.sha256(canonical(event).encode("ascii")).hexdigest()


def verify(events, checkpoint):
    """Compare the chain with a previously retained, independently trusted head."""
    prior = GENESIS
    for sequence, row in enumerate(events, 1):
        body = dict(row)
        recorded = body.pop("digest", None)
        if (body.get("sequence") != sequence or body.get("previous") != prior
                or recorded != digest(body)):
            raise AuditError(f"invalid event {sequence}")
        prior = recorded
    if checkpoint != {"length": len(events), "head": prior}:
        raise AuditError("checkpoint mismatch")
    return True


class Gate:
    """The host keeps the approver handle private and binds worker identities out of band."""
    def __init__(self, path, clock: Callable[[], int], approver: object):
        if type(approver) is not object:
            raise TypeError("host must supply a private object handle")
        self.path, self.clock, self.__approver = path, clock, approver
        self.worker, self.peer = object(), object()
        with closing(self._connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS grants (
                    id TEXT PRIMARY KEY, owner TEXT, intent TEXT, expires INTEGER,
                    attempts INTEGER DEFAULT 0, done INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY, label TEXT, failures INTEGER, writes INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS audit (
                    sequence INTEGER PRIMARY KEY, body TEXT NOT NULL, digest TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS next_event BEFORE INSERT ON audit
                    WHEN NEW.sequence != (SELECT COALESCE(MAX(sequence),0)+1 FROM audit)
                    BEGIN SELECT RAISE(ABORT, 'non-consecutive insert'); END;
                CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON audit
                    BEGIN SELECT RAISE(ABORT, 'append only'); END;
                CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON audit
                    BEGIN SELECT RAISE(ABORT, 'append only'); END;
            """)
            db.executemany("INSERT OR IGNORE INTO notes(id,label,failures) VALUES(?,'inbox',?)",
                           [("note-a", 0), ("note-b", 1), ("note-c", 2)])

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def approve(self, authority, worker, raw, ttl):
        return self._handle("approve", worker, raw, authority, ttl)

    def call(self, worker, raw):
        return self._handle("call", worker, raw, None, None)

    def _handle(self, operation, worker, raw, authority, ttl):
        owner = "worker" if worker is self.worker else "peer" if worker is self.peer else None
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            last = db.execute("SELECT * FROM audit ORDER BY sequence DESC LIMIT 1").fetchone()
            now = self.clock()
            if type(now) is not int or now < 0 or (last and now < json.loads(last["body"])["at"]):
                raise ValueError("invalid trusted clock")
            intent = None
            if operation == "approve" and authority is not self.__approver:
                result = Result("untrusted-approval")
            elif owner is None:
                result = Result("unknown-worker")
            else:
                try:
                    intent = Intent.parse(raw)
                except ValueError:
                    result = Result("invalid-intent")
                else:
                    result = self._decide(db, owner, intent, operation, now, ttl)
            body = dict(sequence=last["sequence"] + 1 if last else 1, at=now, operation=operation,
                        worker=owner, intent=asdict(intent) if intent else None, code=result.code,
                        expires=now + ttl if result.code == "granted" else None,
                        previous=last["digest"] if last else GENESIS)
            db.execute("INSERT INTO audit VALUES(?,?,?)",
                       (body["sequence"], canonical(body), digest(body)))
            return result

    @staticmethod
    def _decide(db, owner, intent, operation, now, ttl):
        grant = db.execute("SELECT * FROM grants WHERE id=?", (intent.request,)).fetchone()
        binding = canonical(asdict(intent))
        if operation == "approve":
            if type(ttl) is not int or not 1 <= ttl <= MAX_TTL:
                return Result("invalid-ttl")
            if grant:
                return Result("id-in-use")
            if not db.execute("SELECT 1 FROM notes WHERE id=?", (intent.resource,)).fetchone():
                return Result("unknown-resource")
            db.execute("INSERT INTO grants(id,owner,intent,expires) VALUES(?,?,?,?)",
                       (intent.request, owner, binding, now + ttl))
            return Result("granted")

        if not grant:
            return Result("no-grant")
        if grant["owner"] != owner or grant["intent"] != binding:
            return Result("outside-scope")
        if now >= grant["expires"]:
            return Result("expired")
        if grant["done"]:
            return Result("duplicate")
        if grant["attempts"] >= MAX_ATTEMPTS:
            return Result("exhausted")

        db.execute("UPDATE grants SET attempts=attempts+1 WHERE id=?", (intent.request,))
        row = db.execute("SELECT * FROM notes WHERE id=?", (intent.resource,)).fetchone()
        if row["failures"]:
            db.execute("UPDATE notes SET failures=failures-1 WHERE id=?", (intent.resource,))
            return Result("retryable" if grant["attempts"] + 1 < MAX_ATTEMPTS else "exhausted")
        if intent.tool == Tool.SET:
            db.execute("UPDATE notes SET label=?, writes=writes+1 WHERE id=?",
                       (intent.label, intent.resource))
        db.execute("UPDATE grants SET done=1 WHERE id=?", (intent.request,))
        return Result("applied", intent.label if intent.tool == Tool.SET else row["label"])

    def snapshot(self):
        """Host-only diagnostics. Never available to proposal authors."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            events = [json.loads(r["body"]) | {"digest": r["digest"]}
                      for r in db.execute("SELECT * FROM audit ORDER BY sequence")]
            anchor = {"length": len(events), "head": events[-1]["digest"] if events else GENESIS}
            verify(events, anchor)
            notes = [dict(r) for r in db.execute("SELECT id,label,writes FROM notes ORDER BY id")]
            grants = [dict(r) for r in db.execute("SELECT id,attempts,done FROM grants ORDER BY id")]
            return dict(events=events, checkpoint=anchor, notes=notes, grants=grants)
