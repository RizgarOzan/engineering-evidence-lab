"""Audit saved calibration artifacts independently of the CLI summary functions."""
import csv
import json
import math
from pathlib import Path
import statistics
import sys


def verify(directory):
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    if (report["schema"], report["mode"], report["status"]) != ("edgebench/1", "calibrate", "passed"):
        raise ValueError("A completed CPU calibration is required")
    with (directory / "samples.csv").open(encoding="utf-8", newline="") as handle:
        samples = list(csv.DictReader(handle))
    if not len(samples) == len(report["samples"]) == report["config"]["repeats"] or not samples:
        raise ValueError("Invalid sample count")
    if report["workload"]["input_crc32"] != "3a05c981" or report["workload"]["bytes"] != 1081344:
        raise ValueError("Calibration workload changed")
    for run, (raw, sample) in enumerate(zip(samples, report["samples"]), 1):
        if int(raw["run"]) != run or sample["run"] != run:
            raise ValueError("Nonsequential run")
        elapsed = float(raw["elapsed_ms"])
        rate = float(raw["input_mib_per_s"])
        if not all(math.isfinite(v) and v > 0 for v in (elapsed, rate)):
            raise ValueError("Invalid sample")
        if elapsed != sample["elapsed_ms"] or rate != sample["input_mib_per_s"]:
            raise ValueError("CSV/JSON disagreement")
        if not math.isclose(rate * elapsed, 1000 * 1081344 / 2**20):
            raise ValueError("Incorrect rate")
    for field in ("elapsed_ms", "input_mib_per_s"):
        values = sorted(float(s[field]) for s in samples)
        n = len(values)
        expected = {"p50": values[(n - 1) // 2], "p95": values[(95 * n - 1) // 100],
                    "mean": sum(values) / n, "population_sd": statistics.pvariance(values) ** 0.5}
        if any(not math.isclose(value, report["summary"][field][k]) for k, value in expected.items()):
            raise ValueError("Inconsistent summary")
    page = (directory / "index.html").read_text(encoding="utf-8")
    if "No AI model ran" not in page or page.count("<meter ") != len(samples):
        raise ValueError("Missing disclaimer or bars")
    return len(samples)


if __name__ == "__main__":
    print(f"Verified {verify(Path(sys.argv[1]))} CPU calibration rows. No inference results.")
