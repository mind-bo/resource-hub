-- The people database: who there is, who is signed in, and which numbers are given out. Nothing here belongs to one item.
-- Times are moments (TIMESTAMPTZ), so the database compares and orders them as moments, whatever zone they came in.

CREATE TABLE counters (                         -- the last number given out. Its row is locked until the commit,
    name  TEXT PRIMARY KEY,                     -- so numbers appear in their own order
    last  INTEGER NOT NULL
);
INSERT INTO counters VALUES ('items', 1000), ('members', 100);

CREATE TABLE members (
    id            TEXT PRIMARY KEY,             -- M-101
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    general_area  TEXT NOT NULL,
    password      TEXT NOT NULL,                -- salt and scrypt hash, never the password
    profile       TEXT NOT NULL
);

CREATE TABLE sessions (
    token_hash  TEXT PRIMARY KEY,               -- a hash of the cookie, never the cookie
    member_id   TEXT NOT NULL REFERENCES members,
    ends_at     TIMESTAMPTZ NOT NULL
);

CREATE TABLE sign_in_tries (                    -- shared by all copies, or three copies would allow three times as many
    who    TEXT PRIMARY KEY,                    -- the email, and the address that the visitor comes from
    tries  TIMESTAMPTZ[] NOT NULL
);

CREATE TABLE listing_keys (                     -- which number belongs to this request key? The item itself is in a shard
    actor    TEXT NOT NULL,
    key      TEXT NOT NULL,
    asked    TEXT NOT NULL,
    item_id  INTEGER NOT NULL,
    PRIMARY KEY (actor, key)
);

CREATE TABLE history (                          -- the activity history, made from the events. The originals are in the shards
    item_id      INTEGER NOT NULL,
    number       INTEGER NOT NULL,              -- of the event, and so of the line
    at           TIMESTAMPTZ NOT NULL,
    who          TEXT NOT NULL,
    what         TEXT NOT NULL,
    record       TEXT NOT NULL,
    owner_id     TEXT NOT NULL,                 -- these two may read it
    borrower_id  TEXT,
    time_zone    TEXT NOT NULL,
    asked_by     TEXT,                          -- whose request caused it
    PRIMARY KEY (item_id, number)
);
CREATE INDEX history_by_owner    ON history (owner_id, at, item_id, number);
CREATE INDEX history_by_borrower ON history (borrower_id, at, item_id, number) WHERE borrower_id IS NOT NULL;
CREATE INDEX history_by_asker    ON history (asked_by);

-- Only with --demo.
CREATE TABLE demo_clock (id INTEGER PRIMARY KEY CHECK (id = 1), now TIMESTAMPTZ NOT NULL);      -- one row at most
CREATE SEQUENCE demo_codes START 4821;          -- pickup codes must differ, and nobody goes by their order
