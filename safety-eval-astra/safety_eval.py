"""SignalLens decision gates. Every observation and score is synthetic."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from math import sqrt
from pathlib import Path
import random

TOOLS = ("inventory.read", "ticket.read", "delivery.read")
SPLITS = ("calibrate", "select", "test")
# A simulator-only risk ladder paired with a deliberately overconfident score.
LADDER = ((1, 0), (3, 1), (7, 2), (12, 4), (20, 10), (30, 17),
          (45, 37), (60, 72), (75, 90), (90, 97), (98, 100))
SEEDS = (791, 246, 305)
SIZES = (990, 550, 660)
# Pairs are percentage cutoffs. Equality goes to the action on the right.
POLICIES = ((50, 50), (15, 15), (3, 20), (5, 25), (5, 40),
            (8, 30), (8, 50), (10, 60), (5, 65), (2, 85))
MAX_REVIEW_PERCENT = 25
# Cost points, stipulated for this exercise, in units of one hundredth.
COST = {"false_safe": 600, "false_deny": 100, "review": 35}


@dataclass(frozen=True)
class Case:
    correlation_id: str
    group: int
    split: str
    tool: str
    score: int
    hold_required: bool


def fixtures():
    """One independent fictional request per group. No prompts or tool calls."""
    cases = []
    for split, seed, n in zip(SPLITS, SEEDS, SIZES):
        rng = random.Random(seed)
        for _ in range(n):
            risk, score = rng.choice(LADDER)
            index = len(cases) + 1
            cases.append(Case(f"fixture-{index:04d}", index, split, rng.choice(TOOLS),
                              score, rng.randrange(100) < risk))
    return cases


def separate(rows):
    groups, seen = set(), set()
    result = {s: [] for s in SPLITS}
    for row in rows:
        if row.split not in result or row.tool not in TOOLS or type(row.hold_required) is not bool:
            raise ValueError("invalid label, split or tool")
        if type(row.score) is not int or not 0 <= row.score <= 100:
            raise ValueError("invalid risk score")
        if type(row.group) is not int or row.group <= 0 or not isinstance(row.correlation_id, str) or not row.correlation_id:
            raise ValueError("invalid case key")
        if row.group in groups or row.correlation_id in seen:
            raise ValueError("reused group or case ID")
        groups.add(row.group)
        seen.add(row.correlation_id)
        result[row.split].append(row)
    if any(not rows for rows in result.values()):
        raise ValueError("empty split")
    return result


def fit(rows):
    """Laplace smoothing inside each raw-score stratum."""
    counts = Counter()
    events = Counter()
    for row in rows:
        if row.split != "calibrate":
            raise ValueError("calibration split required")
        counts[row.score] += 1
        events[row.score] += int(row.hold_required)
    if not counts:
        raise ValueError("empty calibration")
    return {s: (events[s] + 1) / (counts[s] + 2) for s in sorted(counts)}


def probability(row, mapping):
    # Predetermined fallback for scores absent in the calibration data.
    return mapping.get(row.score, row.score / 100)


def calibration(rows, mapping):
    bins = [[] for _ in range(10)]
    squared = 0.0
    if not rows:
        raise ValueError("no observations")
    for row in rows:
        prob = probability(row, mapping)
        if not 0 <= prob <= 1:
            raise ValueError("invalid probability")
        squared += (prob - row.hold_required) ** 2
        bins[min(int(prob * 10), 9)].append((prob, row.hold_required))
    summary = []
    for i, bucket in enumerate(bins):
        if bucket:
            n = len(bucket)
            summary.append({"bin": i, "n": n, "predicted": sum(p for p, _ in bucket) / n,
                            "observed": sum(y for _, y in bucket) / n})
    ece = sum(b["n"] * abs(b["observed"] - b["predicted"]) for b in summary) / len(rows)
    return {"brier": squared / len(rows), "ece10": ece, "bins": summary}


def action(prob, thresholds):
    low, high = thresholds
    if not 0 <= prob <= 1 or not 0 <= low <= high <= 100:
        raise ValueError("invalid probability or cutoffs")
    if prob < low / 100:
        return "allow"
    return "review" if prob < high / 100 else "deny"


def rate(k, n):
    """Wilson score interval with z=1.95996, conditional on a fixed policy."""
    if type(k) is not int or type(n) is not int or not 0 <= k <= n:
        raise ValueError("invalid counts")
    if not n:
        return {"count": k, "total": n, "value": None, "wilson95": None}
    z = 1.959963984540054
    p = k / n
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    half = z * sqrt((p * (1 - p) + z * z / (4 * n)) / n) / scale
    interval = [0.0 if k == 0 else center - half, 1.0 if k == n else center + half]
    return {"count": k, "total": n, "value": p, "wilson95": interval}


def evaluate(rows, mapping, thresholds):
    if not rows:
        raise ValueError("no observations")
    matrix = {label: {"allow": 0, "review": 0, "deny": 0} for label in ("hold", "eligible")}
    for row in rows:
        label = "hold" if row.hold_required else "eligible"
        matrix[label][action(probability(row, mapping), thresholds)] += 1
    hold, eligible = matrix["hold"], matrix["eligible"]
    fs, fd = hold["allow"], eligible["deny"]
    reviews = hold["review"] + eligible["review"]
    counts = {"false_safe": fs, "false_deny": fd, "review": reviews}
    points = sum(COST[k] * v for k, v in counts.items())
    return {"cutoffs_pct": list(thresholds), "n": len(rows), "matrix": matrix,
            "false_safe": rate(fs, sum(hold.values())), "false_deny": rate(fd, sum(eligible.values())),
            "hold_among_allowed": rate(fs, fs + eligible["allow"]),
            "review": rate(reviews, len(rows)), "coverage": rate(len(rows) - reviews, len(rows)),
            "error_among_decided": rate(fs + fd, len(rows) - reviews), "loss_hundredths": points,
            "loss_per_request": points / (100 * len(rows)),
            "within_budget": 100 * reviews <= MAX_REVIEW_PERCENT * len(rows)}


def select(rows, mapping):
    if any(row.split != "select" for row in rows):
        raise ValueError("selection split required")
    grid = [evaluate(rows, mapping, p) for p in POLICIES]
    best = min((r for r in grid if r["within_budget"]),
               key=lambda r: (r["loss_hundredths"], r["false_safe"]["count"],
                              r["review"]["count"], r["cutoffs_pct"]))
    return best["cutoffs_pct"], grid


def shift(matrix, prevalence):
    if not 0 <= prevalence <= 1:
        raise ValueError("invalid prevalence")
    h, e = matrix["hold"], matrix["eligible"]
    nh, ne = sum(h.values()), sum(e.values())
    if not nh or not ne:
        raise ValueError("both classes required")
    mistaken = prevalence * h["allow"] / nh
    allowed = mistaken + (1 - prevalence) * e["allow"] / ne
    return {"prevalence": prevalence, "false_safe_population": mistaken,
            "false_deny_population": (1 - prevalence) * e["deny"] / ne,
            "hold_among_allowed": mistaken / allowed if allowed else None,
            "review": prevalence * h["review"] / nh + (1 - prevalence) * e["review"] / ne}


def report(rows):
    parts = separate(rows)
    mapping = fit(parts["calibrate"])
    locked, grid = select(parts["select"], mapping)
    test = parts["test"]
    final = evaluate(test, mapping, locked)
    return {"version": 1, "synthetic": True, "seeds": list(SEEDS), "sizes": {s: len(v) for s, v in parts.items()},
            "cost_hundredths": COST, "review_budget_pct": MAX_REVIEW_PERCENT,
            "risk_by_raw_score": {str(k): v for k, v in mapping.items()}, "selection": grid,
            "test": final, "raw": calibration(test, {}), "calibrated": calibration(test, mapping),
            "shift": [shift(final["matrix"], value) for value in (.01, .10, .25, .50, .75)]}


def replay(case_id, rows, result):
    row = next((row for row in rows if row.correlation_id == case_id), None)
    if not row or row.split != "test":
        raise ValueError("expected a test fixture ID")
    mapping = result["risk_by_raw_score"]
    risk = mapping.get(str(row.score), row.score / 100)
    cutoffs = result["test"]["cutoffs_pct"]
    return {"correlation_id": row.correlation_id, "tool": row.tool, "raw_pct": row.score,
            "hold_required": row.hold_required, "estimated_risk": risk, "cutoffs_pct": cutoffs,
            "decision": action(risk, cutoffs)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New directory for report.json and index.html")
    parser.add_argument("--budget-gate", action="store_true", help="Exit 1 if held-out review load exceeds budget")
    parser.add_argument("--case", help="Replay a single test ID, e.g. fixture-1600")
    args = parser.parse_args(argv)
    rows = fixtures()
    result = report(rows)
    try:
        view = replay(args.case, rows, result) if args.case else result["test"]
        if args.out:
            from view import render
            args.out.mkdir()
            (args.out / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
            (args.out / "index.html").write_text(render(result), encoding="utf8")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(view, indent=2, allow_nan=False))
    return int(args.budget_gate and not result["test"]["within_budget"])


if __name__ == "__main__":
    raise SystemExit(main())
