"""Audit saved calibration artifacts independently of the CLI summary functions."""
import csv
import json
from html.parser import HTMLParser
import math
from pathlib import Path
import statistics
import sys


class ReportRows(HTMLParser):
    """Read visual evidence without relying on the report generator."""
    def __init__(self):
        super().__init__()
        self.meters = []
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "meter":
            self.meters.append(dict(attrs))
        elif tag == "tr":
            self.row = []
        elif tag in ("th", "td") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self.cell is not None:
            self.row.append("".join(self.cell).strip())
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def verify(directory):
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    if (report["schema"], report["mode"], report["status"]) != ("edgebench/1", "calibrate", "passed"):
        raise ValueError("A completed CPU calibration is required")
    with (directory / "samples.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ["run", "elapsed_ms", "input_mib_per_s"]:
            raise ValueError("Unexpected CSV schema")
        samples = list(reader)
    if not len(samples) == len(report["samples"]) == report["config"]["repeats"] or not samples:
        raise ValueError("Invalid sample count")
    workload = report["workload"]
    if (workload["name"], workload["level"], workload["bytes"], workload["input_crc32"]) != (
            "zlib-roundtrip", 6, 1081344, "3a05c981"):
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
    visual = ReportRows()
    visual.feed(page)
    peak = max(float(s["elapsed_ms"]) for s in samples)
    expected_meters = [(0.0, peak, float(s["elapsed_ms"])) for s in samples]
    observed_meters = [tuple(float(m[k]) for k in ("min", "max", "value")) for m in visual.meters]
    if "No AI model ran" not in page or observed_meters != expected_meters:
        raise ValueError("Missing disclaimer or inconsistent chart samples")
    expected_rows = [["Metric", "p50", "p95", "Mean", "SD"]]
    for field in ("elapsed_ms", "input_mib_per_s"):
        expected_rows.append([field] + [f"{report['summary'][field][k]:.3f}"
                              for k in ("p50", "p95", "mean", "population_sd")])
    if visual.rows != expected_rows:
        raise ValueError("Inconsistent visual summary")
    return len(samples)


if __name__ == "__main__":
    print(f"Verified {verify(Path(sys.argv[1]))} CPU calibration rows. No inference results.")
