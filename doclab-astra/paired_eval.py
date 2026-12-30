"""Paired receipt-level resampling for DocLab's recorded field matches. Standard library only."""
import argparse
from collections import defaultdict
import hashlib
import json
from math import ceil
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parent
FIELDS = ("receipt", "date", "subtotal", "tax", "total")
CONDITIONS = ("clean", "skew", "sideways", "faded")
METHODS = ("raw", "prepared")
SLICES = {
    "all": CONDITIONS,
    **{c: (c,) for c in CONDITIONS},
    "without_sideways": ("clean", "skew", "faded"),
}


def pair(records):
    """Return exact counts for both methods keyed by original and condition."""
    receipts, groups, splits, seen = {}, {}, {}, set()
    pairs = defaultdict(dict)
    for row in records:
        group, split, cond = (row.get(s) for s in ("group", "split", "condition"))
        if not isinstance(group, str) or not group or split not in ("dev", "heldout"):
            raise ValueError("Missing group or unknown split")
        if cond not in CONDITIONS or row.get("case") != f"{group}-{cond}":
            raise ValueError("Expected case ID to match original and condition")
        if (group, cond) in seen:
            raise ValueError("Duplicate original and condition")
        seen.add((group, cond))
        if splits.setdefault(group, split) != split:
            raise ValueError("Original crosses splits")
        truth = row.get("truth")
        if (not isinstance(truth, dict) or set(truth) != set(FIELDS)
                or not all(isinstance(v, str) and v for v in truth.values())):
            raise ValueError("Expected exactly five nonempty string labels")
        if groups.setdefault(group, truth) != truth:
            raise ValueError("Inconsistent ground truth across variants")
        if receipts.setdefault(truth["receipt"], group) != group:
            raise ValueError("Same receipt ID under different originals")
        if split != "heldout":
            continue
        matched = []
        for method in METHODS:
            result = row.get(method)
            fields = result.get("fields") if isinstance(result, dict) else None
            if (not isinstance(fields, dict) or not set(fields).issubset(FIELDS)
                    or not all(isinstance(v, str) for v in fields.values())):
                raise ValueError(f"Missing or malformed {method} prediction for {row['case']}")
            # A missing field is a measured OCR failure. A missing pipeline is invalid.
            matched.append(sum(fields.get(k) == truth[k] for k in FIELDS))
        pairs[group][cond] = tuple(matched)
    if len(pairs) < 2:
        raise ValueError("At least two held-out originals are required")
    for group, variants in pairs.items():
        if set(variants) != set(CONDITIONS):
            raise ValueError(f"Incomplete condition block for {group}")
    return dict(sorted(pairs.items()))


def bootstrap(pairs, repeats=20000, seed=2026):
    """Resample entire paired receipts, sharing each draw across all slices."""
    if repeats < 100:
        raise ValueError("Use at least 100 bootstrap resamples")
    n = len(pairs)
    by_slice = {}
    for name, conditions in SLICES.items():
        by_slice[name] = [
            tuple(sum(block[c][i] for c in conditions) for i in (0, 1))
            for block in pairs.values()
        ]
    differences = {s: [b-a for a, b in scores] for s, scores in by_slice.items()}
    samples = {s: [] for s in SLICES}
    rng = random.Random(seed)
    for _ in range(repeats):
        draw = [rng.randrange(n) for _ in range(n)]
        for s, diffs in differences.items():
            samples[s].append(sum(diffs[i] for i in draw))

    rows = {}
    for name, scores in by_slice.items():
        raw, prepared = map(sum, zip(*scores))
        denominator = n * len(SLICES[name]) * len(FIELDS)
        def percent(hits):
            return round(100 * hits / denominator, 6)
        distribution = sorted(samples[name])
        interval = [percent(distribution[ceil(repeats * p / 1000)-1]) for p in (25, 975)]
        rows[name] = dict(raw_hits=raw, prepared_hits=prepared, fields=denominator,
                          raw_pct=percent(raw), prepared_pct=percent(prepared),
                          effect_pp=percent(prepared-raw), percentile_95_pp=interval,
                          original_deltas_hits=differences[name])
    return dict(unit="original receipt", originals=list(pairs), seed=seed, repeats=repeats,
                conditions=CONDITIONS, field_names=FIELDS, comparisons=rows)


def analyze(report, repeats=20000, seed=2026):
    pairs = pair(report["records"])
    result = bootstrap(pairs, repeats, seed)
    recorded = report["scores"]["heldout"]
    for condition in ("all", *CONDITIONS):
        computed = result["comparisons"][condition]
        for method in METHODS:
            prior = recorded[condition][method]
            if (prior["exact_fields"] != computed[f"{method}_hits"]
                    or prior["expected"] != computed["fields"]
                    or prior["scans"] * len(FIELDS) != computed["fields"]):
                raise ValueError(f"Recorded score disagrees with {condition} {method} pairs")
    return result


def markdown(result):
    n = len(result["originals"])
    rows = result["comparisons"]
    total, sensitivity = rows["all"], rows["without_sideways"]
    sideways, faded = rows["sideways"], rows["faded"]
    def effect(row):
        low, high = row["percentile_95_pp"]
        return f'{row["effect_pp"]:+.2f} pp [{low:+.2f}, {high:+.2f}]'
    lines = [
        "# DocLab • Paired OCR comparison", "",
        f"Across {n} synthetic held-out receipts, the prepared pipeline changed exact field accuracy "
        f"by **{effect(total)}**. Excluding the fixed rotation condition, the change was "
        f"**{effect(sensitivity)}**.", "",
        f"The sideways slice contributes {sideways['prepared_hits'] - sideways['raw_hits']:+d} field matches "
        f"to the overall net change of {total['prepared_hits'] - total['raw_hits']:+d}. "
        "The preparation step assumes every portrait scan was rotated 90° counterclockwise. "
        f"The faded scan difference is {faded['prepared_hits'] - faded['raw_hits']:+d} matches.", "",
        "| Slice | Raw matches | Prepared matches | Change in percentage points [95% interval] |",
        "|---|---:|---:|---:|",
    ]
    for name, row in rows.items():
        lines.append(f"| {name.replace('_', ' ').capitalize()} "
                     f"| {row['raw_hits']}/{row['fields']} ({row['raw_pct']:.2f}%) "
                     f"| {row['prepared_hits']}/{row['fields']} ({row['prepared_pct']:.2f}%) "
                     f"| {effect(row)} |")
    lines.extend([
        "", "## How the intervals were calculated", "",
        "Each method is scored against the same five strings on each scan. A missing field "
        "is a miss. The effect is prepared accuracy minus raw accuracy on the same receipts. "
        "All four conditions receive equal weight in the main comparison.", "",
        f"With seed {result['seed']}, each of {result['repeats']:,} bootstrap draws sampled {n} "
        f"originals with replacement from the {n} held-out originals. Each selection kept both "
        "pipelines, all variants and all fields together. All slices use the same draw. The "
        "95% percentile intervals use the nearest ranks at 2.5% and 97.5%. They are marginal, "
        "with no adjustment for multiple comparisons.", "",
        "The recorded case keys, split assignments, ground truth within each original, complete "
        "condition blocks and saved aggregate counts were checked before reporting. The comparison "
        "uses the saved OCR outputs before any manual corrections.", "",
        "## What these numbers can support", "",
        f"Only {n} artificial originals and one held-out layout were observed. The intervals describe "
        "resampling variation in this fixed mix of synthetic conditions. They do not predict outcomes "
        "for new vendors, other rotation directions or real-world damage rates. A zero-width interval "
        "means that every observed original had the same paired difference in that slice. "
        "It offers no guarantee for unseen receipts.", "",
        "Both pipelines use the same Tesseract engine. This analysis reuses recorded predictions "
        "without rerunning OCR or training a model.", "",
        "## Reproduce from the project root", "",
        "```sh",
        f"python -B paired_eval.py --seed {result['seed']} --repeats {result['repeats']} --out rerun/paired",
        "python -B -m unittest -v test_paired_eval", "```", "",
        f"Input SHA-256 `{result['source_sha256']}`", "",
        "[Per-original differences and numeric intervals](comparison.json)", ""
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT/"evidence/report.json")
    parser.add_argument("--out", type=Path, default=ROOT/"paired_evidence")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--repeats", type=int, default=20000)
    args = parser.parse_args()
    source = args.input.read_bytes()
    result = analyze(json.loads(source), args.repeats, args.seed)
    result["source_sha256"] = hashlib.sha256(source).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/"comparison.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    text = markdown(result)
    (args.out/"comparison.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
