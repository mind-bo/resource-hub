# Challenge 11 — Distributed Cache (Redis)

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,071 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-10-central-postgres`. Next: `challenge-12-read-replicas`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 10 gave three copies one truth. But each copy still has its own `Recent`, the small cache of Challenge 6, and `Recent` hears only of the commits of its own copy.

Ana renames her drill. Her request goes to copy a, which saves the new name and forgets the old page. Copies b and c know nothing about it. They showed the old name for 5.0 more seconds. Cal clicks three times, the door sends him to a, b and a, and he reads new, old, new.

Nobody is booked wrongly, because a cache never decides. But a cache in each copy has three faults that grow with every copy we add:

- **They disagree.** One change, and three answers to the same question.
- **They repeat work.** Three copies make the same page three times.
- **They cannot count together.** If each copy let a person ask 100 times, the person could ask 300 times. So far nothing limits this at all.

The cure is the step we took with the files in Challenge 10. What each copy kept for itself moves to one place that all of them ask.

## Product

A member sees no new screen. A change by anybody shows at once, whichever copy answers. The one new sentence is "That was too fast. Try again in 7 seconds.", and a person who only clicks hardly ever reads it. The page says it in yellow, and keeps what you typed.

Whoever runs the product gets these. All other commands stay as they were:

| Command | What it does |
|---|---|
| `docker compose up --build` | starts six containers now: `cache` is new |
| `docker compose exec cache redis-cli` | look into the cache |
| `docker compose stop cache`, `start cache` | take it away and bring it back. Booking goes on |
| `REQUEST_LIMIT=1000000 docker compose up -d` | another limit, for the scripts that measure. The usual is 100 |
| `python check.py --popular 10` | many people look at the same few things, and an item changes every 10 seconds |

### The strict rules

1. **The cache never decides (BR-14).** Reserving, approving and handing over read the database, as before.
2. **Commit, then a new version, then the answer.** Whoever asks after a change was answered sees it, at every copy.
3. **No kept answer is found when it is more than 4 seconds old,** also if the cache never heard of the change.
4. **Only what a stranger may see is kept.** Owners, and everybody who ever asked for an item, get its page from the database.
5. **Without the cache everything works,** and more questions reach the database.
6. **One person may ask 100 times in 10 seconds,** counted over all copies. More gets 429, a sentence, and the header `Retry-After` with the seconds to wait. Before sign-in, the address counts. Without the cache there is no limit.

### What this delivers

The first half of QR-05 (a change shows in search in under 5 seconds; Challenge 17 has the other half), QR-06 for the cache (borrowing still works when it is down), and BR-14 with a shared cache. No new FR and no new exception row. It completes milestone M4.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ana sends a PATCH that renames EQ-1001 to Hammer drill, and Cal asks for the page of EQ-1001 a moment later. Both go through the door, nginx, which now also tells the copies the address of the visitor. Copy a commits and then writes a new version. Copy c finds the page of that version. Every copy talks to two containers. The container db runs Postgres, the one truth, with the items, reservations, sessions and request keys: only what stands there decides who gets a slot. The new container cache runs Redis. It holds version:EQ-1001 with the value 365f, the page under page:EQ-1001:365f for at most 4 seconds, an old page under d0b5 where nobody looks, and asked:M-103, the number of Cal's requests in 10 seconds. It has no volume and at most 100 MB. All copies show a change at once, and without the cache every answer comes from the database.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

**Redis** is a server that holds a dictionary in memory. A program sends "set this key" or "get that key" over the network, and any key can have an end, after which it is gone. We keep three kinds of text in it:

| Key | Value | Ends after |
|---|---|---|
| `version:EQ-1001`, and `version:searches` for all searches together | a random word, new at each change | 60 seconds |
| `page:EQ-1001:365f...` and `search:["drill", ...]:365f...` | the answer as JSON, with the moment we began to read it | 4 seconds |
| `asked:M-103` | how often Cal asked | 10 seconds |

Nothing here is worth saving. The pages can be made again, and a lost count lets somebody ask a little more. So Redis gets no volume and writes nothing to a disk, and 100 MB are enough. When they are full, it throws out what was not used for longest. If you ever feel the need to back up a cache, something is in it that belongs in the database.

**Why JSON?** Python has `pickle`, which stores any object. But reading a pickle can run code that somebody put into it. What comes from a shared place is data and must never be code. JSON can also be read by you, with `redis-cli`.

**What stays in Postgres?** Wrong sign-ins do. They protect passwords, so they must also count when Redis is down. The limit on requests only protects our own speed.

#### Process

Four things can happen. The copy is always the one who asks. Redis and Postgres do not know about each other.

**A hit.** Cal opens the page of EQ-1001, and somebody did so a moment ago.

```
Cal ──► door ──► copy c ── what is version:EQ-1001? ──────► Redis:    365f
                        ── is there page:EQ-1001:365f? ───► Redis:    {"name": "Hammer drill", ...}
Cal ◄───────────────────   the page                         Postgres: not asked for it
```

**A miss.** Nobody was here in the last 4 seconds, or the drill has changed.

```
Cal ──► door ──► copy c ── what is version:EQ-1001? ──────► Redis:    365f
                        ── is there page:EQ-1001:365f? ───► Redis:    no
                        ── load the desk to look at ──────► Postgres: the rows
                        ── keep it under ...:365f ────────► Redis:    ok, for 4 seconds
Cal ◄───────────────────   the page
```

**A change.** Ana renames her drill.

```
Ana ──► door ──► copy a ── lock, load, decide, COMMIT ────► Postgres: saved
                        ── version:EQ-1001  = 9ab0  ──────► Redis:    ok
                           version:searches = 9ab0
Ana ◄───────────────────   200, and only now
```

Ana's copy removes nothing. It changes the word that everybody asks for first. From then on all readers look for `page:EQ-1001:9ab0`. The page under `365f` is still there, but **nobody looks there any more**, and it ends by itself. The searches share one version, because the drill may enter or leave any of them.

**Redis stopped.** The first request notices, and the others do not even try.

```
Cal ──► door ──► copy c ── what is version:EQ-1001? ──✗      Redis:    away, or silent for 0.1 s
                        ── load the desk to look at ──────► Postgres: the rows
Cal ◄───────────────────   the page, always the newest
```

**Why not simply delete the old page?** That is the usual way, and it has a gap you know from Challenge 6: the slow reader. There, the cache counted changes, and a thread did not keep what it had read before one. A copy cannot see the counter of another copy. So the count moves into the key:

![A time axis with three copies and Redis in between. Copy b: Dee opens the page, reads version d0b5, reads Cordless drill from Postgres, and is slow. Meanwhile copy a commits Hammer drill, writes the new version 365f to Redis, and only then answers Ana. Now Dee's copy keeps what it read, under the version it asked for before reading, d0b5: the old page is back in Redis, in a place that nobody asks for. Copy c: Cal opens the page after that, reads version 365f, finds no page there, reads Hammer drill from Postgres and keeps it under 365f. Below: if the new version never reaches Redis, the old page is found until 4 seconds after we began to read it, so the worst case is under 5 seconds. If Redis stops or hangs, a copy waits 0.1 seconds at most, asks the database, and leaves Redis alone for a second. Booking goes on.](./concept.png)

The order is the whole trick. **Ask for the version first, and read the database second.** Then a page under version 365f was read after 365f was written, and 365f was written after the commit. So it cannot be older than that commit. We also built the usual way, with one key that a change deletes, and ran the same test: it showed old pages after the change.

**Why a random word and not 1, 2, 3?** Redis may throw out a version when it is full, or lose all of them at a restart. A count would begin at 1 again, and perhaps find a page that was kept under 1 before. A random word never comes back.

**What if the new version never arrives?** Copy a may die between the commit and the message to Redis, or its line may be cut. Then nobody else hears of the change, and the old page is found until it ends. This is what the 4 seconds are for. They count from the moment *before* we read the database, not from the moment we keep the page. The PRD allows 5, and the rest is for the way to the reader. With one copy cut off from Redis, the others showed the old name for 4.0 seconds.

**Counting requests.** Every request adds one to the number under the asker's name. The first one also sets the end, 10 seconds later. This is called a **fixed window**, and it is not exact: somebody can ask 100 times just before the end and 100 times just after it. That is fine for a limit that should stop a program that runs wild, and not a person.

A refusal like this says "later", not "no". The desk never saw the request, so its key is not used up, and the same request can come again.

#### Infrastructure

```
        ┌─────────────────────────────────────────────────────────────────────────┐
        │                       Your Machine + OS + Docker                        │
        │            ┌─ network ───────────────────────────────────────────────┐  │
        │            │ ┌────────┐     ┌─────────────┐      ┌────────────────┐  │  │
  Ana   │ 127.0.0.1  │ │  door  │  ┌─►│ container a │◄──┬─►│ db   Postgres  │  │  │
   O  ◄─┼─► :8000 ───┼►│ nginx  │  │  └─────────────┘   │  │ the one truth  ├──┼──┼─► volume
  /|\   │            │ │        │  │  ┌─────────────┐   │  └────────────────┘  │  │   db-data
        │            │ │ to the │──┼─►│ container b │◄──┤                      │  │
  Cal   │            │ │ next   │  │  └─────────────┘   │  ┌────────────────┐  │  │
   O  ◄─┼─► :8000 ───┼►│ living │  │  ┌─────────────┐   │  │ cache  Redis   │  │  │
  /|\   │            │ │ copy   │  └─►│ container c │◄──┴─►│ may be old,    │  │  │   no volume
        │            │ └────────┘     └─────────────┘      │ may be away    │  │  │
        │            │                                     └────────────────┘  │  │
        │            └─────────────────────────────────────────────────────────┘  │
        └─────────────────────────────────────────────────────────────────────────┘
```

**Infrastructure** grows by one server. **Data** moves out of the copies: they now keep nothing that another copy would need. **Process** grows by a few questions to Redis per request. The desk, the rules and the two guards of Challenge 10 do not change.

### Compile-Time — How to Implement It

The run-time asks for one class that talks to Redis and never fails, a `Recent` with versions in place of a dictionary, and a small limit. `desk.py`, `database.py`, `storage.py` and `lists.py` stay as they are.

One package joins `requirements.txt`: **`redis`**, the client, pinned at 8.2.1.

#### `shared.py`: the only place that knows Redis can fail

```python
class Shared:
    def __init__(self, url: str, patience: float = 0.1):
        self.redis = redis.Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=patience, socket_timeout=patience,
            retry=Retry(NoBackoff(), 0))        # the usual is 5 seconds for each try, and more than one try
        self.away = False
        self.ask_again_at = 0.0

    def ask(self, question: Callable[[redis.Redis], Any]) -> Any:
        """The answer of Redis, or None if there is none. Never an error."""
        if monotonic() < self.ask_again_at:
            return None
        try:
            answer = question(self.redis)
        except redis.RedisError as error:
            self.ask_again_at = monotonic() + LEAVE_ALONE
            if not self.away:                   # one line when it goes, and one when it is back
                self.away = True
                note("cache-away", error=type(error).__name__)
            return None
        ...
        return answer
```

Things worth noticing:

1. **`None` means "I do not know".** A miss and a broken Redis look the same to the caller, and both lead to the database. So no other file needs a `try`.
2. **Look at the time limits of a library before you trust it.** This one waits 5 seconds by default and then tries again. With that, a frozen Redis would hold every request longer than the door waits for a copy. A cache that is slower than the database is of no use, so 0.1 seconds is plenty.
3. **`ask_again_at` is one line with a large effect.** Without it, every request would pay 0.1 seconds, several times, for as long as Redis hangs. With it, a copy tries about once a second, and all other requests go straight to the database. This is a very small form of the circuit breaker of Challenge 16.
4. One client serves all threads. It keeps a pool of connections by itself.

#### `cache.py`: `Recent`, now with versions

```python
    def _get(self, about: str, key: str, make: Callable[[], Any]) -> Any:
        """The answer kept for this version. If there is none, make it and keep it."""
        version = self._version(about)              # before anything is read from the database
        if version is None:                         # no Redis: work as if there had never been one
            note("cache", kept=False)
            return make()
        key = f"{key}:{version}"
        if found := self._find(key):
            note("cache", kept=True)
            return found[0]
        with self.turns[hash(key) % len(self.turns)]:
            found = self._find(key)                 # someone else may have made it while we waited
            ...
            made_at, since = self.clock.now(), monotonic()
            answer = make()                         # reads the database, and takes its time
            left = KEEP_FOR.total_seconds() - (monotonic() - since)
            if left > 0:
                kept = json.dumps({"made_at": made_at.isoformat(), "answer": answer})
                self.shared.ask(lambda redis: redis.set(key, kept, px=int(left * 1000) or 1))
            return answer

    def _version(self, about: str) -> str | None:
        """What stands there now. If nothing does, a new random value, the same for everybody who asks."""
        new = secrets.token_hex(8)
        return self.shared.ask(lambda redis: redis.set(f"version:{about}", new, nx=True, get=True, ex=KEEP_VERSION_FOR) or new)
```

1. **`nx=True, get=True`** is one command: "set this if nothing is there, and tell me what was there". Two copies that find no version at the same moment get the same one. With a `GET` and then a `SET`, each could choose its own.
2. **`px=left`:** the time that reading took is already spent. A page that took a second to make is kept for 3.
3. **`made_at` is still needed,** although Redis has a clock. In the demo, `wait 24h` moves the product's clock by a day while Redis counts one second. An entry must be young by both.
4. **One at a time, per copy.** If 40 people miss the same page together, one thread makes it and the others of that copy wait, as in Challenge 6. So three copies make it at most three times. A lock in Redis could make it once, but then somebody must decide what happens when its holder dies. Two spare searches are cheaper.
5. **It is a replacement, not a second layer.** A dictionary in front of Redis would save the trip over the network, and bring back copies that disagree.

A change writes both versions in one message:

```python
        def renew(redis):
            with redis.pipeline() as all_at_once:
                for name in (*codes, "searches"):
                    all_at_once.set(f"version:{name}", new, ex=KEEP_VERSION_FOR)
                all_at_once.execute()
        self.shared.ask(renew)
```

`Catalog` calls it where it called `Recent` before, after the commit. A page also shows the owner's name, so a changed profile renews all items of that owner.

#### `limit.py`: count, and refuse

```python
    def count(self, who: str) -> None:
        """One more request of this member or address. Refuses if there were too many. Without Redis there is no limit."""
        def add_one(redis):
            with redis.pipeline() as all_at_once:
                all_at_once.incr(f"asked:{who}")
                all_at_once.expire(f"asked:{who}", WINDOW, nx=True)     # nx: only the first request starts the window
                all_at_once.pttl(f"asked:{who}")
                return all_at_once.execute()

        counted = self.shared.ask(add_one)
        if counted and counted[0] > self.most:
            raise TooOften(wait=max(1, math.ceil(counted[2] / 1000)))
```

1. **`INCR` adds one inside Redis** and returns the new number. Redis runs one command after the other, so two copies cannot both read 99 and write 100. "Read, add, write" would be the race of Challenge 3 again.
2. **Without Redis, everybody may ask.** The other way round, a broken cache would lock every member out, and the helper would do more harm than what it protects us from. For a password the choice is the other way, and that count is in Postgres.
3. **Why 100?** A choice made here. One screen asks once or twice, so even fifty screens in ten seconds are allowed, and a loop meets it in a second. In our test, a person opens every screen twice, searches and books within 10 seconds, and is still below it. The door may send one request to a second copy, which then counts twice. That is no problem at this distance.

In `api.py` one function runs before every route:

```python
    def counted(request: Request, session: Annotated[str | None, Cookie()] = None) -> str | None:
        """Who asks? Every request counts, for the member, or before sign-in for the address it comes from."""
        try:
            who = sessions.member(session)
        except NotSignedIn:
            who = None
        limit.count(who or visitor(request))
        return who
```

`visitor` is the function of Challenge 10: the address that the door writes into the header. A made-up cookie does not help, because it belongs to no member, so the address counts. The files of the screens are not counted.

**Who is at the door?** A copy sees only the door's address, so all strangers would share one count. The door now passes the address on, with one line in `door.conf`:

```nginx
    proxy_set_header X-Real-IP $remote_addr;    # who is at the door? Whatever the visitor wrote there is replaced
```

Anybody can write such a header. We may believe it only because nobody reaches a copy except through the door, and the door overwrites it. On your own computer, all browsers come from Docker's address, so strangers still share one count there.

In `app.js`, a refusal now knows if it was only too early:

```js
    this.early = response.headers.has("Retry-After");
```

The header is there exactly when the server says how long to wait. The number 429 alone would not do, because "Too many wrong sign-ins" is a 429 too, and that one is a real no. With `early`, these conditions change:

1. **`change` keeps the request key.** A refusal like this ends nothing, so the next press sends the same key. Otherwise a request whose answer was lost could be made twice.
2. **`attempt` and `pages` say it in yellow, not in red.** Nothing is wrong, it is only early. The form keeps what you typed, and "Show more" keeps its lines.
3. **`failed` offers "Try again"** for a screen that did not come. After any other refusal, asking again would not help.
4. **The check of a time on Reserve says "We could not check this time."** The page asked for it by itself, so nobody is told that he was too fast.

There is no countdown, and the page never tries again by itself. A page that repeats by itself is what the limit is there for. A press that comes too early costs nothing, because `nx=True` leaves the end of the window where it is.

**A change and the screen after it are two requests.** If only the second one is refused, the change is saved. Then the message says "Saved.", and only the screen below it says "This page did not load. That was too fast." In the same way, a page that is loaded anew too fast shows this and not the sign-in form, because only a 401 means that nobody is signed in. And whoever creates an account needs two requests as well: one makes the account, and one signs in. If the second is refused, or its answer is lost, the page says that the account is made.

#### `compose.yaml`: one more service

```yaml
  cache:                                        # nobody waits for it, and nobody needs it to start
    image: redis:8-alpine
    command: ["redis-server", "--save", "", "--maxmemory", "100mb", "--maxmemory-policy", "allkeys-lru"]
```

The copies get `CACHE_URL: redis://cache:6379`, `REQUEST_LIMIT: ${REQUEST_LIMIT:-100}` and this line:

```yaml
    dns: ["127.0.0.1"]                          # no names from outside, so a stopped service is unknown at once
```

1. **There is no `depends_on: cache`.** A product that cannot start without its cache depends on it.
2. **No port is published.** Whoever can write into the cache can change what people see.
3. **`dns` closes a hole that no time limit covers.** When a container stops, its *name* is gone too. Docker then asks the name server of your network who `cache` is, and Python waits for that before any of our 0.1 seconds begins. With a good network this took 4 milliseconds. With a name server that does not answer, it took 4 seconds. Our copies need no outside names, so we tell Docker to ask nobody. Then it took 4 milliseconds every time.

### Build order

1. Copy `challenge-10-lending-desk` to `challenge-11-lending-desk`. Add the service `cache`, start it, and play with `SET`, `GET`, `TTL` and `INCR` in `redis-cli`.
2. Write `Shared`. Test it against a port where nobody listens, and against a socket that never answers.
3. Write `Recent` first the usual way, one key and a delete. Write the test with the slow reader and watch it fail.
4. Put the version into the key. The test passes. Bring the tests of Challenge 6 back to green.
5. Turn the test of Challenge 10 round: another copy shows a change at once. Then cut one copy off from Redis, and measure 4 seconds.
6. Write the limit, the door's header, and `REQUEST_LIMIT`.
7. Stop, freeze and restart the cache while people race for drills.

## Run It

```
$ docker compose up --build -d --wait
```

This took 6.5 seconds here, with the images of Postgres, Redis, nginx and Python already there. Open `http://127.0.0.1:8000` in two browsers, and sign in as Ana and as Cal. Then watch every question that Redis gets:

```
$ docker compose exec cache redis-cli MONITOR
```

Cal opens the page of the drill twice, Ana renames it to "Hammer drill", and Cal opens it once more. Each line of the real output begins with a time and an address, and every request also counts itself. We left out those parts and the `MULTI` and `EXEC` around a pipeline, and shortened the pages:

```
.6  "SET" "version:EQ-1001" "fc4b0502d71122f5" "NX" "GET" "EX" "60"         Cal, a miss
.6  "GET" "page:EQ-1001:d0b5a2fe2844d4bb"
.6  "GET" "page:EQ-1001:d0b5a2fe2844d4bb"
.6  "SET" "page:EQ-1001:d0b5a2fe2844d4bb" "{... \"Cordless power drill\" ...}" "PX" "3995"
.4  "SET" "version:EQ-1001" "64b1f4a8f9a641ac" "NX" "GET" "EX" "60"         Cal, a hit
.4  "GET" "page:EQ-1001:d0b5a2fe2844d4bb"
.5  "SET" "version:EQ-1001" "365f23a0ca5d6a6f" "EX" "60"                    Ana, a change
.5  "SET" "version:searches" "365f23a0ca5d6a6f" "EX" "60"
.6  "SET" "version:EQ-1001" "b349d5af456aba56" "NX" "GET" "EX" "60"         Cal, a miss
.6  "GET" "page:EQ-1001:365f23a0ca5d6a6f"
.6  "GET" "page:EQ-1001:365f23a0ca5d6a6f"
.6  "SET" "page:EQ-1001:365f23a0ca5d6a6f" "{... \"Hammer drill\" ...}" "PX" "3996"
```

The number at the left is the end of the copy's address. Cal's second request went to another copy (`.4`) and found the page that `.6` had kept. Every reader offers a new version (`fc4b...`, `64b1...`), but `NX` means that it counts only if there is none. Between his two looks at a page, a thread waits for its turn. Only Ana's `SET` has no `NX`.

**Ask too often,** without signing in:

```
$ for i in $(seq 105); do curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8000/api/items; done | sort | uniq -c
    100 401
      5 429
$ curl -i http://127.0.0.1:8000/api/items
HTTP/1.1 429 Too Many Requests
...
retry-after: 10

{"refused": "That was too fast. Try again in 10 seconds."}
```

**Take the cache away** while three people race for 1,000 drills. The race asks faster than any person, so raise the limit first. (`twice.py` obeys `Retry-After`, so it also works with the usual limit, only with pauses: 100 rounds took 37 seconds.)

```
$ REQUEST_LIMIT=1000000 docker compose up -d --wait
$ python twice.py --rounds 1000              $ docker compose stop cache
EQ-1103 to EQ-2102 are free. Go.
1000 rounds, 3 people each. Confirmed: nobody 0, one 1000, more 0
Asked again after no answer: 0 times
In the database: promised twice 0, told but not saved 0
$ docker compose exec a sh -c 'grep -h "cache-" *.log'
{"at": "2026-12-24T07:54:35.585+00:00", "id": "f460db95eed4faf7", "ms": 1.9, "event": "cache-away", "error": "ConnectionError"}
{"at": "2026-12-24T07:54:35.613+00:00", "id": "ccb64c90b015020f", "ms": 2.3, "event": "cache-away", "error": "ConnectionError"}
{"at": "2026-12-24T07:54:35.601+00:00", "id": "c3a1b9d9cbf8e4ec", "ms": 3.3, "event": "cache-away", "error": "ConnectionError"}
```

One line from each copy, and not one per request. After `docker compose start cache`, each writes one line `cache-back`.

`python main.py --demo` without containers works as in Challenge 10. It finds no Redis at 127.0.0.1, and goes on without one.

### Is it faster?

Not much, and it is good to know why. We used the large catalog of Challenge 10 (100,000 items, 1,019,800 past reservations), everything on one computer with 4 cores, both versions on the same day with the same script and the same start. Your numbers will differ.

First, 100 people who look at the same six things for 60 seconds, about 1 second between two clicks:

| `python check.py --popular 10 --people 100 --pause 1` | Challenge 10, three caches | Now, one cache |
|---|---|---|
| Searches and pages asked for | 5,947 | 5,960 |
| of them made by the database | 1,024 | 595 |
| "All items", median | 3.5 ms | 4.4 ms |
| A search when nothing is free, median and 95% | 3.4 and 236 ms | 4.3 and 272 ms |
| How long another copy shows the old state | up to 5.0 s | not at all |

The database makes 4 of 10 answers less, because the copies share. A hit is about 1 ms *slower*, because Redis is a trip over the network and a dictionary is not.

With a change every *second* instead of every 10, the gain was gone: 938 answers made now, 869 before. Every change makes all searches new, at all copies. Before, two copies out of three simply went on showing old results. **Part of the old speed came from being wrong.**

Then the mix of Challenge 10, where 200 people look at many different things and about 25 items change each second. Only 77 of 4,754 answers came from the cache. This load is carried by the indexes of Challenge 7, not by any cache:

| 95% were faster than | Target | Challenge 10 | Now | Cache stopped | Cache frozen |
|---|---|---|---|---|---|
| every search (QR-03) | 300 ms | 95 ms | 158 ms | 67 ms | 157 ms |
| every confirmation (QR-04) | 500 ms | 17 ms | 21 ms | 20 ms | 112 ms |

The search numbers jump because 5% of our searches are of the slow kind, about 230 ms, so the 95% line falls exactly on their edge. That is also why Challenge 10's own page shows 240 ms for the same check, in another run. On another day the first minute after the start missed the target, with 360 ms, and three more runs gave 266, 242 and 131 ms. Read the confirmations instead. With the cache frozen for the whole minute, the median stayed at 10 ms. Some requests paid the 0.1 seconds, because all that arrive while a copy is trying wait together. No request failed in any of these runs.

So what is the cache for? It protects the database when many people want the *same* thing, and it does so without showing them different answers. How much that is worth depends on the visitors, so measure yours: `python explain.py *.log` now prints how many answers were found in the cache.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The tables of times above are separate measurements, and they are not part of the saved run.

The PRD's check is: **all copies show a change within 5 seconds, and with the cache stopped booking still works.**

| Area | Test |
|---|---|
| All copies show a change | six containers: after a rename, 12 answers through the door, from all three copies, all have the new name. The same with the cache stopped and with it frozen |
| Many readers | an owner makes 300 changes, four people at two copies read all the time: nobody who asks after a change was answered sees an older one. With one key and a delete, the test fails, as it should |
| The slow reader | reads, then a commit at another copy, then keeps: the next reader gets the new page |
| The worst case | one copy cannot reach Redis and saves a change: the others show it after 4.0 seconds |
| Always true a moment ago | random steps and waits, and every kept answer was right at some moment in the last 4 seconds |
| Booking without the cache | 400 rounds each while the cache is stopped, frozen for 4 seconds, or started again: one winner in every round, nothing promised twice, nothing lost |
| A whole loan | request, approval, handover, return and inspection, with Redis stopped and with Redis hanging. All 60 approvals took less than 0.5 seconds |
| Starting | the copies start while the cache is away, and use it when it comes |
| A hanging Redis | costs one question of 0.1 seconds, then none for a second |
| Full, lost, or rubbish | a full Redis throws out and goes on. A lost version never leads to an old page. Text that we did not write counts as a miss |
| Nothing private | after random steps, no address, code, borrower or account of an issue stands anywhere in Redis |
| The limit | one count over all copies, 100 at the same moment count as 100, another person is not held up, a made-up address does not help, the same key works later, and without Redis there is no limit. The files of the page do not count |
| What a person reads | in Chrome, at two sizes, with the real limit: yellow at a press, a form, a screen and "Show more", and what was typed is still there. A change that was saved is said as saved. A reload that is too fast signs nobody out. The next press sends the same key |
| A quick person | every screen twice, a search, a time chosen with 12 arrow keys, four presses in the bar of the demo and a request, all within 10 seconds: nothing is refused |

**Every earlier test still passes.** Changed openly: the tests of the dictionary (its size, its oldest entry) left with it, `KEEP_FOR` is 4 seconds and no longer 5, and "another copy may show the old page for five seconds" became "another copy shows a change at once". The tests now also start one Redis in a container, and every test gets a numbered part of it.

## What's Missing

- **A cache that is only slow.** Our one line skips Redis for a second after a failure. Real time limits, careful retries and a circuit breaker for every part, and the check of QR-04 while one hangs, are Challenge 16.
- **Every search still starts anew after any change.** A search that has not been asked before costs the database its full price. Challenge 12 moves reading to copies of the data, and Challenge 17 keeps ready-made views.
- **One Redis.** If it is gone, so is the limit on requests. The PRD asks for no second one, and nothing would be lost that matters.
- **An attack from many addresses,** or a flood of files, passes a limit like ours. That is work for the door or for whoever stands in front of it. No challenge names it.
- **Going live:** HTTPS, the `Secure` flag, backups and the demo sandboxes are still open, as Challenge 10 said, and so are the single door and the single database.

## Notes

- **Share what copies must agree on.** First the truth, then the recent answers and the counts. Now a copy can be thrown away and nothing is missed.
- **Do not chase old answers. Move the place where people look.** Deleting is a race against everybody who still holds an old answer. A version in the key ends the race.
- **Ask for the version before you read.** The other way round, an old page gets a new name.
- **Two guards, again.** The version makes a change show at once, when all goes well. The 4 seconds hold when something does not.
- **A helper must be allowed to fail.** Give it a short time limit, treat "no answer" as "I do not know", and test the product without it.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| Keep each page *and* its version in one entry | one trip to Redis instead of two | a slow reader would overwrite a good entry. Correct, but harder to see through |
| Write the new page into the cache at each change | no miss after a change | two changes at once could store the older one last, and most pages are never read again |
| Redis tells all copies about each change, and they keep dictionaries | hits without the network | a copy that misses one message shows old pages, and must notice that itself |
| Let searches only run out, with no version | far fewer misses while many items change | Ana would not see her own new item in the search for up to 4 seconds. Worth another look if real visitors make the misses expensive |

### Looking back at Phase 3

- **Challenge 9** ran a second copy with its own file, and both confirmed the same slot. Each copy was right by its own data.
- **Challenge 9.5** packed the program into an image, so that every copy is the same on every machine. The double booking came along.
- **Challenge 10** gave all copies one Postgres. The row lock makes them take turns, and the constraint refuses what must never be saved.
- **Challenge 11** gave them one cache, which they may lose at any time.

Together they deliver QR-01 on several machines (each a container here), QR-06 for the cache, and the program for Release 1. That completes **M4**, which the PRD defines as "Several copies keep every rule". The rules in `LendingDesk` did not change in the whole phase.

Look at the shape we ended with. The copies in the middle own nothing. What must never be wrong is in one place, which is careful and slower. What may be wrong for a moment is in another, which is fast and may vanish. **For every piece of data, ask what happens if it is lost, and what happens if it is old.** The answers tell you where it belongs.

What is left is one database that does all the work. Phase 4 takes that on, and Challenge 12 begins with reading from copies that are seconds behind.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `cache`, one Redis with pages, searches and counts | Shared cache: "Recent item pages and search results, and limits on excessive requests" | this is its final shape |
| Copies that keep nothing | App copies, several identical | their final shape |
| Every miss, list and history asks the one Postgres | Read replicas, then Read views | 12, 17 |
| One Postgres for all items | Item shards | 13 |
| `ask_again_at`, one line | time limits and a circuit breaker around every helper | 16 |
