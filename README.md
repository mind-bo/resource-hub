# Challenge 7 — Pagination

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,945 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-06-caching`. Next: `challenge-08-observability`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

The PRD measures speed with 100,000 items and 1 million past reservations. So the first thing you write in this challenge is `fill.py`, which makes such a file in 18 seconds. Then ask the program from Challenge 6 for its first page, before anything is in its cache:

| Challenge 6, on 100,000 items | Time |
|---|---|
| One search, which opens the desk of every item | 30 seconds |
| One sweep, which should run every 10 seconds | 95 seconds |

And the answer to that search would be a list of 98,400 items. Nobody reads that, and a phone could not show it.

It is not only search. "My borrowing", "My equipment", "Incoming requests" and "Activity" open every item too, to find the few that belong to one person. The cache cannot help with any of this. It makes the second visit fast, and here the first one never ends.

Two ideas solve it. **Send one page at a time**, and **let the database find the lines**, so that the program never looks at an item that is not on the page. Both sound easy, and each hides a trap. Pages get slow and wrong if you number them. And a database knows only what was saved, while our deadlines count from the moment they pass, saved or not.

## Product

Long lists show 20 lines, and a button **Show more** that adds the next 20 below. You stay where you are. If the next lines cannot be loaded, the page says so beside the button, and what you have stays. Whoever opens an item from a long result and goes back finds the same lines, at the same place. No other screen or rule changes.

| List | Comes in pages? | Order |
|---|---|---|
| Explore and every search | yes | items in your general area first, then the others; the oldest listing first |
| My equipment | yes | the newest listing first, so that what you just listed is on the first page |
| Notifications | yes | the newest first |
| Activity: the log, and the history of one item | yes | the newest first |
| Activity: "Past lending and borrowing" | yes | what started last comes first |
| My borrowing, Incoming requests, the operator's disputes | no | their lines go away by themselves: a request is answered or expires within 24 hours |

The routes stay, with one more parameter, and a new shape for the answer. `GET /api/past` is new, because two long lists cannot share one `after`:

```
GET /api/items?available_now=true                    200 {"lines": [... 20 items], "next": "near,1157"}
GET /api/items?available_now=true&after=near,1157    200 {"lines": [... 20 items], "next": "near,1313"}
...                                                  200 {"lines": [... the rest], "next": null}
GET /api/items?after=near,x                          422 {"refused": "That is not a place in this list."}
```

`after` goes with `/api/items`, `/api/equipment`, `/api/notifications`, `/api/activity`, `/api/past` and `/api/items/{code}/activity`. A program sends back what it got as `next`, and never makes one up.

### The strict rules

**"No repeats or gaps" (FR-11).** A person walks through a list, and meanwhile the list changes. This is what we promise, for one walk with the same filters:

| An item that, during the walk ... | is shown |
|---|---|
| fits the search all the time | exactly once |
| is added, or begins to fit | at most once: yes if its place is still ahead, no if the reader has passed it |
| stops fitting | at most once: yes if its page was read before that, no if after |
| is moved to another area by its owner | once, twice or not at all |

Every line that is shown was right when its page was read. The last row is the one exception, and it has a reason. "Near you" is part of the order, so an owner who edits the area moves the item to another place in the list. Everything else in the order is a number that never changes.

**A page is as true as the desk (BR-08).** A search answers as if every desk had been opened at that moment, also for a deadline that passed a second ago and that no sweep has saved. As in Challenge 6, a search may be up to five seconds old, and it never decides (BR-14).

**An old file keeps everything.** The program changes a file from Challenge 5 or 6 to the new form when it starts, completely or not at all.

### What this delivers

FR-11, and FR-09 for a large catalog. It is a big step toward QR-03 (95% of searches under 300 ms). "Run It" shows what we measured, and Challenge 8 checks it properly.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben, Ana and Cal use browsers that send HTTP requests to the ResourceHub process. Ben borrows EQ-1001 and Ana opens the page of her own drill, as in Challenge 6, through a desk made from the file. When Ben's change is saved, the desk now also saves wake_at, the moment at which it must be opened next. Cal has pressed Show more: his request says after=near,1157, and the answer holds 20 lines and the next place, near,1313. His thread asks the cache Recent, which keeps a page of results by filters, area and place. If it is not kept, a new part called Lists asks the database for 21 lines with an id greater than 1157, and opens no desk. The sweep asks the database which items are due and opens only those. The file has user_version 2, the column wake_at and six new indexes; the rest is carried over.](./diagram.png)

#### Data

**By number or by place?** The first idea for pages is a number: page 3 is "skip 40 lines, then give me 20". SQL has words for it, `LIMIT 20 OFFSET 40`. It has two faults:

![Three rows of boxes show the same list. First, at 10:00, Cal gets page 1 with four items: drill and tent from his area, camera and ladder from elsewhere. At 10:01 Ana lists a new saw in Cal's area, which belongs after the tent and moves four items to the right. Second, page 2 by number skips four lines, and the ladder comes again. If the drill had been retired instead, the kayak would never be shown. Third, page 2 by place asks what comes after far,1004, and gets kayak and stove: nothing twice, nothing missing. At the bottom, the work for page 1,000 of 98,400 items: by number 19,980 lines are read, sorted and thrown away in 88 milliseconds; by place one look into the index leads to the 20 lines in 0.08 milliseconds.](./concept.png)

1. **It is wrong while the list changes.** The number counts from the start. Whatever is added or removed before your place moves every line after it.
2. **It gets slower with every page.** To skip 19,980 lines, the database must first find them.

So we do not say how many lines to skip. We say which line we saw last: "what comes after EQ-1004?" This is a **cursor**, also called keyset pagination. On this page we call it a **place**. For it to work, the order must be **total**: no two lines may share a place. The time of an entry is not enough, because two things can happen in the same moment. So each place ends in something unique:

| List | Place | Example |
|---|---|---|
| search | near or far, item number | `near,1157` |
| My equipment, Notifications | number | `1490` |
| Activity | time, item number, entry number | `2026-12-23T03:18:00.000000+00:00,65905,62` |
| Past | start, item number, reservation | `2026-12-22T02:38:00.000000+00:00,80888,R-9` |

There is a price. You cannot jump to page 1,000, because nobody knows which line it begins with until someone has walked there. And we do not say "page 3 of 4,920", since counting all lines costs as much as finding them. For a list with a "Show more" button neither is missed.

**Indexes.** "What comes after 1004" is fast only if the database can go straight to it. An **index** is a sorted copy of one or a few columns, each with a pointer to its row, like the index of a book. The primary key has one already. Without another one, "all items of Ana" means reading 100,000 rows; with it, one look finds the first and the rest lie beside it. Every index must be kept right at each change, so we add one for each question we ask, and no more. This challenge has six.

**What the file does not know.** The row says that R-1 is Confirmed. It is 2:31 PM, the pickup deadline was 2:30, and the sweep comes in eight seconds. Is the drill free? By BR-08 it is. So the question to the database must hold the time in it: a Confirmed reservation blocks only if its pickup deadline is still ahead. The same goes for a return that nobody answered for 48 hours: the item counts as Missing from then on.

**When to open an item next.** The desk knows the next moment at which time alone changes something: an approval deadline, the start of a pickup, a due time, a reminder. It now saves that moment with the item, in the new column `wake_at`. For most items there is none.

#### Process

One page of a search:

1. Cal presses "Show more". His browser sends the filters again, and the `next` of the last page as `after`.
2. His thread looks into the cache. The key holds the filters, Cal's area and the place. All three change the answer.
3. Not there? The thread works out what "2 PM" means in each time zone that occurs in the catalog, because a pickup time is typed on the clock of the item (BR-16).
4. It asks for 21 items after this place, in the area that Cal lives in. If fewer come, it asks for the others.
5. 20 are shown. The 21st is only a sign that there is more. The place of the 20th becomes `next`.

**The sweep** asks which items have a `wake_at` that has passed, and opens those. Each one saves its deadline, tells its people, and writes down its next moment. On the large file, asking when nothing is due took about 0.01 ms.

**Activity** has a problem that search has not: an entry that is not in the file cannot be on a page. A deadline that has passed is an entry that is still missing. So before one member's Activity is read, the program saves what is due on the items that this member owns or has ever asked for. Mostly that is nothing. My borrowing and Incoming requests need no such step. The database only names the items that may have a line, and the desk of each has the last word.

**One search at a time?** That was a rule in Challenge 6, because four at once were a hundred times slower than one. Is it still needed? We measured both kinds of work again, with 20 threads that never pause, one or four of them at a time:

| 20 threads, 95% are faster than | one at a time | four at a time |
|---|---|---|
| an item page, which loads a desk | 29 ms | 451 ms |
| a rare search, which reads 100,000 names and finds nothing | 449 ms | 310 ms |
| the slowest search we found: a time at which nothing is free | 4,469 ms | 3,096 ms |
| the plain first pages | 11 ms | 184 ms |

(100,000 items, one run.) The reason is the hand-over. Python runs one thread at a time, but SQLite works on its own while it searches, and four cores can do that side by side. At every row that it hands to Python, the thread must wait for its turn again. A desk of the large file is about 100 rows, and a search that finds little hands over almost none. So **loading desks stays one at a time, and searches may go on four at a time**. The small ones lose a little by this. The slow ones no longer hold everybody up.

#### Infrastructure

Nothing new. The same machine, process and file.

```
                 ┌──────────────────────────────────────────────────────────┐
                 │                    Your Machine + OS                     │
   Ana           │  ┌─────────────┐          ┌───────────────────────────┐  │
    O  ◄───────► │  │ browser     │◄──┐      │ ResourceHub process       │  │
   /|\           │  └─────────────┘   │ HTTP │ (python main.py)          │  │
   Ben           │  ┌─────────────┐   ├─────►│                           │  │
    O  ◄───────► │  │ browser     │◄──┤:8000 │ search ► Recent ► Lists   │  │
   /|\           │  └─────────────┘   │      │ change ► Catalog, a desk  │  │
   Cal           │  ┌─────────────┐   │      │ sweep  ► which are due?   │  │
    O  ◄───────► │  │ browser     │◄──┘      │                           │  │
   /|\           │  └─────────────┘          └───────┬───────────▲───────┘  │
                 │                            writes │           │ 21 rows  │
                 │                            ┌──────▼───────────┴───────┐  │
                 │                            │ disk: demo.db, version 2 │  │
                 │                            │ and its indexes          │  │
                 │                            └──────────────────────────┘  │
                 └──────────────────────────────────────────────────────────┘
```

This challenge grows **data**: three columns, six indexes, and a place in every long list. **Process** does less than before, with the same threads. **Infrastructure** does not grow.

### Compile-Time — How to Implement It

The run-time asks these things of the code:

1. A second version of the schema, and a way to get there from the first.
2. A question to the database that knows as much about "free" as the desk does.
3. One way to cut and continue every long list.
4. The next moment of each item.
5. A large file, and proof at that size.

#### The model: `schema_2.sql`

Never edit `schema.sql` again. Files out there were made with it. The change is a second file, a **migration**:

```sql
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
```

And in `Database`, all steps that a file is missing, in one transaction:

```python
STEPS = [HERE / "schema.sql", HERE / "schema_2.sql"]        # step n makes version n out of version n - 1
...
        db.create_function("casefold", 1, str.casefold, deterministic=True)
        with self.writing():                        # all missing steps, or none
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > len(STEPS):
                raise SystemExit(f"{path} has schema {version}, and this program knows {len(STEPS)}.")
            for step in STEPS[version:]:            # a new file has version 0, so it takes every step
                db.executescript(step.read_text())
```

Things worth noticing:

1. **A new file takes the same steps as an old one.** There is no second, complete schema that could differ from what a migrated file looks like.
2. **We store the folded text.** SQLite's own `lower` knows only the letters A to Z. `str.casefold` makes `Äpfel` and `ÄPFEL` equal, as search has done since Challenge 4. SQLite can borrow a Python function, and we need that only once, for the old rows. After that, `rows_of` in `storage.py` writes the columns together with the name.
3. **We do not compute `wake_at` in SQL.** That would be a second copy of the desk's rules, for one use. Instead every item is due at once, and the first sweep lets each desk work it out. On 100,000 items the migration took 1.3 seconds and that first sweep 2 minutes, one small transaction after another, while people go on working.
4. **There is no way back.** The program of Challenge 6 refuses the new file: `demo.db has schema 2, and this program needs 1.` Copy the file before the first start.

#### The model: `Page` and `Filters`

New file `lists.py`:

```python
@dataclass(frozen=True)
class Page:
    lines: list
    next: str | None        # the place of the last line, if there are more lines after it
```

`Filters` is frozen too, with `name, category, area, start, end, available_now`. A frozen dataclass can be the key of a dictionary, so it goes into the cache's key as it is.

#### The library: cutting and continuing

Two functions serve all six lists:

```python
def cut(rows: list, place: Callable) -> Page:
    """We always ask for one line more than a page holds. If it came, there is a next page."""
    more = len(rows) > PAGE
    return Page(rows[:PAGE], ",".join(str(part) for part in place(rows[PAGE - 1])) if more else None)


def read_place(text: str, *kinds: Callable) -> list:
    """near,1040 -> ["near", 1040]. Anyone can write anything here, so check it."""
    try:
        return [kind(part) for kind, part in zip(kinds, text.split(","), strict=True)]
    except ValueError:
        raise NotUnderstood("That is not a place in this list.") from None
```

This is what a list looks like with them:

```python
    def equipment(self, who: str, after: str | None = None) -> Page:
        """The codes of a member's items, the newest first, so that what you just listed is on the first page."""
        [last] = read_place(after, number) if after else [2**62]
        rows = self._all("SELECT id, display_code FROM items WHERE owner_id = :who AND id < :last"
                         " ORDER BY id DESC LIMIT :count", who=who, last=last)
        return cut(rows, lambda row: [row["id"]])
```

If a place has several parts, compare them together. SQL can: `(a.at, a.item_id, a.id) < (:at, :item, :id)`, with the same three columns in `ORDER BY ... DESC`.

**A place gives no rights.** It says where to continue, never whose list it is. `who` always comes from the session, so Ana's place in Ben's request shows Ben his own lines.

#### The library: the search

One long question, in three layers. The first two say how each item stands *now*:

```sql
standing AS (
    SELECT items.*,
        EXISTS (SELECT * FROM loans WHERE item_id = items.id AND closed_at IS NULL) AS on_loan,
        CASE WHEN EXISTS (SELECT * FROM loans WHERE item_id = items.id AND closed_at IS NULL
                          AND state = 'Return claimed' AND return_claimed_at <= :claimed_by)
             THEN 'Missing' ELSE state END AS state_now,
        EXISTS (SELECT * FROM issues WHERE item_id = items.id AND type = 'damage' AND outcome IS NULL) AS damaged
    FROM items),
lines AS (
    SELECT *, state_now = 'In service' AND NOT on_loan AS ready,
        state_now IN ('In service', 'Awaiting inspection') AND NOT paused AND NOT damaged AS open_to_requests
    FROM standing)
```

`:claimed_by` is 48 hours ago. The third layer picks and continues:

```sql
SELECT * FROM lines
WHERE state <> 'Retired' AND instr(name_folded, :name) AND instr(area_folded, :area)
  AND (:category IS NULL OR category = :category)
  AND id > :last AND area_folded {same_area} :near {time}
ORDER BY id LIMIT :count
```

`{same_area}` is `=` for the first part of the list and `<>` for the second. `{time}` is empty unless the search has a time. Then it is this, with `AND ready` in front for "available now":

```sql
  AND open_to_requests AND EXISTS (SELECT * FROM asked WHERE zone = lines.time_zone
      AND EXISTS (SELECT * FROM availability a WHERE item_id = lines.id AND kind = 'window'
                  AND a."start" <= asked."start" AND asked."end" <= a."end")
      AND NOT EXISTS (SELECT * FROM availability a WHERE item_id = lines.id AND kind = 'owner block'
                      AND a."start" < asked."end" AND asked."start" < a."end")
      AND NOT EXISTS (SELECT * FROM reservations r WHERE item_id = lines.id AND state IN ('Confirmed', 'Fulfilled')
                      AND r."start" < asked.blocked_until AND asked."start" < r.blocked_until
                      AND (state = 'Fulfilled' OR pickup_deadline > :now)))
```

`asked` is a small table with one line per time zone: the period, as UTC text, and its end with the inspection buffer. Python makes it with `to_utc` and hands it over as JSON, which SQLite reads with `json_each`.

Things worth noticing:

1. **Two questions instead of one sorted one.** "Near first" as one `ORDER BY` would sort all 98,400 lines for every page. Asked one after the other, each part follows an index that is already in order. Both run in one `reading()` block, so they see the same moment.
2. **This is a second copy of rules that the desk already has.** We said since Challenge 1 that rules live in one place. A search cannot ask 100,000 desks, so here we pay for speed with a copy, and then we must prove that both say the same. That is the most important test of this page. The copy decides nothing. If it were wrong, a line would be wrong, and the booking would still be right.
3. **No desk is opened, not even for the 20 lines.** Opening 20 took 8 ms, and 0.8 seconds with four people at once. `views.found` makes the line from the row, with the same fields as before.
4. **A time that does not exist** in one zone, because the clocks skip it that night, leaves out the items there. Until now, it refused the whole search. This is a choice made here.

#### The desk: `next_moment`

The only new method of the desk. No rule changes:

```python
    def next_moment(self, after: datetime) -> datetime | None:
        """The next moment at which a deadline passes or a reminder may be due. Until then, time changes nothing."""
        moments = [at for at, _ in self._deadlines()]
        for r in self.reservations:
            if r.state is ReservationState.CONFIRMED:
                moments += [r.start - self.rules.reminder, r.start]     # at its start, an item not ready is a risk
        ...
        return min((m for m in moments if m > after), default=None)
```

The dots stand for the open loan: an hour before its due time and the due time itself, or 24 hours after the claim. `Catalog.desk` saves the result with everything else:

```python
            opened = desk.apply_deadlines()
            yield desk
            for notice in self.tell(desk):
                storage.add_notification(db, notice)
            desk.wake_at = desk.next_moment(after=opened)
```

Why `after=opened`, and not "after now"? A deadline could pass while the block runs. Asked with a later "now", the desk would leave it out, and nobody would ever wake for it. A moment too early costs one visit for nothing. A moment too late costs a reminder.

The sweep is the same loop as before, over fewer codes:

```python
    def apply_deadlines(self, member_id: str | None = None) -> None:
        """Save every deadline that has passed and send every reminder that is due. For one member: on their items."""
        due = self.database.connection.execute(
            "SELECT display_code FROM items WHERE wake_at <= :now AND (:who IS NULL OR owner_id = :who OR EXISTS"
            " (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = :who)) ORDER BY wake_at",
```

Write `ORDER BY id` there, and SQLite reads every item, because it wants to save itself the sorting. `EXPLAIN QUERY PLAN` in front of a question tells you such things. `SCAN items` is the line to look for.

#### What changes in `cache.py`, `api.py` and `app.js`

The one lock `turn` becomes a few, and the key chooses one. The same question always gets the same lock, so 40 people who miss at once still make one answer:

```python
        with self.turns[hash(key) % len(self.turns)]:       # the same key always means the same turn
```

`pages` keeps one turn, `searches` gets four. The limit of `searches` goes from 50 to 1,000, because an entry is now 20 lines, about 24 KB in memory. In `api.py` the search route becomes shorter: the function `fits` is gone, and the key is `(filters, near, after)`. The near area is new in it, because the order now comes from the database. So the popular searches are shared by people of one area.

`each_desk` stays for the short lists and for the 20 items of My equipment, and gets the codes as a parameter. In the browser one function, `pages`, makes the button and asks for the next page. All the long lists use it.

The button is off while a page is on its way. This is not decoration. A place makes the answer of the server right, but `after` in the browser changes only when that answer comes, so two quick presses would ask twice with the same place, and get the same 20 lines twice:

```js
  async function next() {
    more.disabled = true;                       // two quick presses have the same place, so they would bring the same lines twice
```

"No repeats" is a promise of the whole product, so the button has to keep it as well as the database. After a failure `after` is still the old one, and the next press asks for the same page.

The way back works without a request. `draw` keeps the last list of Explore: its elements, how far it was scrolled, and what had the focus. When the browser goes back to that step of its history, `draw` puts them there again. The list can be as old as the visit to the item. That is allowed, since a list never decides. A press on "Explore" always makes a new one.

#### The tools: `fill.py` and `walk.py`

**`fill.py`** must be fast, and its rows must be possible. Rows written by hand in SQL are fast, and soon wrong. Desks make right rows, but 100,000 of them take too long. So do both: 500 real desks live ten reservations each, on a `TestClock` in the past, and some have something going on now. Then SQL copies these patterns until there are 100,000 items. Only what differs is replaced:

```python
        "items": {"id": "c.item_id", "display_code": "'EQ-' || c.item_id", "owner_id": role("t.owner_id"),
```

It uses a random generator with a fixed start, so the same moment gives the same file. It leaves out the request keys, which a real file would have.

**`walk.py`** measures pages by number and by place on that file. Then it starts the server and walks through all pages over HTTP, while two people list, move, borrow and retire about 20 items a second.

### Build order

1. Copy `challenge-6-lending-desk` to `challenge-7-lending-desk` and run its tests. Keep a file that Challenge 5 or 6 made, for step 2.
2. Write `schema_2.sql` and the steps in `Database`. Test that the old file keeps every row, and that a step that fails leaves version 1.
3. Write `fill.py`. Open some of the copies as desks and check them.
4. Write pages by number first, with `OFFSET`. Measure page 1,000, and see a line twice. Then write `cut`, `read_place` and `Lists.search` for the plain list.
5. Add the filters and the time. Keep the old way, which opens every desk, in the tests, and compare both after random commands and waits.
6. Move the other lists over, one at a time, against the same comparison. Then the "Show more" button.
7. Add `next_moment` and `wake_at`, and let the sweep use it. Test that an item that is not due has nothing to save.
8. Put the place into the cache's key. Run `walk.py` and `browse.py`, and decide with numbers how many searches may run at once.

## Run It

```
$ python fill.py big.db
members            10,000
items             100,000
reservations    1,019,800
loans             807,600
activity        6,248,600
notifications     249,600
1.2 GB in 18 s
$ python main.py --file big.db
```

Sign in as `p6@example.com` with `demo-password`. Explore shows 20 items in Ann Arbor. Press "Available now", then "Show more". The network tab of the browser shows `after=near,1157`. Stop the server, and walk to the end:

```
$ python walk.py big.db
98,400 items on 4,920 pages of 20. Milliseconds in the database, the median of 15:
  page   by number    by place
     1       16.15        0.09
    10       16.58        0.09
   100       22.83        0.09
  1000       87.75        0.08
  4920      197.29        0.08
Explore, by place, over HTTP:
  4,922 pages in 9 s, 185 items changed or added. Median of the first 100: 1.7 ms, of the last 100: 1.3 ms
  Of 98,277 items that nobody changed, 0 repeated and 0 missing
Available now, by place, over HTTP:
  4,288 pages in 22 s, 427 items changed or added. Median of the first 100: 4.7 ms, of the last 100: 4.9 ms
  Of 85,566 items that nobody changed, 0 repeated and 0 missing
Explore, pages 701 to 1,000 by number, in the database:
  300 pages in 27 s, 517 items changed or added. Median of the first 100: 76.6 ms, of the last 100: 89.8 ms
  Of 5,738 items that nobody changed, 46 repeated and 20 missing
```

(Python 3.13 on 4 cores. Your numbers will differ, the shape should not.) Then `browse.py`, with more kinds of clicks than in Challenge 6, run in both folders: 20 people, 60 seconds, a change every 10 seconds.

| 20 people, 60 s | Challenge 6, 1,000 items: answers | median | 95% | Now, 1,000 items: answers | median | 95% | Now, 100,000 items: answers | median | 95% |
|---|---|---|---|---|---|---|---|---|---|
| all items | 10 | 351 ms | 1,108 ms | 131 | 3 ms | 4 ms | 121 | 3 ms | 4 ms |
| a later page | 7 | 11 ms | 823 ms | 56 | 3 ms | 4 ms | 55 | 4 ms | 5 ms |
| a popular search | 5 | 6 ms | 685 ms | 87 | 3 ms | 4 ms | 93 | 4 ms | 15 ms |
| a search by time | 4 | 598 ms | 917 ms | 49 | 4 ms | 5 ms | 55 | 8 ms | 11 ms |
| a rare search | 1 | 977 ms | 977 ms | 25 | 3 ms | 4 ms | 25 | 25 ms | 36 ms |
| an item page | 32 | 12 ms | 121 ms | 218 | 3 ms | 5 ms | 217 | 4 ms | 6 ms |
| my activity | 1 | 19,730 ms | 19,730 ms | 34 | 3 ms | 4 ms | 30 | 6 ms | 26 ms |

Challenge 6 gave 60 answers here, and all 20 people were waiting at the end. Now nobody waits, with a hundred times as many items. (Challenge 6 does not know `after`, so its "later page" is the whole list.) With 100 people and a change every second for 40 seconds, still nobody was left waiting, and 95% of the rare searches took under 31 ms.

So with this mix of clicks, 95% of every kind of search are far under the 300 ms of QR-03. That says nothing about the worst search. If 20 people ask at the same moment for a time at which nothing is free, they wait much longer than 300 ms: see "What's Missing".

Your old `demo.db` works too. Start `python main.py --demo` in the new folder, and your loans are where you left them.

## Done When

The PRD's check is: **with 100,000 items, page 1,000 is about as fast as page 1, with no repeats or gaps.** The table and the walk above show both, at that size. In a test, time is a poor judge, so there we count the steps that SQLite needs for a page. That number is the same on every machine: for each kind of search, no page costs four times as much as the usual one, in lists of up to 200 pages.

| Area | Test |
|---|---|
| The same answers as opening every desk | random commands and waits, often to the exact moment of a deadline or just before it, and no sweep. After each, four searches with random filters, alone and together, are walked to the end. Every line and every field equals what the old way says. 60 long runs, 48,000 searches, no difference. The personal lists are compared in the same way |
| No repeats or gaps | 144 walks while items are added, changed, retired and moved. The table in "The strict rules" is checked for every item, and so is "right when its page was read" |
| Newest first | new lines arrive on top during a walk of the other five lists: the walk gives exactly the lines that were there when it began |
| Places | 11 texts that are no place are refused with 422; Ana's place shows Ben nothing of hers |
| Due items | at random moments, every item that is not due is opened as a test: no row would change, and nobody would be told anything. After a sweep nothing is due |
| Migration | a file made by Challenge 5 keeps every row and has the same schema as a new file; a failing step leaves version 1 as it was; 8 starts at the same moment upgrade it once; its people go on with their loan |
| The large file | the copies are valid desks without overlaps; the same moment gives the same rows; no list reads a whole table |
| The browser | 25 tents: 20 lines, one press, the rest below, also when one is added in between. Two presses at once bring one page. A page that does not come is said beside the button, all lines stay, and the next press asks again. A person walks to the end of 60 items while their owner lists, retires and moves some. Back from an item leads to the same lines, words and place |
| What ended last | Pickup and return finds it with two first pages, also after a reload. If the past list does not have it on its first page, nothing is shown, and never an older one |

**The tests must be able to fail.** Take one rule out of the question to the database, such as `pickup_deadline > :now` or the buffer, and the comparison finds a wrong line. We tried five. One test found a real mistake of ours, the `ORDER BY id` above.

**Every earlier test still passes.** Those that read a list now read its `lines`. "A second search opens no item" now counts questions to the database, once for each area. The walkers of Challenge 6 collect their 50 items from three pages.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The walk on 100,000 items and the table of times are measurements with `walk.py` and `browse.py`, and they are not part of the saved run.

## What's Missing

- **Seeing it.** We measured from outside, with invented people. Which request was slow, and why? And do we meet QR-03 and QR-04 under real use? Challenge 8.
- **The slowest search** has to read all items to find that nothing fits. A time at which nothing is free took 0.22 seconds, and 1.5 seconds (median) when 20 people ask for different ones at once. Challenge 8 measures whether this matters. Challenge 17 has a read view for search.
- **One item with a very long history.** Its desk still loads everything. With 1,000 past reservations, opening its page took 164 ms for a stranger and a change 86 ms. The usual item has ten, so we left it. Pages do not suffer: they open no desk for a search.
- **Your own long history.** A page of Activity reads all entries of your items and sorts them, because they lie with their items and not with you. For the usual member that is under a millisecond in the database, for an owner of 500 items 10 ms. The read views of Challenge 17 keep them ready.
- **First results are kept for good.** Every change leaves its answer in the file, for request keys that nobody will use again. No challenge names a cleaning.
- **Numbers that are given out late.** Our item numbers are given inside the only transaction that writes, so a higher number is never visible before a lower one. With many writers that is not true, and a line could appear behind a reader's place. Think of it in Challenge 10.

## Notes

- **A place, not a number.** "Skip 19,980" depends on everything that happened before your place. "After EQ-20980" does not.
- **The order is a promise.** Sort by something that never changes and is unique, and paging is easy. We have one part that can change, the area, and it is the one exception in our promise.
- **An index is an answer prepared for one question.** Without it the answer is still right, only slow. So tests of results are not enough, and one test asks the database for its plan.
- **A copy of a rule needs a judge.** The search repeats what the desk knows. The random comparison is what makes that acceptable.
- **The cache matters less now.** Challenge 6 made the popular pages fast. This challenge made all of them cheap, and a cheap miss is worth more than a frequent hit. We keep the cache, since it still saves work when many people ask for the same page.

### Three other ways we did not take

| Way | What it would buy | Why not now |
|---|---|---|
| Save all due deadlines before each search, and ask only about saved states | no time in the question to the database | a search would have to wait for its turn to write, and Challenge 5 promised that looking waits for nobody |
| Remember the whole result for each person who walks | not even the exception for a moved item | memory for every reader, and old results; the PRD asks for less |
| A full-text index for names | rare words found without reading 100,000 names | the reading takes 20 ms, and it finds parts of words as before |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `Lists` asks the same file that takes the changes | Read replicas answer browsing and history | 12 |
| `standing` and `lines`, worked out for each question | Read views for search, My borrowing, My equipment, Incoming requests and the activity history | 17 |
| `schema_2.sql`, run when the program starts | the same idea for the shared Central Postgres, before the new program starts | 10 |
| `wake_at`, and a sweep that asks every 10 seconds | Job queue for reminders and expiring requests, then a Reservation workflow for each reservation | 14, 18 |
| Items in order of one number for the whole catalog | Item shards: each has its own order, and lists must be put together | 13 |
| `walk.py` and `browse.py`, started by hand | measurements the running program makes itself | 8 |
