"""SQLite reference pipeline for append-only, one-based crawl event streams."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import islice
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent
ID = re.compile(r"[a-zA-Z0-9._-]{1,96}")
MAX_INT = 2**63-1


def connect(path, *, readonly=False):
    location = Path(path).resolve().as_uri() + "?mode=ro" if readonly else path
    db = sqlite3.connect(location, isolation_level=None, timeout=10, uri=readonly)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0 and not readonly:
            db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        elif version != 1:
            raise ValueError(f"Unknown schema version {version}")
        return db
    except BaseException:
        db.rollback()
        db.close()
        raise


def integer(value, lo=1, hi=MAX_INT):
    return type(value) is int and lo <= value <= hi


def identifier(value):
    return isinstance(value, str) and ID.fullmatch(value)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(value)


def parse(raw):
    try:
        obj = json.loads(raw, object_pairs_hook=unique_keys, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        return None, "invalid_json"
    if not isinstance(obj, dict) or not identifier(obj.get("source")) or not integer(obj.get("offset")):
        return None, "invalid_envelope"
    if set(obj) != {"source","offset","event_id","version","fetched","payload"}:
        return obj, "schema_drift"
    if not identifier(obj["event_id"]) or not integer(obj["version"]) or not integer(obj["fetched"], 0):
        return obj, "invalid_event"
    payload = obj["payload"]
    if (not isinstance(payload, dict) or set(payload) != {"status","bytes"}
            or not integer(payload["status"], 100, 599) or not integer(payload["bytes"], 0)):
        return obj, "invalid_payload"
    return obj, None


def reject(db, raw, reason):
    changed = db.execute("INSERT OR IGNORE INTO rejected VALUES (?,?)", (raw,reason)).rowcount
    return reason if changed else "replay"


def record(db, raw, touched):
    obj, reason = parse(raw)
    if obj is None:
        return reject(db, raw, reason)
    src, pos = obj["source"], obj["offset"]
    existing = db.execute("SELECT raw FROM receipts WHERE source=? AND pos=?", (src,pos)).fetchone()
    if existing:
        if existing[0] == raw:
            return "replay"
        return reject(db, raw, "offset_conflict")

    touched.add(src)
    if reason:
        db.execute("""INSERT INTO receipts(source,pos,raw,outcome,reason)
                      VALUES (?,?,?,'invalid',?)""", (src,pos,raw,reason))
        return "invalid"

    event, version = obj["event_id"], obj["version"]
    values = obj["fetched"], obj["payload"]["status"], obj["payload"]["bytes"]
    same = db.execute("""SELECT fetched,status,size FROM receipts
                         WHERE source=? AND event_id=? AND version=? AND outcome='accepted'""",
                      (src,event,version)).fetchone()
    if same is None:
        outcome = "accepted"
    elif same == values:
        outcome = "duplicate"
    else:
        outcome, reason = "conflict", "version_conflict"
    db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?,?,?,?,?)",
               (src,pos,raw,event,version,*values,outcome,reason))
    if outcome == "accepted":
        db.execute("""INSERT INTO canonical VALUES (?,?,?,?,?,?,?)
                      ON CONFLICT(source,event_id) DO UPDATE SET
                         version=excluded.version, pos=excluded.pos, fetched=excluded.fetched,
                         status=excluded.status, size=excluded.size
                      WHERE excluded.version > canonical.version""",
                   (src,event,version,pos,*values))
    return outcome


def advance(db, src):
    row = db.execute("SELECT contiguous FROM checkpoints WHERE source=?", (src,)).fetchone()
    cursor = row[0] if row else 0
    for (pos,) in db.execute("SELECT pos FROM receipts WHERE source=? AND pos>? ORDER BY pos",
                             (src,cursor)):
        if pos != cursor + 1:
            break
        cursor = pos
    db.execute("INSERT OR REPLACE INTO checkpoints VALUES (?,?)", (src,cursor))


def ingest(db, lines, batch_size=1000, before_commit=None):
    """A batch is acknowledged only after COMMIT. The optional hook injects test faults."""
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")
    lines = iter(lines)
    counts = Counter()
    while batch := list(islice(lines, batch_size)):
        touched = set()
        db.execute("BEGIN IMMEDIATE")
        try:
            for line in batch:
                counts[record(db, line.rstrip("\n\r"), touched)] += 1
            for src in touched:
                advance(db, src)
            if before_commit:
                before_commit(db)
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return dict(counts)


def reconcile(db):
    """Rebuild expected cursor and latest accepted event projections independently."""
    db.execute("BEGIN")
    try:
        rows = db.execute("""
            WITH ranked AS (
              SELECT source,pos,outcome,row_number() OVER(PARTITION BY source ORDER BY pos) n
              FROM receipts
            ), totals AS (
              SELECT source,count(*) deliveries, max(pos) high_water,
                     max(pos)-count(*) gaps, sum(pos=n) expected_cursor,
                     sum(outcome='accepted') accepted, sum(outcome='duplicate') duplicates,
                     sum(outcome='invalid') invalid, sum(outcome='conflict') conflicts
              FROM ranked GROUP BY source
            ), keys AS (SELECT source,count(*) records FROM canonical GROUP BY source)
            SELECT t.*, c.contiguous AS checkpoint, coalesce(k.records,0) AS records
            FROM totals t LEFT JOIN checkpoints c USING(source) LEFT JOIN keys k USING(source)
            ORDER BY source""")
        columns = [d[0] for d in rows.description]
        streams = [dict(zip(columns, r)) for r in rows]
        drift = db.execute("""
            WITH ranked AS (
              SELECT source,event_id,version,pos,fetched,status,size,
                     row_number() OVER(PARTITION BY source,event_id ORDER BY version DESC) n
              FROM receipts WHERE outcome='accepted'
            ), expected AS (
              SELECT source,event_id,version,pos,fetched,status,size FROM ranked WHERE n=1
            ), missing AS (SELECT * FROM expected EXCEPT SELECT * FROM canonical),
               extra AS (SELECT * FROM canonical EXCEPT SELECT * FROM expected)
            SELECT (SELECT count(*) FROM missing)+(SELECT count(*) FROM extra)""").fetchone()[0]
        bad_cursors = sum(s["expected_cursor"] != s["checkpoint"] for s in streams)
        bad_cursors += db.execute("""SELECT count(*) FROM checkpoints c
                   WHERE NOT EXISTS (SELECT 1 FROM receipts r WHERE r.source=c.source)""").fetchone()[0]
        rejected = db.execute("SELECT count(*) FROM rejected").fetchone()[0]
        reasons = dict(db.execute("SELECT reason,count(*) FROM quarantine GROUP BY reason ORDER BY reason"))
        total = sum(s["deliveries"] for s in streams) + rejected
        quarantined = sum(reasons.values())
        return {"consistent": drift == bad_cursors == 0, "canonical_row_diff": drift,
                "checkpoint_errors": bad_cursors, "streams": streams, "unique_inputs": total,
                "canonical_records": sum(s["records"] for s in streams),
                "quarantined": quarantined, "reasons": reasons,
                "valid_percent": round(100*(total-quarantined)/total, 3) if total else None}
    finally:
        db.rollback()  # Release the read snapshot.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    sub = parser.add_subparsers(dest="action", required=True)
    load = sub.add_parser("ingest")
    load.add_argument("jsonl", type=Path)
    load.add_argument("--batch-size", type=int, default=1000)
    sub.add_parser("check")
    args = parser.parse_args()
    if args.action == "check" and not args.database.is_file():
        parser.error("Database does not exist")
    with closing(connect(args.database, readonly=args.action == 'check')) as db:
        if args.action == "ingest":
            with args.jsonl.open(encoding="utf-8") as stream:
                print(json.dumps(ingest(db,stream,args.batch_size), sort_keys=True))
        else:
            report = reconcile(db)
            print(json.dumps(report, indent=2))
            return 0 if report["consistent"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
