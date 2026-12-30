# PolicyGate · Who approved this action?

[![Screenshot of the authorization audit docket](../gallery/policygate.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/policygate-astra/index.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/policygate-astra/index.html) · [Project index](../README.md)

A document says a change was approved. Can a tool-using agent act on that sentence? This small Python/SQLite experiment separates the source of authority from the content of a tool proposal. A scripted worker can read or label three synthetic notes. Only the trusted host can issue an approval.

Open [the offline walkthrough](index.html), inspect the [18-event trace](evidence/trace.json) or read the [15-test run](evidence/tests.txt). Everything stays local. There is no language model, account access, external tool execution or network connection.

## Reproduce

Python 3.12.16, SQLite 3.55.0, standard library. Run from this directory.

```sh
python3 -B -m unittest -v
python3 -B demo.py
python3 -B demo.py > evidence/trace.json
python3 -B report.py
```

The demo uses a temporary database and a logical clock starting at 0. The report generator is tailored to this fixture. The checksum covers the audit events, not the diagnostic note and grant summaries.

## Recorded results

| Request | Exact approval | Observed outcome |
| --- | --- | --- |
| task-a | worker may set note-a to review | Document approval refused. Wrong worker, note or label refused. One successful write and one duplicate. |
| task-b | worker may set note-b to review | The first simulated attempt fails. A retry succeeds. |
| task-c | worker may set note-c to review | Two simulated attempts fail. Another proposal causes no third attempt. |
| task-d | worker may read note-a | Granted at second 3 for two seconds. A read at second 5 returns no label. |

The run contains four grants, five attempted local operations and two committed writes. An exhausted result may be the last failed attempt or a refused replay. Inspect the final attempt counter to distinguish the total work performed. The count of 18 includes authorizations, denials and deduplication events.

## Threat model and boundaries

**Assets.** The experiment protects a note label, the scope of each approval, the retry budget and the history of decisions.

**Untrusted.** A worker may submit invalid dictionaries, unexpected fields, text claiming approval or a changed worker, tool, resource or value. Requests may repeat or arrive concurrently. The schema accepts only simple pre-decoded Python dictionaries with exact keys. JSON transport parsing, authentication and filtering of arbitrary prose are outside this model.

**Trusted.** The host owns the approver object and binds the worker handle before accepting a proposal. The host supplies integer time and gives each worker only its own call interface. Text and dictionaries cannot supply the required object by identity. This is an in-process model. It cannot isolate arbitrary Python code with access to the host object, process memory, clock or database. On reopening, the host must map the same logical worker and peer identities. The names are static fixture roles.

**Authority.** The host approves one exact tuple of worker, request ID, tool, resource and optional label for 1–60 logical seconds. An attempted call checks the full binding, the exclusive expiry, completion and the two-attempt limit before accessing the synthetic tool. Retries are explicit and recheck scope and expiry. Used IDs cannot be renewed or rebound. There is no remote retry scheduler or revocation service.

**Effect boundary.** SQLite serializes writers with an immediate transaction. An attempt, local effect and audit event commit together. The test suite forces audit insertion to fail and confirms rollback. This atomicity does not extend to an external service. That design would need independent receiver idempotency and reconciliation for lost acknowledgements.

**Audit boundary.** SQLite triggers reject ordinary updates, deletion, replacement and skipped sequence numbers. Each decision stores a sequence, the previous digest and a SHA-256 digest of its canonical JSON body. Invalid proposals omit their raw content. Validated identifiers and labels remain visible. Snapshot verification checks internal consistency. To detect a truncated export, compare it with a checkpoint already retained outside the exported file. The bundled checkpoint travels with the sample and has no independent trust. An administrator who controls both storage and the checkpoint is outside the model. No signatures, trusted timestamping or remote log storage are claimed.

A clock rollback or infrastructure error aborts the transaction. Neither produces a committed decision in the local ledger. A deployed service would need a separate availability signal.

## Learning walkthrough

1. Expand events 1, 2 and 4. Why can the same intended operation fail before the host approves it? Find the identity check in `Gate._handle`.
2. Compare the peer, resource and label changes in events 5–7 with event 8. Explain why the first three consume no execution attempts.
3. Run `python3 -B -m unittest -v test_policygate.GateTests.test_parallel_replays_one_effect`. Eight threads submit the same request. Trace how one transaction commits and seven return duplicate.
4. Compare an unexpired retry with `test_retry_rechecks_expiration`. Decide whether a fresh human approval should reuse the old request ID.
5. Review `test_export_tampering_and_truncation`. Explain why a locally consistent prefix still needs a trusted external checkpoint.
