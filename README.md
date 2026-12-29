# Challenge 16 — Timeouts and Circuit Breakers

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,244 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-15-kafka-events`. Next: `challenge-17-cqrs`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Seventeen containers run now, and booking needs only a few of them. We have stopped the others one by one, and booking went on. But a machine does not always die cleanly. Sometimes it takes your question and says nothing.

**Slow is worse than dead.** A server that is off refuses the connection, and you know that at once. A server that hangs keeps you waiting. While you wait, you hold a thread and perhaps a connection to a database. You hold them for nothing, and the next person cannot have them.

We tried it with Challenge 15. Four people borrow drills, and 60 others search. Then we made every search by words slow, and nothing else:

| Challenge 15, for 25 seconds | Bookings confirmed | Median | 95% |
|---|---|---|---|
| Everything well | 700 of 700 | 27 ms | 76 ms |
| Searches slow | 8 of 11. Three people gave up after 30 seconds | 1,395 ms | 30 s |
| Searches slow, both replicas silent | **0 of 4** | 30 s | 30 s |

No booking needs a search. Still, the slow searches stopped them all, and the logs show how:

1. **They took what everybody shares.** A copy has 40 threads and 10 connections to each database. The searches had them.
2. **A shard that was only busy looked dead.** No connection was free for three seconds, so the copy decided that the shard was away. For the next 5 seconds it refused the bookings, too.
3. **A copy that was only slow looked dead.** After 5 seconds without an answer the door gave the search to the next copy, which made more work, and stopped using the first one for 3 seconds. Soon it had no copy left to ask. In a run of 90 seconds it answered 4,064 requests with 502, all by itself.

Each of these three rules was sensible when we wrote it. Together they turned something slow into a product that was down.

## Product

What a member notices: a booking is as quick as ever, whatever the helpers do. And there are two new sentences, for searches, Activity and the history of an item:

| Message | When |
|---|---|
| "Many people are searching at this moment. Try again in a few seconds." | this copy already runs as many searches as it may. Told at once |
| "That takes too long at this moment. Try again, or ask for less." | the database gave the question up after one second |

What you see stays on the screen, and the page says that it is the list from before. What you typed stays, too. And a whole loan, from the request to the inspection, can be done while every search is refused.

There is no new container, table, package or tool. `twice.py` learns one option, so that you can see all this yourself. With `python twice.py --searching 60`, three people race for drills as before, while 60 others search, and it prints how long the three waited.

To make a part hang, use Docker's own command, `docker compose pause cache`. It freezes the container: connections stay open, and nobody answers. `unpause` ends it.

### The strict rules

1. **Every wait has an end.** And whoever waits inside gives up before whoever waits outside.
2. **After a part has been silent, nobody waits for it for a while.** Then one request tries it, not all of them.
3. **Only silence counts, or no connection at all.** A "no" is an answer. So is "this question is too much for me".
4. **Searches, Activity and Past have a share of each copy, and never more.** All else goes on beside them.
5. **Refusing at once is better than waiting without hope.** The sentence says what to do.
6. **Whoever repeats a request pauses longer each time, with a little chance in it, and stops at some point.** And it repeats only what does no harm twice.
7. **A letter that cannot be sent holds up no deadline.** Letters wait in their queue, and keep their tries.

### What this delivers

The rest of **QR-06**: "Borrowing when email, search or another supporting part is down: still works". And **QR-04**, 95% of confirmations under 500 ms, now also with email, the cache or search *hanging*. The rules stay as they are: BR-04 (no two bookings for one moment) and BR-14 (a search decides nothing) must hold while parts hang. The PRD's row "Part of the product stops or is cut off: carries on without breaking a rule" is met for parts that are silent, too. It is a further step to milestone M5, "Slow or failed parts don't stop borrowing".

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). Three questions lead through this page. How long may each wait be? Who stops asking, and who tries again? What may one kind of work take from another?

### Run-time — What's Actually Happening

![Ana approves R-1 while four parts are silent and searches are slow, and gets "200 Confirmed" as quickly as on any other day. Cal searches for a drill and is told at once, with status 503: "Many people are searching at this moment. Try again in a few seconds." In container a, 5 of the 40 threads are marked: searches may have those at most, and the others are for bookings and everything else. Below them is a box with a breaker for each part. Those of people, shard 1 and shard 2 are closed. Those of cache, replica1 and replica2 are open: nobody asks, and after a rest one request tries again. Containers b and c are the same inside, each with its own breakers. The workers have an open breaker for mail: letters wait, deadlines and reminders go on. On the right, people and both shards work, and each shard gives up a search after 1 second. The replicas, cache and mail are drawn in red, because they are silent, and the lines to them are cut. A green line leads from container a to shard2, for Ana's approval. Below, announcer, kafka, history and notifier are as in Challenge 15. At the bottom: a part that is silent costs one request a moment. A search that is slow costs a place in its own share, never in a booking's.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

Nothing new is saved. The new data lives in the memory of each process, and it is small:

- **A breaker for each part:** is it open, and when may somebody try again? That is one yes or no and one time.
- **How many searches run now** in this copy, 0 to 5.

A restart forgets both, and that does no harm. The first request finds out again.

#### Process

**First, the end of each wait.** Here are all of them. Two are new.

| Who waits | For what | How long | And then |
|---|---|---|---|
| The browser | any answer | 10 s | says so, or asks again with the same key |
| The door | an answer of a copy | 5 s, and 0.3 s for the connection | asks the next copy |
| A copy or worker | an answer of a database | 4 s, for a replica 2. **New for `people`** | gives the connection up |
| | a connection that works | 3 s, for a replica 0.5 | the same |
| | Redis | 0.1 s | goes on without it |
| A database | a lock that somebody holds | 3 s | ends the question itself |
| | **a question that only looks (new)** | 1 s | ends the question itself |
| | the next statement of an open transaction | 2 s, and 8 s for all of it | undoes it |
| A worker | an answer of the mail server | 5 s, and a letter needs up to 8 | puts the letter off |
| Others | the end of a worker's lease | 60 s | another worker takes the job |
| The announcer | Kafka | no end | nobody waits behind it, so it may |
| Kafka | a sign of life from a reader | 10 s | gives its work to the next reader. Nobody waits for that either, so it stays as it was in Challenge 15 |

Look at the order: 3, 4, 5, 10. **The limit inside is shorter than the one outside.** If a shard gave up a lock after 6 seconds, the door would have left already. Then nobody hears the answer, and the work goes on for no one. It is the same with letters: 8 times 5 seconds is less than the lease of 60.

**Why does the database need a limit of its own,** when our side stops waiting after 4 seconds? Because our side only hangs up. The database does not notice, and works on the question to the end. People press again, and soon ten questions run that nobody wants. A limit on our side frees *our* thread. A limit in the database frees *the database*. We need both.

**Where does 1 second come from?** We measured first. In a catalog of 100,000 items, the slowest search we have is for a time when nothing is free. It asks four questions, and none of them took longer than 0.2 seconds. A limit close to what is normal would cut off good answers on a busy day. A limit of a minute would protect nobody.

**Second, the breaker.** The limits alone are not enough. If Redis hangs and a booking waits 0.1 seconds for it, twice, then every booking is 0.2 seconds slower for an hour, although we know the result beforehand. In your house, a circuit breaker cuts the current when something is wrong, so that the rest of the house keeps its light. A **circuit breaker** in a program does the same with questions:

![Part one, the breaker with its three states. Closed: everybody asks, the usual state. When no answer comes in time, and one is enough, it becomes open: nobody asks, everybody is told at once and goes on without it. When the rest of 1, 5 or 30 seconds is over, it is half-open: one request asks, and the others are still told at once. If there is still no answer, it is open again. If it answers, it is closed again. A box says what opens it: silence for longer than any wait of its own, or no connection at all. And what does not: a no of the rules, a search that the database gave up, one broken line, a wait for a lock, all our connections in use, an address that does not exist. Part two, the share: in one copy, many slow searches run, and Ana approves. Before, one pool of 40 threads is for all. 40 searches have every thread and more wait for one. Ana's approval needs 30 ms of work and waits behind them all. Now, searches have 5 of them at most, each for a second. The next one is told at once to try again. 35 threads are left for everything else, and Ana's approval is confirmed at once.](./concept.png)

1. **Closed.** Everybody asks. This is the usual state.
2. **Open.** The part has been silent. For a while, its **rest**, nobody asks. Everybody is told at once and does what they would have done without an answer.
3. **Half-open.** The rest is over. *One* request asks. If it gets an answer, the breaker closes. If not, the next rest begins. All others are told at once, as before.

We had most of this already. "Leave it alone for a while" was written by hand for Redis in Challenge 11, for the replicas in 12 and for the shards in 13. Redis lacked the third state: when its second was over, everybody who came asked together and waited together. `people` and the mail server had nothing at all.

| Part | Rest | What people do meanwhile |
|---|---|---|
| `cache` | 1 s | ask the database |
| `replica1`, `replica2` | 5 s | ask the shard |
| `shard1`, `shard2` | 5 s | "cannot reach its data", for its items only |
| `people` | 5 s | the same, for everybody. Nobody can be recognized without it |
| `mail` | 30 s | letters wait in the queue |

The rests of the first three rows are those of the earlier challenges. `mail` rests longest: a try costs a worker 5 seconds, and nobody minds a letter that is half a minute late.

**Why is one failure enough?** Many breakers wait for five in a row, or for half of all requests to fail. That is right where a failure now and then is normal. Our limits are far above what is normal: Redis answered in 0.1 ms here and has 100, and the mail server took a whole letter in 5 ms. If a database that needs milliseconds says nothing for four seconds, one missing answer tells us enough.

**What is a failure?** This is the part to be careful with, because a breaker that opens by mistake stops something that works.

| It happened | Is the part away? |
|---|---|
| Silence for longer than any wait that the part would end by itself, or no connection | **yes** |
| The rules refuse a booking | no, that is an answer |
| The database gives up a search after a second, or a lock after three | no. It says so itself, so it is alive |
| One connection breaks | no. The next request gets another one |
| All 10 connections are in use | no, *we* are busy. In Challenge 15 this counted, see the problem above |
| The mail server does not know one address | no. It answers well, and refuses this letter only |

**Third, the share.** Now take a search that is really slow, for a second, and not silent. No breaker opens, and that is right. But 40 of them have all threads of a copy, and Ana's approval waits for one. So searches get a share: at most 5 run in a copy at once, and the sixth is told to try again. Ships are built like this. Walls divide the hull, so that a hole fills one part and not the whole ship. Such a wall is a **bulkhead**, and the pattern has its name from there.

Why 5? A list holds one connection at a time, and a copy has 10 for each database. So half of them stay free for bookings, and 35 of 40 threads. With five places in each, the three copies answered 43 searches a second in the large catalog, see below.

**What is in the share?** The lists that may come from a replica: search, Activity and Past. My borrowing, My equipment, requests and notifications are not. They are short, they use an index, and a borrower at the owner's door needs the pickup code. This border is the one of Challenge 12, and using it here is a choice.

#### Infrastructure

```
                        ┌──────────── copy a ───────────────┐
                        │  threads                          │
 60 people search ────► │ ┌─────────┐    (5 are busy: 503)  │
                        │ │ 5 of 40 ├──┐                    │     ┌──────────┐
                        │ └─────────┘  │  ┌──────────────┐  │  ✗  │ replicas │  silent
                        │              ├─►│ a breaker    ├──┼─────│ cache    │
 Ana approves ────────► │ ┌─────────┐  │  │ for each part│  │     └──────────┘
                        │ │ 35 more ├──┘  │              ├──┼──►┌──────────────┐
                        │ └─────────┘     └──────────────┘  │   │ people       │
                        └───────────────────────────────────┘   │ shard1       │
                                                                │ shard2       │
                        ┌──────────── worker1 ──────────────┐   │  1 s for each│
 a deadline passes ───► │ looks go on     (breaker: mail) ──┼─► │  search      │
                        └───────────────────────────────┬───┘   └──────────────┘
                                                      ✗ └──────  mail, silent
```

**Infrastructure** and saved **data** do not grow. **Process** changes: who waits, for how long, and who does not wait any more.

**Why does each process have its own breakers,** when three copies could share what they know in Redis? A breaker says what *this* process can reach. If the cable between copy b and `shard1` breaks, then the shard is away for b and well for the others. A shared breaker would close it for all, or for none. And the place where we shared it could hang itself. The price is small: when a part goes silent, each of the three copies finds out alone.

**Fourth, who repeats?** A repeat helps when the trouble is short. When it is long, it makes it worse: a server that has too much to do gets the same questions again. And repeats **multiply**. If the browser tries 4 times, the door asks 3 copies and each copy asks a database 3 times, then one press becomes 36 questions. So we wrote down everybody who repeats:

| Who | Repeats what | Ends | Changed now |
|---|---|---|---|
| The browser | a change, with the same request key | after 4 tries, with pauses of 0.5, 1 and 2 s | a little chance in each pause |
| The door | a request that a copy did not answer | after each copy had it once, and never after a 503 | no. Searches no longer get there: they end before its 5 s |
| A copy | the question where a moving bucket is | after 2 s | it asked every 0.02 s. Now the pauses grow to 0.25 s |
| A copy | at the shard, a list that its replica could not give | after one | not if the list was too *slow*. It would be as slow there |
| A worker | a job | after 40 tries, about a day | no |
| The announcer and the two readers | an event | never | no. Their order must hold, and each is one program that asks once a second at most |

Why chance? If 50 people fail in the same moment and all wait exactly one second, they come back in the same moment, and fail again. With chance, they spread out.

### Compile-Time — How to Implement It

The run-time asks for one small class, one limit in the database, and one share. `desk.py`, `catalog.py`, `cache.py`, `lists.py`, `topic.py`, `reader.py`, the tables and `compose.yaml` stay as they are, line for line. One file is new. `database.py`, `replica.py`, `shared.py` and `explain.py` get shorter.

#### `breaker.py`: ask, or leave it alone

```python
class Breaker:
    """Closed: everybody may ask. Open: nobody, until the rest is over. Half-open: one asks, and the others are told at once.
    Each process has its own, for it is about what this process can reach."""

    def __init__(self, name: str, rest: float):
        self.name = name
        self.rest = rest                    # seconds
        self.open = False
        self.again_at = 0.0
        self.lock = threading.Lock()

    @property
    def resting(self) -> bool:
        return self.open and monotonic() < self.again_at

    def lets_through(self) -> bool:
        """May this request ask? If it is the one that tries, the others have one more rest to wait for it."""
        with self.lock:
            if self.resting:
                return False
            self.again_at = monotonic() + self.rest
            return True

    def worked(self) -> None:
        if self.open:                       # nearly always not, and then nobody needs the lock
            ...

    def failed(self, error: BaseException) -> None:
        """One is enough: our limits are far above what is normal, so an answer that is missing says a lot."""
        with self.lock:
            was, self.open, self.again_at = self.open, True, monotonic() + self.rest
        if not was:
            note("opened", part=self.name, error=type(error).__name__, rest=self.rest)
```

Things worth noticing:

1. **Three states, two fields.** Half-open needs no name of its own. It is "open, and the rest is over".
2. **`lets_through` sets the next time before it says yes.** So the second one who comes finds a new rest, and is told no. The lock makes sure that there is no moment between the two.
3. **If the one who tries never comes back,** the next one tries after one more rest. The right to try is lent, like a job in Challenge 14.
4. **Two log lines, `opened` and `closed`, once each.** `explain.py` turns them into "cache did not answer (TimeoutError), so leave it alone for 1 s". Without them you would not know, a week later, why nobody asked the cache for an hour.

The second thing in this file is `pause`, for everybody who repeats:

```python
def pause(tries: int, first: float, longest: float) -> float:
    """Seconds until the next try: twice as long each time. A little chance keeps many who failed together from coming back together."""
    return min(first * 2 ** tries, longest) * random.uniform(0.5, 1)
```

#### `shared.py`: the simplest user

```python
        if not self.breaker.lets_through():
            return None
        try:
            answer = question(self.redis)
        except redis.RedisError as error:
            self.breaker.failed(error)
            return None
        self.breaker.worked()
        return answer
```

Every user of a breaker has these three calls: may I ask, it failed, it worked. The code around it decides what "failed" means, because only that code knows the part.

#### `database.py`: silent, slow or busy?

All databases now share one way to get a connection, with a breaker in it. Before, only the shards had one, and `replica.py` had another.

```python
        if not self.breaker.lets_through():
            raise Unreachable(self.name)
        ours = None
        try:
            with self.pool.connection() as ours:
                self.breaker.worked()
                self.threads.db = ours
                self.busy.add(threading.get_ident())
                yield ours
        except QueryCanceled as error:              # it answers, only this question is too much for it
            raise TooBusy("That takes too long at this moment. Try again, or ask for less.") from error
        except (OperationalError, InterfaceError, IdleInTransactionSessionTimeout, TransactionTimeout) as error:
            if ours.silent if ours else len(self.busy) < self.size:
                self.breaker.failed(error)          # not if a line only broke, and not if we just have too much to do
            raise Unreachable(self.name) from error
```

1. **`QueryCanceled` comes first.** Postgres sends it when its own limit has ended a question. In psycopg it is a kind of `OperationalError`, so in the other order each slow search would be taken for a missing database.
2. **The table "What is a failure?" is one line here.** We had a connection: was it silent? We got none: was one of the ten free to be had? If all ten were in use, those who have them will find out whether the shard is well.
3. **`worked` comes before the question.** The pool has just sent an empty question over this connection and got an answer, so the database is alive.
4. **`TooBusy` is a refusal like the others,** with status 503. It is not `Unreachable`, so nobody asks a second database after it.

The limit itself is a few words more in the statement that begins each look:

```python
            db.execute(f"BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY; SET LOCAL statement_timeout = '{SLOW}s'")
```

`SET LOCAL` ends with the transaction. So the next user of this connection, perhaps a booking that waits for a lock, has no such limit.

#### `api.py`: the share

```python
    places = threading.BoundedSemaphore(SEARCHES_AT_ONCE)

    def in_the_share() -> Iterator[None]:
        """Searches, Activity and Past can be slow, and no booking needs them. So they never have more than their share."""
        if not places.acquire(blocking=False):
            raise TooBusy("Many people are searching at this moment. Try again in a few seconds.")
        try:
            yield
        finally:
            places.release()

    share = [Depends(in_the_share)]
    ...
    @app.get("/api/items", dependencies=share)
```

1. **A semaphore is a number of places.** `acquire` takes one and `release` gives it back. **`blocking=False` is the point here.** If the sixth search *waited* for a place, it would wait in a thread. Then 35 waiting searches would take the 35 threads that we wanted to keep.
2. **FastAPI runs a dependency with `yield` around the route.** What stands behind the `yield` runs after the answer, also after an error, so no place gets lost.

#### `app.js`: "not now" is not "no"

A page that was refused in this way now shows the sentence. Until now, every 503 became "No answer. Try again." The page knows three kinds of bad news, and only the first one is red:

| Kind | Example | On the page |
|---|---|---|
| No | "EQ-1001 has no window that holds the whole period." | red. Trying again does not help |
| Not now | too fast (429 with the seconds to wait), or a 503 | yellow, with the sentence, and trying again helps |
| No answer | the line is cut | yellow: "No answer" |

```js
const later = problem => problem.early || problem.status === 503;
```

1. **What was there stays.** A refused search begins with "Not searched. Below is the list from before." If there is no list yet, Explore still has its form, for somebody who asks for less may get an answer.
2. **Only what was refused is missing.** Activity asks two questions, so one half can be there while the other half has "Try again". That press asks for this half only. Pickup and return also looks for what ended last. If that is refused, the page is shown without it, because nobody should wait at a door for a history.
3. **No page tries again by itself.** A hundred open pages that all come back after three seconds would fill the share again. So the person decides, and `pause` is only for changes.
4. **A change never shows a 503.** The page repeats it with the same key, as before, and then says "No answer. Your request may have arrived. Press again: it will not be done twice."
5. **The third sentence with a 503,** "ResourceHub cannot reach its data", may be about one item or about everything, and the page cannot know which. So a screen that did not load has "Try again" and also a link to Explore.

#### `worker.py`: letters wait, looks do not

```python
                kinds = ("look",) if self.breaker.resting else ("look", "email")
                job = jobs.take(shard, self.catalog.clock.now(), self.lease, kinds)
```

While `mail` rests, a worker takes no letters. This is better than to take one and fail at once, because each try counts, and after 40 a letter is given up. And only `SMTPRecipientsRefused` and `SMTPDataError` are the letter's own fault. After them the breaker is told `worked`, and the next letter goes out.

### Build order

1. Copy `challenge-15-lending-desk` to `challenge-16-lending-desk`. Give `twice.py` the option `--searching`, and look at the failure before you repair it: make searches slow as shown below, and race.
2. Write `breaker.py`, and test the three states with a clock that the test moves. Forty threads ask at the end of a rest, and one may.
3. Use it in `shared.py`. Every test of Challenge 11 still passes.
4. Move the breaker into `Database.connection`, and take the old lines out of the shards and of `replica.py`. Test each row of "What is a failure?".
5. Add the limit for a question that looks. Test that the replica's "too slow" is not asked again at the shard.
6. Add the share to the four routes of search, Activity and Past. Take it away once in a test, and see that the limit of time alone does not save the bookings.
7. Use the breaker in the worker, and `pause` wherever something is repeated.
8. Freeze the containers, one by one and all together, and measure.

## Run It

```
$ REQUEST_LIMIT=1000000 docker compose up --build -d --wait          (the 60 searchers share one account)
$ python twice.py --searching 60
EQ-1003 to EQ-1102 are free. Go.
100 rounds, 3 people each. Confirmed: nobody 0, one 100, more 0
Asked again after no answer: 0 times
Time to be told yes or no (QR-04: 95% under 500 ms): median 42 ms, 95% 85 ms, longest 180 ms
60 people searched: 1,350 answered
In the shards: promised twice 0, told but not saved 0
```

**Freeze four parts.** Mail, cache and both replicas go silent, all at once:

```
$ docker compose pause mail cache replica1 replica2
$ python twice.py --searching 60
EQ-1103 to EQ-1202 are free. Go.
100 rounds, 3 people each. Confirmed: nobody 0, one 100, more 0
Asked again after no answer: 0 times
Time to be told yes or no (QR-04: 95% under 500 ms): median 36 ms, 95% 76 ms, longest 138 ms
60 people searched: 1,191 answered, 92 told to try again (503)
In the shards: promised twice 0, told but not saved 0
```

Nobody who books can tell the difference. 92 searches were refused: each time a copy tries a replica again, that one search needs half a second longer, and holds its place for so long.

**Now make searches slow,** too. Only a search by words calls the function `strpos`. We put one of our own in front of it, which takes 3 seconds for each item:

```
$ for s in shard1 shard2; do docker compose exec -T $s psql -q -U resourcehub \
    -c "CREATE SCHEMA slow" \
    -c "CREATE FUNCTION slow.strpos(text, text) RETURNS integer VOLATILE LANGUAGE sql
        AS 'SELECT pg_catalog.strpos(\$1, \$2) FROM pg_sleep(3)'" \
    -c "ALTER ROLE resourcehub SET search_path = slow, public, pg_catalog"; done
$ docker compose restart a b c && docker compose up -d --wait a b c
```

In Challenge 15, the race ended like this: `Cal got no answer for 30 seconds.` Now, with the four parts still frozen:

```
$ python twice.py --searching 60
EQ-1203 to EQ-1302 are free. Go.
100 rounds, 3 people each. Confirmed: nobody 0, one 100, more 0
Asked again after no answer: 0 times
Time to be told yes or no (QR-04: 95% under 500 ms): median 31 ms, 95% 60 ms, longest 131 ms
60 people searched: 984 told to try again (503)
In the shards: promised twice 0, told but not saved 0
```

**What does the log say?** This search came first after the replicas went silent, so it paid for all the others. (Take the ID of a search from your own log.)

```
$ docker compose exec a python /app/explain.py a.log 442c60174eaaac91
Request 442c60174eaaac91 at a, Dec 25, 2026, 00:23:01
      0.0 ms  GET /api/items, with name
      2.8 ms  a thread took it: M-104 is signed in
      3.9 ms  no kept answer, so ask the database
    505.9 ms  replica 1 did not answer (PoolTimeout), so leave it alone for 5 s
    506.0 ms  read from shard 1 itself, because its replica did not answer
    514.0 ms  the database found 0 lines
  1,016.6 ms  replica 2 did not answer (PoolTimeout), so leave it alone for 5 s
  ...
  1,024.2 ms  answered 200
```

Here `PoolTimeout` means that no connection answered within half a second. A slow search looks different: `read from shard 1 itself` at 5 ms, and then `refused (TooBusy)` at 1,010 ms. No breaker opened.

To end it, `docker compose unpause mail cache replica1 replica2`. Then give both shards `ALTER ROLE resourcehub RESET search_path` and `DROP SCHEMA slow CASCADE` in the same way as above, and restart a, b and c.

### What did it cost, and what did it buy?

Four people borrow drills one after the other for 25 seconds, 60 others search, on one computer with 4 cores. The same script ran against both challenges. Your numbers will differ. "Confirmed" counts the bookings that got an answer within 30 seconds, with the same key again after each failure.

| What hangs | Challenge 15: confirmed, median, 95% | Now | Searches refused now |
|---|---|---|---|
| Nothing | 700, 27 and 76 ms | 690, 35 and 110 ms | 53 of 3,289 |
| `mail` | 700, 22 and 45 ms | 700, 28 and 61 ms | 3 of 3,137 |
| `cache` | 680, 31 and 145 ms | 666, 36 and 138 ms | 47 of 3,248 |
| Both replicas | 700, 23 and 51 ms | 694, 34 and 102 ms | 130 of 3,256 |
| All four | 700, 26 and 131 ms | 700, 26 and 62 ms | 6 of 3,082 |
| Nothing, but searches slow | **8 of 11**, 1.4 s and 30 s | 700, 27 and 54 ms | all 2,479 |
| Both replicas, and searches slow | **0 of 4** | 700, 25 and 60 ms | all 2,472 |
| All four, and searches slow | **0 of 4** | 700, 19 and 39 ms | all 2,356 |

**The first five rows were good before.** Challenges 11 to 14 had already seen to it. The differences there are chance: the same row changes by 10 ms or more from run to run. What we gain in them is less code, and no crowd that waits together. A few searches are refused even on a good day, when six come in the same instant.

**The last three rows are the reason for this page.** All searches by words were refused in them, some after a second and most at once. We cannot make them quick. We can keep them from taking the bookings along.

**Deadlines beside a silent mail server.** With letters waiting, we let 12 deadlines pass, one after the other. A worker had saved them 4.3 seconds later (median) in Challenge 15, and up to 9.3 seconds later. Now it is 0.3 seconds, for all of them. The 48 letters had used up 40 tries before, and now 2.

**A large catalog, with nothing broken.** We filled the shards with 100,000 items and a million past reservations, and ran `check.py`. This time it is only the number of people that makes it slow:

| | 100 people: 15 | 100 people: now | 200 people: 15 | 200 people: now |
|---|---|---|---|---|
| 95% of confirmations (target 500 ms) | 49 ms | 28 ms | 666 ms, missed | 83 ms |
| 95% of searches (target 300 ms) | 495 ms, missed | 176 ms | 2,008 ms, missed | 741 ms, missed |
| Answers with 5xx | 0 of 2,033 | 0 of 2,062 | **2,141 of 5,217** | 805 of 5,916, searches that were told to try again |

At 100 people nobody meets the new limits. At 200, this computer has more to search than it can do. Challenge 15 tried to do it all, and four in ten requests failed, bookings among them. Now one search in four is refused, and every booking is quick. Under too much load something must give way, and it is better to choose what.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The two tables with Challenge 15 and now, and the times of the deadlines, are separate measurements, and they are not part of the saved run.

The PRD's check is: **With email, the cache or search hanging, confirming still meets QR-04.**

| Area | Test |
|---|---|
| The check itself, in containers | three people race for 60 drills while 60 others search: `mail` frozen, `cache` frozen, both replicas frozen, all four, searches slow, and all of it together. 95% of confirmations under 500 ms each time, one winner in each round, nothing promised twice |
| The three states | closed, open, half-open with forty threads at once: exactly one tries. If it dies, another one tries a rest later |
| Redis is silent | with 20 threads, one request a second waits for it, and no other |
| What opens the breaker of a database, and what does not | silence, no connection. Not: a wrong question, a question given up, a broken line, a lock, a full pool |
| `people` is silent | everybody is told after 4 seconds, and the next ones at once |
| A slow search | is given up after a second, and nothing of it goes on in the database. The person reads why. The replica's "too slow" is not asked again at the shard |
| The share | 60 people search without a pause at one copy, and confirming stays quick. My borrowing works. Each place is given back, also after an error |
| Without the share | the same with the limit of one second only: confirming takes longer than a second. So the share is needed |
| The mail server is silent, or says no to everything | one letter tries, the others keep their tries, and deadlines are on time. Afterwards each letter comes once |
| What a person reads | in Chrome, on a phone and on a desktop: a refused search is yellow, the old list and the typed words stay. Explore without a first list has its form. One half of Activity can be there without the other. "Show more", the history of an item and a reload say it, too. No question is sent without a press |
| A whole loan with a full share | asked for, approved, handed over, brought back and inspected from the page, while every search, Activity and Past is refused |
| One address that the mail server refuses | the breaker stays closed, and all other letters go out |
| Repeats | whoever waits for a moving bucket asks every shard 15 times in 2 seconds, where it was 94 times |
| One shard is silent | the items of the other shard are confirmed, 95% under 500 ms |

**Every earlier test still passes.** Changed openly: tests that looked for the old log lines, such as `cache-away`, look for `opened`. A test in which twenty browsers send requests without any pause now accepts "Many people are searching". A mail server that is away makes one letter fail and not all of them. When a line to a database is back, a copy needs up to 5 seconds to notice. And a page that cannot be loaded shows the server's sentence, where it said "No answer. Try again."

**What is not covered,** and cannot be: a shard that hangs cannot confirm its own items, for they are only there. Its members read "ResourceHub cannot reach its data", after 3 or 4 seconds for the first ones and at once for the next. If `people` hangs, that is true for everybody. And the share protects our threads and connections, not the processor of the shard. A search that keeps its processor busy for a second still slows down the bookings beside it.

## What's Missing

- **Searches are refused when there are too many.** That is honest, but it is no search. The question itself is too expensive: each one looks at the items one by one. Challenge 17 keeps ready-made views in a database of their own, so that a search is cheap and does not come near the shards.
- **Nothing follows a reservation from request to return.** Challenge 18 adds a long process for each one, and the limit of three borrowings. That limit asks a second database before each confirmation, so everything on this page will matter again.
- **One announcer, and nothing makes sure of it.** Challenge 19.
- **Nobody is told when a breaker opens.** The log has a line, and a person must read it. A real product would raise an alarm. No challenge of this roadmap adds that.

## Notes

- **A limit without a measurement is a guess.** Measure what is normal, go well above it, and stay below the limit outside.
- **A timeout protects one request. A breaker protects the next hundred. A bulkhead protects everybody else.** They answer three different questions, and each alone left a hole here.
- **Two protections can harm together.** The door's rule for dead copies and the copy's rule for dead shards were both right alone. Look at them in a test where something is slow, not only where something is off.
- **Busy is not dead.** Most of the care on this page went into that difference.
- **Refuse early.** A refusal costs little and tells the truth. In a queue without an end, those at its end have left already.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| A ready-made package for breakers and repeats | settings for every case | ours has 40 lines, and the hard part, what counts as a failure, is ours in any case |
| One time budget for each request, passed on to every question | the waits can never add up | with one silent part, our sums stay under the door's 5 seconds. If `people` and a shard go silent in the same second, they do not, and the door gives up first |
| Let searches wait a moment for a place | fewer refusals when six come at once | they would wait in threads. FastAPI can also make them wait without one, but then the line has no end |
| A breaker that opens after several failures | no rest after a single hiccup | each further failure costs somebody 3 seconds |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `Breaker` around email, and 5 seconds for each answer | Job workers: "Time limits, careful retries and a circuit breaker around email" | this is its final form |
| Breakers around cache, replicas, shards and `people` | the note "What can fail safely" of diagram 01 | this is its final form |
| The share for searches | stays, around Read queries | 17 makes its places free much sooner |
| Searches read the replicas, or the shards | Read views | 17 |
| The job `look` | Reservation workflow | 18 |
