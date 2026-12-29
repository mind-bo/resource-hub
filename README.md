# Challenge 5 — SQLite

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,848 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-04-http`. Next: `challenge-06-caching`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 4 put the product in a browser, and it is one key press away from losing everything. Press Ctrl+C, close the laptop, or hit one bug that ends the process, and every account, item, reservation and loan is gone. Ben stands at Ana's door with the code 4821, and the program has never heard of him.

"Save it in a file" sounds like one line of code. It is not, because of two questions. **What does the file hold if the program dies in the middle of saving?** A handover changes a reservation, a loan, a check, two activity entries and two notifications. Half of that is worse than nothing. **And when may Ben be told "Confirmed"?** If he hears it before the file has it, a crash can take back a promise.

There is a smaller gap as well. Reminders wait until someone opens the item, and in Challenge 4 that made the most useful ones come too late.

## Product

```bash
python main.py            # saves in resourcehub.db
python main.py --demo     # saves in demo.db
```

No screen and no route changes. What a member notices:

- After a restart, everything is as it was: accounts, items, calendars, reservations, loans, checks, issues, history, notifications and what has been read. People are even still signed in.
- Requests expire, disputes open and reminders arrive on time, even if nobody is looking.

The program has two new options, `--file` and `--port`. The demo continues where it stopped, clock included. To start it afresh, stop it and delete `demo.db`, together with `demo.db-wal` and `demo.db-shm` if they are there.

### The strict rules

**"Confirmed" is said only after it is saved (BR-12).** The PRD's number for confirmed reservations lost after a crash is 0 (QR-02).

**A command is saved completely or not at all.** This is the domain model's "together or not at all" from Challenge 0. Until now it held against a refusal. Now it also holds against a crash.

| The process dies | After the restart | Asking again with the same key |
|---|---|---|
| before the change is saved | as if nobody had asked | the request is decided now |
| after it is saved, before the answer arrives | everything is there | the first answer, word for word (BR-11) |
| while a deadline is being recorded | the deadline still counts | |

The second row means that a reservation can exist although nobody heard "Confirmed". That is allowed. The opposite never is.

**A deadline that passed while the program was off took effect at its own time (BR-08).** Stop the program on Friday and start it on Monday: a request that ran out on Saturday at 10:00 AM is Expired, and its history says Saturday, 10:00 AM. A reminder is different. It is sent late if it is still true, and not at all if it no longer is.

**A sweep that is late, or has stopped, never changes an answer.** It only decides how soon something is recorded and people are told.

### What this delivers

QR-02, BR-12 (the PRD starts it "from Challenge 5 on"), the exception row "The product crashes during a pickup", and "expire old requests automatically" from the roadmap. With it comes milestone **M2**: accounts and transactions survive a crash.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben, Ana and Cal use browsers that send HTTP requests to the ResourceHub process, as before. Inside, Ben's thread has the turn to write. The Catalog makes a LendingDesk for EQ-1001 from the file for him, saves it whole in one commit, and forgets it. Ana's thread wants to change EQ-1002 and waits, because only one thread at a time may write to the file, whatever the item. Cal's thread only looks, waits for nobody, and gets a copy that is never saved. A new thread, the sweep, asks for a turn every 10 seconds. A Database part gives each thread its own connection. Below the process lies the file demo.db with the tables members, sessions, notifications, items, reservations, first_results, activity and others, and demo.db-wal beside it with the newest commits. The web folder and the clock are carried over; with --demo the time is now a row in the file.](./diagram.png)

#### Data

A **database** is a program or library that keeps data on disk and answers questions about it. We use **SQLite**. It is a library, already part of Python as `sqlite3`, and the whole database is one file. There is no server to install or start.

The data lies in **tables**. A table has named columns, and each record is a **row**. This is what the drill looks like after Ben's request and Ana's approval:

```
reservations   item_id  id    borrower_id  state      start                             ...
               1001     R-1   M-102        Confirmed  2027-01-09T19:00:00.000000+00:00
```

A **primary key** names a row: there can be only one with that value. A **foreign key** is a column that points to a row elsewhere, such as `borrower_id` to a member. The tables follow architecture diagram 02:

| Table | One row is | Key |
|---|---|---|
| `members` | an account | `id`; `email` is unique |
| `sessions` | a signed-in browser | a hash of the cookie |
| `notifications` | one notice to one member | `id` |
| `items` | a physical unit | `id` (1001); `display_code` is unique |
| `availability`, `reservations`, `loans`, `checks`, `issues`, `activity` | one record of one item | `item_id` and `id` |
| `first_results` | a request key and its first answer | `item_id`, member, key |
| `reminders_sent` | a reminder that must not come twice | `item_id`, type, record |
| `listing_keys` | the key of a "list an item" request | member, key |

Why `item_id` *and* `id`? Our `R-1` has been counted per item since Challenge 1, so `R-1` alone names nothing. The pair does. It also keeps everything about one item under one number, and Challenge 13 will split the data by exactly that number.

**Times** are stored as text in UTC, always at full length: `2027-01-09T19:00:00.000000+00:00`. UTC has no hour that is skipped or repeated. The fixed length means that comparing two texts also compares the times. The item's zone is in the item's row, and it is applied when a time is shown, as before. Whoever reads one back must put it on the item's clock again, also for notifications.

**What is left in memory?** Only the count of wrong sign-ins, and nobody outside can restart the program to clear it. Everything else lives in the file, and **the file is the truth**. There is no copy in memory that could be ahead of it.

#### Process

The one new idea is the **transaction**: a group of changes that the database treats as one. You say `BEGIN`, change as many rows as you like, and say `COMMIT`. Before the commit, none of it counts. After it, all of it does. There is no state in between, not even if the process dies between two rows, or during the commit itself. `ROLLBACK` throws the group away.

**One command is one transaction.** Follow Ana's handover of the drill:

1. **Request.** The server finds Ana from her cookie and gives the request to a thread, as in Challenge 4.
2. **Begin.** The thread waits for its turn to write, then says `BEGIN IMMEDIATE`. From here on, nobody else can change the file.
3. **Load.** The rows with `item_id` 1001 become a `LendingDesk`, with its reservations, loans, activity and first results.
4. **Deadlines.** The desk reads the clock and applies what has passed.
5. **Decide.** Is the request key known? If not, `hand_over` decides, exactly as in Challenge 2, and the answer is kept with the key.
6. **Tell.** The notifier makes the two notifications.
7. **Write.** Every row that is new or different is written.
8. **Commit.** Now it is true.
9. **Answer.** Only now does the thread send `200`. The desk is forgotten.

![A time line of one handover in one transaction: BEGIN IMMEDIATE, load the desk from its rows, decide, write the notifications, the item, the reservation, the loan, the check, the activity and the first result, COMMIT, and then the answer. A crash after some of the writes and before the commit leaves the file as if nobody had asked. Asking again with the same key makes the handover happen then, with one loan. A crash after the commit and before the answer leaves everything saved. Asking again gives the first answer word for word, still with one loan. A third box shows the same crash without a transaction: both people were told that the loan started and R-1 is Fulfilled, but there is no loan, and asking again is refused.](./concept.png)

Steps 3 and 7 are translation. Step 5 is the old program. The key is saved in the same transaction as the change it belongs to. If it were saved a moment earlier or later, a crash in between would either swallow a request or do it twice.

**Looking is lighter.** A `GET` loads a desk, applies deadlines to that copy, draws the answer, and throws the copy away. It saves nothing and waits for nobody. The passed deadline is in the answer all the same. This is why a late sweep cannot matter: whoever asks works out the truth for the present moment.

**The sweep** is one more thread. When the program starts, and every 10 seconds after that, it opens each item through the same door as everyone else, in one transaction per item. Opening applies the deadlines, sends the reminders and saves both. It has no rules of its own, so it cannot disagree with anybody. If one item fails, it prints the error and goes on with the next.

**One writer for the whole file.** In Challenge 3, each item got a lock so that people at different items never wait for each other. SQLite takes that back: it allows one writing transaction at a time per file. Ana now waits while Ben changes another item. What does that mean for the item's lock?

- It no longer protects anything. `BEGIN IMMEDIATE` comes before the check, so check and change already sit in one transaction that nobody can enter. That holds even for a second program on the same file.
- It does not make a good queue either. A connection that finds the file busy sleeps a little and looks again, so whoever is lucky goes first. We let 40 threads change 40 items: with item locks, one thread finished 1 command while another finished 502, and the slowest waited 4.4 seconds.
- One lock for the file puts everybody in one line. The same 40 threads then finished 84 or 85 commands each, and the slowest waited 0.08 seconds.

So **the item locks are gone, and one lock for the file stands in their place** (a choice made here). The cost is real: changes to different items no longer overlap. Each is short, about 3 ms for an item with ten past loans, which is some 300 changes per second. That is plenty for a neighborhood. Challenge 10 brings a database that can lock one item again.

**What is safe against what?** A committed change must survive two kinds of trouble, and they are different.

- If the **process** dies, the operating system is still there. Whatever the process had handed to it still reaches the disk.
- If the **power** fails, the operating system's memory is lost too. The change survives only if the program had waited until the disk said "I have it". That waiting is called a **sync**.

SQLite lets you choose, with `PRAGMA synchronous` (a **pragma** is a setting of SQLite). According to its documentation, in the mode we use (WAL, explained below):

| `synchronous` | Process killed | Power cut |
|---|---|---|
| `FULL`, our choice | safe | safe: one sync at every commit |
| `NORMAL` | safe | the file stays whole, but the last commits may be gone |
| `OFF` | safe | the file may be damaged |

BR-12 says that a restart cannot undo a "Confirmed", and it makes no exception for power cuts. So we choose `FULL`. Be clear about what we can test. **Killing the process cannot test a power cut**: all three settings pass that test. For `FULL` we rely on the documentation, on the disk telling the truth, and on one observation. The tool `strace` shows 20 syncs for 20 commands with `FULL`, and none with `NORMAL`.

#### Infrastructure

Still one machine and one process. New is the disk, which until now only held our source code.

```
                 ┌──────────────────────────────────────────────────────────┐
                 │                    Your Machine + OS                     │
   Ana           │  ┌─────────────┐          ┌───────────────────────────┐  │
    O  ◄───────► │  │ browser     │◄──┐      │ ResourceHub process       │  │
   /|\           │  └─────────────┘   │ HTTP │ (python main.py)          │  │
   Ben           │  ┌─────────────┐   ├─────►│                           │  │
    O  ◄───────► │  │ browser     │◄──┤:8000 │ request threads: 1 desk   │  │
   /|\           │  └─────────────┘   │      │   per request             │  │
   Operator      │  ┌─────────────┐   │      │ sweep thread: every 10 s  │  │
    O  ◄───────► │  │ settle.py   │◄──┘      └───────┬───────────▲───────┘  │
   /|\           │  └─────────────┘           writes │           │ rows     │
                 │                            ┌──────▼───────────┴───────┐  │
                 │                            │ disk: demo.db and its WAL│  │
                 │                            └──────────────────────────┘  │
                 └──────────────────────────────────────────────────────────┘
```

This challenge grows **data** (it is now on disk, in tables) and **infrastructure** (a file). **Process** grows by one thread, the sweep. The part that decides does not grow.

### Compile-Time — How to Implement It

The run-time asks these things of the code:

1. Begin, commit and roll back, with one connection per thread.
2. Turn a desk into rows and rows into a desk.
3. Put load, decide and save into the one door everybody uses.
4. Move accounts, sessions and notifications into tables.
5. Open every item now and then.

#### How should the desk meet the database?

| Way | For | Against |
|---|---|---|
| **Load the desk for each command, save what changed** (our choice) | the desk needs no change; a failed save leaves nothing behind | reads the item's whole history every time |
| Keep the desks in memory, and also write each change to the file | fast | two truths. If the commit fails, memory says Confirmed and the file does not, so every failure needs an undo |
| Write SQL inside the desk's methods | reads only what it needs | every rule must be rewritten and proven again |

The first is the slowest and the simplest to believe. When a transaction fails, for whatever reason, the desk is dropped with it. There is no undo code, because there is nothing to undo.

#### The model: `schema.sql`

The **schema** is the list of tables. Two of the tables, shortened:

```sql
CREATE TABLE reservations (
    item_id            INTEGER NOT NULL REFERENCES items,
    id                 TEXT NOT NULL,           -- R-1
    borrower_id        TEXT NOT NULL REFERENCES members,
    "start"            TEXT NOT NULL,
    "end"              TEXT NOT NULL,
    ...
    PRIMARY KEY (item_id, id),
    CHECK ("start" < "end"),
    CHECK ((state IN ('Declined', 'Cancelled', 'Expired')) = (end_reason IS NOT NULL)),
    CHECK (state NOT IN ('Confirmed', 'Fulfilled') OR pickup_code IS NOT NULL)
) STRICT;

CREATE TABLE loans (
    ...
    FOREIGN KEY (item_id, reservation_id) REFERENCES reservations,
    UNIQUE (item_id, reservation_id),                                   -- BR-07
    CHECK ((state IN ('Returned', 'Lost')) = (closed_at IS NOT NULL))
) STRICT;
CREATE UNIQUE INDEX one_open_loan ON loans (item_id) WHERE closed_at IS NULL;   -- BR-05
```

Things worth noticing:

1. **Constraints repeat rules that are cheap to check.** The desk already refuses a second open loan. If someone breaks the desk one day, `one_open_loan` turns a wrong record into an error, and the transaction is rolled back. A **unique index** with `WHERE` counts only the rows that match, here the open loans.
2. **An item cannot be deleted** (BR-13). Its activity points to it, and SQLite refuses to delete a row that others point to.
3. **SQLite does not check overlapping periods here (BR-04).** It has no constraint for "these two periods must not touch". The desk checks it, and the transaction keeps the check true until the commit. Our schema would accept a double booking written by hand. Postgres can refuse one, and the PRD asks for that in Challenge 10.
4. **`STRICT`** makes SQLite check types. Without it, a text goes into an `INTEGER` column without complaint. `end` stands in quotes because it is a word of SQL.
5. **The column names are the field names of our models.** That is what keeps the next library short.

A schema will change one day: a new field, a new table. Existing files then need new columns, filled in for old rows. That step is called a **migration**. We only prepare for it: `PRAGMA user_version = 1` marks the file, and the program refuses a file with another number instead of guessing.

#### The library: `Database`

```python
    @property
    def connection(self) -> sqlite3.Connection:
        """The connection of this thread. It belongs to no other, because a transaction does not either."""
        if not hasattr(self.threads, "db"):
            db = sqlite3.connect(self.path, timeout=30, autocommit=True)    # we say BEGIN ourselves
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA synchronous = FULL")     # a commit returns when the disk has it
            db.execute("PRAGMA foreign_keys = ON")
            self.threads.db = db
        return self.threads.db

    @contextmanager
    def writing(self) -> Iterator[sqlite3.Connection]:
        """One transaction. It is saved if the block ends normally, and never happened if not."""
        db = self.connection
        if db.in_transaction:
            raise RuntimeError("This thread is already in a transaction.")      # or it would wait for itself
        with self.turn:
            db.execute("BEGIN IMMEDIATE")           # take the write lock before reading anything
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
```

Things worth noticing:

1. **One connection per thread.** A transaction belongs to a connection. If two threads shared one, Ben's commit would also save Ana's half. `self.threads` is a `threading.local()`: each thread sees its own values in it.
2. **`IMMEDIATE`** takes the write lock at the start. With a plain `BEGIN`, two threads can both read first. When both then want to write, SQLite tells the second one at once that the `database is locked`, because what it read is out of date.
3. **`autocommit=True` sounds wrong and is right.** It tells Python not to open transactions on its own. We say `BEGIN` and `COMMIT` where we mean them.
4. **`foreign_keys` is off unless you turn it on**, for every connection.

When the file is opened, `PRAGMA journal_mode = WAL` is set as well. **WAL** stands for write-ahead log: a commit is appended to a second file, `demo.db-wal`, and moved into `demo.db` later. Readers go on reading the last commit while someone writes. A crash leaves at most an unfinished end in the log, and SQLite ignores that when it next opens the file. So the `-wal` file is part of your data. Never delete it, and never copy the main file alone while the program runs.

#### The library: `storage.py`

It translates, and decides nothing. A desk becomes a dictionary of rows:

```python
def rows_of(desk: LendingDesk) -> Rows:
    """Every row this desk should have."""
    rows = {("items",): to_row(desk.item) | {name: getattr(desk, name) for name in COUNTS}}
    for table in RECORDS:
        for number, record in enumerate(getattr(desk, table), start=1):
            row = to_row(record)
            row.setdefault("id", number)            # only activity entries have no ID of their own
            rows[table, row["id"]] = row
    ...
```

`load` goes the other way, and the type of each field says how to read its column. To save, compare the rows before and after:

```python
def save(db: Connection, item_id: int, before: Rows, after: Rows) -> None:
    """Write the rows that are new or changed since the desk was loaded, and nothing else."""
    for place, row in after.items():
        table = place[0]
        if place not in before:
            insert(db, table, {"id" if table == "items" else "item_id": item_id} | row)
        elif row != before[place]:
            ...
```

So nobody has to remember to save something. A new rule that changes a new record is saved because the record is different. Values always go in through `?` placeholders, never by pasting them into the SQL text. Otherwise an item named `'); DROP TABLE items; --` would be a command.

#### The library: `Catalog`, still the only door

```python
    @contextmanager
    def desk(self, display_code: str) -> Iterator[LendingDesk]:
        """The desk of one item, to change it. One transaction: all of it is saved, or nothing."""
        with self.database.writing() as db:
            desk, item_id = storage.load(db, display_code, self.clock, self.new_code, self.rules)
            before = storage.rows_of(desk)
            desk.apply_deadlines()
            yield desk
            for notice in self.tell(desk):
                storage.add_notification(db, notice)
            storage.save(db, item_id, before, storage.rows_of(desk))

    @contextmanager
    def look(self, display_code: str) -> Iterator[LendingDesk]:
        """A copy of the desk, only to look at. Passed deadlines count in it, and nothing is saved."""
        with self.database.reading() as db:
            desk, _ = storage.load(db, display_code, self.clock, self.new_code, self.rules)
        desk.apply_deadlines()
        yield desk
```

`with catalog.desk(code) as desk:` was "take the lock". Now it is "take the turn, load, save, commit", and `decide` in `api.py` keeps its shape. The answer was already made inside the block and sent after it, so it now leaves after the commit without any change. The `GET` routes use `look` instead.

An error inside the block saves nothing. A *refusal* is not an error here: `decide` catches it, keeps it as the first result, and the block ends normally. That matters for a wrong pickup code, which must be counted.

#### What changes in `LendingDesk`

Two counters. The numbers for `W-1` and `B-1` came from `itertools.count`, which cannot be saved. They are now plain numbers, `windows_added` and `blocks_added`. Counting the windows instead would be wrong: remove `W-3`, and the next one would be `W-3` again. No rule changes. This is what it was worth to keep the desk free of input, output and locks.

#### The rest

- **`Members`, `Sessions`, `Notifications`** keep their methods and lose their dictionaries. An email is unique in the table too. `Notifications` reads the zone of the item together with each notice, so Ana reads 10:00 AM for what happened at 10:00 AM in Detroit, although the file says 15:00.
- **Sessions are saved**, because of the page's retry. After a crash, Ben's browser sends its request again with the same key. If the program had forgotten who he is, the answer would be "Sign in first", and the key would be of no use. The table holds a SHA-256 hash of the cookie, so whoever reads the file cannot sign in with it.
- **`Notifier`** returns the notifications instead of writing them, so that they are saved in the item's transaction.
- **`DemoClock`** replaces `TestClock` in the demo. Its time is a row in the file. Kept in memory, it would go back to Friday 10 AM after a restart, before things that had already happened. In real use, `SystemClock` needs nothing.
- **`sweep.py`** is a loop around `catalog.apply_deadlines()` in a daemon thread, which ends with the program. If it is cut off in the middle, that is a crash, and we are ready for those.

**Where the secrets are now.** The file holds emails, pickup addresses, pickup codes and password hashes. `Database` creates it readable by you alone (mode 600), and SQLite gives its companions the same mode. It is not encrypted. Keep it out of `web/`, whose files are sent to anyone, and out of Git: put `*.db*` into `.gitignore`.

### Build order

1. Copy `challenge-4-lending-desk` to `challenge-5-lending-desk` and run its tests.
2. Write `schema.sql` and `Database`. Test that an error in the middle leaves nothing, and that a second open loan is refused.
3. Replace the two counters in the desk. Write `storage.py`, and test it alone: save, load, compare.
4. Give `Catalog` its new `desk` and `look`, and delete the item locks. Run the races of Challenge 3 against the file.
5. Move `Members`, `Sessions` and `Notifications` into tables, and let the `Notifier` return its notices.
6. Add `DemoClock`, the options, and the sweep. Stop the program and start it again by hand.
7. Write `crash.py`, and let it kill the real program. Then break the program on purpose, and see the test fail.

## Run It

```bash
cd solution
python main.py --demo
```

```
Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with demo-password
ResourceHub is open on http://127.0.0.1:8000 and saves in demo.db. Ctrl+C closes it.
```

As in Challenge 4, let Ana open a window on Saturday, let Ben ask for 2 PM to 5 PM, and let Ana approve. Now do not close the program. Kill it, from another terminal:

```bash
kill -9 $(pgrep -f "main.py --demo")
python main.py --demo
```

Reload both pages. Ben is still signed in, `R-1` is Confirmed, and his code is still `4821`. You can also ask the file directly, without the program:

```
$ python -m sqlite3 demo.db "SELECT id, at, who, what, record FROM activity WHERE item_id = 1001"
(1, '2027-01-08T15:00:00.000000+00:00', 'M-101', 'listed', 'EQ-1001')
(2, '2027-01-08T15:00:00.000000+00:00', 'M-101', 'added W-1', 'EQ-1001')
(3, '2027-01-08T15:00:00.000000+00:00', 'M-102', 'requested', 'R-1')
(4, '2027-01-08T15:00:00.000000+00:00', 'M-101', 'approved', 'R-1')
```

Now the real test. `crash.py` starts the program as a process of its own. Eight clients book as fast as they can: Ben asks, Ana approves, on eight items. After 0.1 to 1 second, at a random moment, `crash.py` sends SIGKILL, which no program can catch or delay. Then it compares what the clients heard with what the file holds, starts the program again on the same file, and repeats every request that got no answer, with its old key.

```
$ python crash.py 50
50 kills. Answers received: 3573 Pending, 3377 Confirmed.
Requests without an answer: 400, of which 40 were saved.
Rounds with a problem: 0 of 50.
```

Those 40 are the second row of our table: saved, and the answer lost. Each got its first answer when asked again.

A test that never fails proves little. So `broken.py` starts the same program with one of two faults. `LateCommit` answers at once and commits every 50 ms for everybody, a popular trick because commits are slow. `NoTransactions` never says `BEGIN`, so each statement is saved on its own.

```
$ python crash.py 25 LateCommit
25 kills. Answers received: 1574 Pending, 1491 Confirmed.
Requests without an answer: 200, of which 0 were saved.
Rounds with a problem: 24 of 25.
  told Pending, not saved: 113
  answer without its key: 254
  told Confirmed, not saved: 141
  asked again: no: 60
  not one reservation per request: 201
  half saved: request keys: 21
$ python crash.py 25 NoTransactions
25 kills. Answers received: 1107 Pending, 1014 Confirmed.
Requests without an answer: 200, of which 10 were saved.
Rounds with a problem: 13 of 25.
  half saved: requested: 10
  half saved: request keys: 7
  not one reservation per request: 5
  half saved: approved: 7
  asked again: no: 4
```

With `LateCommit`, 141 answers said "Confirmed" for nothing. With `NoTransactions`, about every second crash left a half. The numbers differ from run to run.

## Done When

The PRD's check is: **the program is stopped in a burst of bookings, and every confirmed one is still there with none half saved.** `crash.py` is that check. Four runs of 50 made 200 kills: 12,924 received "Confirmed" and 13,734 "Pending", none lost and none half saved. 1,600 requests had no answer, 142 of them were saved, and none was done twice. It looks in both directions:

| Direction | Checks |
|---|---|
| What was said is saved | every received answer has its reservation, at least in that state, and its request key |
| What is saved is whole | as many "requested" entries as reservations, notifications and keys; the same for "approved" |
| What is saved breaks no rule | no overlapping bookings (BR-04); `PRAGMA integrity_check` and `foreign_key_check` find nothing |
| Asking again is safe | one reservation per request, and the first answer if there was one |

The PRD's exception row marked 5, **the product crashes during a pickup**, deserves more than luck. SQLite can call a function before each statement it runs, with `set_trace_callback`. Let that function kill the process at statement 1, then in a new process at statement 2, and so on:

| Test | Expects |
|---|---|
| A handover killed before each of its 37 statements, and once more after the `COMMIT` | the whole file is as before the handover 37 times, and complete once; never anything else |
| The same request again, after each of the 38 | 200 and `L-1`; one loan. With a new key: refused |
| The same with `NoTransactions` | half a handover, at 8 of 36 places; this shows that the test can fail |

And the rest:

| Area | Test |
|---|---|
| Restart | every screen gets the same JSON for Ana, Ben and Cal before and after, in the middle of a dispute; signed out stays signed out, and no cookie can be read in the file |
| Off for days | requests and pickups that ran out have their own times in the history, on the first look and after the sweep |
| Sweep | the same 150 random commands with a sweep after every step and with none: every answer is equal; `main.py`, started and left alone, saves a request that ran out as Expired; a reminder arrives without a visitor; one failing item does not stop the others |
| Translation | 300 random commands on a desk that is saved and loaded each time, and on one that stays in memory: every answer and all records are equal |
| Failure | an error in the block, or a full disk (`PRAGMA max_page_count`), changes nothing, and the next request works |
| Constraints | the file itself refuses a second open loan, a second loan for `R-1`, an email used twice, and deleting an item |
| Times | a notice about a drill in Detroit and one about a saw in Chicago, sent at the same moment, read 10:00 and 9:00; the file holds one time, in UTC |
| Races | Challenge 3's 100 people and 1,000 rounds, through the file: one winner each time (QR-01); two catalogs on one file: still one winner |

**Every earlier test still passes.** The tests that looked into the catalog's memory now load the item from the file. `race.py`, which took the lock away to show the damage, is replaced by `NoTransactions`.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The saved run kills the program 8 times; `crash.py` with a larger number is the longer check.

## What's Missing

- **Speed.** Every look loads the item with its whole history, and every search loads every item. With 1,000 items and ten past loans each, one search takes about 0.35 seconds here, already more than QR-03 allows. At that rate, 100,000 items take 35. Reusing results is Challenge 6, loading page by page Challenge 7.
- **Knowing what happened.** An error is a few lines in a terminal. Which request was it, and how slow are the others? Challenge 8.
- **A sweep that scales.** It opens every item, due or not: about 1 second for 1,000 items, spent in the writers' line. Expiry moves to background jobs in Challenge 14, and to one process per reservation in Challenge 18.
- **More than one writer, and more than one machine.** One file has one writer, and it lies on one disk. Challenge 9 runs two copies with their own files and shows the double booking. Challenge 10 gives them one database.
- **A database that refuses overlaps itself.** Challenge 10.
- **Changing the schema of a file that is in use.** The version number notices it, and nothing more. It must be solved before the first change to a file that people depend on.
- **A copy elsewhere.** If the disk dies, everything is gone. The roadmap has no step for backups. SQLite can make a safe copy of a running file with `VACUUM INTO`.

The open points of Challenge 4 stay open, such as a forgotten password.

## Notes

- **Save first, then speak.** Between the two there is always a moment for a crash. This way round, the worst case is a saved booking that nobody heard about, and the request key repairs it. The other way round, the worst case is a broken promise, and nothing repairs that.
- **A crash is a normal way to end.** We wrote no code for shutting down cleanly, because the program must survive the unclean way in any case. Ctrl+C is only a polite crash.
- **One truth.** Most trouble with saving comes from two copies that disagree. Challenge 6 will add a second copy on purpose, a cache, and the rule will be the same: it may be fast and it may be old, but it never decides.
- **Know what your test can see.** `kill -9` proves that a transaction is whole. It says nothing about power cuts, and it passes with `synchronous = OFF`.
- **A bigger lock can be the right one.** Challenge 3 argued for a lock per item, and the argument was right for memory. The file has one writer whatever we do, so the honest lock is one per file.

### Looking back at Phase 1

- **Challenge 3** let many people act at the same moment, and made check and change one step.
- **Challenge 4** added the **frontend**, ten screens in a browser, and the **backend**, an HTTP API that knows who asks and answers a repeated request once.
- **Challenge 5** added the **database**, one file that is the truth.

Together they deliver FR-01, FR-02, FR-09, FR-10, FR-16, FR-17, FR-25 and FR-27. **M1** (usable by many) came with Challenge 4, and **M2** (persistent) is complete now. The rules inside `LendingDesk` are those of Phase 0.

So Phase 2 starts from a program that is **correct but slow, and hard to look into**. That is the right order. A cache in front of a correct program can be tested against it. A cache in front of a wrong one only makes it wrong sooner. And you cannot say what to speed up until you can measure it.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| One SQLite file | one shared Postgres that also refuses overlaps itself, then item shards, split by item | 10, 13 |
| One command, one transaction, one item | the same, in the shard that owns the item | 10, 13 |
| `first_results`, saved with the change | the same rows, in the item's shard | 10, 13 |
| `look`, a fresh copy for every reader | read queries from a cache, read replicas and read views | 6, 11, 12, 17 |
| The sweep thread | background jobs, then the reservation workflow | 14, 18 |
| Notifications written with the change | event consumers that read the committed changes | 15 |
| `members` and `sessions` | Member data, with the count of open borrowings | 18 |
| `notifications` | Notifications, kept and never rebuilt | 10 |
