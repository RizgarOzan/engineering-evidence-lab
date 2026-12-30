# QueueFoundry · Failed notification redrive

[![Screenshot of the crash replay and process timeline](../gallery/queuefoundry.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/queuefoundry-astra/index.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/queuefoundry-astra/index.html) · [Project index](../README.md)

What happens if a worker dies **after** a provider has accepted a notification but **before** the queue records success?

This standalone Python/SQLite model explores the [failed-message redrive gap in insider-notification](https://github.com/RizgarOzan/insider-notification/blob/main/docs/DETAILS.md). The existing Go service already has retries and lease fencing. This experiment keeps the original notification immutable and gives an operator a single explicit chance to requeue a failed notification while preserving its provider key. The experiment uses a synthetic fixture and two isolated databases. Nothing connects to the service or sends a real notification.

Open [the recorded timeline](index.html) directly in a browser. Expand or collapse each event to inspect what each worker knows. The [raw trace](evidence/demo.json) and [test output](evidence/tests.txt) are included.

## Reproduce

Verified with Python 3.12.16 and SQLite 3.55.0 on Linux. Standard library only. From this directory run

```sh
python3 -B -m unittest -v
python3 -B demo.py
python3 -B demo.py > evidence/demo.json
python3 -B timeline.py
```

The demo creates temporary databases and deletes them on exit. A child deliberately exits with code 42 after a provider commit. The parent checks that exit code, opens the databases again and continues. The timestamps use a virtual clock, so an apparent 16-second run takes no real sleeps. The CLI returns zero on a normal rehearsal. The timeline generator is specific to this fixture.

## Recorded experiment

| Logical second | Action | Durable observation |
| --- | --- | --- |
| 0–1 | Approve twice, claim once | One job for the source ID |
| 2 | Simulate a temporary failure | Retry becomes due at 4 |
| 4 | Child claims generation 2, commits mock receipt and exits | Queue still says running |
| 14 | New worker observes expiry and claims generation 3 | Same provider key, existing receipt |
| 15–16 | Submit a simulated stale update, then a valid completion | Stale update rejected, job succeeded |

There were three grants, two calls to the provider simulator and one durable simulated receipt. This demonstrates at-least-once processing with provider-side deduplication under the stated assumptions. A real provider could ignore keys or expire them, allowing duplicate sends. A final crash may leave a dead job with a receipt. Reconcile it before considering any further action.

## Process crash under a real SQLite write lock

Run `python3 -B process_recovery.py` for a separate three-worker experiment. Read the [captured JSON](evidence/process-recovery.json) alongside [the test assertions](test_process_recovery.py). Worker PIDs vary. The original two-database demonstration above remains unchanged.

1. **Worker A** claims generation 1 and commits a receipt in the receiver database. A test-only audit hook pauses the actual queue acknowledgement transaction after it writes success, before commit.
2. **Worker B** attempts `BEGIN IMMEDIATE` with zero lock wait. It observes `SQLITE_BUSY` on the queue database and independently reads the committed receipt in the receiver database. Only then does the coordinator kill A. On Linux the captured exit code is −9 (SIGKILL).
3. **Worker B** reopens the queue and sees running with no committed success. At logical second 9 there is no grant. At second 10 it claims generation 2, then stalls.
4. **Worker C** claims generation 3 at second 20. Replaying the original source ID creates no additional receipt. While C's grant is live, B submits a late permanent failure with its own generation 2 token. The write is rejected. C commits success at second 22.

The 11-test suite includes three groups of checks over this single process experiment. Five further runs yielded the same JSON after removing PIDs. Pipe handshakes and process joins have ten-second timeouts. Lease time is injected rather than tied to scheduling or sleeps. OS process death and SQLite contention are real. The receiver is a local simulator. The test does not cover power loss, host failure or cross-machine delivery.

## API and invariants

- `Failure(source, channel, payload_ref, status="failed")` is an immutable, validated fixture. References must identify immutable content. The model trusts the caller's failure status. It stores opaque identifiers, no destination or message body.
- `Queue(path).approve(job, now)` authorizes one redrive per source. Identical approval returns false even after completion. Changed metadata under the same key raises an error. The operator action is a local API call with no authentication layer.
- `claim(now)` chooses the oldest eligible job, breaking ties by source ID. SQLite serializes writers with `BEGIN IMMEDIATE`. Each operation gets a fresh connection. Work occurs outside the transaction. Every committed transition appends history in that same transaction.
- `record(lease, now, event)` accepts heartbeat, success, transient or permanent events. The current generation must still be running with a deadline strictly greater than now. A heartbeat renews the ten-second grant. Temporary failures wait two then four seconds. Permanent failures and exhaustion finish dead. Each claim consumes one of three grants, including crashes. Recovery is lazy on the next claim.
- `Provider(path).deliver(job)` writes a unique source ID to an independent SQLite file. A duplicate returns false. A changed reference or channel fails. A generation number must never be used as the provider key.
- `inspect(source)` returns job state and audit events. A job's due value means availability while ready, deadline while running and is ignored in terminal states.

## Scope and next steps

The tests include eight simultaneous callers through independent connections, a real child-process exit, a forced audit failure, retry exhaustion, lease boundaries and stale acknowledgements. They are functional concurrency checks. No Go race detector, load benchmark, real delivery, Linux package, live deployment or distributed consensus was tested. A Go compiler was unavailable in the execution environment.

This model assumes a trusted shared nondecreasing clock, immutable references and durable provider keys. SQLite serializes all writers and the simple inspection call also acquires a write transaction. For a Go/PostgreSQL integration, validate the original failed row and operator authorization inside a transaction, enforce a unique redrive source, use database time and row locks, retain the original provider key, and add reconciliation for unknown outcomes. Run parallel claim tests against the real database and the Go race detector before making Go-specific claims.

## Five-minute interview drill

1. Change the crash point to before delivery. Which database will be empty at recovery, and why should the final count stay one?
2. Remove the generation check temporarily. Predict how the delayed permanent error at second 15 can invalidate the current worker. Run the tests and restore the check.
3. Explain why the provider must deduplicate by source even when the SQL lease is perfect. A fence protects local state, while a remote side effect can outlive a lease.
4. Trace the third expired grant. How could a job be dead even after delivery? Design an operator lookup that reconciles a receipt without dispatching again.
