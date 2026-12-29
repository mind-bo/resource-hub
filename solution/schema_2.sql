-- From version 1 to version 2: what search, the lists and the sweep ask for.
-- casefold() is Python's str.casefold, lent to SQLite by Database.

ALTER TABLE items ADD COLUMN name_folded TEXT NOT NULL DEFAULT '';      -- without capitals, for searching
ALTER TABLE items ADD COLUMN area_folded TEXT NOT NULL DEFAULT '';
ALTER TABLE items ADD COLUMN wake_at TEXT;      -- the next moment at which time alone changes something, or NULL

UPDATE items SET name_folded = casefold(name), area_folded = casefold(general_area),
                 wake_at = '2000-01-01T00:00:00.000000+00:00';      -- long ago: the first sweep opens every item once

CREATE INDEX items_by_area  ON items (area_folded);                 -- nearby first
CREATE INDEX items_by_owner ON items (owner_id);                    -- My equipment, Incoming requests, Activity
CREATE INDEX items_by_zone  ON items (time_zone);                   -- which zones are there?
CREATE INDEX items_to_wake  ON items (wake_at) WHERE wake_at IS NOT NULL;               -- the sweep
CREATE INDEX reservations_by_borrower ON reservations (borrower_id, "start");           -- My borrowing, Activity
CREATE INDEX reservations_that_block  ON reservations (item_id, blocked_until)          -- search by time
    WHERE state IN ('Confirmed', 'Fulfilled');

PRAGMA user_version = 2;
