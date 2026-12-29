# Challenge 12 — Read Replicas

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,110 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-11-redis-cache`. Next: `challenge-13-sharding`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

After Challenge 11, three copies of the program and one cache stand in front of one database. The cache helps when many people want the same thing. But people mostly want different things, and then every question reaches Postgres. In the load of Challenge 11, with 200 people, the cache could answer only about 2 of 100. The database spent 82 seconds of processor time on one minute of visitors, and nearly all of it went into searches. Bookings were a small part.

A fourth copy of the program does not help, because the copies are not what is busy. A second database with the same data would help, as somebody could then search there while others book here. But two databases with the same data brings back the fear of Challenge 9: which one is right?

So this challenge adds one database and one idea. The second database repeats what the first one did, a moment later. It may only be read. **For every read, we decide whether "a moment ago" is good enough**, and there is one person for whom it never is:

- Ben books a drill. He opens Activity a second later. If the answer comes from the second database, his booking may be missing.
- He thinks that it failed, and books again.

That is worse than a slow page. So the PRD demands it: "make sure members always see their own changes".

Phase 4 begins here. It is about more people, more items, and parts that fail.

## Product

A member sees no new screen and no new sentence. For whoever runs the product:

| Command | What it does |
|---|---|
| `docker compose up --build` | starts seven containers now: `replica` is new |
| `docker compose exec replica psql -U resourcehub` | look into the second database. It refuses every change |
| `docker compose stop replica`, `start replica` | take it away and bring it back. Nothing else stops |
| `REPLICA_MAY_LAG=1000 docker compose up -d` | how many seconds behind it may be before we stop using it. The usual is 4 |
| `python explain.py *.log` | also says how many lists the replica read, and why it did not read the others |

### The strict rules

1. **The replica never decides (BR-14).** Reserving, approving and handing over use the main database only.
2. **Members see their own changes at once,** at every copy and on every device, however far the replica is behind.
3. **Other people's changes may be missing for up to 4 seconds** in searches, Activity and past borrowings.
4. **If the replica is further behind than that, stopped or silent, the main database reads,** and nobody gets an error.
5. **A confirmation never waits for the replica.**
6. **Only a complete answer goes into the cache.** What the replica made while it was behind is shown once and not kept.

### What this delivers

The PRD lists no new FR for this challenge. It keeps QR-05 (a change shows in search in under 5 seconds) and BR-14 true with a second database, and adds to QR-06, because the replica is one more supporting part that may fail. It is the first of the seven steps to milestone M5.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben sends a POST that books EQ-1001 and a moment later opens his activity. Cal searches for a drill. Both go through the door to three identical copies of the program. Inside copy a, before a list is read, two questions are asked for this member: has the replica their last change, and is it at most 4 seconds old? If both are true the replica reads, otherwise the main database. The container db holds the one truth, with R-1 Confirmed and the counter changes of M-102 at 7. Its log goes line by line to the new container replica, which holds the same tables a moment ago, with the counter still at 6. So Ben's list comes from the main database and his booking is there, and Cal's search comes from the replica and may be up to 4 seconds old. The cache keeps an answer only if nothing was missing in it. Nobody waits for the replica.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

Two words first, because "copy" is already taken. In this project, a **copy** is one of the three running programs a, b and c. The second database is called the **replica**, and the first one is the **main database**.

**What does the main database send?** Not our SQL, and not whole tables. Before Postgres changes a table on the disk, it writes what it is about to do into a file that only grows at its end, the **write-ahead log**. A commit is done when its line in that file is on the disk. If the machine dies, Postgres reads the file at the next start and does everything again. You have relied on this since Challenge 10.

A replica uses the same file for a second purpose. It gets the log over the network and repeats every line, as if it were always starting again after a crash. This is called **streaming replication**. So the replica holds the same tables, indexes and rows, in the same order of commits. What was one transaction on the main one appears as one transaction on the replica: a reservation never shows there without its notifications.

**The new data is one number per member.** The table `counters` of Challenge 10 holds it, so there is no new table:

```
          name          | last
------------------------+------
 changes of M-101       |    2
 changes of M-102       |    2
 items                  | 1002
```

Whenever Ben changes something, `changes of M-102` goes up by one *in the same transaction*. So the number travels to the replica together with the change. If the replica says 2 and the main one says 2, the replica has everything that Ben ever did.

**Who reads what?**

| Read | From | Why |
|---|---|---|
| Everything inside a booking, approval or handover | main | it decides |
| Sessions and wrong sign-ins | main | a person who has just signed out must be out |
| An item's page, "is this time free?" | main | the next click is a booking, and it is a cheap read by key. So a kept page is always complete |
| My borrowing, My equipment, Incoming requests, disputes, notifications | main | people act on them, and they are short |
| A search that is not in the cache | replica | the expensive part, and a booking checks again anyway |
| Activity and past borrowings | replica | they only grow, and nobody decides by them |

The last two rows are the "browsing and history" of the PRD.

#### Process

**A change** is as before, with one more row:

```
Ben ──► door ──► copy a ── lock, load, decide ────────────► main:    R-1 saved
                        ── changes of M-102 = 7, COMMIT ──► main:    on its disk
Ben ◄───────────────────   200 Confirmed, and only now
                                                            main ──log──► replica, a moment later
```

The main database does not ask whether the replica has got it. This is **asynchronous** replication. The other way is **synchronous**: a commit then waits until the replica has it too. That would cost every booking a trip to a second machine, and if the replica stopped, all bookings would stop with it. We chose asynchronous, and it has a price: if the machine of the main database burns down, the last few commits may not have reached the replica, although people were told "Confirmed". A restart loses nothing, so BR-12 holds.

**A read** goes through five steps:

1. The copy finds out who asks, from the main database, as always.
2. It asks the main database for this member's number, and for the place where its log ends now.
3. It asks the replica three things. Is your number for this member as high? Have you repeated the log up to that place? If not, when was the last commit that you have?
4. Number too low, or too old: the main database reads the list. Otherwise the replica does.
5. The list goes out. It goes into the cache too, if the replica had everything at step 3.

![A time axis. On the main database, a commit saves R-1 of Ben and in the same transaction sets changes of M-102 to 7. The same commit is 3 seconds on its way in the log. Until then the replica has no R-1 and says 6, after that it has both. One second after the commit Ben opens his activity: 7 at the main one, 6 at the replica, so the main database reads and R-1 is there. Cal searches in the same second: he changed nothing lately, his numbers are equal, the replica is 3 seconds old and 4 are allowed, so the replica reads and the drill still looks free. After 4 seconds Ben looks again: 7 and 7, and the replica reads. Below: if Cal books that drill, the main database refuses, since an old list can never decide. If the replica is 5 seconds behind, the main database reads for everybody. If the replica stops or hangs, the main database reads every list, and one request in 5 seconds tries again. If the main database stops, nobody takes over.](./concept.png)

**Why is the replica behind at all?** The log line must cross the network, be written there, and be repeated. That took 0.3 milliseconds here, on one computer. It takes longer when the network is slow or the replica is busy, and it takes for ever when the replica stands still. The delay is called **lag**. You cannot promise a small one. You can only notice a large one, which is what steps 2 and 3 do.

**Two questions, because they protect two people.** The number protects Ben from missing his own change, and it is exact at any lag. The age protects Cal from a search that is older than QR-05 allows. A single rule would not do. By age alone, Ben could miss his booking for 4 seconds. By number alone, Cal could look at yesterday's drills whenever replay has stopped.

**How do we know the age without comparing two clocks?** The replica names the time of the last commit that it has repeated, and that time was written by the main database. The main database says what time it is now. Both come from one clock. The result is "at most this old": in a quiet hour the last commit can be long ago, and the moment something new is on its way, the replica looks older than it is. Then the main one reads, which is never wrong. If the replica has the whole log, it is not old at all, whatever the time says.

**And the cache?** Challenge 11 promised that a page under version `365f` was read after the commit that made that version. A replica that is behind breaks this promise quietly: Ana renames her drill, Cal searches under the new version, the replica answers with the old name, and that answer would be kept as if it were new. A second later the replica has caught up, Ana searches, and the cache hands her the old name. We built exactly this fault, and the test caught it.

So `make` now says whether its answer is complete, and the cache keeps only those. The rule of Challenge 11 is true again, word for word. It also keeps the ages from adding up. A kept answer was complete when it was read, and ends after 4 seconds. An answer from a replica that is behind is up to 4 seconds old, and is not kept. Nothing is ever 4 plus 4.

**Pages of a list.** Page 1 may come from the replica and page 2 from the main database. This works because a place names the last line that you saw and not its number (Challenge 7). No line comes twice, and what was there when you began is not skipped. An item listed in the last seconds may be missing at the end, as if it had come during the walk.

#### Infrastructure

```
        ┌─────────────────────────────────────────────────────────────────────────┐
        │                       Your Machine + OS + Docker                        │
        │            ┌─ network ───────────────────────────────────────────────┐  │
        │            │ ┌────────┐     ┌─────────────┐      ┌────────────────┐  │  │
  Ben   │ 127.0.0.1  │ │  door  │  ┌─►│ container a │◄──┬─►│ db   Postgres  │  │  │
   O  ◄─┼─► :8000 ───┼►│ nginx  │  │  └─────────────┘   │  │ decides        ├──┼──┼─► volume
  /|\   │            │ │        │  │  ┌─────────────┐   │  └───────┬────────┘  │  │   db-data
        │            │ │ to the │──┼─►│ container b │◄──┤          │ its log   │  │
        │            │ │ next   │  │  └─────────────┘   │  ┌───────▼────────┐  │  │
  Cal   │            │ │ living │  │  ┌─────────────┐   ├─►│ replica        │  │  │
   O  ◄─┼─► :8000 ───┼►│ copy   │  └─►│ container c │◄──┤  │ only reads, may├──┼──┼─► volume
  /|\   │            │ └────────┘     └─────────────┘   │  │ be behind      │  │  │   replica-data
        │            │                                  │  └────────────────┘  │  │
        │            │                                  └─►  cache  (Redis)    │  │
        │            └─────────────────────────────────────────────────────────┘  │
        └─────────────────────────────────────────────────────────────────────────┘
```

**Infrastructure** grows by one server with its volume. The problem that forces it: one Postgres does all the reading. **Data** grows by one number per member. **Process** grows by two small questions before a list. No rule in `LendingDesk` changes, and no question in `lists.py`.

**What happens when one of them stops?**

| Stopped | What members notice |
|---|---|
| The replica is stopped or frozen | a request may take half a second longer. Then the main database reads everything |
| The replica comes back | nothing. It repeats what it missed, and is used again when it has caught up |
| The main database | every request that needs to know who you are gets 503 after 3 seconds, as in Challenge 10. Nobody can book, and nobody can browse. The files of the page still come, so the page can say so |
| Only the way from *one* copy to the main database | that copy says 503, although it still reaches the replica. The two others answer as always. A press is repeated by the page, and a screen has "Try again" |

The last two rows may surprise you. The replica holds everything and answers, so why does nobody read there? Because a copy without the main database cannot know two things: who asks, as the sessions are in the main one, and what this member did last, which would have to be compared. It could only guess, and then Ben might miss his booking after all. So it says "I cannot reach my data", which is true, and does not show a list that may lack something. The door does not ask another copy after a 503 (Challenge 10), so while one copy is cut off, about a third of the questions get this answer.

We do not let the replica take over either. To make it the new main database is one command, but somebody must first be certain that the old one is really gone. Otherwise there are two main databases, and we are back in Challenge 9. Choosing a new leader safely is the subject of Challenges 19 and 20, on other examples. **This replica makes reading cheaper. It does not make the product survive the loss of its main database.**

### Compile-Time — How to Implement It

The run-time asks for a second Postgres that starts itself, a number that goes up with each change, one class that chooses the database, and a connection that does not wait for ever. `desk.py`, `lists.py`, `schema.sql`, `notifier.py` and `door.conf` stay as they are, no package is added, and the page changes in one place.

#### `replica.sh` and `pg_hba.conf`: how a replica begins

```sh
set -e
if [ ! -d "$PGDATA" ]; then
    rm -rf "$PGDATA.new"
    until pg_basebackup -h db -U resourcehub -D "$PGDATA.new" -R; do sleep 1; done
    mv "$PGDATA.new" "$PGDATA"          # all of it, or nothing
fi
exec postgres
```

1. **`pg_basebackup`** comes with Postgres. It copies the files of a running database, and the log that was written meanwhile. **`-R`** adds a file that says "you are a replica" and the address to follow.
2. **Copy beside, then rename.** If the container is killed in the middle, the next start begins again and does not take half a database for a whole one.
3. **At the second start** the folder is there, so Postgres only goes on where it stopped.

The official image lets people in by password, but not for replication, which has a line of its own in `pg_hba.conf`. We mount that file, so an old volume `db-data` gets the new line too:

```
# kind   database     user         from       how
local    all          all                     trust             # inside the container
host     all          all          all        scram-sha-256     # everybody else gives a password
host     replication  resourcehub  all        scram-sha-256     # "all" does not include this one: reading the whole log
```

The replica signs in as `resourcehub`, the user that we already have. A real product would give it a user that can do nothing else.

#### `compose.yaml`: one more service

```yaml
  db:
    command: ["postgres", "-c", "hba_file=/etc/pg_hba.conf", "-c", "wal_keep_size=1GB"]
    ...
  replica:                                      # repeats what db does. Nobody waits for it, as for the cache
    image: postgres:18-alpine
    user: postgres
    entrypoint: ["sh", "/replica.sh"]
    environment: { PGPASSWORD: "${DB_PASSWORD:-demo}" }
    volumes: ["replica-data:/var/lib/postgresql", "./replica.sh:/replica.sh:ro"]
    depends_on: { db: { condition: service_healthy } }
    healthcheck: *answers
```

The copies get `REPLICA_URL` and `REPLICA_MAY_LAG`, and no `depends_on: replica`. `db` also mounts `pg_hba.conf`, and its health check gets the name `&answers` and `interval: 10s`.

**`wal_keep_size` answers a real question:** how much log should the main database keep for a replica that is away? Postgres offers a **replication slot**, which keeps everything until the replica has it. If the replica never comes back, the log fills the disk, and then the *main* database stops. We chose the other way: keep 1 GB, and no more. A replica that missed more than that can never catch up. We tried it, and it says so:

```
FATAL:  could not receive data from WAL stream: ERROR:  requested WAL segment 0000000100000000000000E7 has already been removed
```

The product goes on, because such a replica is too old and is not used. The cure is a new copy. It took under 5 seconds with our 100,000 items:

```
$ docker compose rm -s -f replica && docker volume rm resourcehub_replica-data && docker compose up -d
```

The helper gives way, and not the part that decides.

#### `storage.py` and `catalog.py`: the number goes up with the change

```python
def count_change(db: Connection, who: str) -> None:
    """One more change of this member. The number reaches the replica together with the change, see replica.py.
    It comes after the item and before the notifications in every transaction, so nobody waits in a circle."""
    next_number(db, f"changes of {who}")
```

`Catalog.desk(code, who)` calls it, if somebody asked for the change and a row differs:

```python
                storage.save(db, item_id, before, after)
                if who and after != before:
                    storage.count_change(db, who)
                storage.add_notifications(db, notices)
```

Listing an item and editing a profile call it too. Things worth noticing:

1. **The order of locks is fixed:** the item, then this number, then the notifications by member. With another order, two transactions could each hold what the other wants, the deadlock of Challenge 10.
2. **What does it cost?** One row per change. Two changes of the *same* member at the same moment now wait for each other, but only from here to the commit, since the number comes nearly last. Different members never wait for each other here. A single counter for the whole product would make everybody wait in one queue.
3. **Opening Activity can save a deadline** that has passed (Challenge 7). That counts as the reader's own change, so the list they are opening shows it.

#### `replica.py`: which database reads this list?

```python
MAIN = """
SELECT coalesce((SELECT last FROM counters WHERE name = %(name)s), 0) AS number,
       pg_current_wal_flush_lsn() AS position, clock_timestamp() AS now"""

REPLICA = """
SELECT coalesce((SELECT last FROM counters WHERE name = %(name)s), 0) >= %(number)s AS has_own,
       pg_last_wal_replay_lsn() >= %(position)s::pg_lsn AS complete,
       extract(epoch FROM %(now)s - pg_last_xact_replay_timestamp())::float AS age"""
```

A place in the log has the type `pg_lsn`, for "log sequence number". It is a count of bytes, so a larger one is later.

```python
    def read[T](self, who: str, make: Callable[[Lists], T]) -> tuple[T, bool]:
        """The list, and whether it holds everything that was committed when we began."""
        ...
        there = self._how_far(who)
        why = self._why_not(there)
        if not why:
            try:
                answer = make(self.replica)
                ...
                return answer, there["complete"]
            except NotFound:                # perhaps it is only not there yet
                why = "not there"
            except (Unreachable, psycopg.Error):
                why = "gave up"
        note("read", where="main", why=why)
        return make(self.main), True

    def _why_not(self, there: dict | None) -> str | None:
        """The reason not to read from the replica now, if there is one."""
        if there is None:
            return "away"
        if not there["has_own"]:
            return "own change"
        if not there["complete"] and (there["age"] is None or there["age"] > self.may_lag):
            return "too old"
```

1. **`self.main` and `self.replica` are two `Lists`,** the class of Challenge 7, each with another database. That is why `lists.py` did not change.
2. **First the main one, then the replica.** The main one says how far it is *now*, and the replica must have reached that. In the other order, a commit could slip in between and nobody would notice. In a search, both come after the version in Redis, so the order of Challenge 11 holds too.
3. **"Not there" is not "no".** An item that was listed a second ago is unknown to the replica. A 404 from a replica would be a wrong answer, so the main one has the last word.
4. **The replica may break off a question.** The main one throws away old rows, and that is in the log too. If a long question at the replica still needs them, the replica waits, 30 seconds by default, and then ends the question with "conflict with recovery". For us this is one more "gave up", and the main one reads.

`_how_far` asks the two questions above. If the replica is silent, it leaves it alone for 5 seconds, and then **one** request tries while the others go on. This is the idea of `Shared` in Challenge 11 with one line more.

In `api.py`, each of the four routes changes in the same way:

```python
        page, _ = replica.read(who, lambda lists: lists.past(who, after))
        return shown(page, views.past)
```

#### `app.js`: two questions, and perhaps two databases

Pickup and return shows what ended last. For this it asks twice: for the history of the item, which knows the order, and for the past borrowings, which have the rest. Each question decides anew which database reads it, so one answer can be older than the other. The page had a rule for this already: if the past list does not have what the history names last, it shows nothing about the past, and never an older reservation.

The other way round it had a fault. The history was old, and the past list knew already that a pickup was missed. The page then took the time of the last line that the history had, and said "It was not collected by" with the time of the approval. Now it takes the time only from the line that names this ending, and without that line it shows nothing:

```js
  const pickup_deadline = at(line.reason);        // the history may come from the replica, and not know this ending yet
  return pickup_deadline && { ...line, pickup_deadline };
```

The next look has both. **As soon as two answers are put together on one screen, ask what it shows if one of them is older.**

#### `database.py`: a connection that does not wait for ever

A stopped server is easy, because the connection breaks. A *frozen* one keeps it open and says nothing, and a time limit inside that server is frozen too. So the limit must be on our side:

```python
class Impatient(Counting):
    """A connection that does not wait for a server that hangs. Only for reading: a change could have been saved."""
    patience = 2            # seconds, for each answer

    def wait(self, answer, *given, **options):
        try:
            return super().wait(answer, timeout=self.patience)
        except OperationalError:
            if self.info.transaction_status == psycopg.pq.TransactionStatus.ACTIVE:
                self.close()                        # its answer may still come, and nobody must take it for the next one
            raise
```

`ReplicaDatabase(Database)` uses this class, makes no tables, and may be away when the program starts. Before a connection leaves the pool, it gets an empty question with half a second to answer. That finds a frozen replica quickly, and a long search still has its 2 seconds. Why two limits? With one of 2 seconds for both, a frozen replica pushed our searches over the target of QR-03, because people who ask for the same search wait for the first of them.

#### `cache.py`: keep only what is complete

```python
            answer, complete = make()               # reads the database, and takes its time
            left = KEEP_FOR.total_seconds() - (monotonic() - since)
            if complete and left > 0:
```

### Build order

1. Copy `challenge-11-lending-desk` to `challenge-12-lending-desk`. Add `replica.sh`, `pg_hba.conf` and the service. Change something, and look for it with `psql` at the replica. Try to change something *there*.
2. Write `ReplicaDatabase` and a `Replica.read` that always takes the replica. Everything still seems to work.
3. Set the replica 5 seconds behind, and write the test of the "done when". Watch it fail.
4. Count the changes and compare the numbers. The test passes.
5. Pause the replay, and see that Cal never gets news any more. Add the age.
6. Write the test in which Cal's old search is kept for Ana. Watch it fail, and let `make` say whether it is complete.
7. Stop, freeze and restart both databases. Add `Impatient` and the 5 seconds.

## Run It

```
$ docker compose up --build -d --wait
```

This took 6.8 seconds here, with everything downloaded before. Is the replica following?

```
$ docker compose exec db psql -U resourcehub -xc "SELECT state, sync_state, sent_lsn, replay_lsn, replay_lag FROM pg_stat_replication"
-[ RECORD 1 ]----------------
state       | streaming
sync_state  | async
sent_lsn    | 0/32494F0
replay_lsn  | 0/32494F0
replay_lag  | 00:00:00.000315

$ docker compose exec replica psql -U resourcehub -c "DELETE FROM sessions"
ERROR:  cannot execute DELETE in a read-only transaction
```

**Now hold it back.** First without the limit on the age, so that you see the number alone at work:

```
$ REPLICA_MAY_LAG=1000 docker compose up -d --wait
$ docker compose exec replica psql -U resourcehub -c "ALTER SYSTEM SET recovery_min_apply_delay = '5s'" -c "SELECT pg_reload_conf()"
```

Open `http://127.0.0.1:8000` in two browsers, as Ana and as Ben. Give the drill a window on Saturday, and move the demo clock by a minute, so that the newest line stands on top. Then let Ben ask for the drill (his fourth request in our run), and open Activity in both, again and again. We asked once a second for the newest line of each:

```
 seconds   Ben's Activity         Ana's Activity
   0.0     R-4 Ben requested      R-3 Ben requested
   1.0     R-4 Ben requested      R-3 Ben requested
   5.0     R-4 Ben requested      R-3 Ben requested
   5.9     R-4 Ben requested      R-4 Ben requested
```

Two people look at the same history in the same second and see different things, and both are served correctly. The logs say why. The first two lines are at 0 seconds, the last two at 5.9:

```
$ docker compose exec a sh -c 'grep -h "\"read\"" *.log | sort'
{"at": "2026-12-24T13:33:36.467+00:00", "id": "379da7b8df28bb7f", "ms": 12.8, "event": "read", "where": "main", "why": "own change"}
{"at": "2026-12-24T13:33:36.502+00:00", "id": "2f30eee16cbea98c", "ms": 18.1, "event": "read", "where": "replica", "age": 4.5}
...
{"at": "2026-12-24T13:33:42.372+00:00", "id": "9c92acef7a5768c8", "ms": 6.8, "event": "read", "where": "replica", "age": 0}
{"at": "2026-12-24T13:33:42.391+00:00", "id": "6c9a3113b133a2b0", "ms": 5.9, "event": "read", "where": "replica", "age": 0}
```

**With the usual limit** (`docker compose up -d --wait`), and still 5 seconds behind, Ana saw Ben's next request at once too. Her line in the log then says `"where": "main", "why": "too old"`. So a replica that is always 5 seconds behind is of little use to us, and does no harm.

**Freeze it.** First take the delay away, with `ALTER SYSTEM RESET recovery_min_apply_delay` and `pg_reload_conf()` as above. Then, with the cookie of a signed-in browser:

```
$ docker compose pause replica
$ for i in $(seq 12); do curl -s -o /dev/null -w "%{http_code} %{time_total}\n" -b cal.jar http://127.0.0.1:8000/api/past; done
200 0.512177
200 0.514117
200 0.516754
200 0.010994
...
```

Each of the three copies found out for itself, once. After `docker compose unpause replica`, each wrote one line `replica-back`.

`python main.py --demo` without containers works as in Challenge 11. Without `REPLICA_URL`, the main database reads everything.

### What did it take off the main database?

We used the large catalog (100,000 items, 1,019,800 past reservations) and the mix of Challenge 10: 200 people with about 2 seconds between two clicks, for 60 seconds, one run each, after a short warm-up. Everything ran on one computer with 4 cores. Your numbers will differ.

| `python check.py --people 200` | Challenge 11 | Now | Replica stopped | Replica frozen |
|---|---|---|---|---|
| Processor time of the main database | 82 s | **8 s** | 94 s | 85 s |
| Processor time of the replica | – | 80 s | – | not counted |
| Searches (QR-03, target 300 ms), median and 95% | 17 and 100 ms | 19 and 225 ms | 22 and 243 ms | 19 and 245 ms |
| Searches under 300 ms | 99.3% | 99.4% | 97.6% | 97.3% |
| Confirmations (QR-04, target 500 ms), 95% | 22 ms | 18 ms | 24 ms | 24 ms |
| Answers with 5xx | 0 | 0 | 0 | 0 |

**Nine tenths of the work left the main database.** The work did not get less: 82 seconds before, 88 now. It moved, and it moved to a place that we can have more than once.

**Nothing got faster,** and one computer cannot show more than that. Both databases share the same 4 cores, so the replica adds no power here. On a second machine it would. (The 95% of all searches jumps between 100 and 240 ms because 5% of our searches are of a slow kind, as in Challenge 11.)

Of 3,719 lists, the replica read all but 2. Those two people had changed something a moment before. Under a load that keeps all 4 cores busy (20 people without a pause), the replica fell behind more often, and 3,051 of 6,220 lists went to the main one because of "own change". That load still misses QR-03, before (1,041 ms) and now (910 ms). So a replica takes the least off exactly when people write the most. **It multiplies reading. It does nothing for writing,** because every replica must repeat every write.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The tables of times above are separate measurements, and they are not part of the saved run.

The PRD's check is: **with the copy 5 seconds behind, members still see their new booking right away.**

| Area | Test |
|---|---|
| The check itself | seven containers, the replica 5 seconds behind and no limit on the age: Ben borrows, and six answers through the door all have it. The replica gets it 5 seconds later. The same with the replay paused. Without the number, the test fails, as it should |
| What two people read | in Chrome, while the replica stands still: Ben cancels, and his Activity shows it at once. Ana's does not yet, but her notification and the page of her drill do. Pickup and return never names an older ending as the last one of Ben, and never a wrong time |
| Every kind of own change | listing, renaming, requesting, withdrawing, and a new name of the member show at once, at the other copy too, while the replica stands still. A stranger sees the old state |
| Random steps | 600 random steps while the replica stops and goes: each list holds all the reader's own changes, and was right at some moment since the replica stopped |
| The cache | an old search made for Cal is never kept for Ana. With "keep everything", the test fails |
| QR-05 | Ana changes her drill about 5 times a second. The oldest search that anybody got was 2.0 s old with the replica 2 s behind, and 3.8 s with 5 s |
| Too old, and quiet | past the limit the main one reads. A quiet hour does not make the replica look old |
| Walks | pages from both databases in turn, with new items in between: nothing twice, and nothing skipped that was there at the start |
| An old list never decides | Cal books what the replica still calls free, and is refused |
| The number | goes up with the change or not at all. 400 changes of two members in 20 threads at two copies: all are counted, no deadlock |
| Replica stopped, frozen, or it breaks off a question | every answer is 200, and the longest took about half a second. 400 rounds of the race each: one winner in every round |
| Replica back, volume lost, main one restarted | it catches up, or copies everything again |
| Main one stopped | the replica has every booking and refuses every change. The product says 503, and nobody takes over |
| One copy cut off from the main one | it still reaches the replica, and says 503 to every question. The other copy answers |

**Every earlier test still passes.** Changed openly: in the tests of the cache, `make` for a search now also says whether its answer is complete. The tests start a second Postgres that follows the first.

## What's Missing

- **Writing is as it was.** Every booking still goes to one database, and more replicas would not change that. Challenge 13 splits the items over several.
- **Searches are cheaper for the main one and not cheap.** The replica runs the same long questions. Challenge 17 keeps ready-made views.
- **Somebody else's news may come late.** Ben reads the notice "Confirmed", which comes from the main one, and for up to 4 seconds his Activity may not show Ana's approval. PRD and QR-05 allow this, and it is not Ben's change. In the same 4 seconds, a search can also go back a step: a kept answer already had Ana's new item, and the next one comes from the replica, which does not have it yet. And if somebody asks for Ana's drill and withdraws at once, her Pickup and return may still name the ending before that one.
- **One gap of Challenge 11 is still there.** If Redis misses the new version, an old search can be found for up to 4 seconds, also by the member who made the change. Lag plays no part in it.
- **Time limits and "leave it alone" now exist twice,** for Redis and for the replica, each written by hand. Challenge 16 makes one careful tool of them.
- **The main database is still the only one that decides.** If it is gone, the product stands still until it is back. No challenge of ResourceHub changes that.
- **A replica is no backup.** It repeats a wrong `DELETE` as faithfully as everything else. Backups, HTTPS and the demo sandboxes are still open, as Challenge 10 said.

## Notes

- **A replica repeats the log.** It is not a second opinion. It is the same database, a moment ago.
- **For every read, ask: does a moment ago matter, and to whom?** The same history may be old for one reader and must not be for another.
- **Let the proof travel with the change.** The number and the booking are one transaction, so whoever has one has the other. No clock is needed, and it works on every device.
- **Never keep an old answer under a new name.** Two places that may each be a little old can add up, unless one of them says so.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| Read from the main one for some seconds after a member's change | no number to count | it guesses the lag. At 5 seconds it breaks the promise if you guessed 3, and with a paused replay it always does |
| Keep the place in the log of the last change in the member's cookie | no question to the main one for the number | the member's phone does not know what the laptop did. And a busy replica would have to repeat everybody's changes up to there |
| Wait until the replica has caught up | the main one reads even less | the request takes as long as the lag |
| Synchronous replication | no confirmed booking is lost with the machine | every booking waits for a second machine, and stops with it |
| More replicas | more reading | two replicas are behind by different amounts, so a list could go back in time between two clicks. The number would still protect each member |
| A slot for the replica | it can be away for as long as it likes | it can fill the disk of the main one |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `replica`, seconds behind, serves browsing and history | Read replicas: "Copies, seconds behind. Serve browsing and history" | this is its final job. 13 decides how replicas and shards go together |
| `db`, one Postgres for all items | Item shards | 13 |
| `Replica.read` chooses for each list | Read queries: "Members always see their own changes right away" | 13 asks several databases, 17 asks Read views |
| Activity is read from the tables of the items | Activity history, built from the Event log | 15 |
| Searches run over all items at the replica | Read views | 17 |
