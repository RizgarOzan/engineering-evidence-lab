# SignalLens

[![Screenshot of synthetic trace comparison](../gallery/signallens.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/signallens-astra/demo.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/signallens-astra/demo.html) · [Project index](../README.md)

**Can a faster tool-call path be a regression?** This small Python case study compares two retry policies against 24 labelled, synthetic scenarios. Open `demo.html` locally for the recorded comparison. Use the checkbox to isolate failures, then expand any case to inspect the attempt timelines and its replay command.

## Reproduce

Tested with Python 3.12.16 using the standard library. No external requests, credentials, packages, or setup required. Run from this directory.

```sh
python3 -B -m unittest -v
python3 -B signallens.py
python3 -B signallens.py --profile regressed --case throttle
python3 -B signallens.py --profile regressed --html demo.html --json comparison.json
```

The first two commands should exit 0. The two explicitly regressed commands should exit 1. The latter still writes both artifacts. Invalid arguments and failures of the baseline oracle exit 2. Use the default stable profile for a passing check, and run the deliberate mutation as a negative control.

## Recorded result

| Policy | Labelled cases | Contract violations by case |
| --- | ---: | ---: |
| Stable | 24 | 0 |
| Regressed | 24 | 3 |

The only policy change treats rate limiting as terminal. It breaks `throttle`, `two-throttles` and `mixed-recovery`. In `throttle`, the stable runner receives the first response after 4 simulated ms, waits 20 ms, then receives a valid result after another 15 ms. The mutated runner exits after 4 ms with an unresolved rate limit. A latency-only check would reward that failure. All times here are simulated. The recorded results describe the fixture suite only.

## Engineering walkthrough

1. **Specify the contract.** Each case defines a tool, a sequence of synthetic responses, expected attempt outcomes, and a separate terminal result. A denial can be the correct result. The oracle rejects a needless retry even if it eventually succeeds.
2. **Advance a controlled clock.** Each call consumes at most 100 simulated ms. At most three attempts share a 250 ms budget, including 20 ms and 40 ms backoff. A response arriving exactly on its deadline is accepted. A retry that cannot start within the remaining budget is skipped.
3. **Validate on the boundary.** The parser admits a single `state` field with one of two allowed values. Duplicate keys, nonstandard constants, malformed JSON, unexpected fields and invalid types produce bounded error labels. Only fixed symbols and timing metadata reach the trace. The input body is discarded. A synthetic marker test checks JSON, HTML and console output for leakage.
4. **Correlate and replay.** Each logical fixture has a stable correlation ID across both runs. Unique run and child span IDs distinguish the two timelines. Replaying one case keeps its original correlation ID. IDs are defined by fixture order within this version of the suite.
5. **Verify independently.** The baseline must satisfy the labelled contract before a candidate can receive a result. Tests cover exact waits, cross-run identity, recovery, malformed output, redaction, permission denials, replay and exit codes. The JSON includes per-case traces and a nearest-rank p95 computed from simulated durations.

## Files

- `signallens.py` contains the fixture suite, mock runner, schema checks, oracle and CLI.
- `view.py` renders an offline report from the measured fixture output. The page has no scripts or external assets.
- `test_signallens.py` and `tests.txt` contain the executable checks and their latest output.
- `comparison.json`, `demo.html` and `demo.txt` capture the same deliberate mutation run.

## Limits and next exercise

This is an offline simulator with fixed read-only tool responses. It uses a local trace format. It has no OpenTelemetry exporter, live model, production traffic, Android or iOS SDK integration, remote collector, or hosted deployment. The example mutation demonstrates what the local checks catch. A real system would need an adapter and explicit handling of untrusted traces, payload retention, partial failures and clock differences. The HTML was checked through generated markup and CLI tests. Visual and browser interaction testing remain separate.

**Exercise.** Add a 429 response with a retry-after delay longer than the remaining budget. First write a failing case proving that no extra tool call starts. Then implement the policy, update the timing assertions, and explain why retrying a tool that writes to an external service needs an idempotency guarantee.
