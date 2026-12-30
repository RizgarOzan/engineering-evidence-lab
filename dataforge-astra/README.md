# DataForge

[![Screenshot of the ingestion reconciliation ledger](../gallery/dataforge.jpg)](https://rizgarozan.github.io/engineering-evidence-lab/dataforge-astra/evidence/run.html)

[Live demo](https://rizgarozan.github.io/engineering-evidence-lab/dataforge-astra/evidence/run.html) · [Project index](../README.md)

What happens if a crawl feed sends offset 3 before 2, reuses a version with different content, or crashes after updating its cursor? DataForge is an offline Python/SQLite reference implementation for these three failure modes. The checked-in evidence uses only synthetic input.

**Start with [the audit report](evidence/run.html)** (download and open offline), [raw measurements](evidence/run.json), [15 test results](evidence/tests.txt) or [the Turkish walkthrough](WALKTHROUGH.tr.md).

## Reproduce

Tested on Linux x86_64 with Python 3.12.16 and SQLite 3.55.0. Standard library only. Use a fresh database in a writable directory. These commands assume the project root.

```sh
python -B -m unittest -v
python -B dataforge.py scratch.sqlite ingest sample.jsonl --batch-size 2
python -B dataforge.py scratch.sqlite ingest sample.jsonl
python -B dataforge.py scratch.sqlite check
python -B demo.py --rows 100000 --seed 37 --out rerun
python -B render.py rerun/run.json
```

The nine-line [sample](sample.jsonl) deliberately includes malformed JSON. Its first pass includes one exact replay. All nine lines become replays on the second pass. See [sample output](evidence/sample.txt). The checker opens an existing database read-only, returns 1 on projection or cursor drift and 0 on agreement. Inspect gaps and quarantine separately. Consistency alone does not mean the input was complete or valid.

The demo generates a new temporary database and JSONL file, runs the import twice, checks counts and projections, compares query plans, then removes its temporary files. Pass `--write-jsonl fresh.jsonl` to keep input in a new file. Use positive multiples of 40. Render the resulting JSON to open the report without a server.

## Contract and design

A delivery is one UTF-8 line. The envelope contains a source and positive, one-based offset. Source and event identifiers are ASCII letters, digits, dot, dash or underscore, up to 96 characters. Version starts at 1. The fetched field is nonnegative Unix seconds. Status is 100–599 and bytes is nonnegative. Integers must fit a signed SQLite integer. Unknown keys, duplicate JSON keys, boolean numbers and invalid payloads go to quarantine.

```json
{"source":"eu","offset":1,"event_id":"page-1","version":1,"fetched":1700000001,"payload":{"status":200,"bytes":2400}}
```

```text
JSONL -> parse -> no trustworthy position or mutated offset -> rejected ──┐
               -> receipts(source, pos) -> invalid or conflict ──────────┴-> quarantine view
                  |                    -> duplicate, retain provenance
                  |                    -> accepted -> canonical(source, event_id)
                  +-> highest consecutive position -> checkpoints(source)
```

- **Delivery identity.** Source and offset are immutable. Matching text after stripping line terminators is a replay. At the same offset even a whitespace change is an offset conflict. Rejected raw strings are stored once. This policy requires immutable source messages.
- **Version identity.** A partial unique index permits one accepted row per source, event ID and version. At a new offset the same version and values are a duplicate. A difference in fetched time, status or size is a conflict. The first accepted version payload wins, so conflicting inputs arriving in a different order can change the winner. A larger version always supersedes a smaller one regardless of timestamp.
- **Restart.** One immediate transaction commits receipts, rejections, projections and affected cursors together per batch. A cursor covers every settled position, including quarantined deliveries with trustworthy envelopes. A missing position stops it even when newer data is already visible. Producers can restart at cursor + 1 or replay the file. Corrections require a fresh offset and, for an accepted event, a higher version. There is no external source acknowledgement protocol.
- **Audit.** In a separate read snapshot, SQL ranks accepted versions, compares expected and actual canonical rows in both directions with EXCEPT and recalculates every cursor independently. A changed projected row produces two differences. For unique positive positions, a row number equal to its position means no earlier gap. The check trusts receipts and cannot detect a coordinated rewrite of all stored state.
- **Quality.** Unique inputs equal unique position receipts plus distinct rejected raw texts. The valid percentage excludes quarantined inputs and includes semantic duplicates. Exact replays are outside the denominator. It is undefined on empty input.

Find original evidence for a current row with this query.

```sql
SELECT c.source, c.event_id, c.version, c.pos, r.raw
FROM canonical c JOIN receipts r USING(source)
WHERE c.pos = r.pos AND c.source = 'a' AND c.event_id = 'item';
```

## Recorded local run

Seed 37 shuffled groups of 20 deliveries across two sources. Each group retains order internally so a repeated version and the following collision have a predictable winner. A newer version carries an earlier timestamp. Alternating groups introduce schema drift or a bad payload. Both sources finished without gaps at 50,000. The first pass accepted 85,000 versions, observed 5,000 semantic duplicates, 5,000 conflicts and 5,000 invalid rows. This left **80,000 current records** and 10,000 quarantined inputs. The second pass recognized all 100,000 deliveries as replays. Both checks agreed with the expected state.

First pass took 2.475 s (about 40,400 input rows/s) and replay took 0.898 s. These are single local measurements including file reads and commits, excluding input generation and reconciliation. An aggregate over EU 503 responses returned 1,380 records and 37,287,226 bytes under both plans. The baseline used the primary key's source prefix. The experimental index on source, status, fetched and size covered the filter and aggregate. Median warm reads were 1.656 ms and 0.075 ms, respectively. See run.json for parameters, SQLite EXPLAIN QUERY PLAN output and all nine samples per condition after one warm-up. The index is added after ingestion only in the experiment. This comparison excludes write overhead, extra storage and cold reads.

## Engineering boundaries and next tests

The process-death test exits a real child after checkpoint update and before commit. Two independent connections also race on identical offsets. SQLite serializes writers and waits up to ten seconds for a lock. There is no automatic retry loop. A failed batch rolls back and the caller can rerun. The v1 bootstrap migration is transactional and failure-tested. There is no downgrade command.

Only SQLite was exercised. No PostgreSQL server, cloud deployment, orchestrator, broker or external data was used. Before extrapolating, port the constraints and upserts to PostgreSQL, lock touched stream rows in a stable order, test conflicting writers under a real server and repeat using EXPLAIN (ANALYZE, BUFFERS). Then measure latency, storage and peak memory under skew and repeated writes. dbt, Dagster, ClickHouse, Compose and a live dashboard remain outside the tested slice. The file reader assumes bounded UTF-8 lines, persistence retains raw inputs, and fixture generation holds a group list in memory. Review privacy, retention and input-size controls before accepting outside data.
