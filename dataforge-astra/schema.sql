-- One source offset maps to one immutable delivery. Bad payloads with valid
-- envelopes also get an offset, so they cannot block later valid input.
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS receipts (
    source TEXT NOT NULL, pos INTEGER NOT NULL CHECK(pos > 0),
    raw TEXT NOT NULL, event_id TEXT, version INTEGER, fetched INTEGER,
    status INTEGER, size INTEGER,
    outcome TEXT NOT NULL CHECK(outcome IN ('accepted','duplicate','conflict','invalid')),
    reason TEXT, PRIMARY KEY(source,pos),
    CHECK((reason IS NOT NULL) = (outcome IN ('invalid','conflict'))),
    CHECK(outcome = 'invalid' OR
          (event_id IS NOT NULL AND version IS NOT NULL AND fetched IS NOT NULL
            AND status IS NOT NULL AND size IS NOT NULL))
) WITHOUT ROWID;
CREATE UNIQUE INDEX IF NOT EXISTS one_version
    ON receipts(source,event_id,version) WHERE outcome = 'accepted';
CREATE TABLE IF NOT EXISTS canonical (
    source TEXT NOT NULL, event_id TEXT NOT NULL, version INTEGER NOT NULL,
    pos INTEGER NOT NULL, fetched INTEGER NOT NULL, status INTEGER NOT NULL,
    size INTEGER NOT NULL, PRIMARY KEY(source,event_id),
    FOREIGN KEY(source,pos) REFERENCES receipts(source,pos)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS checkpoints (
    source TEXT PRIMARY KEY, contiguous INTEGER NOT NULL CHECK(contiguous >= 0)
) WITHOUT ROWID;
-- Malformed envelopes have no trustworthy position. A second message with a
-- changed body at an existing position must never overwrite the first one.
CREATE TABLE IF NOT EXISTS rejected (
    raw TEXT PRIMARY KEY, reason TEXT NOT NULL
) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS quarantine AS
    SELECT raw,reason FROM receipts WHERE reason IS NOT NULL
    UNION ALL SELECT raw,reason FROM rejected;
PRAGMA user_version=1;
COMMIT;
