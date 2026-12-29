-- Every time is UTC text of one fixed width, such as 2027-01-09T19:00:00.000000+00:00.

CREATE TABLE members (
    id            TEXT PRIMARY KEY,             -- M-101
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    general_area  TEXT NOT NULL,
    password      TEXT NOT NULL,                -- salt and scrypt hash, never the password
    profile       TEXT NOT NULL
) STRICT;

CREATE TABLE sessions (
    token_hash  TEXT PRIMARY KEY,               -- a hash of the cookie, never the cookie
    member_id   TEXT NOT NULL REFERENCES members,
    ends_at     TEXT NOT NULL
) STRICT;

CREATE TABLE notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,       -- 12, shown as N-12
    member_id  TEXT NOT NULL REFERENCES members,
    type       TEXT NOT NULL,
    item       TEXT NOT NULL,
    record     TEXT NOT NULL,
    text       TEXT NOT NULL,
    sent_at    TEXT NOT NULL,
    read       INTEGER NOT NULL CHECK (read IN (0, 1))
) STRICT;
CREATE INDEX notifications_by_member ON notifications (member_id, id);

CREATE TABLE items (
    id               INTEGER PRIMARY KEY,       -- 1001
    display_code     TEXT NOT NULL UNIQUE,      -- EQ-1001
    owner_id         TEXT NOT NULL REFERENCES members,
    name             TEXT NOT NULL,
    category         TEXT NOT NULL,
    description      TEXT NOT NULL,
    accessories      TEXT NOT NULL,             -- a JSON list
    condition_notes  TEXT NOT NULL,
    general_area     TEXT NOT NULL,
    pickup_address   TEXT NOT NULL,
    time_zone        TEXT NOT NULL,             -- America/Detroit
    state            TEXT NOT NULL CHECK (state IN
        ('In service', 'Awaiting inspection', 'Maintenance', 'Missing', 'Retired')),
    paused           INTEGER NOT NULL CHECK (paused IN (0, 1)),
    borrow_now       INTEGER NOT NULL CHECK (borrow_now IN (0, 1)),
    windows_added    INTEGER NOT NULL,          -- so that W-3 is never used twice
    blocks_added     INTEGER NOT NULL,
    told             INTEGER NOT NULL           -- how many activity entries people were told about
) STRICT;

-- From here on, everything belongs to one item. R-1 is counted per item, so the key is both.

CREATE TABLE availability (
    item_id  INTEGER NOT NULL REFERENCES items,
    id       TEXT NOT NULL,                     -- W-1 or B-1
    kind     TEXT NOT NULL CHECK (kind IN ('window', 'owner block')),
    "start"  TEXT NOT NULL,
    "end"    TEXT NOT NULL,
    PRIMARY KEY (item_id, id),
    CHECK ("start" < "end")
) STRICT;

CREATE TABLE reservations (
    item_id            INTEGER NOT NULL REFERENCES items,
    id                 TEXT NOT NULL,           -- R-1
    borrower_id        TEXT NOT NULL REFERENCES members,
    kind               TEXT NOT NULL CHECK (kind IN ('Borrow now', 'Book for later')),
    "start"            TEXT NOT NULL,
    "end"              TEXT NOT NULL,
    blocked_until      TEXT NOT NULL,
    pickup_deadline    TEXT NOT NULL,
    approval_deadline  TEXT,
    pickup_code        TEXT,
    wrong_code_tries   INTEGER NOT NULL,
    state              TEXT NOT NULL CHECK (state IN
        ('Pending', 'Confirmed', 'Fulfilled', 'Declined', 'Cancelled', 'Expired')),
    end_reason         TEXT,
    PRIMARY KEY (item_id, id),
    CHECK ("start" < "end"),
    CHECK ((state IN ('Declined', 'Cancelled', 'Expired')) = (end_reason IS NOT NULL)),
    CHECK (state NOT IN ('Confirmed', 'Fulfilled') OR pickup_code IS NOT NULL)
) STRICT;

CREATE TABLE loans (
    item_id            INTEGER NOT NULL REFERENCES items,
    id                 TEXT NOT NULL,           -- L-1
    reservation_id     TEXT NOT NULL,
    picked_up_at       TEXT NOT NULL,
    due_at             TEXT NOT NULL,
    return_claimed_at  TEXT,
    closed_at          TEXT,
    state              TEXT NOT NULL CHECK (state IN
        ('Active', 'Return claimed', 'Disputed', 'Returned', 'Lost')),
    PRIMARY KEY (item_id, id),
    FOREIGN KEY (item_id, reservation_id) REFERENCES reservations,
    UNIQUE (item_id, reservation_id),                                   -- BR-07
    CHECK ((state IN ('Returned', 'Lost')) = (closed_at IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX one_open_loan ON loans (item_id) WHERE closed_at IS NULL;   -- BR-05

CREATE TABLE checks (
    item_id      INTEGER NOT NULL REFERENCES items,
    id           TEXT NOT NULL,                 -- C-1
    loan_id      TEXT,
    moment       TEXT NOT NULL,
    accessories  TEXT NOT NULL,
    notes        TEXT NOT NULL,
    passed       INTEGER,
    PRIMARY KEY (item_id, id),
    FOREIGN KEY (item_id, loan_id) REFERENCES loans
) STRICT;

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
) STRICT;

CREATE TABLE activity (
    item_id  INTEGER NOT NULL REFERENCES items,
    id       INTEGER NOT NULL,                  -- 1, 2, 3, ... for this item
    at       TEXT NOT NULL,
    who      TEXT NOT NULL,
    what     TEXT NOT NULL,
    record   TEXT NOT NULL,
    PRIMARY KEY (item_id, id)
) STRICT;

CREATE TABLE first_results (
    item_id  INTEGER NOT NULL REFERENCES items,
    actor    TEXT NOT NULL,
    key      TEXT NOT NULL,                     -- the request key
    asked    TEXT NOT NULL,
    status   INTEGER NOT NULL,
    body     TEXT NOT NULL,                     -- the first answer, word for word
    PRIMARY KEY (item_id, actor, key)
) STRICT;

CREATE TABLE reminders_sent (
    item_id  INTEGER NOT NULL REFERENCES items,
    type     TEXT NOT NULL,
    record   TEXT NOT NULL,
    PRIMARY KEY (item_id, type, record)
) STRICT;

CREATE TABLE listing_keys (                     -- listing makes the item, so its key stands apart
    actor    TEXT NOT NULL,
    key      TEXT NOT NULL,
    asked    TEXT NOT NULL,
    item_id  INTEGER NOT NULL REFERENCES items,
    PRIMARY KEY (actor, key)
) STRICT;

CREATE TABLE demo_clock (now TEXT NOT NULL) STRICT;     -- one row, and only with --demo

PRAGMA user_version = 1;
