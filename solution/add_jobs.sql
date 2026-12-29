-- Adds the queue to a shard of Challenge 13, once. A new shard has it already, from shard.sql.
BEGIN;
CREATE TABLE jobs (
    item_id    INTEGER NOT NULL REFERENCES items,
    kind       TEXT NOT NULL CHECK (kind IN ('look', 'email')),
    number     INTEGER NOT NULL,
    due        TIMESTAMPTZ NOT NULL,
    tries      INTEGER NOT NULL DEFAULT 0,
    try_after  TIMESTAMPTZ NOT NULL DEFAULT now(),
    error      TEXT,
    PRIMARY KEY (item_id, kind, number)
);
CREATE INDEX jobs_by_time ON jobs (kind, due);
CREATE TABLE arriving.jobs (LIKE jobs);
INSERT INTO jobs (item_id, kind, number, due) SELECT id, 'look', 0, wake_at FROM items WHERE wake_at IS NOT NULL;
ALTER TABLE items DROP COLUMN wake_at;                  -- the job says it now
ALTER TABLE arriving.items DROP COLUMN wake_at;
COMMIT;
