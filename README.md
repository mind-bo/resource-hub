# Challenge 8 — Observability

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,980 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-07-pagination`. Next: `challenge-09-multiple-servers`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Ben calls. "I pressed Send request, and it said No answer. What happened?"

Today you cannot say. The terminal shows nothing, or a page of Python errors that may belong to anybody. Did his request arrive? Was the drill reserved? Did the program break, or was it only slow? The activity history does not help, because it holds what changed. A request that failed changed nothing.

The second thing we cannot say is whether the product is fast enough. The PRD wants 95% of searches under 300 ms and 95% of confirmations under 500 ms. We have measured pages, but never many people who search and book at the same time.

Both questions have one answer: **the program must write down what it does**, in a form in which one request can be found again among thousands. The property we want is called **observability**: you can tell from the outside what went on inside, without changing the program and trying again.

## Product

A member sees one small thing. Every refusal, and every request without an answer, now ends with the number of the request. It is small, and stands on a line of its own:

```
The slot is taken for part of that time. No later time of that length is free. Request b2fadd1a93494b3f
No answer. Your request may have arrived. Press again: it will not be done twice. Request 66b2e1c512f24121
```

One press selects the whole number, so it can be copied without an error. A page that did not load shows it too, and has a button **Try again**. An answer such as "That time is not free" has no number: the page asked a question and got a true answer, so nothing went wrong.

There is no button that sends the number to somebody, and no page that shows the log. The product has nobody yet who would read it, and the log holds member IDs.

You, who run the program, get a log and a tool:

| Command | What it does |
|---|---|
| `python main.py --demo` | as before, and writes `demo.log` beside `demo.db` |
| `python explain.py demo.log <ID>` | explains one request, from its ID alone |
| `python explain.py demo.log` | counts and times for each kind of request, the slowest, and the last that broke |
| `python check.py <a copy of big.db>` | 100 invented people search and book, and the result is compared with QR-03 and QR-04 |

### The strict rules

1. **Every request has an ID**, and every answer carries it in the header `X-Request-ID`. That includes refusals, unknown addresses and errors.
2. **The browser makes the ID and sends it along.** So the screen can show one even if no answer ever came. The server takes it over if it is exactly 16 characters of `0-9a-f`. Otherwise it makes its own.
3. **The log never holds what a person wrote.** No password, cookie, pickup code, address, email, name, search word or operator key. The PRD asks for this: "Internal records of problems never contain names, emails or addresses."
4. **The log never stops a request.** If the disk takes no more lines, the lines wait or are lost, and the request goes on.
5. **The log is not the activity history.** The history (BR-17) belongs to the product: it is saved with the change, shown to members, and kept for good. The log belongs to whoever runs the program. It may lose lines, it is thrown away after a while, and no rule ever reads it.

### What this delivers

The first check of QR-03 and QR-04. It adds no FR, and the PRD's exception table has no row for it. With it, milestone M3 (Measured) and Phase 2 are complete.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Cal, Ana and Ben use browsers that send HTTP requests to the ResourceHub process, as before. Cal asks for EQ-1001. His request carries the header X-Request-ID: b2fadd1a93494b3f, and the answer, 409 The slot is taken, carries the same ID, which his screen shows. Inside the process a new part, Tracing, stands before everything else: it gives each request its ID and writes how it ended. Every part writes with note() into the new file demo.log, one JSON object per line. Each round of the sweep has an ID as well. You start a second program, python explain.py demo.log and the ID, which reads only the log and prints the steps with their times. The rest is carried over; in the cache, a quick search no longer waits for a slow one. The activity history stays in demo.db, because it belongs to the product.](./diagram.png)

#### Data

**One line for each step.** A **structured log** is a log whose lines are data and not sentences. Ours are JSON objects. This is Cal's request, shortened (`at`, the time of day, is on every line):

```
{"id": "b2fadd1a93494b3f", "ms": 0.1, "event": "arrived", "method": "POST", "path": "/api/items/EQ-1001/reservations", "filters": []}
{"id": "b2fadd1a93494b3f", "ms": 1.3, "event": "member", "who": "M-103"}
{"id": "b2fadd1a93494b3f", "ms": 2.2, "event": "turn", "behind": null}
{"id": "b2fadd1a93494b3f", "ms": 2.5, "event": "loaded", "item": "EQ-1001"}
{"id": "b2fadd1a93494b3f", "ms": 2.6, "event": "key", "mark": "0f41ebe4d76e0295", "repeated": false}
{"id": "b2fadd1a93494b3f", "ms": 2.7, "event": "refused", "kind": "NotFree", "why": "The slot is taken for part of that time."}
{"id": "b2fadd1a93494b3f", "ms": 3.7, "event": "saved", "rows": 1}
{"id": "b2fadd1a93494b3f", "ms": 4.3, "event": "answered", "status": 409, "gone": false}
```

`ms` counts from the arrival of the request. A line is written when its step is **done**, so the gap before a line is the time that this step took. No step needs a stopwatch of its own.

Why a line for each step, and not one long line at the end? One line would be smaller. But if the program is killed in the middle, the end never comes, and that is a request you want to explain. With a line for each step you see how far it got.

These are all the events:

| Event | Written when | With |
|---|---|---|
| `arrived`, `answered` | the request comes, and its answer has been sent | method, path, which filters; status, was the browser `gone`? |
| `member`, `sign-in` | we know who asks; a password was checked | member ID; was it right? |
| `cache`, `searched` | the cache was asked; the database answered | `kept` or not; how many lines |
| `turn`, `loaded` | this thread may write now; a desk is made | the ID of the request it waited `behind`; item |
| `key`, `decided`, `refused` | the request key was looked up; the desk said yes, or no | a mark of the key; record and state; kind and sentence |
| `saved`, `undone`, `failed` | commit; rollback; an unexpected error | rows; nothing; kind of error and the way to it |
| `swept` | deadlines were saved | how many items |

**What must never be written.** A log gets copied, searched and sent to others when something is wrong. It is the easiest place to lose a secret. "Do not log the password" is not enough, because people type anything anywhere: an address in the search box, an email in the address bar. So our rule is about the source, not the word: **text that a person wrote stays out**. Two choices follow:

- For a search we write *which* boxes were filled in (`"filters": ["name", "start"]`), not what was in them.
- For an unexpected error we write its kind and its place in the code, not its message. `KeyError: '12 Example Street'` is a real kind of message.

What is left is still about people. M-103 is Cal, for anyone who has the database. So the file is readable by its owner only (mode 600), and old lines go away.

#### Process

![Above, Cal's request goes through seven steps: Tracing, signed_in, Database, Catalog, LendingDesk, Database and Tracing. Nobody hands the ID on as an argument; it lies in the context, and note() finds it there. Each step writes one line with the ID b2fadd1a, what happened and the time: arrived, member M-103, turn, loaded EQ-1001, refused NotFree, saved 1 row, answered 409. In the middle, demo.log holds the lines of all requests, mixed. Below, python explain.py with the ID picks out the lines of this one and prints them in order, and then the sentence: The product said no, the slot is taken for part of that time.](./concept.png)

One failed request:

1. Cal's browser makes an ID and sends it with the request.
2. `Tracing` stands around the whole app. It takes the ID, puts it where all code of this request can find it, and writes `arrived`.
3. The request goes its usual way. Whatever part has done something worth knowing writes a line.
4. The desk refuses. The desk itself writes nothing, because it knows nothing about requests. The line about the refusal comes from `api.py`, where every refusal becomes an answer.
5. The answer leaves with the ID in its header, and `Tracing` writes `answered` with the status and the whole time.
6. The screen shows the sentence and the ID.

**How does the ID get everywhere?** `Database.writing()` must write it, and it has no idea what a request is. Handing the ID down as an argument would change nearly every function we have. A global variable would be wrong at once: 40 threads work at the same time. Python has something in between, the **context variable** (`contextvars`). It is a variable with a value of its own for each request. When FastAPI gives a request to a thread of the pool, the thread gets a copy of the context, and so the ID comes along. A thread that you start yourself with `threading.Thread` does not get it. That is why every round of the sweep makes its own ID.

**What if the browser is gone?** The browser gives up after 10 seconds. The program does not notice while a thread is working, and finishes the job. So `Tracing` looks just before it sends: has the connection been closed? If yes, the line says `"gone": true`. The change may be saved all the same, and this is exactly what Ben wanted to know.

**What if the disk is full?** The database cannot save, and the log cannot either, if it lies on the same disk. The lines then wait in memory, up to a megabyte, and go to the file as soon as there is room. After that megabyte new lines are counted and dropped, and the log says how many.

#### Infrastructure

```
                 ┌───────────────────────────────────────────────────────────┐
                 │                    Your Machine + OS                      │
   Cal           │  ┌─────────────┐          ┌────────────────────────────┐  │
    O  ◄───────► │  │ browser     │   HTTP   │ ResourceHub process        │  │
   /|\           │  │ makes an ID │◄────────►│ (python main.py)           │  │
   Ana, Ben      │  │             │  :8000   │                            │  │
    O  ◄───────► │  └─────────────┘          │ Tracing ► everything else  │  │
   /|\           │                           └──────┬──────────────┬──────┘  │
                 │                         note()   │              │         │
                 │                           ┌──────▼─────┐  ┌─────▼──────┐  │
   You           │  ┌─────────────┐  reads   │ demo.log   │  │ demo.db    │  │
    O  ◄───────► │  │ explain.py  │◄─────────│ demo.log.1 │  │ (truth)    │  │
   /|\           │  └─────────────┘          └────────────┘  └────────────┘  │
                 └───────────────────────────────────────────────────────────┘
```

This challenge grows **data**: one more file, that nobody needs to be right. **Process** gets one step before and one after each request. **Infrastructure** does not grow. `explain.py` runs only while you look.

### Compile-Time — How to Implement It

The run-time asks these things of the code:

1. A file that takes lines from many threads and never gets in the way.
2. A place for the ID that every layer can reach.
3. One gate that every request goes through.
4. A mark on each sentence that repeats what a person typed.
5. A program that turns lines back into a story, and one that measures.

#### The library: `Log`

New file `log.py`. The heart of it is one method:

```python
    def write(self, line: dict) -> None:
        with self.lock:
            if len(self.waiting) > self.most_waiting:
                self.lost += 1
            else:
                self.waiting += json.dumps(line).encode() + b"\n"
            try:
                written = os.write(self.file, self.waiting)     # the system has it now, even if we are killed
                self.waiting = self.waiting[written:]
                self.size += written
                ...
            except OSError:
                pass                            # no room: the lines wait, and the request goes on
```

Things worth noticing:

1. **A full disk may take half a line.** `os.write` says how many bytes it took. The rest stays in `waiting` and goes first next time, so no line is ever broken.
2. **`os.write` hands the line to the operating system.** If our process is killed now, the line is safe. If the power fails, the last lines may be lost. We do not call `fsync` as we do for a commit: a log is not worth that wait.
3. **The dots are the size limit.** Beyond 50 MB the file is renamed to `demo.log.1`, and the old `.1` is gone. So the log never takes more than two files of that size.
4. **Why not Python's `logging`?** It could do all of this. But it is made for sentences with values put in, and those are what we want to avoid. Here a line is a dictionary, and one short class is enough. This is a choice made here.

#### The model: `Trace`, in a context variable

```python
@dataclass(frozen=True)
class Trace:
    """One request, or one round of the sweep: everything written while it runs carries its ID."""
    id: str
    start: float
    log: Log | None


current: ContextVar[Trace | None] = ContextVar("current", default=None)

def note(event: str, **facts) -> None:
    """Write one line about the request that this code runs for, if it runs for one."""
    trace = current.get()
    if trace and trace.log:
        trace.log.write({"at": datetime.now(UTC).isoformat(timespec="milliseconds"), "id": trace.id,
                         "ms": round((time.perf_counter() - trace.start) * 1000, 1), "event": event} | facts)
```

`with tracing(log, id):` sets the variable and puts the old value back at the end. Outside such a block `note` does nothing, so tests that use a desk or a catalog alone need no log.

**This is the one place that does not use our `Clock`.** The rule since Challenge 0 is that only the clock knows the time. That is the time of the *product*, and in the demo it stands still. The log is about the machine, so it takes the machine's time.

#### The library: `Tracing`

New file `tracing.py`. FastAPI is a function that is called for every request (the standard for this is called ASGI). `Tracing` has the same form and calls FastAPI inside. Code that wraps an app like this is called **middleware**.

```python
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        ...
        async def answer(message: Message) -> None:
            nonlocal status, gone
            if message["type"] == "http.response.start":
                status, gone = message["status"], await has_left(receive)
                message["headers"] = [*message["headers"], (b"x-request-id", id.encode())]
            await send(message)

        with tracing(self.log, given if A_REQUEST_ID.fullmatch(given) else None) as id:
            note("arrived", method=scope["method"], path=self.clean(scope["path"]), filters=...)
            try:
                await self.app(scope, receive, answer)
            except Exception as error:
                note_failure(error)     # FastAPI has answered 500 already, and passes the error on to us
            note("answered", status=status, gone=gone)
```

Things worth noticing:

1. **It stands outside of FastAPI,** not between its layers. Our first version was added with `add_middleware`, and a body over 64 KB was refused before it got there. `make_app` now returns `Tracing(app, log, words)`.
2. **`clean` keeps only what we know.** A path is written part by part: words from our own routes and IDs of records stay, everything else becomes `?`. `/api/items/ana@example.com` is written as `/api/items/?`.
3. **The ID is in the header, not in the body.** The body is a first result (BR-11). It is saved, and sent again for a repeated key. The ID belongs to this one request.
4. **Someone could send the ID of another request on purpose.** Then the lines are mixed, and the tool says so. This confuses the log and gives nobody a right.

`has_left` asks for the next message of the connection with `asyncio.timeout(0)`, which means: if there is none right now, do not wait.

#### The model: `Refused`, with a sentence for the log

Our refusals are good explanations, because we wrote them. But a few of them repeat what was typed, such as `There is no item ana@example.com.` These now give the typed part separately:

```python
class Refused(Exception):
    def __init__(self, sentence: str, typed: str | None = None):
        """If the sentence repeats what somebody typed, give that apart, and write {} where it belongs."""
        super().__init__(sentence if typed is None else sentence.replace("{}", typed, 1))
        hidden = typed is not None and not A_RECORD.fullmatch(typed)
        self.for_log = sentence.replace("{}", "(what was typed)", 1) if hidden else str(self)
...
raise NotFound("There is no item {}.", typed=code)
```

The screen shows what it always showed. The log gets `for_log`. An ID like `EQ-9999` is no secret and stays readable. In `desk.py` only four such sentences change, and one about accessories. No rule does.

#### The notes in the other files

They are few, and each is one line. `Database.writing()` has the most to tell:

```python
        behind = self.writer if self.turn.locked() else None
        with self.turn:
            self.writer = (trace := current.get()) and trace.id
            db.execute("BEGIN IMMEDIATE")           # take the write lock before reading anything
            note("turn", behind=behind)
```

`behind` is the ID of the request that had the turn when we came. A slow request often waits for another one, and now the log names it.

- `decide` in `api.py` writes `key`, with `mark(who, key)`. That is a hash, because the key is text from outside. The same key gives the same mark, so the tool can find the request whose answer was repeated. `refused()` is where every refusal becomes an answer, so one `note` there covers them all.
- `Members.sign_in` writes whether an account was found, and whether the password was right. The screen never says which of the two was wrong.
- The sweep no longer prints its errors. It writes `failed`, like everything else.

One old number changed. If another program was writing in the file, SQLite waited 30 seconds before it gave up, but the browser leaves after 10. Now it waits 5, so that the browser gets an answer and can try again with the same key.

#### The number on the screen

In `web/app.js`, `call` makes the ID before it asks. If anything goes wrong, it puts the ID on the error, and whoever shows the error can add it:

```js
async function call(method, path, body, key) {
  const id = crypto.randomUUID().replaceAll("-", "").slice(0, 16);      // made here, so we know it even if no answer comes
  try { return await once(id, method, path, body, key); }
  catch (problem) { problem.request = id; throw problem; }
}
...
const withId = problem => problem.request && el("small", { class: "request" }, " Request ", el("code", {}, problem.request));
```

`withId` is always the last thing in a message. A change is tried up to four times with the same `Idempotency-Key`, and each try has an ID of its own. The screen shows the one of the last try. The tool finds the others through the key, because their lines have the same `mark`.

There is no "Copy" button. A browser gives a page the clipboard only on `localhost` or with HTTPS. One line in `style.css`, `user-select: all`, does the job everywhere.

#### The tools: `explain.py` and `check.py`

`explain.py` reads the log and picks the lines with this ID. `step(line)` turns each into words with `match`, and `in_short(lines, log)` answers "why?". It looks for the strongest reason first: something broke, then a refusal, then a repeated answer, then a status that only the framework knows (404, 405, 413). Afterwards it adds what is also true: it never ended, the browser had gone, it was slow and here is where the time went.

Without an ID it prints a table. **Look at the 95% column, not at the average.** In our run of `check.py`, half of all searches took under 8 ms, and one in twenty took more than 226 ms. The average was 24 ms, a time that hardly anybody had. "95% took at most 226 ms" is a promise you can compare with a target. For a figure like that you need all the times, and `faster_than(times, 0.95)` simply sorts them.

`check.py` starts the server, signs everybody in, and lets each person do one thing, read for about two seconds, and do the next. With `--screens` a person also asks for everything that our pages ask for around it.

### Build order

1. Copy `challenge-7-lending-desk` to `challenge-8-lending-desk` and run its tests.
2. Write `log.py`. Test many threads, `/dev/full` (a file in Linux that always says "no space left") and the renaming.
3. Write `Tracing` and wrap the app. Every answer now has an ID, and every request two lines.
4. Add the notes one file at a time. Send 120 requests at once and test that no line stands under the wrong ID.
5. Add `typed` to `Refused`. Write the test that puts the word SECRET into every field of every request and looks for it in the log. Do this before you add more notes.
6. Write `explain.py`. Cause one failure after another and stop when the log alone tells you why.
7. Show the ID on the screen, in `app.js`, as the last thing of every message, and in what `settle.py` prints.
8. Write `check.py`, run it on a copy of the large file, and follow the slowest requests with your own tool.

## Run It

Start `python main.py --demo`. As Ana, give the drill a window on Saturday, January 9, from 9 AM to 6 PM. Ben asks for 2 to 5 PM, Ana approves, and then Cal asks for the same time. Copy the ID from his screen:

```
$ python explain.py demo.log b2fadd1a93494b3f
Request b2fadd1a93494b3f, Dec 24, 2026, 04:15:00
      0.1 ms  POST /api/items/EQ-1001/reservations
      1.3 ms  a thread took it: M-103 is signed in
      2.2 ms  got the turn to write
      2.5 ms  made the desk of EQ-1001
      2.6 ms  a new request key
      2.7 ms  refused (NotFree): The slot is taken for part of that time.
      3.7 ms  committed, 1 row
      4.3 ms  answered 409

The product said no: The slot is taken for part of that time.
```

Now break something. In a second terminal, hold the file for a minute:

```
$ python -c "import sqlite3, time; db = sqlite3.connect('demo.db', autocommit=True); db.execute('BEGIN IMMEDIATE'); time.sleep(60)"
```

Let Cal ask again. His browser tries four times and then shows "No answer" with an ID:

```
      0.0 ms  POST /api/items/EQ-1001/reservations
      1.2 ms  a thread took it: M-103 is signed in
  5,012.6 ms  failed: OperationalError SQLITE_BUSY, at api.py:430 reserve > api.py:262 decide > catalog.py:61 desk > database.py:52 writing
  5,012.6 ms  answered 500

Another program was writing in the database file and did not let go of it in time.
Nothing was saved, so it is safe to ask again.
It took 5,013 ms. 5,011 ms went by before "failed: OperationalError SQLITE_BUSY".
```

Make a mistake on purpose: write `if desk.reservations: 1 / 0` as the first line of `Notifier.tell`, start again, and let Ben ask for the drill.

```
      2.3 ms  decided: R-1 is Pending
      2.9 ms  rolled back, nothing is saved
      3.4 ms  failed: ZeroDivisionError, at api.py:430 reserve > api.py:262 decide > catalog.py:67 desk > notifier.py:51 tell
      3.5 ms  answered 500

Something unexpected broke: ZeroDivisionError at notifier.py:51 tell.
Nothing was saved, so it is safe to ask again.
```

With `time.sleep(2)` there instead, and a client that waits one second:

```
      2.4 ms  decided: R-1 is Pending
  2,005.0 ms  committed, 5 rows
  2,005.5 ms  answered 200, but nobody was there any more

The browser had closed the connection before the answer was ready. The change is saved all the same.
It took 2,006 ms. 2,003 ms went by before "committed, 5 rows".
```

### Are we fast enough?

Fill a file with `fill.py` as in Challenge 7, and work on a copy.

**The load.** 100,000 items and 1,019,800 past reservations. 100 people, each with about 2 seconds between two clicks, for 2 minutes: 6,374 requests, 53 a second. Of the clicks 60% are searches, 20% item pages, 10% "borrow now" and 10% a request for later that the owner approves at once. The mix is ours, not the PRD's. Server and people ran on one machine with 4 cores. Times are measured from outside, by the people.

```
$ python check.py copy.db --seconds 120
100 people, 2 s between two clicks, 120 s: 6,374 requests, 53 a second. Answers with 5xx: 0
milliseconds                    count  average  median     95%   worst
  all items                       740      5.3     3.7     9.4   324.5
  a later page                    557      5.3     3.6     9.4   274.0
  a popular word                  697     10.2    11.0    18.6   242.4
  available now                   373      9.8     8.7    14.5   237.7
  a time                          698     11.1     8.9    15.1   282.8
  a rare word                     345     28.8    28.1    33.1   170.5
  a time when nothing is free     173    284.1   270.3   348.2  1189.7
  item page                     1,177      5.5     4.3    11.3    56.6
  (request for later)             605      8.0     6.7    15.0    67.3
  borrow now                      603      8.2     6.9    15.8    39.7
  approve                         406      6.9     5.6    13.5    43.9
QR-03, every search             3,583     23.6     7.7   226.2  1189.7
  target 300 ms: met, 98.4% were faster
QR-04, every confirmation       1,009      7.7     6.4    15.3    43.9
  target 500 ms: met, 100.0% were faster, 915 confirmed
```

| Load | Requests a second | QR-03: 95% of searches, target under 300 ms | QR-04: 95% of confirmations, target under 500 ms |
|---|---|---|---|
| 20 people, 2 s between clicks | 10 | 31 ms, met | 9 ms, met |
| 100 people, 2 s between clicks | 53 | 226 ms, met | 15 ms, met |
| 200 people, 2 s between clicks | 105 | 264 ms, met | 66 ms, met |
| 20 people who never pause | 169 to 175 | 290 to 307 ms in four runs: **not reliably met** | 424 to 457 ms, met |

(The last row is all that this one process can do. Your numbers will differ.)

**Whole screens.** The four rows above count single requests: a search, a booking. A real page asks for more. Before a booking it asks for the item and whether the time is free, and afterwards it shows My borrowing. The owner opens Incoming requests before the approval. And every open page asks every 10 seconds for the number beside "Notifications", which we call the count. With `--screens` the people ask for all of this too. We ran it on December 26, 2026, for 2 minutes each time, on another day than the table above:

| Load | Requests a second | QR-03: 95% of searches, target under 300 ms | QR-04: 95% of confirmations, target under 500 ms |
|---|---|---|---|
| 100 people, single requests, two runs | 53 | 222 and 231 ms, met | 15 and 17 ms, met |
| 100 people, whole screens, three runs | 90 to 92 | 164, 234 and 252 ms, met | 97, 99 and 446 ms, met |
| 200 people, single requests | 106 | 238 ms, met | 51 ms, met |
| 200 people, whole screens | 96 | 1,662 ms: **missed** | 2,335 ms: **missed** |

So one process carries 100 people who use the real pages, and not many more: one of the three runs came close to 500 ms. **200 people are too many for it.** The two rows "met" for 200 people are true, but only for people who never see a whole page.

Without an ID, the tool shows at once what the pages ask for. Look at the column "count", here from one of the three runs:

```
$ python explain.py copy.log
milliseconds                                     count    4xx   5xx  average  median     95%  target
GET /api/items                                   3,482      0     0     32.8     9.4   232.4  300: met
GET /api/items/…                                 2,341      0     0     58.6     4.1   360.8
GET /api/notifications                           1,193      0     0      9.8     3.4    43.7
GET /api/items/…/free                            1,170      0     0     15.0     3.0    78.9
POST /api/items/…/reservations                   1,170    301     0     25.3     6.0   114.2  500: met
GET /api/borrowing                                 869      0     0     39.4     6.9   239.7
GET /api/requests                                  382      0     0     29.7     4.0   122.5
POST /api/items/…/reservations/…/approve           382      0     0     25.9     5.1    98.1  500: met
```

The count is one request in nine, because the page asks for it every 10 seconds. If every screen asked for it, it would be nearly every second request, since most screens ask only once for themselves. **The cheapest request is the one that a page does not send.** That is why the number of requests of each screen is a test of its own.

One more thing we found by a mistake. At first our invented people kept what they booked. After two minutes each had about ten open reservations, My borrowing made ten desks each time, and 100 people missed both targets, with 400 to 490 ms for searches and more than a second for confirmations. Hardly anybody borrows ten things at once, so with `--screens` each booking is now made by somebody else. But it shows where this program is weak: a list that opens a desk for each line.

**What does not pass.** One kind of search misses the target by itself: a time at which nothing is free, 348 ms. SQLite must look at all 100,000 items to learn that none fits. Such searches were 5% of our mix, and that is why the figure for all searches is as high as 226 ms. If people ask for hopeless times more often, QR-03 gets close to missed. Making this search cheap needs another index or a prepared view, and that is no small fix, so we left it (see What's Missing).

**What the log found.** The first run gave 278 ms for QR-03, met, but only just. More surprising was the plain list of all items: 169 ms at 95%, though it needs 0.1 ms in the database. The table names the slowest requests, and the tool explains one:

```
      0.0 ms  GET /api/items
      0.9 ms  a thread took it: M-1076 is signed in
  1,032.1 ms  no kept answer, so ask the file
  1,033.2 ms  the database found 21 lines
  1,034.2 ms  answered 200
```

It waited in the *cache*, for its turn to make the answer. Challenge 7 gave the searches four turns, and the key chooses one. So one quick search in four stood behind a slow one, when a slow one was running. Of 440 searches that took more than 150 ms, 234 had spent most of the time there. The fix is one number: `turns=64`. All items went from 169 to 9 ms at 95%, and QR-03 from 278 to 226. With 20 people who never pause it went from 570 to about 300.

This has a price. More searches at once leave less of Python's time for everything else, and under that heaviest load the confirmations went from 262 to about 450 ms. We take it, because both targets matter and only one was missed.

**What the log costs.** One line takes about 7 microseconds, and a request writes four to eight. One person alone, 20,000 times each, with and without `--no-log`: a kept search 1.36 and 1.27 ms, an item page 2.14 and 2.04 ms (medians). Under the heaviest load, in three pairs of runs, the program gave 169 to 175 answers a second with the log, and 178 to 179 without: about 3% fewer. Each request writes about 750 bytes, so 100 MB hold the last 130,000 requests.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The times from `check.py` are measurements, and they are not part of the saved run.

The PRD's check is: **any failed request can be explained from its ID alone.** Each row below is a test over HTTP. It causes the failure, and then gives the tool the log and the ID, and nothing else.

| Failure, caused on purpose | What the explanation says |
|---|---|
| a refusal of each kind: 401, 403, 404, 409, 422, 429, a wrong pickup code | the sentence from the screen; for a sign-in also what the screen hides: no such account, or a wrong password |
| a bad request: no key, no JSON, a wrong time, an unknown field, too large, unknown address, wrong method | which field, or which rule |
| 2,000 random requests by everybody | every one that failed gives the reason that was on the screen |
| an error in the middle of a command | kind, file and line; "Nothing was saved", and the database agrees |
| an error after the commit | "The change had been saved before that." |
| a full disk, and a file that another program holds | which of the two, and nothing was saved |
| a slow request, and one that waits behind it | where the time went, and the ID of the one it waited for |
| an answer repeated from a request key | the ID of the first request and its reason; an attempt that broke does not count as first |
| a client that gave up | "nobody was there any more", and the change is saved |
| the program killed in the middle | "It never ended", the last step, and nothing is saved |
| a request that the network lost | "No request ... arrived since ..." |

We also ran the real program on a disk of 700 KB until it was full: the commit failed, the tool said why, and searching went on.

| Area | Test |
|---|---|
| Secrets | recognizable text in every field, path, query, key and header; none of it is in the log or on the terminal. Nor are the cookies, the pickup code, the password, the addresses, the emails, the names and the operator's header |
| The right ID | 120 requests at once in the thread pool: every line stands under its own request |
| Never in the way | `/dev/full` as the log: answers go on, and the lines arrive when there is room; half a line is finished later; the files stay under their limit |
| The browser | a refusal, an error, a lost request and a "Show more" that failed each show a number on the screen, and the tool explains it. One press selects the 16 characters and nothing else. A page that failed can be tried again |
| Names | nobody can take the name "operator" or "product", nor "The operator" or "ResourceHub", neither with a new account nor later in the profile. In the history they stand for whoever is no member |
| How often a screen asks | every screen is opened once, and its requests are counted. A quick change of the times, a second press on "Send request" and the buttons of the demo bar add no more than they should |

**The tests must be able to fail.** We wrote the error's message into the log, then the raw path, then the full sentence, and we made the context variable a plain global. Each time at least one test failed.

**Every earlier test still passes.** Two changed openly: the failing item of a sweep is now looked for in the log and not on the terminal, and the message of a failed "Show more" now has to end with a number.

## What's Missing

- **A search that finds nothing** still reads the whole catalog. The read view for search of Challenge 17 is made for this. Until then more machines do not make one such search faster.
- **One process has an end.** About 170 requests a second is all it gives, and fewer when the pages ask for whole lists, because Python runs one thread at a time. 200 people with real pages are already too many. A second copy of the program would help, and Challenge 9 shows what then goes wrong.
- **My borrowing makes a desk for each line.** For a few lines that is cheap. Challenge 17 keeps such lists ready.
- **A second log.** Two copies mean two logs. The IDs still work, but you must know where to look. Nothing in the PRD collects them.
- **Nobody is told.** The log answers when you ask. It wakes nobody when half of all requests fail. No challenge names this.
- **What came before us.** Text that is not HTTP is refused by uvicorn itself and gets no ID. And our clock starts when Python takes the request, so a wait before that shows only from outside. In our run the two figures agreed: 226 and 226 ms.
- **A disk that hangs.** A full disk is handled, but `os.write` could still wait if the disk stops answering. Writing from a thread of its own would solve this, and would lose the last lines when the program is killed.
- **Still open from Challenge 7:** the item with a very long history, and first results that are kept for good.

## Notes

- **Write for the question, not for the program.** "Entering function X" helps nobody. "Got the turn, after waiting behind 74624195bb425838" answers why it was slow.
- **The gap is the measurement.** Lines with a time at the end of each step tell how long everything took, without a stopwatch in any function.
- **A log is a place where secrets get lost.** Decide by where text comes from, and test it with a word that must never appear.
- **Say what was saved.** After a failure this is the first thing people want to know. It is also what the program knows best, because of the transactions of Challenge 5.
- **Measure from both sides.** Inside you see why, outside you see what people feel.
- **Know your mix.** A 95% figure for all searches depends on how many of them are the slow kind. So show the kinds as well.
- **Copying a file can spoil a measurement.** In an early run one commit took 490 ms. The likely cause was our fresh copy of the large file, still on its way to the disk. `check.py` now waits for that before it starts, and the worst confirmation fell to 44 ms.

### Looking back at Phase 2

- **Challenge 6** kept recent answers for a few seconds. A second visit became fast, and an old copy never decides.
- **Challenge 7** let the database find 20 lines among 100,000 items. The first visit became fast too.
- **Challenge 8** shows what happens inside, and compared the product with its targets for the first time.

Together they deliver FR-11 and the first check of QR-03 and QR-04, which hold for up to 100 people who use the real pages. That completes **M3**: speed is known, and any failure can be explained. No rule in `LendingDesk` changed in this phase. The only new method was `next_moment`.

Notice how the three depend on each other. The cache hid that searches were slow until we asked for something rare. The index made them fast, and the rule "four at a time", which we chose for the cache with those numbers, then became the slowest part. We found that only when we could follow a single request. **A cure for one bottleneck uncovers the next**, so you need to see before you speed up.

Phase 3 leaves the one machine. The program is now correct, quick and explainable, and all three rest on one process and one file. Challenge 9 starts a second copy with its own file, and the double booking comes back.

### Toward the final architecture

The architecture diagram shows no log, because it draws the product. The log stands beside each part of it.

| Today | Becomes | In challenge |
|---|---|---|
| One process that writes one log | App copies, several identical, each with its log | 9, 10 |
| `X-Request-ID`, made in the browser | the same ID, handed on whenever one part calls another | 11 to 16 |
| `turn`, one line of waiting for the whole file | a wait for one item in Central Postgres, then in its item shard | 10, 13 |
| `failed`, with SQLITE_BUSY after 5 seconds | time limits and a circuit breaker for every part that can hang | 16 |
| `swept`, one ID for each round | an ID for each job in the Job queue, then each step of a Reservation workflow | 14, 18 |
| `check.py` against one process | the same check while email, cache or search hang: confirming must still meet QR-04 | 16 |
| `activity`, separate from the log | an activity history built from the event log, which is no log of this kind: it must not lose a line | 15 |
