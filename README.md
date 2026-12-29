# Challenge 10 — Central Postgres

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,026 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-09-5-containerization`. Next: `challenge-11-redis-cache`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 9 ran two copies of the program, each with its own file. Ben and Cal asked for the same drill, and both were told "Confirmed". Neither copy made a mistake. Each checked its own file, and its own file said that the drill was free. Challenge 9.5 put the copies into containers, and the double booking came along.

The check asks "is there any other reservation for this time?" Only a place that holds **all** reservations of the item can answer that. So the files have to go, and all copies must ask one shared database.

Sharing alone is not enough. If two copies read the same rows at the same moment, both see a free drill, and we are back at the race of Challenge 3, now between machines. So the database must also make them take turns, and it must be the last to say no.

## Product

A member sees one address, `http://127.0.0.1:8000`, whichever copy answers. No rule, route or screen changes, and all commands of Challenge 8 work as before. Whoever runs the product gets these:

| Command | What it does |
|---|---|
| `docker compose up --build` | starts the database, three copies and the door |
| `docker compose stop b`, `docker compose start b` | takes one copy away, and brings it back. Nobody has to notice |
| `docker compose up -d db`, then `python main.py --demo` | one copy without a container, against the same database |
| `python twice.py [--rounds 100] [--at ADDRESS ...]` | the race of Challenge 9, now with three people |
| `python explain.py *.log [ID]` | what happened to a request, whichever copy had it |
| `python move.py FILE` | moves one file of Challenge 8 into an empty database |
| `python check.py [--people 200] [--screens]` | measures searches and confirmations of the running product |

### The strict rules

1. **One item is decided by one copy at a time,** and it decides by the newest saved rows.
2. **The database itself refuses two overlapping promises,** whoever writes them, and however.
3. **Commit first, answer after.** "Confirmed" is said only when Postgres has saved it (BR-12).
4. **Without the database, nothing is confirmed.** The answer is 503: "ResourceHub cannot reach its data. Try again: nothing is done twice." The request key makes that sentence true (BR-11).
5. **Any copy may stop at any moment.** What it had not committed never happened, and its locks are gone.

### What this delivers

BR-04 and BR-14 across several copies, and QR-01 (no double bookings) checked again. BR-04 is the one that Challenge 9 broke. It delivers the exception row "Part of the product stops or is cut off: carries on without breaking a rule". No new FR.

The PRD lets Release 1 go live after this challenge. What still stands between this page and the public is in What's Missing.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben and Cal send a request to borrow EQ-1001, each with a request key, to one address, 127.0.0.1:8000. There nginx, the door, gives each request to the next of three identical containers a, b and c. If a copy gives no answer, the door asks another copy with the same key. Each copy has a pool of at most 10 connections to one container db, which runs Postgres and keeps its data in the volume db-data. In the table items, the row EQ-1001 is locked by Ben's transaction: guard one. The table reservations holds R-1, Ben, Confirmed, 2 PM to 5 PM, and refuses any overlap: guard two. Ben reads 200, R-1 is Confirmed. Cal waited at the row and reads 409, the slot is taken. The drill is promised once.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

**Why does one shared place cure Challenge 9?** There, no lock could help, because the copies had nothing in common. Now there is something that every decision about EQ-1001 must touch, whichever copy makes it: the row of EQ-1001 in the table `items`. We let everybody take hold of that row first.

![Two rows on a time axis. Copy a: Ben's transaction selects EQ-1001 for update and has the row, finds no reservation at that time, writes R-1, commits, and Ben reads Confirmed. Copy c: Cal's transaction asks for the same row, waits a few milliseconds, gets it when Ben's transaction commits, reads only now, finds R-1, and Cal reads that the slot is taken. Below left, the second guard: an INSERT by hand that overlaps R-1 meets the constraint one_promise_at_a_time and cannot commit. Below right: the lock gives Cal a good answer, and the constraint makes sure that no mistake of ours can save two promises. Both were tested alone.](./concept.png)

#### Data

The tables are those of Challenge 5 and 7. Four things change.

1. **Real types.** SQLite kept times as text. Postgres has a type for a moment (`TIMESTAMPTZ`), for true and false, and for a list of texts. It compares moments as moments, whatever zone they were written in.
2. **A rule in the table.** `reservations` now has a constraint that knows BR-04.
3. **Counters.** A small table holds the last number given out, for items, for members and for each member's notifications.
4. **What each process kept for itself.** Wrong sign-ins move into a table, or three copies would allow three times five tries. The demo's clock and its pickup codes are shared too, so two people no longer get the same code, as they did in Challenge 9.

`Recent` stays in the memory of each copy, and that has a price, as you will see.

**Text has an order, and databases disagree about it.** SQLite sorts by bytes, so "Z" comes before "a". Our Postgres sorts like an English dictionary, where "a" comes first. A page of a list goes on after "the last one you saw", so asking and sorting must use one order. Our lists go by numbers and moments, which are safe, except the past list, which also uses IDs such as `R-1`. There we write `COLLATE "C"`, which means "by bytes, as before".

**Numbers that are given out late.** Challenge 7 warned us. Postgres offers a **sequence**: ask it, and you get the next number at once. But it gives numbers before the commit. Copy a takes 7, copy b takes 8 and commits first. Someone reads up to 8, and 7 appears later, behind their back. A row in `counters` is changed *inside* the transaction and stays locked until the commit, so **numbers appear in their own order**. The price is that listings wait for each other for a moment. Listing is rare, so we pay it. Notifications have the same trap ("read up to N-12"), and get a counter per member. Pickup codes of the demo have no order that matters, so a sequence is right for them.

#### Process

Ben borrows EQ-1001 now, until 5 PM. Cal does the same through another copy.

1. **The door** gives Ben's request to copy a, and Cal's to copy c.
2. **Borrow a connection.** Each copy keeps a **pool** of open connections, because opening one takes longer than most questions. A thread takes one, uses it for one transaction and gives it back.
3. **Begin, and lock the row.** `SELECT ... FROM items WHERE display_code = 'EQ-1001' FOR UPDATE`. Ben's transaction now holds this **row lock**. Cal's transaction asks the same and waits *in the database*. People who want other items decide at the same time.
4. **Load and decide.** The desk is made from its rows and decides as it has since Challenge 0. It does not know that anything changed.
5. **Save and commit.** The changed rows are written. At `COMMIT`, Postgres checks the constraint, puts everything on the disk, and lets go of the row.
6. **Answer.** Only now does Ben read "Confirmed".
7. **Cal's turn.** His `SELECT` returns. He loads the reservations *now*, sees R-1, and his desk refuses with the usual sentence.

**Why does Cal see Ben's row, though his transaction began before Ben's commit?** The answer is the **isolation level**, which says what a transaction sees of others. Under READ COMMITTED, the default, every statement sees whatever was committed when *that statement* started. Our first statement waits for the lock, and all others come after it. Nobody can change this item while we hold the row, so nothing we read can become old before we commit.

**`reading()` is different.** It takes no lock, and loads a desk with several questions. Under READ COMMITTED, a commit could land between two of them, and the page would show a loan without its reservation. So it uses REPEATABLE READ: all questions see one **snapshot**, the state at the first of them. It waits for nobody, and what it shows may be a moment old. That is fine, because it never decides (BR-14).

**The second guard.** The lock works as long as every change goes through `catalog.desk`. A script, an import, or a line of ours next year may forget it. So the table has the rule itself:

```sql
    -- BR-04: no two Confirmed or Fulfilled reservations of one item may block the same moment. Asked at the commit.
    CONSTRAINT one_promise_at_a_time EXCLUDE USING gist (item_id WITH =, tstzrange("start", blocked_until) WITH &&)
        WHERE (state IN ('Confirmed', 'Fulfilled')) DEFERRABLE INITIALLY DEFERRED
```

This is an **exclusion constraint**. Read it as: no two rows may have the same `item_id` and periods that overlap (`&&`), if both are Confirmed or Fulfilled. The period ends at `blocked_until`, so the 30 minutes of buffer count.

Each guard has its own work. The lock gives the *good answer*: "taken", with the next free time. The constraint gives the *certainty*. We took each away and tested the other. Without the constraint, the lock alone gives one winner in every round. Without the lock, nobody is promised twice either, but some people get an error in place of an answer. (Often two copies then also choose the same `R-1`, and the primary key stops them even earlier.)

**What happens when a part stops**

| What we did while people were booking | What happened |
|---|---|
| `stop b` (polite) | b finishes what it has begun. The door goes to a and c |
| `kill b` while it held the lock and had saved nothing | Postgres sees the connection end, undoes the transaction and frees the row. Cal got his answer in less than half a second |
| froze a copy (`SIGSTOP`) while it held the lock | its connection stays open, so nobody can know. After 2 seconds without a word, Postgres ends that transaction. Cal waited 1.6 seconds and got the drill. The frozen copy woke up, tried to save, and could not |
| froze a copy between the questions with which it loads the desk | here the first limit does not help, see `database.py` below. After 8 seconds, Postgres ends any transaction. Cal was told "try again" twice, and then got the drill |
| `restart db` | copies answer 503 while it is away. Their pools then open new connections. No copy needs a restart, and nothing confirmed was lost |
| cut the line exactly at `COMMIT` | see below |

**The one question without an answer.** A copy sends `COMMIT`, and the line breaks. Did Postgres hear it? The copy **cannot know**. Saying "Confirmed" may be a lie, and so may "not saved". So it says 503, and the log says "unsure". The request key settles it: whoever sends the same request with the same key to any copy gets the first result if it was saved, and is decided for the first time if it was not. We cut the line before and after Postgres heard it. Both times Ben ended with exactly one reservation.

#### Infrastructure

```
        ┌───────────────────────────────────────────────────────────────────────────┐
        │                        Your Machine + OS + Docker                         │
        │              ┌─ network ───────────────────────────────────────────────┐  │
        │              │ ┌────────┐     ┌──────────────────┐                     │  │
  Ben   │  127.0.0.1   │ │  door  │  ┌─►│ container a      │◄─┐  ┌────────────┐  │  │
   O  ◄─┼──► :8000 ────┼►│ nginx  │  │  └──────────────────┘  │  │ db         │  │  │
  /|\   │              │ │        │  │  ┌──────────────────┐  │  │ Postgres   │  │  │
        │              │ │ to the │──┼─►│ container b      │◄─┼─►│            │  │  │
  Cal   │              │ │ next   │  │  └──────────────────┘  │  │ one truth  │  │  │
   O  ◄─┼──► :8000 ────┼►│ living │  │  ┌──────────────────┐  │  │ two guards │  │  │
  /|\   │              │ │ copy   │  └─►│ container c      │◄─┘  └─────┬──────┘  │  │
        │              │ └────────┘     └────────┬─────────┘           │         │  │
        │              └─────────────────────────┼─────────────────────┼─────────┘  │
        │                         volume logs: a.log, b.log, c.log     volume       │
        │                                                              db-data      │
        └───────────────────────────────────────────────────────────────────────────┘
```

**Infrastructure** grows most: a database server, a third copy, a door. **Data** moves, and gains a constraint and counters. **Process** hardly grows: the steps are the old ones, and the place to wait moved from our program into the database. The lock `turn` of Challenge 5 is gone. It was one queue for the whole file. "Each item is decided on its own" is true again.

**The door is a choice made here.** The architecture shows "App copies, several identical" and no door. But three addresses are no product, and only now can any copy answer any request.

### Compile-Time — How to Implement It

The run-time asks for a schema with a rule in it, a `Database` over a pool, a lock where the desk is loaded, a few numbers and counts in tables, and two files for Compose and nginx. `desk.py`, `models.py`, `notifier.py` and everything in `web/` stay exactly as they were.

Two packages join `requirements.txt`: **`psycopg`**, which speaks to Postgres, and `psycopg_pool`. We pin 3.3.11 and 3.3.4. Placeholders are now `%s` and `%(name)s` instead of `?` and `:name`.

#### `database.py`: the same shape, another floor

SQLite leaves the product completely. Two storages would mean two sets of queries, and tests that prove the wrong one. `writing()` and `reading()` keep their names, so most callers do not change.

```python
class Database:
    def __init__(self, url: str, patience: float = 3, size: int = 10, longest: int = 8):
        """longest: seconds for one transaction. 0 is for a tool that needs its time."""
        self.url = url
        self.threads = threading.local()
        with self.alone() as db:                    # three copies may start at the same moment
            if db.execute("SELECT to_regclass('items')").fetchone()[0] is None:
                db.execute(SCHEMA.read_text())      # several statements in one call are one transaction
        limit = f"{patience * 1000:.0f}"            # milliseconds
        self.pool = ConnectionPool(
            url, connection_class=Counting, min_size=1, max_size=size, timeout=patience, reconnect_timeout=patience,
            open=True, check=ConnectionPool.check_connection,       # is this one still alive? Ask before using it
            kwargs={"autocommit": True, "row_factory": dict_row, "connect_timeout": 3, "tcp_user_timeout": limit,
                    "options": f"-c timezone=UTC -c lock_timeout={limit} -c idle_in_transaction_session_timeout=2000"
                               f" -c transaction_timeout={longest}s"        # also for a copy that froze in the middle of its questions
                               " -c jit=off -c random_page_cost=1.1"})  # for short questions, and a disk without a moving arm
```

Things worth noticing:

1. **`alone()` solves the start.** Three copies start on one empty database. All find no tables, and all want to make them. Challenge 9.5 saw the same with the demo's people. `alone()` opens a connection and takes an **advisory lock**, a lock on a number we chose, which has no meaning for Postgres. One copy at a time sets up, and the next finds it done. If a copy dies there, its connection ends and the lock goes with it. The same lock stands around `add_demo`.
2. **How many connections?** FastAPI runs up to 40 threads per copy, and the pool holds 10 connections, so sometimes a thread waits. That is fine, since a transaction takes a few milliseconds. Three copies make 30 connections, and Postgres allows 100 by default. The rest is for tools and for the moment when copies are replaced. If each copy opened 40, three copies would exceed the limit.
3. **A thread never takes a second connection while it has one.** Otherwise ten threads could each hold one and wait for another, for ever. `connection()` hands the same one to nested calls.
4. **Every wait has an end, and the ends are in order.** A frozen transaction ends after 2 seconds, a lock is awaited for 3, the door waits 5 for a copy, and the browser 10 for the door. So whoever waits further out lives long enough to hear the answer from further in.
5. **One freeze needs a limit of its own.** `load` below sends many questions at once. If a copy freezes in the middle of them, Postgres believes that more are coming, and does not count this as silence. The lock would stay for as long as the copy sleeps. So `transaction_timeout` ends *every* transaction after 8 seconds. That is longer than anybody waits, so Cal hears "try again" meanwhile, but it is not for ever.
6. **`check`** asks each connection whether it is alive before it is used. After a restart of the database, the dead ones are thrown away quietly.
7. **`jit=off`:** Postgres can compile a query before running it. For questions of a few milliseconds this took longer than the question.

```python
            try:
                with db.transaction():              # BEGIN, and at the end COMMIT or ROLLBACK
                    note("began")
                    yield db
                    committing = True
                    note("committing")
            except BaseException as error:
                note("unsure" if committing and isinstance(error, OperationalError) else "undone")
                raise
            note("saved", rows=db.written - before)
```

A broken connection becomes our own exception `Unreachable`, and one handler in `api.py` turns it into the 503 of rule 4.

#### `storage.py` and `catalog.py`: the first guard is two words

```python
def load(db: Connection, code: str, clock: Clock, new_code: Callable[[], str], rules: TimeRules,
         to_change: bool = False) -> tuple[LendingDesk, int]:
    """The desk of one item, as it was saved, and the ID of the item. To change it, wait until nobody else does."""
    item = db.execute(f"SELECT * FROM items WHERE display_code = %s {'FOR UPDATE' if to_change else ''}", (code,)).fetchone()
    ...
    with db.pipeline():                     # send every question at once, and then read the answers
        found = {table: db.execute(f"SELECT * FROM {table} WHERE item_id = %s", (item["id"],))
                 for table in (*RECORDS, "first_results", "reminders_sent")}
```

`catalog.desk` calls it with `to_change=True`, `catalog.look` without. The **pipeline** matters because the database is no longer in our process. Every question is now a trip over the network, so eight questions should make one trip.

```python
        try:
            with self.database.writing() as db:
                desk, item_id = storage.load(db, display_code, self.clock, self.new_code, self.rules, to_change=True)
                ...
                yield desk
                ...
                storage.save(db, item_id, before, after)
                storage.add_notifications(db, notices)
        except ExclusionViolation:          # the second guard. Nobody comes here while the lock does its work
            raise Refused("The slot is taken for part of that time.") from None
```

1. **`DEFERRABLE INITIALLY DEFERRED` keeps `save` simple.** One save can expire R-1 and confirm R-2 for the same time. If the constraint looked at each statement, R-2 would be refused when it is written first. Deferred, it looks once, at the commit, when all rows are in place. The alternative is to write in the right order, which is one more thing to forget.
2. **Every wait for two locks needs an order.** One change can tell two members, and so lock two counters. If one transaction takes Ana's and then Ben's, and another the other way round, both wait for ever. Postgres notices such a **deadlock** after a second and ends one. We avoid it: `add_notifications` sorts by member, and it comes last, after the item, so two items of one owner wait for each other only at the very end.

#### Numbers in the order of their commits

```python
def next_number(db: Connection, name: str) -> int:
    """1, 2, 3, ... The row stays locked until the commit, so whoever reads number 7 can read all before it."""
    return db.execute("INSERT INTO counters VALUES (%s, 1) ON CONFLICT (name) DO UPDATE SET last = counters.last + 1"
                      " RETURNING last", (name,)).fetchone()["last"]
```

#### `members.py`, `clock.py`, `sweep.py`: what three copies must share

`sign_in` counts the try in the table `sign_in_tries`, for the email and the address that the visitor comes from, under a row lock, *before* it checks the password. Five guesses are five, whichever copies they go to. Behind the door, every request seems to come from the door, so `visitor` in `api.py` reads the header `X-Real-IP`, which the door writes. `notifications.py` puts each time on the clock of its item again, because Postgres gives us moments in UTC. `DemoClock` keeps its time in one row and reads it every time, so `wait` at one copy moves all.

**The sweep runs in every copy, and nothing had to change for that.** It opens each due item with `catalog.desk`. The first copy does the work, and the others wait for the row and find it done. A reminder is sent once, because "sent" is a row in the same transaction. Choosing one copy as the leader would save a few questions, and would need a plan for when the leader dies.

#### `door.conf`: one address

**nginx** is a web server that can also pass requests on. That is all we use it for.

```nginx
upstream copies {
    zone copies 64k;                            # what the door knows about each copy
    resolver 127.0.0.11 valid=2s;               # Docker's own list of names: ask again, because addresses change
    server a:8000 resolve fail_timeout=3s;      # after a failure, ask only the others for 3 seconds. The usual 10 are
    server b:8000 resolve fail_timeout=3s;      # too long: replace all three quickly, and nobody is left to ask
    server c:8000 resolve fail_timeout=3s;
}

server {
    listen 8000;
    proxy_set_header Host $http_host;           # the address that the browser used. Our check of Origin compares it
    proxy_connect_timeout 300ms;                # they are close. Whoever is slower than this is gone
    proxy_read_timeout 5s;                      # a browser waits 10, so there is time to ask a second copy

    location / {
        proxy_pass http://copies;
        proxy_next_upstream error timeout;      # not after a 503: the database is away, and mostly for all
        error_page 502 = @again;
    }

    location /api/items {                       # every change under this address carries a request key
        proxy_pass http://copies;
        proxy_next_upstream error timeout non_idempotent;
        error_page 502 = @again;
    }

    # If the list of names changes while a request waits for a dead copy, nginx gives that request up and says "no live
    # upstreams", although two are there. So a question begins once more. A change does not: perhaps it was done, and only
    # the page knows whether it has a key to ask again with.
    location @again {
        if ($request_method != GET) { return 502; }
        proxy_pass http://copies;
        proxy_next_upstream error timeout;
    }
}
```

1. **Which requests may be sent twice?** If a copy gives no answer, nginx asks the next one. But it does not do that with a POST or PATCH that was already sent, because the first copy may have done the work. nginx is right to be careful. We know more: under `/api/items`, a request with the same key is never done twice. `non_idempotent` tells it so. Signing in and signing up have no key, and stay as they are.
2. **The door looks nowhere.** It does not check copies in advance. It learns that one is gone when a request fails. It asks the next one, and leaves the failed one out for 3 seconds. A copy that hangs is the most expensive: it takes the connection and says nothing, so whoever tries it waits 5 seconds. In our test this was one request in a hundred. With the usual 10 seconds fewer people would meet it, but then the door has nobody left when all three copies are replaced quickly.
3. **A 503 is an answer.** It means that the copy cannot reach the database, and mostly that is so for every copy. In our first version the door asked the next copy after a 503 too, and left out each one that had said it. Soon nobody was left, and whoever loaded the page anew read "502 Bad Gateway" from nginx in place of our own page, although the files of the page need no database. This has a price. If only *one* copy is cut off from the database, the door goes on asking it, and about a third of the questions get the 503. No rule is broken. A press is repeated by the page and soon meets a healthy copy, but a screen can say "This page did not load." until you press "Try again".
4. **A question begins once more.** If a copy disappears in the very moment when a request goes to it, nginx can give this one up with "502 Bad Gateway", although two copies are alive. Its own log says why:

   ```
   upstream timed out (110: Operation timed out) while connecting to upstream, ... upstream: "http://172.18.0.4:8000/"
   no live upstreams while connecting to upstream, ... upstream: "http://copies/"
   ```

   The request went to the dead copy, and the door waited its 0.3 seconds. In the same moment Docker's list of names lost the dead copy, and nginx got a new list. A request that began with the old list may not go on with the new one. The next one would work, so `error_page 502 = @again;` lets the same one begin once more. We killed a copy 30 times and asked six questions right after each kill. Without this part, 4 of the 30 kills ended in a 502. With it, all 180 questions were answered, although the log had the second line twice. It is for questions only. A change may have been done already, and only the page knows whether it has a key to ask again with. After a press it has one, since Challenge 4.
5. **The door is one, and so is the database.** If either stops, the product stops. Rules are kept, but service is not.

#### `compose.yaml`: five services

```yaml
  db:
    image: postgres:18-alpine
    environment:
      POSTGRES_USER: resourcehub
      POSTGRES_PASSWORD: ${DB_PASSWORD:-demo}   # from your shell or .env. It counts when the volume is new
    ports: ["127.0.0.1:5432:5432"]              # only for tools on this machine. The copies do not need it
    volumes: ["db-data:/var/lib/postgresql"]
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "resourcehub", "-h", "127.0.0.1"]
      ...
  a: &copy
    build: .
    image: resourcehub
    command: ["--demo", "--name", "a"]
    environment:
      DATABASE_URL: postgresql://resourcehub:${DB_PASSWORD:-demo}@db/resourcehub
      OPERATOR_KEY:                             # passed on, if it is set
    volumes: ["logs:/data"]
    depends_on: { db: { condition: service_healthy } }
  b:
    <<: *copy
    command: ["--demo", "--name", "b"]
```

Copy `c` looks like `b`, and `door` publishes port 8000. `db` in the address is a name in the network, as Challenge 9.5 promised. From version 18 on, the volume belongs at `/var/lib/postgresql`. Older guides say `.../data`, and that no longer works. For the real product, remove `--demo` and set `OPERATOR_KEY` in `.env`. All copies then have the same key.

#### Tools: what stays, what goes

| Tool of an earlier challenge | Now |
|---|---|
| `twice.py` | three people and three copies. Its judge asks the database, not the answers |
| `explain.py` | reads several logs, and names the copy. New steps: `began`, `committing`, `unsure`. `turn` is gone |
| `check.py` | works through HTTP against the running product |
| `broken.py` | new: a `Database` without the lock, or a slow one that can be stopped at the worst moment |
| `move.py` | new, see below |
| `fill.py`, `browse.py` | removed. Fill the large file with Challenge 8, and bring it over with `move.py` |
| `schema_2.sql` and the upgrade steps | removed. The database starts with one `schema.sql`, and old files come in through `move.py` |
| `crash.py`, `walk.py`, and the test that kills the program at each statement | removed. They proved that *our use of a file* survives a crash. Postgres does that part now. In their place we kill, freeze and cut off copies |

**`move.py`** reads a file of Challenge 7 to 9 and copies every table in one transaction with `COPY`, one long message in place of a million INSERTs. It compares the number of rows per table, sets the counters, and refuses a database that is not empty. It needs minutes for a large file, so it opens the database with `longest=0`, which means no limit.

You can bring over only **one** of the two files of Challenge 9. We tried to add the promises of the second by hand, and the constraint refused every one. That is right, and it cures nothing: Ben and Cal were both told "Confirmed", and no program can decide whom to disappoint. Two truths are easy to make and hard to join.

### Build order

1. Copy `challenge-9.5-lending-desk` to `challenge-10-lending-desk`. Write the service `db`, start it with `docker compose up -d db`, and open it with `docker compose exec db psql -U resourcehub`.
2. Write `schema.sql`. Insert two overlapping reservations by hand and watch the constraint refuse. This needs no Python.
3. Write `Database` with the pool. Port `storage.py`, `catalog.py`, then the others. Bring the old tests back to green with one copy.
4. Leave out `FOR UPDATE`, race three copies, and read the errors. Put it back.
5. Add `alone()`, and start three programs on an empty database until you believe it.
6. Write the door and the other services. Turn the test of Challenge 9 round.
7. Break things: stop, kill, freeze, cut off, restart. Then write `move.py`.

## Run It

You need Docker, and the packages of `requirements.txt` for the scripts that run outside. If a server of your own already uses port 5432 or 8000, change the number in `compose.yaml` (for 5432 also in `DATABASE_URL`). Start everything:

```
$ docker compose up --build -d --wait
$ docker compose ps
NAME                 IMAGE                COMMAND                  SERVICE   CREATED         STATUS                   PORTS
resourcehub-a-1      resourcehub          "python /app/main.py…"   a         5 seconds ago   Up 3 seconds (healthy)
resourcehub-b-1      resourcehub          "python /app/main.py…"   b         5 seconds ago   Up 3 seconds (healthy)
resourcehub-c-1      resourcehub          "python /app/main.py…"   c         5 seconds ago   Up 3 seconds (healthy)
resourcehub-db-1     postgres:18-alpine   "docker-entrypoint.s…"   db        5 seconds ago   Up 5 seconds (healthy)   127.0.0.1:5432->5432/tcp
resourcehub-door-1   nginx:1.29-alpine    "/docker-entrypoint.…"   door      5 seconds ago   Up Less than a second    80/tcp, 127.0.0.1:8000->8000/tcp
```

Open `http://127.0.0.1:8000` and sign in as Ana. You cannot see which copy answers you, and that is the point. Now the race of Challenge 9, with a third person, Dan. Kill a copy in a second terminal as soon as it says "Go":

```
$ python twice.py --rounds 1000              $ docker compose kill b
EQ-1003 to EQ-2002 are free. Go.
1000 rounds, 3 people each. Confirmed: nobody 0, one 1000, more 0
Asked again after no answer: 0 times
In the database: promised twice 0, told but not saved 0
```

(The drills are numbered on, so your codes depend on what you ran before.) "Asked again" counts how often a person had to repeat a request because the door had no answer. Zero is usual, because the door does the repeating. It was also zero while we replaced all three copies one after the other. When the database started again in the middle, it was 3 times in 400 rounds, with the same result. Bring b back with `docker compose start b`.

Below that, the script prints the request IDs of the last round. Ask why one of them lost:

```
$ docker compose exec a sh -c "python /app/explain.py *.log 364d933e4d3fb4fb"
Request 364d933e4d3fb4fb at c, Dec 24, 2026, 06:49:10
      0.0 ms  POST /api/items/EQ-3202/reservations
      2.2 ms  a thread took it: M-103 is signed in
      3.4 ms  got a connection and began a transaction
      8.9 ms  has EQ-3202 to itself, and made its desk
      9.3 ms  a new request key
      9.5 ms  refused (NotFree): The slot is taken for part of that time.
      9.9 ms  asked the database to commit
     10.2 ms  committed, 1 row
     10.5 ms  answered 409

The product said no: The slot is taken for part of that time.
```

Between 3.4 and 8.9 ms Cal stood at the row of EQ-3202. The one row at the end is his request key with its first answer.

**Meet the second guard.** Go around the program and promise a drill of the race to Cal once more, one hour later, with SQL:

```
$ docker compose exec db psql -U resourcehub
resourcehub=# INSERT INTO reservations SELECT item_id, 'R-9', 'M-103', kind, "start" + interval '1 hour', "end",
resourcehub-#   blocked_until, pickup_deadline, approval_deadline, '1234', 0, state, NULL FROM reservations WHERE item_id = 1003;
ERROR:  conflicting key value violates exclusion constraint "one_promise_at_a_time"
DETAIL:  Key (item_id, tstzrange(start, blocked_until))=(1003, ["2027-01-09 20:00:00+00","2027-01-09 22:30:00+00"))
conflicts with existing key (item_id, tstzrange(start, blocked_until))=(1003, ["2027-01-09 19:00:00+00","2027-01-09 22:30:00+00")).
```

**Take the database away.**

```
$ docker compose stop db
$ curl http://127.0.0.1:8000/api/items
{"refused": "ResourceHub cannot reach its data. Try again: nothing is done twice."}
$ docker compose start db
```

This answer took 3 seconds, because that is how long a copy waits for a connection. The page treats a 503 as "no answer". Whoever opens a screen sees two grey lines, and then "This page did not load." with the button "Try again". The page itself still comes, because its files are in every copy, so this is also what you read if you load it anew, and not the sign-in form. Whoever presses "Borrow now" reads "Still waiting for an answer." after 3 seconds. The page tries four times with the same key. After about 16 seconds it gives up and says "Your request may have arrived. Press again: it will not be done twice." If the database is only starting again, one of the four tries succeeds, and nobody has to do anything. After `start` the product works again, and you are still signed in.

**Without containers for the program,** which is handy while you write code: `docker compose up -d db`, then `python main.py --demo`. Its default address is that database. Use another `--port` and `--name` to start more.

**Old data.** `python move.py resourcehub.db` moves a file into an empty database. A database that began as a demo stays one, so run `docker compose down -v` first, take `--demo` out of the file, and start only `db`. Our large file of Challenge 8 took 3 minutes 56 seconds:

```
items             100,000
reservations    1,019,800
activity        6,248,600
...
Every row arrived.
```

**Is it still fast enough?** We ran the check of Challenge 8 on that data, through the door, with 200 people who click every 2 seconds for 60 seconds. Everything, the script included, ran on one computer with 4 cores. Your numbers will differ:

| 95% were faster than | Target | Challenge 8, one copy with SQLite | Now, three copies and Postgres |
|---|---|---|---|
| every search (QR-03) | 300 ms | 264 ms | 240 ms |
| every confirmation (QR-04) | 500 ms | 66 ms | 35 ms |

No request failed. With 20 people who never pause, we got 174 requests a second. That is hardly more than the 170 of one copy, and 95% of searches took up to 1,083 ms, which misses the target. **Three copies on one computer are not three computers.** They share four cores with the database, and the database used most of them. What the copies bring here is that one may stop. What they would bring on separate machines we did not measure.

A query needed care when it moved. Postgres first answered the search with a plan that looked at all open loans. The word `EXPLAIN ANALYZE` in front of a query shows its plan. The fix was to put only those conditions into the question that the person really asked for.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The size of the catalog and the times above are separate measurements, and they are not part of the saved run.

The PRD's check is: **the Challenge 9 test has one winner with three copies running, even if one is stopped.**

| Area | Test |
|---|---|
| The test of Challenge 9, turned round | three programs, 100 rounds: one winner in each, and in the database no drill is promised twice. Nobody was told "Confirmed" without being saved |
| What two people read | in Chrome, Ben and Cal press "Borrow now" at two copies in the same moment. One is confirmed, the other reads why not, and Ana reads one name at all three copies. The number on the screen leads to the copy and the reason |
| Even if one is stopped | five containers, 400 rounds each time, and in the middle of them b is stopped, killed or frozen for four seconds, or the database restarts: one winner in every round, nothing twice, nothing lost |
| Replaced one by one | 1,000 rounds while a, b and c are each stopped, removed and started: the same, and all three ended politely |
| Each guard alone | constraint only, two raw connections that both hold an overlapping row before either commits: 50 of 50 rounds with one. The same without the constraint: two in 50 of 50, so the test can fail. Lock only: one winner in 30 rounds of 12 people |
| One save | reservations of one item swap their times in any order, and a missed pickup makes room for the next person: both are saved at once |
| Killed or frozen with the lock | the next person gets the drill at once, or after about 2 seconds, or after 8 if it froze between its questions. The frozen copy saves nothing when it wakes up |
| Cut at the commit | before and after the database heard it: 503, and the same key at another copy gives exactly one reservation |
| A person during all this | in Chrome, through the door: with b killed, Ben opens every screen and borrows a drill. Then all copies start again. No screen fails, and he is still signed in |
| A copy killed | 15 times, and the next six questions through the door are answered each time |
| No database | 503 with a sentence, and the product comes back by itself |
| The page without a database | "Still waiting for an answer.", then "No answer". A page that is loaded anew says that it did not load, and shows no sign-in form. When the database is back, the same press leaves one reservation |
| Challenge 9's other faults | a session and a request key count at every copy, codes and member IDs are unique, one handover is accepted and two are refused, five wrong sign-ins over two copies are five, and a stranger who comes through the door cannot lock Ana out |
| Three starts | three copies on one empty database: three people, two items |
| Numbers | 400 listings from 12 threads: a reader never sees a gap. With a sequence, it does |
| Three sweeps | each reminder arrives once |
| Moving | every value of every table arrives. A file that breaks BR-04 does not arrive at all |

The exception row for this challenge is "Part of the product stops or is cut off" (BR-04, BR-14), and the rows above from "Even if one is stopped" to "No database" are its tests.

**Every earlier test still passes,** on Postgres. Changed openly: the tests of the SQLite upgrade, of crashes at each statement, and of `fill.py` left with those tools, and tests that looked into the file now ask the database.

**The tests need Docker.** They start one Postgres with its data in memory, and every test gets a database of its own: `CREATE DATABASE test_7 TEMPLATE resourcehub` copies the empty tables in a few hundredths of a second. So no test can see what another one saved.

## What's Missing

- **Another copy shows old pages for up to 5 seconds.** `Recent` hears only of commits in its own copy. Ana renamed her drill at copy a, and copy b went on showing the old name for 5.0 seconds. A reader who is sent from copy to copy can even see new, old, new. Nobody is booked wrongly, because the cache never decides. Challenge 11 gives all copies one cache.
- **Nothing limits how much one person asks.** Challenge 11.
- **One database does all the work,** and is the only one who can. If it stops, the product waits. Challenge 12 moves reading to replicas, 13 spreads the items over several databases, and 20 shows how a group agrees on a new leader.
- **The first door.** nginx, too, is only one. The PRD names no challenge for it.
- **A copy that runs but cannot reach the database** is not taken out. The door would have to ask each copy how it is, and the health check in the image asks only if the program answers.
- **Going live.** The PRD says that Release 1 goes live after this challenge. The program could, but a public service also needs a server on the internet with HTTPS, the `Secure` flag on our cookie, backups of `db-data` that somebody has tried to restore, and the private sandboxes with sample data that the PRD promises to visitors. No challenge of this roadmap covers these four.
- **A change of the tables** on a running product. `schema.sql` knows only how to begin. No challenge names this.

## Notes

- **Share the truth, copy the rest.** Three copies are easy because they own nothing. Everything that must be right lies in one place, and what lies in the copies may be lost at any moment.
- **A lock belongs where everybody passes.** In a process it reached threads, in a file it reached one machine, in the database it reaches all copies.
- **Check in the program, forbid in the database.** The first gives a good sentence. The second is there on the day when the first has a mistake.
- **"No answer" is not "no".** After a broken line you do not know. Do not guess: make it safe to ask again.
- **Every wait needs an end,** and the outer one must be longer than the inner one.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| SERIALIZABLE isolation instead of a row lock | Postgres finds conflicts by itself, without `FOR UPDATE` | the loser gets an error and must start again. A short wait gives a good answer the first time |
| Only the constraint, no lock | less waiting | errors in place of answers, and the other rules of the desk (one open loan, readiness, the request key) need the turn as well |
| An advisory lock per item | works without a row | the item always has a row, and that lock is freed with the transaction, too |
| A person always to the same copy | fewer old pages | hides the staleness and does not end it. When that copy stops, it is back |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| Copies `a`, `b`, `c` behind the door | App copies, several identical | this is its final shape |
| One Postgres for everything | Item shards: Postgres, split by item, "the database itself refuses overlaps" | 13 |
| The row lock and the constraint | the same two, in the shard that owns the item | 13 |
| Search and lists ask the same Postgres | Read replicas, copies that are seconds behind | 12 |
| `Recent`, one per copy | Shared cache (Redis) | 11 |
| The sweep in every copy | Job queue, then the Reservation workflow | 14, 18 |
| A table `activity`, written in the same commit | Event log, which gets the committed changes | 15 |
