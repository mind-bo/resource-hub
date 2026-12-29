-- The views database: ready lines for the lists that people read. All of it is made from the events and the shards, so all of it
-- can be thrown away and made again. Nothing here decides anything, and no pickup code, address or name of a person is in it.

CREATE TABLE counters (name TEXT PRIMARY KEY, last INTEGER NOT NULL);
INSERT INTO counters VALUES ('views are not complete', 0);                      -- so a new one is not read before it is filled

CREATE TABLE items (                            -- one line per item: search and My equipment
    item_id           INTEGER PRIMARY KEY,
    version           INTEGER NOT NULL,         -- the last event that it knows of
    good_until        TIMESTAMPTZ,              -- then time alone may change what is true here. Whoever looks later asks the shard
    owner_id          TEXT NOT NULL,
    time_zone         TEXT NOT NULL,
    category          TEXT NOT NULL,
    name_folded       TEXT NOT NULL,
    area_folded       TEXT NOT NULL,
    listed            BOOLEAN NOT NULL,         -- not Retired
    ready             BOOLEAN NOT NULL,
    open_to_requests  BOOLEAN NOT NULL,
    line              JSONB NOT NULL,           -- what a search shows
    calendar          JSONB NOT NULL,           -- what My equipment shows besides
    warning           TEXT
);
CREATE INDEX items_by_area  ON items (area_folded, item_id) WHERE listed;
CREATE INDEX items_by_owner ON items (owner_id, item_id);
CREATE INDEX items_by_zone  ON items (time_zone);                                    -- which zones are there?

CREATE TABLE free (                             -- one row per period in which an item is free: search by time and next free slot
    item_id    INTEGER NOT NULL,
    time_zone  TEXT NOT NULL,
    during     TSTZRANGE NOT NULL
);
CREATE INDEX free_by_item ON free (item_id);
CREATE INDEX free_by_time ON free USING gist (during);

CREATE TABLE borrowings (                       -- one line per open request, reservation or loan: My borrowing and Incoming requests
    item_id      INTEGER NOT NULL,
    record       TEXT NOT NULL,                 -- R-1 or L-1
    owner_id     TEXT NOT NULL,
    borrower_id  TEXT NOT NULL,
    state        TEXT NOT NULL,
    line         JSONB NOT NULL,
    warning      TEXT,
    PRIMARY KEY (item_id, record)
);
CREATE INDEX borrowings_by_borrower ON borrowings (borrower_id);
CREATE INDEX borrowings_by_owner    ON borrowings (owner_id);

CREATE TABLE history (                          -- the activity history, one line per event. It was in people until Challenge 16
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
