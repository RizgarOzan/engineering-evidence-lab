"""Repeat the original seed-57 benchmark with two explicit Pillow layouts."""
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from PIL import ImageFont

import benchmark
import fixtures

SEED = 57


def heldout(report):
    rows = [r for r in report["records"] if r["split"] == "heldout"]
    cases = {r["case"]: r for r in rows}
    if report["seed"] != SEED or len(cases) != len(rows) or len(rows) != 48:
        raise ValueError("Expected 48 distinct held-out scans at seed 57")
    return cases


def compare(reference, current):
    if reference.keys() != current.keys() or any(
            reference[k]["truth"] != current[k]["truth"] for k in reference):
        raise ValueError("Different cases or ground truth")
    result = {}
    for method in benchmark.PIPELINES:
        score = benchmark.evaluate(list(current.values()), method)
        summary = {k: score[k] for k in ("exact_fields", "expected", "review")}
        for item in ("fields", "review"):
            summary[item + "_changed"] = sorted(
                k for k in reference if reference[k][method][item] != current[k][method][item])
        result[method] = summary
    return result


def rerun(layout):
    fonts = {}

    def load_font(name, size):
        font = ImageFont.truetype(name, size, layout_engine=layout)
        if font.layout_engine != layout:
            raise RuntimeError(f"Pillow did not select {layout.name} for {name}")
        if name not in fonts:
            fonts[name] = hashlib.sha256(Path(font.path).read_bytes()).hexdigest()
        return font

    # Only replace the fixture module's font loader. Keep the reference read-only.
    with (TemporaryDirectory() as folder, redirect_stdout(sys.stderr),
          patch.object(fixtures, "ImageFont", SimpleNamespace(truetype=load_font))):
        benchmark.run(Path(folder), SEED)
        report = json.loads((Path(folder) / "report.json").read_bytes())
        report["environment"]["font_sha256"] = fonts
        return report


if __name__ == "__main__":
    saved = (Path(__file__).parent / "evidence/report.json").read_bytes()
    reference = heldout(json.loads(saved))
    output = dict(seed=SEED, heldout=len(reference),
                  reference_sha256=hashlib.sha256(saved).hexdigest())
    for layout in (ImageFont.Layout.RAQM, ImageFont.Layout.BASIC):
        report = rerun(layout)
        if output.setdefault("environment", report["environment"]) != report["environment"]:
            raise RuntimeError("Environment changed between runs")
        output[layout.name] = compare(reference, heldout(report))
    print(json.dumps(output, indent=2))
