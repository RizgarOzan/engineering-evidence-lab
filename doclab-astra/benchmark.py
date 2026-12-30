"""Run two frozen extraction pipelines. Only the scorer looks at ground truth."""
import argparse
from collections import Counter
import hashlib
import json
from math import ceil
from pathlib import Path
import platform
from statistics import median
import subprocess
from time import perf_counter_ns

import numpy
import PIL
import pydantic

from extract import KEYS, MIN_CONFIDENCE, extract
from fixtures import CONDITIONS, originals, receipt, variants

PIPELINES = ("raw", "prepared")


def evaluate(rows, method):
    good = Counter()
    errors = Counter()
    predicted = exact_docs = reviewed = missed = 0
    times = []
    for row in rows:
        result = row[method]
        fields = result["fields"]
        times.append(result["ms"])
        predicted += len(fields)
        correct = fields == row["truth"]
        exact_docs += correct
        reviewed += bool(result["review"])
        missed += not correct and not result["review"]
        for key in KEYS:
            if fields.get(key) == row["truth"][key]:
                good[key] += 1
            else:
                errors["missing" if key not in fields else "wrong"] += 1
    n, hits = len(rows), sum(good.values())
    expected = n * len(KEYS)
    if n == 0:
        raise ValueError("Cannot score an empty slice")
    return dict(scans=n, exact_fields=hits, expected=expected, predicted=predicted,
                field_accuracy=round(hits/expected, 5), exact_docs=exact_docs,
                micro_f1=round(2*hits/(expected+predicted), 5),
                by_field={key:good[key] for key in KEYS}, errors=dict(errors),
                review=reviewed, auto_accepted=n-reviewed, wrong_auto_accepted=missed,
                median_ms=round(median(times), 3), p95_ms=sorted(times)[ceil(n*.95)-1])


def summarize(records):
    summary = {}
    for split in ("dev", "heldout"):
        group = [row for row in records if row["split"] == split]
        summary[split] = {}
        for cond in ("all", *CONDITIONS):
            rows = [r for r in group if cond == "all" or r["condition"] == cond]
            summary[split][cond] = {m:evaluate(rows,m) for m in PIPELINES}
    return summary


def metadata():
    version = subprocess.check_output(["tesseract", "--version"], text=True).splitlines()[0]
    info = subprocess.check_output(["tesseract", "--list-langs"], text=True)
    folder = Path(info.split('"')[1])
    checksum = hashlib.sha256((folder / "eng.traineddata").read_bytes()).hexdigest()
    return dict(engine=version, language="eng", traineddata_sha256=checksum, psm=6,
                confidence_threshold=MIN_CONFIDENCE, python=platform.python_version(),
                system=platform.system(), arch=platform.machine(), pillow=PIL.__version__,
                numpy=numpy.__version__, pydantic=pydantic.__version__)


def run(out, seed):
    env = metadata()
    original_rows = list(originals(seed))
    if len({row[2]["receipt"] for row in original_rows}) != len(original_rows):
        raise ValueError("original IDs must be distinct")
    scans = out / "scans"
    scans.mkdir(parents=True, exist_ok=True)
    records = []
    for index, (split, group, truth) in enumerate(original_rows):
        for cond, image in variants(receipt(split, truth), seed + index):
            case = f"{group}-{cond}"
            image.save(scans / f"{case}.png")
            row = dict(case=case, group=group, split=split, condition=cond, truth=truth)
            # Alternate order to avoid giving one method every first run.
            methods = PIPELINES if (index % 2 == 0) else reversed(PIPELINES)
            for method in methods:
                start = perf_counter_ns()
                result = extract(image, enhanced=(method == "prepared"))
                result["ms"] = round((perf_counter_ns()-start)/1e6,3)
                row[method] = result
            records.append(row)
        print(group, "complete", flush=True)
    report = dict(seed=seed, environment=env, scores=summarize(records), records=records)
    (out / "report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report["scores"]["heldout"]["all"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=57)
    parser.add_argument("--out", type=Path, default=Path("evidence"))
    args = parser.parse_args()
    run(args.out, args.seed)
