# Research Audit

[![Screenshot of the research reproducibility report](../gallery/research.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/research-audit-astra/evidence/report.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/research-audit-astra/evidence/report.html) · [Project index](../README.md)

When two runs disagree, first ask whether they measured the same thing. This offline Python tool checks experiment provenance and metric compatibility before calculating a tolerance decision. A missing metric cannot silently shrink the denominator.

[Offline report](evidence/report.html) · [17 recorded CLI results](evidence/cli.jsonl) · [Machine-readable decisions](evidence/cases.json) · [15 tests](evidence/tests.txt) · [Turkish walkthrough](WALKTHROUGH.tr.md)

## Reproduce

Tested with Python 3.12.16 on Linux x86_64. Uses only the standard library and a local filesystem supporting hard links. No network, GPU or external account required. Run from this directory.

```sh
python -B -m unittest -v
python -B demo.py --out rerun
```

Open rerun/report.html locally. The demo runs the actual CLI as child processes in a temporary object store. One test regenerates the baseline, HTML, JSON and JSONL files in a separate directory and compares their bytes against the recorded evidence. Keep LF line endings on toy.py because it is hashed as bytes.

To persist your own copy of the measured baseline and check it against its source, run the following.

```sh
python -B audit.py record evidence/baseline.json
ID=70cbfc445594fa68e4b8b93d410300df99b55cd662ce1ec20bccac1160fbeadf
python -B audit.py verify "$ID" --source toy.py
python -B audit.py compare "$ID" "$ID" policy.json
```

The last command is a self-comparison smoke test. The demo separately computes the measurement twice. For a different record, use the ID printed by record. Supply `--store DIRECTORY` before the subcommand to change the default runs/ directory. Save the expected run and policy digests separately so later verification has a trusted reference.

## What was measured

[The fixture](toy.py) uses seed 41 to produce 16 unique integer sensor observations. The upper median offset from eight calibration rows is seven ticks. Eight held-out residuals alternate in magnitude between one and two ticks, giving a measured mean absolute error of 1.5 ticks and maximum error of 2. The second calculation produces the same snapshot ID. All other scenarios deliberately alter a copy to exercise the auditor. These are synthetic checks, with no AI performance measurement.

| Scenario | Expected and observed status | CLI exit |
|---|---|---:|
| Exact replay and a separate boundary injection at 1.520 | pass | 0 |
| Mean error deliberately changed to 1.521 | drift | 1 |
| Missing metric, changed unit or changed configuration | incompatible | 2 |
| Duplicate metric, cross-split input copy or altered manifest | invalid | 3 |

For each metric the permitted absolute difference is `atol + rtol × abs(baseline)`, inclusive. The [policy](policy.json) gives mean absolute error a limit of 0.005 + 0.01 × 1.5 = 0.020 ticks. Maximum error has zero tolerance. Metric values and tolerances are decimal strings with at most 16 integer and 12 fractional digits. Fraction arithmetic gives exact comparisons, including at the boundary. Error values in reports are rational strings, so 1/50 means 0.02. A policy change gets a different digest.

## Snapshot and comparison contract

1. **Validate.** Schema 1 requires an integer seed, a nonempty flat configuration of string, boolean or integer values, a source SHA-256, a complete data list and a nonempty metric list. The [baseline](evidence/baseline.json) is an example. Extra keys, duplicate JSON keys, floating-point literals, ambiguous metric names and unsupported versions fail closed.
2. **Check splits.** Every sample needs a unique ID, a train or test label, a nonempty integer feature vector and an integer target. Identical features are refused both within and across splits, even after relabeling. Both partitions must be present.
3. **Store.** SHA-256 of each canonical configuration and data list is included in the manifest. A second SHA-256 of the whole manifest becomes its file name. Canonical JSON sorts keys, uses compact ASCII escapes and ends with one LF. Array order and numeric string spelling are preserved. Seed, data, configuration, source and measured outputs all participate in identity. A flushed temporary file is hard-linked into place without replacing an existing object. An identical replay is idempotent. A conflicting file at that address is rejected.
4. **Verify.** Recompute the content digest, parse the object again and rebuild derived hashes. Optionally verify a supplied runner file with `--source`. Without that argument, the source digest is only a declaration. Comparing two snapshots rechecks both objects and their declared source, data order, seed, configuration, metric names and units. Any mismatch suppresses numeric scoring.
5. **Decide.** A compatible pair passes only if all policy checks pass. The command writes a JSON object to stdout, with the statuses above for valid CLI invocations. Bad command syntax is handled by argparse separately.

## Boundaries

This is a small local, append-only application interface. A filesystem owner can still edit or delete objects. The digest detects changes against a known ID and provides no signature, authorship or guarantee that the measurements came from the declared code. There is no directory fsync, distributed locking protocol or hostile-filesystem defense. The store keeps full input rows in plaintext and expects trusted small files. Use only synthetic inputs for this example.

Exact vector checks cannot detect near-duplicates, subject overlap or semantic leakage. They can be too strict for repeated real observations. The source hash covers one runner file, with no environment or dependency capture. The comparison deliberately blocks different source revisions and changed configurations, so a cross-version study needs a separate policy. A tolerance verdict is not a statistical inference or evidence of safety.
