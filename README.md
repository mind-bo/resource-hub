# Challenge 3 — Multiple Clients, Concurrent Access

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,739 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-02-many-items-many-people`. Next: `challenge-04-http`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 2 knows Ana, Ben and Cal, but they share one keyboard. While Ben types, Cal has to wait for his turn. Real neighbors each sit at their own screen, and they do not take turns.

Giving each of them a terminal is easy. What it does to the rules is not. Every rule so far works in two steps: **check** that the slot is free, then **change** the records. With one keyboard, nothing could happen between those two steps. With several, Cal's command can slip in after Ben's check and before Ben's change. Both see a free slot, both are told "Confirmed", and there is one drill.

The question for this challenge is: **what happens when two people act at the same moment?** The PRD's answer is short. For one item, two blocked periods never overlap (BR-04), however many people are using the product.

## Product

One program now runs the lending desk, and any number of terminals connect to it. Start the program once, then open a terminal per person:

```bash
python main.py --demo      # the lending desk, runs until Ctrl+C
python client.py Ana       # in a second terminal
python client.py Ben       # in a third
```

All commands are typed as in Challenge 2. These things are different:

| What | Challenge 2 | Challenge 3 |
|---|---|---|
| Starting | the program is also the keyboard | the program listens; `client.py <name>` joins it |
| `as <name>` | changes who types, for the whole program | changes it for this terminal only |
| Before `as` | you are Ana | you are nobody, and everything but `quit` is refused |
| `quit` | ends the program, and everything is forgotten | ends this terminal; the desk and the others go on |
| `*` lines | what others did since you last typed | the same, and the others may really be typing at that moment |
| `wait 24h` (demo) | moves the clock | moves the clock **for every terminal**, because there is one clock |

`client.py Ben` sends `as Ben` as its first line, so you do not have to. There is still no password.

A terminal shows news only when it gets an answer. Press Enter on an empty line to look. Each terminal remembers for itself what it has shown, so a second terminal for Ben starts with all of Ben's news again (a choice made here).

### The strict rules

Nothing in the tables of Challenges 0 to 2 changes. This challenge makes them hold when people act together.

**One item, one command at a time.** Two commands on the same item are always decided one after the other, in some order. Which of two people is first is luck. What the second one gets is not: exactly the answer that they would have got by typing a second later.

That gives the PRD's three exception rows marked 3:

| At the same moment | Whoever is first | The other |
|---|---|---|
| Two people confirm the same slot | is Confirmed | is told that the slot is taken, and the next free time |
| The owner blocks a date while someone books it | gets the date | the booking is refused (an approval ends as Declined: slot taken), or the block is refused because of the reservation |
| A pickup is confirmed as its deadline passes | if the handover: the loan starts, and nothing expires | if the deadline: the reservation expires, and the handover is refused |

**The loser is shown the next free time (FR-16).** The documents do not say how to find it, so here is the rule we use: the **next free time** is the earliest period of the *same length* that starts at the time you asked for, or later, and that the calendar allows. It never suggests an earlier time. It appears in two places:

| How you lost | What you read |
|---|---|
| `request` or `borrow` is refused because of the calendar | `Refused: The slot is taken for part of that time. The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM.` |
| Your Pending request is declined because someone else was approved | `* ...: EQ-1001 R-2 declined: slot taken. The next free time is ...` |

A few details:

- If nothing fits, the text is `No later time of that length is free.`
- It says *when*, never *who*. Everyone could already see when an item is taken, so no new fact gets out (Challenge 2).
- It is a hint and holds nothing. Someone else may take that time while you read.
- `borrow` on an item that is on loan or awaiting inspection names it too, if the calendar has a later time. If the item is late, the calendar may say "free now" while the item is still away. Then no time is named, since nobody knows when it will be back.
- An item that is not open to requests names no time.

One more refusal is new: `Say who you are first, such as: as Ben.`

### What this delivers

FR-16, QR-01 (no double booking in any test) for one program, and BR-04 under load. The three exception rows also lean on BR-06, BR-07, BR-08 and BR-15.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben, Cal and Ana each sit at a client.py process, and each process has a TCP connection to the LendingDesk process on 127.0.0.1 port 8000. Inside that process, a main thread waits at the port and starts one thread per terminal. Thread 1 (Ben) and thread 2 (Cal) both got "borrow EQ-1001 17:00". Thread 1 holds the lock beside the EQ-1001 desk and answers Confirmed; thread 2 waits for that lock and will answer "Refused: the slot is taken, the next free time is". Thread 3 (Ana) borrows EQ-1002 and holds the other lock, so she waits for nobody. Members need no lock because they never change; the clock and the pickup codes each have a small lock of their own. The desks themselves are carried over from Challenge 2.](./diagram.png)

#### Data

Lines of text used to come from the keyboard. Now they arrive over **TCP**, the network's way to carry bytes between two programs in order and without loss. TCP does not know what a line is. It may deliver half a command now and the rest later. So both sides follow one small rule, a **protocol**: a command is one line, and an answer is any number of lines followed by an empty one. The last line of the answer is the next prompt.

```
client → desk:   approve EQ-1001 R-1\n
desk → client:   R-1 is Confirmed for Ben, ...\n
                 * ...: EQ-1001 R-2 declined: slot taken\n
                 Ana> \n
                 \n
```

The records in memory are the same as in Challenge 2. What is new is that several people reach them at once, so for each thing we ask: who changes it, and what protects it?

| In memory | Changed by | Protected by |
|---|---|---|
| Everything about one item | commands, and deadlines that pass | that item's lock |
| The list of items | `list` | one lock for the list, held only while adding or finding |
| The demo clock | `wait` | a lock inside `TestClock` |
| The demo's pickup codes, 4821, 4822, ... | every confirmation, on any item | a lock around the counter |
| Members | `main.py`, before the first terminal joins | nothing: what never changes can be read by anyone |
| Who is typing, and what they have read | one terminal | nothing: each terminal has its own |

The last two rows are worth as much as the first four. **The cheapest protection is not to share, and the next cheapest is not to change.**

#### Process

Until now the program did one thing at a time. A **thread** is a second (third, hundredth) line of work inside the same process. All threads see the same memory, and each has its own place in the code. This process has:

- **The main thread.** It waits at the port for a new terminal, starts a thread for it, and waits again. It never touches a desk.
- **One thread per terminal.** It answers that terminal until it leaves. Nearly all the time it sleeps, waiting for a line.

There is no thread for deadlines. A deadline is still applied by whoever opens the item next, as before.

The loop from Challenge 2 now runs once per terminal thread:

1. Wait for a whole line.
2. Collect the news: open every item in turn and copy the entries this person has not read.
3. Split the line and find the item.
4. **Take the item's lock.** If another thread has it, sleep until it is given back.
5. **Read the clock**, and apply the deadlines that have passed.
6. Check the actor and everything else, or refuse.
7. Change the records together, add the activity entries, and make the text of the answer.
8. **Give the lock back.**
9. Collect the news again, send everything, and loop back.

A **lock** is an object that one thread can hold at a time. Steps 4 to 8 are what it protects.

![Two time lines with time running down. Left, without a lock: Ben's thread checks that 2 to 5 PM is free, and gets yes. In the gap before Ben's change, Cal's thread checks too, and also gets yes. Then Ben is Confirmed, and then Cal is Confirmed: two people were told Confirmed and there is one drill. Right, with one lock per item: Ben's thread takes the lock, reads the clock, checks, changes, and gives the lock back. Cal's thread sleeps until then. Then it takes the lock, reads the clock, checks, finds the slot taken, and refuses with the next free time, 5:30 PM.](./concept.png)

**What goes wrong without it.** The left side is called a **race**: the result depends on who happens to run first. Neither thread did anything wrong. Cal's check was true when he made it, and no longer true when he used it. The bug lives in the gap between check and change, and the lock closes the gap by making both one step for everybody else.

**Why not one lock for everything?** It would also be correct. But the domain model says that changes to different items do not affect each other, so there is no reason why Ana, who wants the tent, should wait for two people who want the drill. Today the difference is small, because a command takes far less than a millisecond. It matters once a command waits for a database while it holds its item. (SQLite in Challenge 5 allows only one writer for the whole file, so the locks per item leave for a while. Challenge 10 brings them back.) The other reason is the roadmap: "one item is decided by one thing at a time" is the rule that later becomes a transaction, and then a shard. It is easier to keep than to add.

**Why the clock is read inside the lock.** Say Ana types the handover at 2:29:59, and her thread has to wait until 2:30:01. If it had read the clock *before* waiting, it would still believe it was 2:29:59. It would hand over a drill after the pickup deadline, and the history would jump back in time. Time spent waiting counts. So the first thing that happens with the lock in hand is to read the clock, and one reading is used for the deadlines, the checks and the records.

**Why reading needs the lock too.** `status` looks harmless. But a deadline takes effect when someone opens the item, so even looking can change it. A reader without the lock could also see a half-made change: R-1 Confirmed, and R-2 not yet declined.

**Why nobody waits forever.** If one thread held the drill and wanted the tent, while another held the tent and wanted the drill, both would sleep for good. That is a **deadlock**. It cannot happen here, because **no command ever holds two item locks**. Commands that look at many items, such as `mine`, `items`, `wait` and the news, open one, copy what they need, close it, and only then open the next. The small locks for the clock and the codes are taken while an item is held, but nothing else is ever taken while holding those.

This has a price. `mine` is not a photograph of all items at one instant. The drill may change while the tent is being read. That is fine, because no rule spans two items yet.

**When a terminal disappears.** Say Ben's laptop loses its connection in the middle of a command. For the desk, nothing has happened. A command is a whole line, and the end of the line never came. That rule matters: `approve EQ-1001 R-1` may be the first half of `approve EQ-1001 R-12`. If the whole line did arrive, the command runs to its end, whether or not anybody is there to read the answer. Ben then does not know whether he has the drill, and must look when he is back. Making it safe to send the command again is Challenge 4.

#### Infrastructure

Still one machine, and one process that knows everything. New are the client processes and the connections between them. The address `127.0.0.1` means "this machine", so nobody else can reach the program.

```
                    ┌───────────────────────────────────────────────────────┐
                    │                   Your Machine + OS                   │
   Ana              │  ┌───────────┐                                        │
    O   ◄─────────► │  │ client.py │◄──────┐       ┌─────────────────────┐  │
   /|\              │  └───────────┘       │       │                     │  │
   Ben              │  ┌───────────┐       │ TCP   │ LendingDesk process │  │
    O   ◄─────────► │  │ client.py │◄──────┼──────►│  (python main.py)   │  │
   /|\              │  └───────────┘       │ :8000 │ one thread for each │  │
   Cal              │  ┌───────────┐       │       │      terminal       │  │
    O   ◄─────────► │  │ client.py │◄──────┘       └──────────▲──────────┘  │
   /|\              │  └───────────┘                          │ time        │
                    │                                  OS system clock      │
                    └───────────────────────────────────────────────────────┘
```

This challenge grows **process** (threads and locks) and **infrastructure** (clients and a connection). **Data** gains only its protocol.

### Compile-Time — How to Implement It

The run-time asks five new things of the code:

1. Accept many terminals, and give each its own thread and its own console.
2. Let one thread at a time use a desk, from reading the clock to the finished answer.
3. Protect the few other things that are shared.
4. Find the next free time.
5. Prove it: make the bug happen, then show that it no longer does.

There are three new files, `server.py`, `client.py` and `race.py`, all with the standard library only. `Reservation`, `Loan`, `Item`, `Members` and every rule about states and deadlines stay as they are.

#### The library: `Catalog`

The lock goes here, beside the desk. There is one way to get a desk, and it is a `with` block:

```python
    @contextmanager
    def desk(self, display_code: str) -> Iterator[LendingDesk]:
        """The desk of one item, for this thread alone until the with block ends."""
        with self.list_lock:
            if display_code not in self.desks:
                raise Refused(f"There is no item {display_code}.")
            desk, lock = self.desks[display_code], self.locks[display_code]
        with lock:
            desk.apply_deadlines()
            yield desk
```

`@contextmanager` turns a function into something that `with` can use. The code before `yield` runs at the start of the block, and the code after it at the end. Things worth noticing:

1. **You cannot forget the lock**, because `catalog.desk(code)` is how everyone reaches a desk. Challenge 4 replaces the console with a web app, and that will come through the same door.
2. **The lock is given back however the block ends**, also when a command is refused. That is what `with lock` does.
3. **The desk does not know about threads.** Its rules were proven for one command at a time, and the lock makes that true again. So they need no new proof.
4. **Opening the desk applies its deadlines**, inside the lock. The desk's own methods still do it first as well. Doing it twice changes nothing.

The list of items has the same kind of gap. `list_item` counts the items and then adds one, so two owners at once could both get EQ-1003. It now does both while holding `list_lock`. It also returns the new code rather than the desk, because a desk outside a `with` block is a desk without a lock. A new method, `codes()`, returns a copy of the list, so that a loop over all items holds no lock between them.

The constructor takes `new_lock=threading.Lock`. You need that for one reason only: to take the lock out in a test.

#### The library: `Clock`, and the pickup codes

`self._now += duration` is a small check-then-change too: read the time, add, write it back. Two `wait` commands at once could lose one of the two. `TestClock` therefore gets a lock of its own. `SystemClock` keeps nothing, so it needs none. The demo's code counter in `main.py` gets the same treatment, since desks of different items may ask it at the same moment.

#### The library: `LendingDesk`

The desk gains one public question, and no rule changes:

```python
    def next_free(self, start: datetime, end: datetime) -> tuple[datetime, datetime] | None:
        """The first period as long as this one, starting at start or later, that is available."""
        length = minute(end) - minute(start)
        starts = [start]                    # the only moments at which a taken time can become free
        for p in self.availability:
            starts.append(p.start if p.kind is PeriodKind.WINDOW else p.end)
        starts += [r.blocked_until for r in self.reservations if r.blocks_calendar]
        for begin in sorted(whole_minute(s) for s in starts if s >= start):
            if self._why_not_available(begin, begin + length) is None:
                return begin, begin + length
        return None
```

Why not try every minute? A time that does not fit can only begin to fit when something in the calendar lets go: a window opens, an owner block ends, or a blocked period ends. Those are few, so we try only those, with the same `_why_not_available` that decides a booking. The suggestion and the decision therefore can never use different rules. `whole_minute` rounds up and `minute` rounds down, because nobody can type seconds.

It is called with the lock held, right after the check that failed. The answer therefore belongs to the same moment as the refusal.

#### The model: `NotFree`

The refusal has to carry the time. `NotFree` is a kind of `Refused` with one more field, `next_free`. `_check_available` raises it, and the console turns the two times into words in the item's time zone. All other code still sees a `Refused`.

#### The library: `DeskConsole`

There is now one console per terminal, so `actor` and `seen` belong to one thread and need no protection. Its method `handle`, which printed, becomes `answer`, which **returns** the text:

```python
            case [command, code, *rest]:
                with self.catalog.desk(code) as desk:       # the lock is held until the text is made
                    try:
                        return self._run_on(desk, [command, *rest])
                    except NotFree as refusal:
                        raise Refused(f"{refusal} {show_next(refusal.next_free, desk.item.time_zone)}") from None
```

This is more than tidiness. The text is made from the desk's records, so it must be made with the lock. Sending it goes over a network, and a network can be slow or stuck. If the console printed straight to Ben's connection while holding the drill, a frozen laptop could lock the drill for everybody. **Never wait for a person or a network while holding a lock.**

For a request that lost its slot, the news line works out the next free time at the moment you read it. A time stored when the request was declined could be hours old.

#### The library: `DeskServer`

```python
    def run(self) -> None:
        while True:
            connection, _ = self.listener.accept()          # waits for the next terminal
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection: socket.socket) -> None:
        """Answer one terminal, line by line, until it says quit or goes away."""
        console = self.new_console()
        try:
            with connection, connection.makefile("rw", encoding="utf-8", errors="replace",
                                                 newline="\n") as stream:
                while (line := stream.readline(LONGEST_LINE)).endswith("\n"):
                    answer = console.answer(line)           # locks are taken and given back in here
                    if answer is None:
                        return
                    stream.write(answer + "\n\n")           # an empty line ends every answer
                    stream.flush()
        except ConnectionError:
            pass                                            # the terminal is gone; nothing to undo
```

A **socket** is a program's end of a connection. `socket.create_server(("127.0.0.1", port))` makes the listening one, and `accept` returns a new one for each terminal. `makefile` lets us read and write it like a file.

`endswith("\n")` is the rule "a command is a whole line". When a connection ends halfway, `readline` returns what it has, without the line end, and the loop stops. The limit of 4,096 characters closes the connection of someone who sends an endless line. `daemon=True` means that these threads do not keep the program alive after Ctrl+C.

**Why threads and not `asyncio`?** Python has another way to serve many connections, in which one thread switches between them only at marked places. It handles more idle connections. But with threads, two commands really can be inside the desk at once, so the race can be seen and must be solved. Challenge 4 also runs its requests in threads, and these same locks go on doing the same job there.

#### The program: `client.py`

About 35 lines. It connects, sends `as <name>`, and then repeats: read an answer up to the empty line, show it, use its last line as the prompt, send what you type. It knows the address and the protocol, and imports nothing from the desk. A client never decides anything, so a changed client cannot break a rule.

#### The program: `race.py`

This is how you see the bug. In each round, 100 threads wait at a `threading.Barrier`, a gate that opens when all have arrived. Then all borrow the same slot of a fresh drill:

```python
    def borrow(who: str) -> None:
        for catalog, code in slots:
            gate.wait()                     # nobody starts until everybody is here
            try:
                with catalog.desk(code) as desk:
                    desk.borrow_now(who, END)
            except Refused:
                pass
```

`race(people, rounds, new_lock, new_code)` runs this and returns the number of Confirmed reservations in each round. To take the lock out, pass `nullcontext` as `new_lock`. It is a standard class that fits wherever a `with` does, and stops nobody.

You may be surprised by the first result: without the lock, nothing goes wrong. Standard Python runs one thread at a time and lets the others in after about 5 milliseconds, or when a thread waits. (This is the **GIL**, the global interpreter lock. It protects Python itself, not your rules.) A whole `borrow_now` takes a few microseconds, so a switch almost never lands in the gap. **This is what makes races dangerous.** The bug is there, and the test says that all is well. So we help it along in two ways:

- **Eager switching.** `sys.setswitchinterval(0.000001)` asks Python to change threads far more often. The code is untouched, and the double booking appears. It was there all along.
- **A slow pickup code.** `borrow_now` asks for a code after the check and before the change. A code source that takes 1 ms makes the gap that long:

```python
def slow_code() -> str:
    """A pickup code that takes 1 ms. The desk asks for it after the check and before the change."""
    time.sleep(0.001)
    return "4821"
```

The pause makes a rare bug visible. It does not create it. A correct program must survive a pause anywhere, and with the lock it does.

### Build order

1. Copy `challenge-2-lending-desk` to `challenge-3-lending-desk` and run its tests.
2. Write `race.py` against the code as it is, with plain calls to one desk. See 0 double bookings, then add the slow code and see them.
3. Give `Catalog` its locks, `codes()` and the `with` form of `desk()`. Change the calls in the console, `main.py` and the tests. The race now has one winner.
4. Let `DeskConsole.answer` return text, and start as nobody. The console tests now read the returned text.
5. Write `server.py`, and let `main.py` start it. Try it with two copies of `client.py`.
6. Put the lock into `TestClock` and into the code counter. Test 100 `list_item` calls, waits and codes at once.
7. Add `next_free`, `NotFree` and the two places that show it.
8. Write the race tests under Done When, also through real connections.

## Run It

First the bug, and then the bug gone:

```bash
cd solution
python race.py             # 100 people, 1000 rounds; takes a minute or two
```

```
100 people, one slot
no lock                    double booked in    0 of 1000 rounds, most winners: 1
no lock, eager switching   double booked in   91 of 1000 rounds, most winners: 3
no lock, slow code         double booked in 1000 of 1000 rounds, most winners: 44
one lock per item          double booked in    0 of 1000 rounds, most winners: 1
one lock, eager switching  double booked in    0 of 1000 rounds, most winners: 1
one lock, slow code        double booked in    0 of 1000 rounds, most winners: 1
```

Your numbers will differ in the second and third row. The first row is honest: we also ran it for 40,000 rounds and saw no double booking. The second row shows what that zero is worth. Look at the third row's reservations and you find a second bug: all the winners are called `R-1`, because each counted the reservations before anyone had added one. The lock fixes that too.

Now the product. Start `python main.py --demo`:

```
The lending desk is open on 127.0.0.1:8000. Join it with: python client.py Ana
Ctrl+C closes it, and everything is forgotten.
```

Then open three terminals. The numbers in brackets give the order in which to type. Ana's terminal:

```
You are Ana.
Ana> window EQ-1001 2027-01-09 09:00 18:30                      [1]
W-1 is open Sat, Jan 9, 2027, 9:00 AM to 6:30 PM.
Ana> approve EQ-1001 R-1                                        [4]
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 requested (Ben)
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 requested (Cal)
R-1 is Confirmed for Ben, Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. Ask Ben for the pickup code.
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 declined: slot taken
Ana> approve EQ-1001 R-3                                        [8]
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-3 requested (Cal)
R-3 is Confirmed for Cal, Sat, Jan 9, 2027, 5:30 PM to 6:30 PM. Ask Cal for the pickup code.
Ana> handover EQ-1001 R-1 4821 "Good"                           [11]
R-1 is Fulfilled.
L-1 is Active, due Sat, Jan 9, 2027, 5:00 PM. Ben has it.
```

Ben's terminal:

```
You are Ben.
Ben> request EQ-1001 2027-01-09 14:00 17:00                     [2]
R-1 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
Ben> mine                                                       [9]
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 approved (Ana)
EQ-1001 Cordless power drill is In service and ready.
  R-1 is Confirmed. Pickup code 4821 works from Sat, Jan 9, 2027, 2:00 PM until Sat, Jan 9, 2027, 2:30 PM.
  Pick it up at 12 Example Street, Ann Arbor.
EQ-1002 Four-person tent is In service and ready.
Ben> quit                                                       [12]
The lending desk has closed this terminal.
```

Cal's terminal, where [5] is an empty line:

```
You are Cal.
Cal> request EQ-1001 2027-01-09 16:00 17:00                     [3]
R-2 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
Cal>                                                            [5]
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 declined: slot taken. The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM.
Cal> request EQ-1001 2027-01-09 17:30 18:30                     [6]
R-3 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
Cal> request EQ-1001 2027-01-09 14:30 15:30                     [7]
Refused: The slot is taken for part of that time. The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM.
Cal> wait 28h10m                                                [10]
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-3 approved (Ana)
It is Sat, Jan 9, 2027, 2:10 PM.
Cal> borrow EQ-1001 15:20                                       [13]
Refused: EQ-1001 is not ready: it is on loan.
```

Three things to see. Cal lost his slot in Ana's terminal and was told in his own, without a name. The time suggested at [7] was still free, because Cal's own request for it holds nothing until Ana approves it at [8]. And Cal moved the clock at [10], after which Ana could hand over at [11]. In step 13, no time is named: after R-3 the calendar has no free period of that length left.

## Done When

The PRD's check is: **100 people race for one slot 1,000 times, with exactly one winner each time.**

A race test needs a partner. A test that also passes without the lock proves nothing, so run each one with the lock taken out and see it fail. Use eager switching in the tests with the lock as well, or they mostly test luck.

| Test | Size | With the lock | Without it |
|---|---|---|---|
| Borrow now, one slot | 100 people, 1,000 rounds, eager switching | exactly one Confirmed, every round | in 20 rounds with the slow code: at least two, every round |
| Approve competing requests | 100 requests for one slot, all approved at once, 50 rounds | 1 Confirmed, 99 Declined | two Confirmed in about 1 round in 20 with eager switching |
| Through real connections | 100 terminals, 20 slots | one Confirmed; 99 read "slot is taken" | not run |

Approvals fail less often because confirming one request declines the others at once, which closes most of the gap. Most is not all.

The three exception rows:

| PRD exception | The test does this, and expects this |
|---|---|
| Two people confirm the same slot at once | the tests above; the loser's next free time is one they can really request |
| Owner blocks a date while someone is booking it | 300 rounds against `approve` and 300 against `borrow`: always exactly one of the two, and each side is first at least once |
| Pickup is confirmed just as the deadline passes | 500 rounds of a handover against the last minute: Fulfilled with one loan, or Expired with none, and both happen |

The last row needs one more test, which leaves nothing to chance. Hold the drill's lock at 2:29, start the handover in another thread, move the clock to 2:30, and give the lock back. The handover must be refused with `R-1 is Expired (pickup missed), so it cannot be handed over.` If you read the clock before the lock, this test fails.

And the rest:

| Test | Checks |
|---|---|
| Next free time | 200 random calendars: the same answer as trying every minute of a day; none for an item that takes no requests |
| Shared things | 100 `list_item` at once give 100 codes in order; 100 waits of a minute move the clock 100 minutes; no pickup code is given twice |
| Waiting | while one thread holds the drill, looking at the drill waits, and looking at the tent does not |
| Terminals | half a line runs nothing; a whole line runs even if nobody reads the answer; a terminal that stops reading holds up nobody; `quit` ends one terminal |
| Everything at once | 20 terminals type 300 random commands each, 10 times: no thread gets stuck, no blocked periods overlap, at most one open loan per item, at most one loan per reservation, and no history goes back in time |

**Every earlier test still passes.** Two things changed openly in them: a desk from the catalog is opened with `with`, and console tests read what `answer` returns.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md).

## What's Missing

- **Proof of who you are.** `python client.py Ana` works for anyone, and only on this machine. Accounts, sign-in and a browser are Challenge 4.
- **Repeating a command safely.** If the connection breaks after you send `borrow`, you cannot tell whether it ran. Sending it again is refused as "slot taken", by your own reservation. Request keys give the first answer again: Challenge 4 (FR-17, BR-11).
- **News that finds you.** You see what others did only when you press Enter, and the program visits every item to find out. Notifications kept per member are Challenge 4 (FR-25).
- **Memory after closing.** Ctrl+C now makes everybody lose everything. Saving is Challenge 5.
- **More than one program.** A lock lives in the memory of one process. Start a second copy of this program and it has its own drill with its own lock, and both can say Confirmed. Challenge 9 makes that happen on purpose, and Challenge 10 fixes it.

## Notes

- **A check is only true while nobody else can change the answer.** Whenever you see "if it is free, take it", ask what could happen between the two halves. The same gap waits in files, databases and web forms.
- **Lock what is decided together, no more and no less.** Smaller than an item would split a check from its change. Larger would make strangers wait for each other. The size came from the domain model, not from the code.
- **Tests do not prove the absence of a race.** 40,000 clean rounds without a lock looked perfect. What convinces is the reasoning about the gap. The test is there to catch you when the reasoning, or a later change, is wrong.
- **The layers paid off.** Three challenges of rules went from one user to a hundred without a new rule. The lock restored the one thing they silently relied on.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `client.py` | the web app | 4 |
| `DeskServer` and its line protocol | an HTTP API over the same catalog, then several identical app copies | 4, 9 |
| One thread per terminal | one thread per request, from a pool | 4 |
| `with catalog.desk(code)`: the item's lock | the same block, now one transaction instead of a lock; then a database that refuses overlaps itself; then one shard that decides about the item | 5, 10, 13 |
| "No command holds two items" | no transaction spans two items, so items can live in different shards | 13 |
| `next_free`, worked out on the spot | shown on the item page, then also a read view that may be seconds old | 4, 17 |
| `race.py` | the test for two copies that fails, and then passes with three | 9, 10 |
