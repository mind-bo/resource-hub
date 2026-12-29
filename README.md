# Challenge 9 — Multiple Server Instances

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,992 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-08-observability`. Next: `challenge-09-5-containerization`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 8 measured where one process ends: about 170 requests a second, and 200 people with real pages are already too many. It is also one single thing that can stop. When it does, everybody waits until it is back.

The obvious answer to both is a second copy. The program is finished, tested and quick, so start it twice, on two machines, and send half of the neighbors to each. Nothing in the code speaks against it.

But each machine has its own disk, so each copy has its own file. On Saturday at 2 PM Ben is at one copy and Cal at the other, and both borrow Ana's drill until 5 PM. Both read "Confirmed". Both ring at Ana's door, and there is one drill.

This breaks the central promise of the product: "the same item is never promised to two people at the same time". In this challenge you make it break on purpose, every time, and find out why. **You do not repair it.** The PRD says so: "This failure is expected and is fixed in Challenge 10". You cannot judge a cure before you know exactly what is ill.

## Product

A member can do nothing new. No screen, route, rule or message changes, and **not one line of the program does**. What you get is one script:

| Command | What it does |
|---|---|
| `python twice.py` | starts copies of the program, lets Ben and Cal borrow the same drill, 100 rounds in each of four arrangements, and counts who was confirmed |
| `python twice.py --rounds 1000` | the same with more rounds |
| `python twice.py --ports 9001 9002` | if 8001 or 8002 is in use |

It leaves its files in the folder `twice/`, so that you can look at them afterwards. The next run replaces them.

### The strict rules

These are rules for the experiment. The product's rules are the same as before.

1. **The failure must be repeatable.** It has to happen in every round, not now and then. A failure that comes only sometimes cannot show that a cure works.
2. **The proof is in the saved data.** Two answers that say "Confirmed" are what people saw. Two rows in two files are what the product believes.
3. **The program is not touched.** If we changed it for the experiment, we would be testing something else.
4. **Each copy must be shown to be right by itself.** Otherwise we might only have found an ordinary bug.
5. **The healthy case is measured beside it.** The same script must find one winner where there is one file. Otherwise the script itself could be wrong.

### What this delivers

The "done when" of this challenge: a repeatable test confirms the same slot twice. It delivers no FR and no exception row. For two copies together it **breaks** BR-04 (blocked periods never overlap), BR-05 (one open loan) and BR-11 (repeating returns the first result), and with them QR-01, whose target is 0 double bookings in any test. The PRD asks for QR-01 "3, and again in 10". This page is the reason for the second number.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![twice.py plays Ben and Cal. Ben's browser sends a POST to borrow EQ-1001 now until 5 PM to copy A, which is python main.py with the file a.db on port 8001. Cal's browser sends the same to copy B, with the file b.db on port 8002. Each copy checks its own file, finds the drill free, saves R-1 as Confirmed for 2 PM to 5 PM, writes decided into its own log, and answers 200 Confirmed. Nothing goes between the two copies. Both files were copied from one prepared file, start.db. At the bottom, twice.py reads both files: EQ-1001 is promised to Ben and to Cal for the same time, although in each file alone every rule holds.](./diagram.png)

Each copy is drawn as one box now. Its inside is the same as in Challenge 8 and is shown there. From here on the pictures are about what stands *between* the copies, and today that is nothing.

One running copy of a program is called an **instance**. Everything here runs on your own computer: two processes with two files stand for two machines with two disks. We did not test separate machines, and for this fault they are not needed. What matters is that no copy can see the data of the other.

#### Data

There are now **two truths**. Both files start as copies of one prepared file, `start.db`: three members, and Ana's drills, all free on Saturday from 9 AM to 6 PM. The clock in it stands at 2 PM. From the moment of copying, the files go separate ways. After one round:

```
a.db   EQ-1001   R-1   M-102 (Ben)   Confirmed   2 PM to 5 PM
b.db   EQ-1001   R-1   M-103 (Cal)   Confirmed   2 PM to 5 PM
```

Both rows are even called `R-1`. Each copy counted the reservations of the drill in its own file, found none, and gave the next number.

This is not the old copy of Challenge 6. A cached answer was a few seconds behind the truth, and it never decided anything. Here neither file is behind. Each is the truth for its copy, each decides, and no amount of waiting brings them together.

#### Process

![Two rows on a time axis. In copy A, Ben borrows EQ-1001 now, from 2 PM to 5 PM. The copy says BEGIN IMMEDIATE in a.db, so nobody else writes there. It checks: is there any reservation in a.db at that time? None. It saves R-1 for Ben as Confirmed and tells him. Copy B does the same with b.db for Cal. A dashed line lies between the rows: no lock, no transaction and no message crosses it. Shift the lower row as far to the right as you like, and both are still confirmed, so this is no race. Below, both bookings lie over each other on one calendar. The cure needs all reservations of an item in one place, and check and save there as one step.](./concept.png)

One round, with everything that protects us:

1. Ben sends his request to copy A, Cal sends his to copy B.
2. Each copy takes its turn to write and says `BEGIN IMMEDIATE`. Nobody else can change **that file** now.
3. Each makes the desk of EQ-1001 from its file and applies the deadlines.
4. Each desk asks: does a Confirmed or Fulfilled reservation block any of this time? It finds none, and that is **correct**. There is none in its file.
5. Each saves, commits and answers. Commit first, answer after, exactly as it should be.

No step is wrong. Look for the line of code with the bug, and there is none.

**Why do the lock and the transaction not help?** They promise that nobody gets between the check and the change. And nobody does. In Challenge 3 the gap was between two threads that looked at the *same* list. A lock closes such a gap. Here the two are looking at *different* lists, and there is no gap to close.

| | What it protects | Who can see it |
|---|---|---|
| the lock `turn` (as the item locks of Challenge 3) | the threads of one process | that process, because it lies in its memory |
| `BEGIN IMMEDIATE` (Challenge 5) | one file | every program that opens this file |
| `with catalog.desk(code)` | both of the above | so: one file, and no more |

**So this is not a race.** That may be the most surprising part. A **race** depends on who comes first by a millisecond. In Challenge 3, without a lock, 40,000 rounds went well before we forced the threads to change places. Here Cal can wait until Ben has read "Confirmed", and he is still confirmed too. That is why the failure needs no luck and no `sleep`, and why it comes in 100 rounds out of 100.

**What would two programs on ONE file do?** They would not double-book. `BEGIN IMMEDIATE` locks the file itself, not something in the memory of a process. The second program waits its turn, reads what the first one saved, and says no. `twice.py` measures this as well.

Then why not simply put the file where both machines can reach it, on a network drive? Because SQLite is made for one machine. We use its WAL mode, in which all programs share a piece of memory beside the file (`demo.db-shm`). SQLite's documentation says that all processes must therefore be on the same host computer, and that WAL does not work over a network filesystem. So one file would let us use a second process, but never a second machine. If the machine stops, both are gone.

The experiment still tells us something. **What cured it was not fewer programs, but one place** for the check and the data.

#### Infrastructure

```
                 ┌───────────────────────────────────────────────────────────┐
                 │        Your Machine + OS, standing for two machines       │
                 │  ┌───────────┐        ┌───────────────┐   ┌────────────┐  │
   Ben           │  │ twice.py  │  HTTP  │ copy A        │   │ a.db       │  │
    O  ◄───────► │  │           │◄──────►│ python main.py│◄─►│ (a truth)  │  │
   /|\           │  │ plays both│  :8001 │               │   │ a.log      │  │
                 │  │ browsers  │        └───────────────┘   └────────────┘  │
                 │  │           │             nothing goes between them      │
   Cal           │  │           │        ┌───────────────┐   ┌────────────┐  │
    O  ◄───────► │  │           │  HTTP  │ copy B        │   │ b.db       │  │
   /|\           │  │           │◄──────►│ python main.py│◄─►│ (a truth)  │  │
                 │  └───────────┘  :8002 │               │   │ b.log      │  │
                 │                       └───────────────┘   └────────────┘  │
                 └───────────────────────────────────────────────────────────┘
```

This challenge grows **infrastructure**: a second process, a second port, a second file. **Data** has the same shape as before, but exists twice. **Process** does not grow at all: each request goes the same way as in Challenge 8.

There is nothing in front of the copies that spreads people over them. You choose by the port. A common address makes sense once any copy can answer any request, and that is not true yet.

#### What else goes wrong

The double booking is the worst fault, but it is not the only one. Everything that is kept in one file is unknown at the other:

| What happens | Why | Broken |
|---|---|---|
| Ben is signed in at A. At B the page asks him to sign in, and a request gets "Sign in first." | a session is a row in `a.db` | nothing, only his patience |
| Ben's request reaches A, and the answer gets lost. His browser sends it again and it reaches B: a second reservation | the request key and its first result are rows in `a.db` | BR-11 |
| Ana lists a kayak at A. At B, "There is no item EQ-1102." | the item is a row in `a.db` | the item cannot be found |
| Ana then lists a ladder at B, and it is EQ-1102 as well | each file counts its own items | BR-01, and FR-05: its own code |
| Dan signs up at A and Eve at B. Both are M-104 | each file counts its own members | one ID names two people |
| Ana enters Ben's code at A and Cal's code at B. Both handovers are accepted | each file has no open loan | BR-05 |

The last three do lasting harm. If you put the two files together later, you cannot tell from the number which EQ-1102 is meant.

### Compile-Time — How to Implement It

The run-time asks the code for four things: files that start out equal, programs that really are separate, two people who press at the same moment, and a judge who believes only the files. The program already has all it needs, `--file` and `--port` from Challenge 5. All of this goes into the one new file `twice.py`.

#### The models: none

No model is added or changed. If two copies needed a new kind of record, that would be a cure, and this is not the place for one.

#### The library: `prepare` and `programs`

`prepare(file, drills)` makes the file with the classes we have, `Members` and `Catalog`: Ana, Ben and Cal, and one drill for each round. A fresh drill per round is simpler than cancelling and starting again, and afterwards every double booking is still in the files. Its last line matters:

```python
    database.connection.close()         # the last connection moves what is in the -wal file into the file itself
```

New commits lie in `start.db-wal` first (Challenge 5). If you copy only `start.db` while a program has it open, the newest changes may be missing from the copy.

`programs` starts the real `main.py` as processes of their own:

```python
@contextmanager
def programs(files: list[Path], ports: list[int]) -> Iterator[list[str]]:
    """Start python main.py once for each file, and stop them all at the end. Gives their addresses."""
    running = [subprocess.Popen([sys.executable, HERE / "main.py", "--demo", "--file", file, "--port", str(port)],
                                stdout=subprocess.DEVNULL) for file, port in zip(files, ports)]
    try:
        ...                     # ask each address until it answers
        yield addresses
    finally:
        for program in running:
            program.terminate()
        for program in running:
            program.wait()
```

Things worth noticing:

1. **Real processes, not two apps in one test.** Two objects in one process could share something by accident, such as a module variable, and hide the fault.
2. **The same path twice in `files` gives two programs on one file.** The control experiment costs no extra code.
3. **`--demo` gives a clock that stands still.** It is Saturday, 2 PM, in every round, so "now until 5 PM" is always the PRD's slot. `main.py` finds items in the file and adds none of its own.

#### The library: `race`

```python
    people = (Browser().sign_in(ben_at, "ben"), ben_at), (Browser().sign_in(cal_at, "cal"), cal_at)
    start = Barrier(2)

    def borrow(browser: Browser, address: str, drill: str) -> tuple[int, dict, str]:
        if together:
            start.wait()                            # both are ready, so go
        return browser.ask("POST", f"{address}/api/items/{drill}/reservations", BORROW_NOW)

    with ThreadPoolExecutor(2) as threads:
        if together:
            return [list(threads.map(lambda person: borrow(*person, drill), people)) for drill in drills]
        return [[borrow(*person, drill) for person in people] for drill in drills]      # Cal asks after Ben's answer
```

A `Barrier(2)` holds everyone who comes until two are there, and then lets both go. `Browser` is the small client from `repeat.py`, and it also returns the ID of each request, so that you can look it up in the log.

Why "borrow now" and not a request for later? Because it is confirmed at once. A request for later needs Ana's approval, and one owner who approves twice would hide the point. The rule that is broken is the same.

#### The library: `promised_twice`, the judge

```python
def promised_twice(files: list[Path]) -> set[str]:
    """The items that these files, put together, promise to two people for the same time (BR-04)."""
    promises = defaultdict(list)
    for file in set(files):
        for code, start, until in saved(file, """SELECT display_code, "start", blocked_until
                FROM reservations JOIN items ON items.id = item_id WHERE reservations.state IN ('Confirmed', 'Fulfilled')"""):
            promises[code].append((start, until))
    return {code for code, periods in promises.items()
            if any(overlaps(*one, *other) for one, other in combinations(periods, 2))}
```

It uses `overlaps` from Challenge 1, the same comparison that the desk makes. The times are UTC text of fixed length, so comparing the text compares the times. Give it one file, and it answers "is this copy right by itself?". Give it both, and it answers what no copy can. **The difference between those two calls is this whole challenge.**

### Build order

1. Copy `challenge-8-lending-desk` to `challenge-9-lending-desk` and run its tests.
2. Try it by hand first, as shown at the end of Run It. The fault needs no script.
3. Write `prepare` and `programs`. Start two copies and open both addresses.
4. Write `Browser` and `race`, and let both people go to one copy. There must be one winner in every round.
5. Write `promised_twice`. For that one file it must find nothing.
6. Give each copy its own file. Now both numbers turn: two winners, and every drill promised twice.
7. Add the other faults, and turn all of it into tests. Mark the test that asserts the double booking, so that nobody "repairs" it by accident.

## Run It

```
$ python twice.py
                                           rounds  confirmed: nobody  one  both  promised twice in the files
one program                                   100                  0  100     0                            0
two programs on one file                      100                  0  100     0                            0
a file each, Cal asks after Ben's answer      100                  0    0   100                          100
a file each, at the same moment               100                  0    0   100                          100

The last round, EQ-1100:
  Ben at A: R-1 is Confirmed, 14:00 to 17:00, code 4920.  python explain.py twice/a.log 708647f1b2df3020
  Cal at B: R-1 is Confirmed, 14:00 to 17:00, code 4920.  python explain.py twice/b.log d8fa8a7494fd4b1f

Other faults:
  Ben asks A for EQ-1101: R-1 is Pending. He presses again: R-1 is Pending. One request key, one reservation.
  His browser sends the same request to B: 401 Sign in first.
  He signs in at B and presses again: R-1 is Pending. The same request key, and a second reservation.
  Ana lists a Kayak at A: EQ-1102. She opens it at B: There is no item EQ-1102.
  Ana lists a Ladder at B: EQ-1102.
  Dan signs up at A: M-104.
  Eve signs up at B: M-104.
```

It takes about 9 seconds. We also ran 1,000 rounds of each: 0 double bookings with one file, 1,000 of 1,000 with two. Unlike a measured time, this table should be the same on your machine. (Both people even have the same pickup code. The demo counts its codes, and each copy counts for itself. Without `--demo` they are random.)

Now ask the logs. Your request IDs will differ:

```
$ python explain.py twice/b.log d8fa8a7494fd4b1f
Request d8fa8a7494fd4b1f, Dec 24, 2026, 04:45:03
      0.0 ms  POST /api/items/EQ-1100/reservations
      0.8 ms  a thread took it: M-103 is signed in
      1.2 ms  got the turn to write
      1.3 ms  made the desk of EQ-1100
      1.4 ms  a new request key
      1.5 ms  decided: R-1 is Confirmed
      1.9 ms  committed, 6 rows
      2.3 ms  answered 200

It got what it asked for.
```

The other log says the same about Ben. Nothing failed and nothing was refused. A log tells you what one copy did, so it cannot show a fault that lies between two.

**See it as Ana does.** Start both copies on the files that are left, in two terminals:

```
$ python main.py --demo --file twice/a.db --port 8001
$ python main.py --demo --file twice/b.db --port 8002
```

Sign in as Ana on `http://127.0.0.1:8001` and open `/#/activity/EQ-1100`. Then do the same on port 8002. The newest row of the history says:

```
at A:  Sat, Jan 9, 2027, 2:00 PM   Ben borrowed now   EQ-1100 · R-1
at B:  Sat, Jan 9, 2027, 2:00 PM   Cal borrowed now   EQ-1100 · R-1
```

The page where she hands the drill over is `/#/pickup/` with the code of the item. Here it is for EQ-1001, at both copies, on a phone:

| At copy A | At copy B |
|---|---|
| ![Pickup and return of the Cordless power drill, EQ-1001, at copy A. The state is Confirmed. The heading of the form is Hand over to Ben. Reservation R-1 is for Ben, Saturday, January 9, 2:00 PM to 5:00 PM.](results/screens/ana-at-copy-a-phone.png) | ![The same page for the same drill at copy B. The state is Confirmed as well. The heading is Hand over to Cal. Reservation R-1 is for Cal, Saturday, January 9, 2:00 PM to 5:00 PM.](results/screens/ana-at-copy-b-phone.png) |

It is one drill and one afternoon, with two names. Neither page warns her, because neither copy knows that there is anything to warn of.

Go back to port 8001, and you are signed out there. A browser keeps cookies per host, not per port, so the cookie from B has replaced the one from A. Use a private window for the second copy if you want both open.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). Where the record says "a wanted failure", the test passes because the product fails.

The PRD's check is: **a repeatable test confirms the same slot twice.** The test asserts the failure, so it is green because the product is wrong. Its comment says so:

```python
# EXPECTED FAILURE OF THE PRODUCT. Both people get the slot, against BR-04 and QR-01.
# Challenge 10 turns this test round: then every round must have one winner, and no item is promised twice.
@pytest.mark.parametrize("together", [True, False], ids=["at the same moment", "one after the other"])
def test_two_copies_promise_the_same_slot_twice_every_time(tmp_path, together, record_property):
    ...
    assert confirmed(rounds) == [2] * ROUNDS
    assert promised_twice(files) == set(DRILLS)
```

pytest has `xfail` for tests that are expected to fail. We do not use it, because by default it would also be content if a copy did not start at all. We want this one failure and no other.

| Area | Test |
|---|---|
| The failure | 100 rounds at the same moment and 100 one after the other: two confirmed in every single one, and all 100 drills promised twice in the saved data |
| Each copy is right | each file alone has no overlap; each log has a `decided ... Confirmed` for each request, and no `refused`, `failed` or `undone` |
| The control | one program, and two programs on one file: exactly one winner in each of 100 rounds |
| What Ana sees | with the real pages in Chrome, Ben and Cal both read "R-1 is Confirmed". Ana opens the drill at both copies, and reads "Hand over to Ben" at one and "Hand over to Cal" at the other |
| Random bookings | 300 requests for random times at random copies, five times over: no overlap within a file, overlaps across the two |
| The other faults | each row of the table in "What else goes wrong"; both handovers are accepted, and each file has one open loan for the same drill |
| Signed in before the copy | such a session counts at both, because its row was copied too |

The PRD's exception table has no row for this challenge. **Every earlier test still passes, unchanged**, as it must: the program is the same.

## What's Missing

- **One place that decides.** That is the cure, and Challenge 10 brings it: one shared database for all copies, which refuses double bookings itself. The test above then gets one winner, with three copies.
- **One address for all copies.** People choose a copy by its port. This makes sense only after Challenge 10, and comes with it.
- **Starting it all by hand.** Two copies need two terminals or a script, the right Python and the right packages. Challenge 9.5 packs that up, still with two files, so the double booking stays with us there.
- **What each process keeps in memory.** The count of wrong sign-ins is per copy, so two copies allow twice as many tries (Challenge 10). Recent answers are per copy as well (Challenge 11).
- **Two logs.** You must know which copy a request went to. The PRD names no challenge for this.

## Notes

- **A rule holds as far as its check can see.** BR-04 speaks about *all* reservations of an item. A check that sees some of them can only promise something about those.
- **Correct parts do not add up to a correct whole.** Each copy passes all of our tests. The fault is in no file of the code, only in the arrangement. That is why it needs a test that looks at both.
- **A lock is as wide as the place where it lives.** In memory it reaches one process, in a file one machine. For many machines it must live where all of them come by.
- **If it fails every time, it is not a race.** Then making something faster or adding a lock does not help. Ask what the parts do not know of each other.

### Three tempting half cures

| Idea | What it buys | What it costs |
|---|---|---|
| Copy the files to each other now and then | everyone sees all items, a little late | both people can be confirmed between two copies, and then one of them must lose a promise (BR-12). Two files that both changed cannot simply replace each other |
| Always send a person to the same copy | the sign-in and the request key work again | nothing for the drill: Ben and Cal are different people. If a copy stops, its people are without their data |
| Always send an item to the same copy | **it does stop the double booking**: one item, one truth | members, sessions and search still concern all copies. If a copy stops, so do its items, and moving an item is a project |

The third idea is a good one, and it comes back as Challenge 13, with databases in place of copies. "Each item is decided on its own" has been true since Challenge 1, and that is what makes it possible. We do not need it yet. One shared database is less work and cures everything on this page at once.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| Two copies of one program | App copies, several identical, in containers | 9.5, 10 |
| `a.db` and `b.db`, two truths | one Central Postgres, then Item shards: many databases, but one truth for each item | 10, 13 |
| `BEGIN IMMEDIATE`, as wide as one file | a lock on the item's row, which every copy meets | 10 |
| `twice.py`, both confirmed | the same test with one winner and three copies, even if one is stopped | 10 |
| `Recent` in each copy | Shared cache (Redis) | 11 |
| Two copies that differ for ever, which is wrong | Read replicas: copies that are seconds behind, which is fine, because they never decide | 12 |
