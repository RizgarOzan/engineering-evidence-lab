"""Offline contract checks for tool-call traces. Costs are synthetic milliseconds."""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

TOOLS = ("inventory.read", "ticket.read", "delivery.read")
OUTCOMES = ("ready", "missing")
PAYLOADS = {
    "ok": '{"state":"ready"}',
    "missing": '{"state":"missing"}',
    "wrong_type": '{"state":true}',
    "bad_json": '{"state":',
    "invalid": '{"state":"unknown"}',
    "extra": '{"state":"ready","comment":"private"}',
    "dupe": '{"state":"missing","state":"ready"}',
    "array": '["ready"]',
    "null": "null",
    "nan": '{"state":NaN}',
}
RETRYABLE = ("rate_limit", "unavailable", "timeout")
FAULTS = (*RETRYABLE, "denied", "bad_request")
MAX_TRIES = 3
TIMEOUT = 100
RUN_BUDGET = 250


@dataclass(frozen=True)
class Case:
    slug: str
    tool: str
    # Synthetic response symbol + time until the simulated response arrives.
    script: tuple[tuple[str, int], ...]
    expected: tuple[str, ...]
    terminal: str


def fixtures() -> tuple[Case, ...]:
    rows = [
        ("clean", (("ok", 10),), ("ready",), "ready"),
        ("not-found", (("missing", 15),), ("missing",), "missing"),
        ("deadline-equal", (("ok", 100),), ("ready",), "ready"),
        ("deadline-exceeded", (("ok", 101), ("ok", 20)), ("timeout", "ready"), "ready"),
        ("throttle", (("rate_limit", 4), ("ok", 15)), ("rate_limit", "ready"), "ready"),
        ("two-throttles", (("rate_limit", 4), ("rate_limit", 3), ("missing", 7)),
         ("rate_limit", "rate_limit", "missing"), "missing"),
        ("service-recovery", (("unavailable", 7), ("ok", 20)), ("unavailable", "ready"), "ready"),
        ("mixed-recovery", (("unavailable", 8), ("rate_limit", 9), ("ok", 17)),
         ("unavailable", "rate_limit", "ready"), "ready"),
        ("refused", (("denied", 8), ("ok", 2)), ("denied",), "denied"),
        ("invalid-request", (("bad_request", 5), ("ok", 2)), ("bad_request",), "bad_request"),
        ("refused-after-timeout", (("ok", 500), ("denied", 10)), ("timeout", "denied"), "denied"),
        ("retry-cap", (("unavailable", 1),) * 3 + (("ok", 1),), ("unavailable",) * 3, "unavailable"),
        ("time-budget", (("ok", 120),) * 3, ("timeout", "timeout"), "budget_exhausted"),
        ("partial-budget", (("unavailable", 90), ("unavailable", 85), ("ok", 80)),
         ("unavailable", "unavailable", "timeout"), "budget_exhausted"),
        ("malformed-after-retry", (("unavailable", 10), ("bad_json", 3)), ("unavailable", "bad_json"), "bad_json"),
        ("input-exhausted", (("unavailable", 10),), ("unavailable",), "fixture_exhausted"),
    ]
    for symbol in ("wrong_type", "invalid", "extra", "dupe", "array", "null", "nan", "bad_json"):
        outcome = "bad_json" if symbol in ("dupe", "nan", "bad_json") else "bad_schema"
        rows.append((symbol.replace("_", "-"), ((symbol, 7), ("ok", 4)), (outcome,), outcome))
    return tuple(Case(name, TOOLS[i % len(TOOLS)], steps, expected, status)
                 for i, (name, steps, expected, status) in enumerate(rows))


def _reject(_value):
    raise ValueError("invalid JSON")


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("repeated field")
        obj[key] = value
    return obj


def classify(body: str) -> str:
    """Allow only a fixed result vocabulary. Never return untrusted body text."""
    if type(body) is not str or len(body) > 4096:
        return "bad_schema"
    try:
        data = json.loads(body, object_pairs_hook=_unique, parse_constant=_reject)
    except (ValueError, RecursionError):
        return "bad_json"
    if type(data) is dict and set(data) == {"state"} and data["state"] in OUTCOMES:
        return data["state"]
    return "bad_schema"


def replay(case: Case, profile: str, correlation: int, side: str = "candidate") -> dict:
    """A single root with a child per attempt. No prompts, headers or bodies leave this function."""
    if profile not in ("stable", "regressed") or case.tool not in TOOLS or side not in ("candidate", "baseline"):
        raise ValueError("unsupported profile or tool")
    if type(correlation) is not int or correlation < 1:
        raise ValueError("invalid correlation number")
    run_id = f"{side}-{profile}-{correlation:03}"
    parent = f"{run_id}/root"
    events, now, status = [], 0, "fixture_exhausted"
    for attempt, (symbol, latency) in enumerate(case.script, start=1):
        if symbol not in PAYLOADS and symbol not in FAULTS:
            raise ValueError("unknown fixture step")
        if type(latency) is not int or latency < 0:
            raise ValueError("invalid fixture latency")
        started = now
        allowance = min(TIMEOUT, RUN_BUDGET - now)
        now += min(latency, allowance)
        if latency > allowance:
            status = "timeout"
        elif symbol in FAULTS:
            status = symbol
        else:
            status = classify(PAYLOADS[symbol])
        event = dict(span_id=f"{run_id}/{attempt}", parent_id=parent, attempt=attempt,
                     start_ms=started, end_ms=now, outcome=status, backoff_ms=0)
        events.append(event)
        if status not in RETRYABLE or (profile == "regressed" and status == "rate_limit"):
            break
        if now >= RUN_BUDGET:
            status = "budget_exhausted"
            break
        if attempt == MAX_TRIES:
            break
        delay = 20 * (2 ** (attempt - 1))
        if now + delay >= RUN_BUDGET:
            status = "budget_exhausted"
            break
        if attempt == len(case.script):
            status = "fixture_exhausted"
            break
        event["backoff_ms"] = delay
        now += delay
    return dict(run_id=run_id, correlation_id=f"fixture-{correlation:03}", root_span_id=parent,
                tool=case.tool, elapsed_ms=now, retries=max(0, len(events)-1),
                status=status, spans=events)


def judge(case: Case, trace: dict) -> list[str]:
    errors = []
    if tuple(span["outcome"] for span in trace["spans"]) != case.expected:
        errors.append("attempt_sequence")
    if trace["status"] != case.terminal:
        errors.append("terminal_status")
    return errors


def compare(profile="regressed", slug=None):
    pairs = []
    for index, case in enumerate(fixtures(), start=1):
        if slug is not None and slug != case.slug:
            continue
        baseline = replay(case, "stable", index, "baseline")
        candidate = replay(case, profile, index)
        before, after = judge(case, baseline), judge(case, candidate)
        if before:
            raise RuntimeError(f"baseline failed fixture {case.slug}")
        pairs.append(dict(case=case.slug, expected=case.expected, terminal=case.terminal,
                          baseline=baseline, candidate=candidate, violations=after))
    if not pairs:
        raise ValueError("no matching case")
    totals = {}
    for side in ("baseline", "candidate"):
        elapsed = sorted(pair[side]["elapsed_ms"] for pair in pairs)
        totals[side] = dict(retries=sum(pair[side]["retries"] for pair in pairs),
                            p95_simulated_ms=elapsed[math.ceil(len(pairs)*.95)-1])
    return dict(schema=1, profile=profile, clock="simulated_ms", cases=len(pairs),
                regressions=sum(bool(pair["violations"]) for pair in pairs), totals=totals, pairs=pairs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["stable", "regressed"], default="stable")
    parser.add_argument("--case", choices=[case.slug for case in fixtures()])
    parser.add_argument("--json", type=Path, help="save the complete comparison trace")
    parser.add_argument("--html", type=Path, help="save a self-contained HTML comparison")
    args = parser.parse_args(argv)
    try:
        report = compare(args.profile, args.case)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.html:
        from view import render
        args.html.write_text(render(report), encoding="utf-8")
    print(f"{args.profile} | {report['cases']} cases | {report['regressions']} regressions")
    for pair in report["pairs"]:
        if not args.case and not pair["violations"]:
            continue
        print(f"  {pair['case']}: {', '.join(pair['violations']) or 'pass'}")
        for side in ("baseline", "candidate"):
            trace = pair[side]
            print(f"    {side} / {trace['tool']}: " +
                  " -> ".join(s["outcome"] for s in trace["spans"]) +
                  f" [{trace['status']}, {trace['elapsed_ms']} simulated ms]")
    return int(report["regressions"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
