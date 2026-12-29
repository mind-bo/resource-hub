-- One shard: a part of the items, each with everything about it. All shards have these same tables.

CREATE EXTENSION btree_gist;                    -- lets one GiST index hold a number and a period, see reservations

CREATE TABLE buckets (                          -- the buckets that this shard has. A bucket is an item number modulo 1000
    bucket     INTEGER PRIMARY KEY,
    moving_to  INTEGER                          -- the shard that it was given to, until that one has it. NULL: it is ours
);

CREATE TABLE counters (                         -- how many events each member caused in this shard, see replica.py and gather.py
    name  TEXT PRIMARY KEY,
    last  INTEGER NOT NULL
);

CREATE TABLE items (
    id               INTEGER PRIMARY KEY,       -- 1001
    display_code     TEXT NOT NULL UNIQUE,      -- EQ-1001
    owner_id         TEXT NOT NULL,
    name             TEXT NOT NULL,
    category         TEXT NOT NULL,
    description      TEXT NOT NULL,
    accessories      TEXT[] NOT NULL,
    condition_notes  TEXT NOT NULL,
    general_area     TEXT NOT NULL,
    pickup_address   TEXT NOT NULL,
    time_zone        TEXT NOT NULL,             -- America/Detroit
    state            TEXT NOT NULL CHECK (state IN
        ('In service', 'Awaiting inspection', 'Maintenance', 'Missing', 'Retired')),
    paused           BOOLEAN NOT NULL,
    borrow_now       BOOLEAN NOT NULL,
    windows_added    INTEGER NOT NULL,          -- so that W-3 is never used twice
    blocks_added     INTEGER NOT NULL,
    told             INTEGER NOT NULL,          -- the last event that people were told about, see notifier.py
    name_folded      TEXT NOT NULL,             -- without capitals, for searching
    area_folded      TEXT NOT NULL
);
CREATE INDEX items_by_area  ON items (area_folded, id);                                 -- nearby first
CREATE INDEX items_by_owner ON items (owner_id, id);                                    -- My equipment, Activity
CREATE INDEX items_by_zone  ON items (time_zone);                                       -- which zones are there?

-- From here on, everything belongs to one item. R-1 is counted per item, so the key is both.

CREATE TABLE availability (
    item_id  INTEGER NOT NULL REFERENCES items,
    id       TEXT NOT NULL,                     -- W-1 or B-1
    kind     TEXT NOT NULL CHECK (kind IN ('window', 'owner block')),
    "start"  TIMESTAMPTZ NOT NULL,
    "end"    TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (item_id, id),
    CHECK ("start" < "end")
);

CREATE TABLE reservations (
    item_id            INTEGER NOT NULL REFERENCES items,
    id                 TEXT NOT NULL,           -- R-1
    borrower_id        TEXT NOT NULL,
    kind               TEXT NOT NULL CHECK (kind IN ('Borrow now', 'Book for later')),
    "start"            TIMESTAMPTZ NOT NULL,
    "end"              TIMESTAMPTZ NOT NULL,
    blocked_until      TIMESTAMPTZ NOT NULL,
    pickup_deadline    TIMESTAMPTZ NOT NULL,
    approval_deadline  TIMESTAMPTZ,
    pickup_code        TEXT,
    wrong_code_tries   INTEGER NOT NULL,
    state              TEXT NOT NULL CHECK (state IN
        ('Pending', 'Confirmed', 'Fulfilled', 'Declined', 'Cancelled', 'Expired')),
    end_reason         TEXT,
    place              TEXT,                    -- which of the borrower's three places it has, see places in people.sql
    PRIMARY KEY (item_id, id),
    CHECK ("start" < "end"),
    CHECK ((state IN ('Declined', 'Cancelled', 'Expired')) = (end_reason IS NOT NULL)),
    CHECK (state NOT IN ('Confirmed', 'Fulfilled') OR pickup_code IS NOT NULL),
    -- BR-04: no two Confirmed or Fulfilled reservations of one item may block the same moment. Asked at the commit.
    CONSTRAINT one_promise_at_a_time EXCLUDE USING gist (item_id WITH =, tstzrange("start", blocked_until) WITH &&)
        WHERE (state IN ('Confirmed', 'Fulfilled')) DEFERRABLE INITIALLY DEFERRED
);
CREATE INDEX reservations_by_borrower ON reservations (borrower_id, "start");           -- My borrowing, Activity
CREATE INDEX reservations_that_block  ON reservations (item_id, blocked_until)          -- search by time
    WHERE state IN ('Confirmed', 'Fulfilled');

CREATE TABLE loans (
    item_id            INTEGER NOT NULL REFERENCES items,
    id                 TEXT NOT NULL,           -- L-1
    reservation_id     TEXT NOT NULL,
    picked_up_at       TIMESTAMPTZ NOT NULL,
    due_at             TIMESTAMPTZ NOT NULL,
    return_claimed_at  TIMESTAMPTZ,
    closed_at          TIMESTAMPTZ,
    state              TEXT NOT NULL CHECK (state IN
        ('Active', 'Return claimed', 'Disputed', 'Returned', 'Lost')),
    PRIMARY KEY (item_id, id),
    FOREIGN KEY (item_id, reservation_id) REFERENCES reservations,
    UNIQUE (item_id, reservation_id),                                   -- BR-07
    CHECK ((state IN ('Returned', 'Lost')) = (closed_at IS NOT NULL))
);
CREATE UNIQUE INDEX one_open_loan ON loans (item_id) WHERE closed_at IS NULL;   -- BR-05

CREATE TABLE checks (
    item_id      INTEGER NOT NULL REFERENCES items,
    id           TEXT NOT NULL,                 -- C-1
    loan_id      TEXT,
    moment       TEXT NOT NULL,
    accessories  TEXT[] NOT NULL,
    notes        TEXT NOT NULL,
    passed       BOOLEAN,
    PRIMARY KEY (item_id, id),
    FOREIGN KEY (item_id, loan_id) REFERENCES loans
);

CREATE TABLE issues (
    item_id           INTEGER NOT NULL REFERENCES items,
    id                TEXT NOT NULL,            -- I-1
    type              TEXT NOT NULL CHECK (type IN ('damage', 'loss', 'dispute')),
    loan_id           TEXT,
    owner_account     TEXT,
    borrower_account  TEXT,
    outcome           TEXT,
    settled_by        TEXT,
    PRIMARY KEY (item_id, id),
    FOREIGN KEY (item_id, loan_id) REFERENCES loans
);

CREATE TABLE activity (
    item_id  INTEGER NOT NULL REFERENCES items,
    id       INTEGER NOT NULL,                  -- 1, 2, 3, ... for this item
    at       TIMESTAMPTZ NOT NULL,
    who      TEXT NOT NULL,
    what     TEXT NOT NULL,
    record   TEXT NOT NULL,
    event    JSON,                              -- the same for others, see events.py. It waits here until Kafka has it. Then NULL
    PRIMARY KEY (item_id, id)
);
CREATE INDEX activity_waiting ON activity (item_id, id) WHERE event IS NOT NULL;        -- small, for few wait

CREATE TABLE first_results (
    item_id  INTEGER NOT NULL REFERENCES items,
    actor    TEXT NOT NULL,
    key      TEXT NOT NULL,                     -- the request key
    asked    TEXT NOT NULL,
    status   INTEGER NOT NULL,
    body     TEXT NOT NULL,                     -- the first answer, word for word
    PRIMARY KEY (item_id, actor, key)
);

CREATE TABLE reminders_sent (
    item_id  INTEGER NOT NULL REFERENCES items,
    type     TEXT NOT NULL,
    record   TEXT NOT NULL,
    PRIMARY KEY (item_id, type, record)
);

CREATE TABLE notifications (                    -- N-1 is counted per item too. The member is in another database
    item_id    INTEGER NOT NULL REFERENCES items,
    id         INTEGER NOT NULL,
    member_id  TEXT NOT NULL,
    type       TEXT NOT NULL,
    item       TEXT NOT NULL,
    record     TEXT NOT NULL,
    text       TEXT NOT NULL,
    sent_at    TIMESTAMPTZ NOT NULL,
    read       BOOLEAN NOT NULL,
    PRIMARY KEY (item_id, id)
);
CREATE INDEX notifications_by_member ON notifications (member_id, sent_at, item_id, id);

CREATE TABLE jobs (                             -- work that may happen a little later, see jobs.py
    item_id    INTEGER NOT NULL REFERENCES items,
    kind       TEXT NOT NULL CHECK (kind IN ('look', 'email')),
    number     INTEGER NOT NULL,                -- of the notice to send. 0 for a look: an item has one at most
    due        TIMESTAMPTZ NOT NULL,            -- when it should be done, by the clock of the product
    tries      INTEGER NOT NULL DEFAULT 0,
    try_after  TIMESTAMPTZ NOT NULL DEFAULT now(),      -- no worker takes it before that, by the clock of this database
    error      TEXT,                            -- why the last try failed
    PRIMARY KEY (item_id, kind, number)
);
CREATE INDEX jobs_by_time ON jobs (kind, due);

CREATE TABLE processes (                        -- the story of each reservation, from the request to the place given back. See workflow.py
    item_id  INTEGER NOT NULL REFERENCES items,
    id       TEXT NOT NULL,                     -- R-1, whose story it is
    step     TEXT NOT NULL,                     -- what it waits for now. When to look again is in jobs
    PRIMARY KEY (item_id, id)
);

-- Rows that come from another shard wait here, where no question looks, until their bucket is ours. See move_items.py.
CREATE SCHEMA arriving;
CREATE TABLE arriving.items (LIKE items);
CREATE TABLE arriving.availability (LIKE availability);
CREATE TABLE arriving.reservations (LIKE reservations);
CREATE TABLE arriving.loans (LIKE loans);
CREATE TABLE arriving.checks (LIKE checks);
CREATE TABLE arriving.issues (LIKE issues);
CREATE TABLE arriving.activity (LIKE activity);
CREATE TABLE arriving.first_results (LIKE first_results);
CREATE TABLE arriving.reminders_sent (LIKE reminders_sent);
CREATE TABLE arriving.notifications (LIKE notifications);
CREATE TABLE arriving.jobs (LIKE jobs);
CREATE TABLE arriving.processes (LIKE processes);
