"""Reproduce the offline crawl-stream experiment. No third-party packages."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import platform
import random
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from dataforge import connect, ingest, reconcile

BASE = 1700000000
QUERY = "SELECT count(*), sum(size) FROM canonical WHERE source=? AND status=? AND fetched>=?"
INDEX = "CREATE INDEX by_response ON canonical(source,status,fetched,size)"
PARAMS = ("eu", 503, BASE)


def generate(rows, seed):
    """Shuffle groups of 20 while preserving their collision order."""
    if rows <= 0 or rows % 40:
        raise ValueError("rows must be a positive multiple of 40")
    rng = random.Random(seed)
    groups = [(src, start) for src in ("eu", "us") for start in range(1,rows//2+1,20)]
    rng.shuffle(groups)
    for src, start in groups:
        for i in range(20):
            pos = start + i
            key = start if i < 4 else pos
            row = dict(source=src, offset=pos, event_id=f"page-{key}",
                       version=2 if i == 3 else 1, fetched=BASE+key-(1 if i == 3 else 0),
                       payload={"status":503 if key%29 == 0 else 200,
                                "bytes":-1 if i == 4 else 2000+key+(1 if i == 2 else 0)})
            if i == 4 and start % 40 == 1:
                row["payload"] = {"status":200, "length":200}
                row["schema"] = 2
            yield json.dumps(row,separators=(",",":")) + "\n"


def profile(db):
    plan = [r[3] for r in db.execute("EXPLAIN QUERY PLAN " + QUERY, PARAMS)]
    def query():
        return db.execute(QUERY,PARAMS).fetchone()
    result = query()
    samples = []
    for i in range(9):
        start = perf_counter_ns()
        current = query()
        samples.append(perf_counter_ns()-start)
        if current != result:
            raise RuntimeError("aggregate changed during timing")
    return {"plan":plan,"result":result,"samples_ns":samples,"median_ns":median(samples)}


def run(db, path, rows, seed):
    def load():
        with path.open(encoding="utf-8") as stream:
            start = perf_counter_ns()
            counts = ingest(db,stream)
            return {"counts":counts,"elapsed_ns":perf_counter_ns()-start}

    first = load()
    report = reconcile(db)
    expected = {"accepted":17*rows//20,"duplicate":rows//20,
                "conflict":rows//20,"invalid":rows//20}
    if (first["counts"] != expected or not report["consistent"]
            or report["canonical_records"] != 16*rows//20
            or report["quarantined"] != rows//10 or report["unique_inputs"] != rows
            or len(report["streams"]) != 2
            or any(s["checkpoint"] != rows//2 for s in report["streams"])):
        raise RuntimeError("fixture and persisted state disagree")
    replay = load()
    if replay["counts"] != {"replay":rows} or reconcile(db) != report:
        raise RuntimeError("replay changed state")
    baseline = profile(db)
    db.execute(INDEX)
    indexed = profile(db)
    if baseline["result"] != indexed["result"]:
        raise RuntimeError("index changed query results")
    return {"environment":{"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
                           "os":platform.system(),"arch":platform.machine()},
            "rows":rows, "seed":seed, "batch_size":1000,
            "first":first, "replay":replay, "reconciliation":report,
            "experiment":{"query":QUERY,"params":PARAMS,"index":INDEX,
                          "baseline":baseline,"indexed":indexed}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows",type=int,default=100000)
    parser.add_argument("--seed",type=int,default=37)
    parser.add_argument("--out",type=Path,default=Path("evidence"))
    parser.add_argument("--write-jsonl",type=Path,help="keep generated input in this new file")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        path = args.write_jsonl or Path(temp)/"events.jsonl"
        with path.open("x",encoding="utf-8") as stream:
            stream.writelines(generate(args.rows,args.seed))
        with closing(connect(Path(temp)/"run.sqlite")) as db:
            report = run(db,path,args.rows,args.seed)
    args.out.mkdir(exist_ok=True,parents=True)
    text = json.dumps(report,indent=2)+"\n"
    (args.out/"run.json").write_text(text,encoding="utf-8")
    print(text,end="")


if __name__ == "__main__":
    main()
