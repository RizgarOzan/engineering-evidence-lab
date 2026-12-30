# FrameCheck · Detect a desync that disappears

[![Screenshot of tick comparison and the divergent timeline](../gallery/framecheck.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/framecheck-astra/index.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/framecheck-astra/index.html) · [Project index](../README.md)

Two runs of the same deterministic simulation finish with checksum `632c3f148b0ddb09`. Did they agree along the way? Open [the offline inspector](index.html) and choose ticks 2, 4 and 8.

This C++20 companion to [Lockstep Tactics](https://github.com/RizgarOzan/lockstep-tactics) compares *two separately recorded runs*. The existing engine can already replay a single recording, verify its checksums and name the first divergent state field. FrameCheck uses those capabilities to distinguish a harmless input discrepancy, a period of state divergence and a later recovery. A final-hash comparison would pass this experiment.

## Reproduced observation

The fixture generator [record.cpp](record.cpp) calls the original engine using seed 73. The [recorded table](evidence/timeline.tsv) came from the engine-linked inspector on Linux x86-64 using GCC 14.2.0.

| Tick | Commands | Verified state |
| --- | --- | --- |
| 2 | One extra attack references a missing actor, unit 888 | Same checksum. The engine ignores the command. |
| 4 | Unit 1 attacks missing target 90 in A and 91 in B | `unit#1.target_id: 90 vs 91` |
| 5–7 | Both inputs are empty | The stored target still differs after the attack order clears. |
| 8 | Both issue the same move | Target IDs reset and checksums rejoin. |
| 12 | No commands | Same final checksum. |

The divergence is intentional, caused by different recorded inputs. This scenario demonstrates a diagnostic blind spot in checking only the last hash. It does not demonstrate nondeterminism in the game.

## Run without the game

A C++20 compiler, Make and Python 3 are sufficient. Use the project directory as the working directory.

```sh
make check
.build/framecheck fixtures/baseline.replay fixtures/candidate.replay
```

The second command writes tab-separated rows and deliberately exits **1**. Exit **0** means equal command streams and recorded checksums, **1** means the pair differs, **2** means invalid input, incomparable runs or an engine verification error. Errors go to stderr without a partial table. Tick numbers begin at 1 and command indices begin at 0.

The standalone build checks structure and compares recorded values. It cannot identify the underlying state field or tell which side of a mismatched checksum is corrupt. Two identically corrupted files can compare equal in this mode.

## Recompute every checksum with Lockstep

Use the original engine from [commit 3737c2c](https://github.com/RizgarOzan/lockstep-tactics/commit/3737c2c1ff73806b1b683c9e3303e4a6342f6c82) in a separate directory. No engine sources or assets are bundled. The linked build needs only the core headers, world.cpp and replay.cpp. This session used those files from the pinned revision in a temporary build tree.

```sh
git clone https://github.com/RizgarOzan/lockstep-tactics.git ../lockstep-tactics-fc
git -C ../lockstep-tactics-fc checkout --detach 3737c2c1ff73806b1b683c9e3303e4a6342f6c82
make LOCKSTEP=../lockstep-tactics-fc report
make LOCKSTEP=../lockstep-tactics-fc sanitize
python3 -B profile_run.py
node check_view.mjs
```

The report target runs both test suites, re-records the pair in memory for a byte-for-byte golden check, then rebuilds the HTML and TSV. The optional command `python3 -B fixtures.py` intentionally overwrites all four fixtures from the built recorder. Run this only when updating the example. Use `.build/engine-check fixtures/baseline.replay fixtures/corrupt.replay` to see [the rejection at tick 12](evidence/rejected.log).

## Design boundaries

- Version 1 is read as bounded newline-terminated text. Each run needs 1–100,000 ticks, 16 hex digits per checksum, at most 256 commands per tick and 250,000 overall. Both traces must share a seed and tick count. Each row must fit the 256-byte input buffer. The inspector restricts players to 0 or 1, orders to 0–2 and coordinates to 0–15. This deliberately accepts a subset of the upstream parser's syntax.
- A strict numeric parser rejects overflow, signed inputs, extra tokens and trailing bytes. The engine-linked build advances two worlds and checks the recorded checksum of each world independently before comparing them. The first differing command field and state field are retained per tick. Input order is significant in the comparison even if the engine normalizes it.
- Streams, vectors and arrays own their storage through RAII. The comparison buffers both traces and its output so a corrupt final frame cannot leave a plausible partial report. Space scales with ticks, command count and output length. Checksum equality is a diagnostic signal, not proof of identical state or authenticity.
- [Test log](evidence/test.log) includes 7 standalone tests and 8 engine-linked tests, with malformed-input subcases. [AddressSanitizer and UndefinedBehaviorSanitizer](evidence/sanitizer.log) passed the 8 linked tests. LeakSanitizer could not operate in this environment, so leak detection was disabled. The recorder was built normally.
- [Benchmark](evidence/benchmark.log) measures the whole process on a deliberately quiet scenario with a maximum of one command per tick per trace. Seven timed runs, one warm-up and 5,000 paired ticks gave median costs of 1.45 µs per pair standalone and 9.89 µs with the engine. These include process startup, file reads and formatting. They are local observations, unsuitable for predicting interactive latency or production throughput.
- The offline viewer uses native HTML buttons and a keyboard-operable range input. [Node checks](evidence/viewer.log) exercise event handling against a minimal DOM substitute. A subsequent live Chromium QA pass on 31 December 2026 rendered the published report and selected tick 8, verifying equal checksums and the rejoin state. No Qt, CMake, or multi-platform builds were tested; the hosted report is static, not the engine running in a browser.

## Candidate walkthrough

1. Start at tick 12. Explain how two run histories can end with the same state. Then show why the extra command at tick 2 did not change state.
2. Compare the changed input at tick 4 with the unchanged inputs at tick 5. A past command can leave state behind after its order clears.
3. Explain why binary search over the predicate “are the checksums equal here?” can fail for this pair. Equality returns after tick 7. The predicate is not monotonic.
4. Run the corrupt fixture in both modes and explain the difference between disagreement and independent validation. Then change the resetting move to tick 9 in a scratch copy and predict the extra drift row before regenerating fixtures.
