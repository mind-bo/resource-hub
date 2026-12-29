-- Everything the product must remember. Times are moments (TIMESTAMPTZ), so the database compares and
-- orders them as moments, whatever zone they came in.

CREATE EXTENSION btree_gist;                    -- lets one GiST index hold a number and a period, see reservations

CREATE TABLE counters (                         -- the last number given out. Its row is locked until the commit,
    name  TEXT PRIMARY KEY,                     -- so numbers appear in their own order, and none is lost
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

CREATE TABLE notifications (
    member_id  TEXT NOT NULL REFERENCES members,
    id         INTEGER NOT NULL,                -- 12, shown as N-12: counted for each member
    type       TEXT NOT NULL,
    item       TEXT NOT NULL,
    record     TEXT NOT NULL,
    text       TEXT NOT NULL,
    sent_at    TIMESTAMPTZ NOT NULL,
    read       BOOLEAN NOT NULL,
    PRIMARY KEY (member_id, id)
);

CREATE TABLE sign_in_tries (                    -- shared by all copies, or three copies would allow three times as many
    who    TEXT PRIMARY KEY,                    -- the email, and the address that the visitor comes from
    tries  TIMESTAMPTZ[] NOT NULL
);

CREATE TABLE items (
    id               INTEGER PRIMARY KEY,       -- 1001
    display_code     TEXT NOT NULL UNIQUE,      -- EQ-1001
    owner_id         TEXT NOT NULL REFERENCES members,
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
    told             INTEGER NOT NULL,          -- how many activity entries people were told about
    name_folded      TEXT NOT NULL,             -- without capitals, for searching
    area_folded      TEXT NOT NULL,
    wake_at          TIMESTAMPTZ                -- the next moment at which time alone changes something, or NULL
);
CREATE INDEX items_by_area  ON items (area_folded, id);                                 -- nearby first
CREATE INDEX items_by_owner ON items (owner_id, id);                                    -- My equipment, Activity
CREATE INDEX items_by_zone  ON items (time_zone);                                       -- which zones are there?
CREATE INDEX items_to_wake  ON items (wake_at) WHERE wake_at IS NOT NULL;               -- the sweep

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
    borrower_id        TEXT NOT NULL REFERENCES members,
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
    PRIMARY KEY (item_id, id)
);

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

CREATE TABLE listing_keys (                     -- listing makes the item, so its key stands apart
    actor    TEXT NOT NULL,
    key      TEXT NOT NULL,
    asked    TEXT NOT NULL,
    item_id  INTEGER NOT NULL REFERENCES items,
    PRIMARY KEY (actor, key)
);

-- Only with --demo.
CREATE TABLE demo_clock (id INTEGER PRIMARY KEY CHECK (id = 1), now TIMESTAMPTZ NOT NULL);      -- one row at most
CREATE SEQUENCE demo_codes START 4821;          -- pickup codes must differ, and nobody goes by their order
