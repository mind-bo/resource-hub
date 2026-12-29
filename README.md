# Challenge 0 — One Item, One Borrower

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 857 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `product-foundation`. Next: `challenge-01-many-items-one-borrower`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

You need a power drill for two hours, and a neighbor owns one that sits unused. ResourceHub is the app that lets you borrow it. Its central promise is that the same item is never promised to two people at the same time.

The finished product serves many people, many items and several machines at once. But all of that exists to protect one small thing: the life of a single loan. Somebody asks for the drill, the owner agrees, the drill changes hands, it comes back, and the owner checks it. If the program cannot say exactly which of those steps is allowed at a given moment, more users and more machines only produce wrong answers faster.

So we begin with one item, one loan at a time, and one person at the keyboard. The question for this challenge is: **where does this loan stand, and what may happen next?**

## Product

A terminal program that manages one item: EQ-1001, a cordless power drill in Ann Arbor. You type a command, the program carries it out or refuses it, and it prints where things stand. Everything is forgotten when the program closes.

You play all the parts yourself. The product has a borrower, an owner and an operator (a neutral person who settles disputed returns), but nothing checks who is typing until Challenge 2.

There are two ways to borrow. **Book for later** asks for a future period and waits for the owner. **Borrow now** starts at once, because the owner has already given permission. (The owner's switch for borrow now arrives in Challenge 2. Until then it counts as on.)

| Who | Command | What it does |
|---|---|---|
| Borrower | `request <start> <end>` | book for later: the reservation is Pending |
| | `borrow <end>` | borrow now: the reservation is Confirmed at once, with a pickup code |
| | `withdraw`, `cancel borrower` | take back a Pending request, or cancel a Confirmed reservation |
| | `claim` | say the item is back |
| Owner | `approve`, `decline`, `cancel owner` | answer a Pending request, or cancel a Confirmed reservation |
| | `handover <code>` | enter the borrower's code; the loan starts |
| | `acknowledge`, `dispute` | agree that the item is back, or disagree |
| | `pass`, `fail` | record the inspection |
| | `maintenance`, `repaired`, `retire` | take the item out of lending, bring it back, or stop for good (also when it is beyond repair) |
| | `missing`, `found`, `confirm-loss` | report the item missing, then say how that ended |
| Operator | `settle back`, `settle lost` | decide a disputed return |
| Anyone | `status`, `history`, `help`, `quit` | look, or stop |
| Demo only | `wait <duration>` | move time forward: `24h`, `30m`, `2h50m` |

Times are typed as `2027-01-09 14:00`, in the item's time zone. The end date can be left out if it is the start date, so `request 2027-01-09 14:00 17:00` is a complete request.

### The strict rules

The three records and every change allowed on them come from the domain model. **Any change not in these tables is refused.**

| Reservation | Action | Becomes |
|---|---|---|
| (new) | request / borrow now | Pending / Confirmed |
| Pending | approve, before the approval deadline | Confirmed |
| Pending | decline / slot taken / item unavailable | Declined, with that reason |
| Pending | withdraw | Cancelled: withdrawn |
| Pending | the approval deadline passes | Expired: approval timed out |
| Confirmed | hand over: right code, from the start until the pickup deadline, item ready | Fulfilled |
| Confirmed | cancel by owner / by borrower / item retired | Cancelled, with that reason |
| Confirmed | the pickup deadline passes, item ready / not ready | Expired: pickup missed / Cancelled: item not ready |

| Loan | Action | Becomes |
|---|---|---|
| (new) | hand over | Active |
| Active | claim | Return claimed |
| Active, Return claimed | acknowledge | Returned |
| Active | confirm the loss, when the item is Missing | Lost |
| Return claimed | dispute, or 48 hours without an answer | Disputed |
| Disputed | settle | Returned or Lost |

| Item | Action | Becomes |
|---|---|---|
| In service | the loan is returned | Awaiting inspection |
| In service | maintenance or retire, both with no open loan | Maintenance or Retired |
| In service | reported missing, or the return is disputed | Missing |
| Awaiting inspection | pass / fail / missing | In service / Maintenance / Missing |
| Maintenance | repaired / retire / missing | Awaiting inspection / Retired / Missing |
| Missing | found, or settled: it came back | Awaiting inspection, and any open loan is Returned |
| Missing | confirm the loss, or settled: it did not | Retired, and the Active or Disputed loan is Lost |

Five more rules join the tables together:

- An item is **ready** when it is In service and has no open loan. Borrow now and handover both need a ready item. An open loan is one that is Active, Return claimed or Disputed.
- When the item goes to Maintenance, Missing or Retired, a Pending request is declined as "item unavailable". Retiring also cancels a Confirmed reservation for the same reason.
- A booking lasts at least one hour. The minute is allowed: 2 PM to 3 PM is a booking, 2 PM to 2:59 PM is not. Nobody types seconds, so if you borrow now at 20 seconds after two, you may bring it back at three.
- A loan is overdue when it is Active and its due time has passed. Overdue is not a state.
- **One live reservation at a time.** A reservation is live while it is Pending, Confirmed, or Fulfilled with an open loan. This is a temporary simplification made here, because there is no calendar yet to tell two periods apart. Challenge 1 removes it.

A refusal always starts with `Refused:` and names the reason. These are the patterns:

| Situation | Message |
|---|---|
| A step not in the tables | `R-1 is Expired (approval timed out), so it cannot be approved.` |
| Borrow now or handover, item not ready | `EQ-1001 is not ready: it is on loan.` |
| Handover too early, or with a wrong code | `R-1 has not started, so it cannot be handed over yet.` / `That is not the pickup code.` |
| Maintenance or retire during a loan | `EQ-1001 is on loan, so it cannot be retired.` |
| `request` or `borrow` for less than an hour | `A booking lasts at least one hour.` |
| A second reservation | `One reservation at a time: R-1 is Pending.` |
| A request while the item is out of lending | `EQ-1001 is Maintenance and takes no requests.` |
| Nothing to act on | `There is no reservation yet.` / `There is no loan yet.` |

### What this delivers

The architecture gives Challenge 0 no functional requirement of its own. It builds the state rules that FR-12 to FR-15, FR-19 and FR-21 to FR-24 will stand on; those count as done in Challenge 2, when real owners and borrowers use them. The business rules that hold from now on are BR-05 (at most one open loan), BR-07 (a reservation creates at most one loan), BR-08 (deadlines), BR-09 (a loan stays open until it is acknowledged, settled or the loss confirmed), BR-10 (ready items only, except for damage reports, which are Challenge 2), BR-13 (retired, never deleted) and BR-17 (activity history).

No row of the PRD's exception table is marked 0. Several rows marked 2 already work in part, and they are listed under Done When.

## Programming

The thinking order is the same in every challenge: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). First ask what happens while the program runs. Then ask what code makes it happen.

### Run-time — What's Actually Happening

![One person at a terminal types "handover 4821" into the stdin of a single LendingDesk process, and reads the new loan and its due time from stdout. The process runs one loop: read, apply deadlines, decide, print. In its memory is one LendingDesk for EQ-1001 holding the Item (In service), Reservation R-1 (Fulfilled), Loan L-1 (Active) and the Activity list. A Clock, fed by the operating system or set by hand in the demo, is its only source of time.](./diagram.png)

#### Data

Data moves in two directions, as lines of text:

- User -> process: `request 2027-01-09 14:00 17:00`, `approve`, `handover 4821`, `status`
- Process -> user: the new state, such as `L-1 is Returned.`, or a refusal, such as `Refused: That is not the pickup code.`

Four kinds of data stay in memory: the item, its reservations, its loans, and the activity history. The item, a reservation and a loan each have a **state**, one word that says where the record stands. A record whose state can only change along listed steps is called a **state machine**, and this challenge has three of them.

Why three, and not one status for the drill? The item says whether the drill is fit to lend. The reservation says who was promised it, and when. The loan says who has it. A drill can be fine, promised for tomorrow and out today, and a single word cannot say all of that.

![A timeline of one loan with a lane each for reservation, loan and item. Request makes the reservation Pending on Friday 10:00 AM and approve makes it Confirmed at 6:00 PM. Handover on Saturday 2:10 PM makes it Fulfilled and starts an Active loan in the same step. Claim at 5:00 PM makes the loan Return claimed. Acknowledge at 5:05 PM makes the loan Returned and the item Awaiting inspection in the same step. Pass at 5:20 PM puts the item back In service. Below are three deadlines: no approval by Saturday 10:00 AM expires the request, no pickup by 2:30 PM ends the reservation, and no answer to the claim by Monday 5:00 PM disputes the loan and marks the item Missing.](./concept.png)

Look at the two green lines. The handover changes the reservation and creates the loan. The acknowledgment changes the loan and the item. If only half of either step happened, the program would describe something that cannot exist, such as an item being inspected while it is still on loan. The domain model lists which pairs may exist:

| Item state | No open loan | Active | Return claimed | Disputed |
|---|---|---|---|---|
| In service | Yes (ready) | Yes | Yes | No |
| Awaiting inspection | Yes | No | No | No |
| Maintenance | Yes | No | No | No |
| Missing | Yes | Yes | Yes | Yes |
| Retired | Yes | No | No | No |

#### Process

One process runs one `while` loop. One turn of the loop does this:

1. Read a line from stdin.
2. Ask the clock for the time, and **apply every deadline that has passed**, oldest first. Print what that changed.
3. Turn the line into a command and its values.
4. Check everything the command needs. If a check fails, refuse, and leave every record as it was.
5. Change the records, together, and add an activity entry for each one.
6. Print the result and loop back.

Step 2 is the unusual one. Time passes while the program waits for you to type, and nothing wakes it at 2:30 PM to expire a reservation. It does not need waking. Nobody can see or change anything without typing a command, so catching up before each command gives the same answers as acting on the minute. The domain model allows this: a deadline takes effect the moment it passes, "even if the product records the change a little later".

It also keeps the reason right. At the pickup deadline the program must ask whether the item is ready. No command has run since then, so the item is still in the state it was in at that moment.

A refusal undoes nothing from step 2. The deadline passed whether or not the next command was allowed.

#### Infrastructure

One machine, one process, one terminal. The operating system provides stdin, stdout and the time of day.

```
                  ┌──────────────────────────────────────────────┐
                  │              Your Machine + OS               │
                  │                                              │
    User          │   stdin    ┌──────────────────────────────┐  │
     O   ───────► │  ────────► │                              │  │
    /|\           │            │     LendingDesk process      │  │
    / \           │            │       (python main.py)       │  │
          ◄────── │  ◄──────── │                              │  │
                  │   stdout   └──────────────▲───────────────┘  │
                  │                           │ time             │
                  │                    OS system clock           │
                  └──────────────────────────────────────────────┘
```

Every later challenge grows one or more of the three. This one sets the starting point: data is three state machines and a history, process is one loop that catches up with the clock, and infrastructure is as small as it can be.

### Compile-Time — How to Implement It

The run-time asks four things of the code:

1. Hold the item, reservations, loans and history, and refuse any step not in the tables.
2. Decide steps that involve more than one record, so they happen together or not at all.
3. Know the time, in a way that tests can control.
4. Turn text into commands and results into text, in a loop.

We build it from two kinds of parts. A **model** represents state. A **library** does work on it. A model here may also guard its own state, so `Reservation.confirm()` refuses an illegal step, but it never reads input, prints, or looks at another record. The models go in `models.py`, and each library gets its own file: `clock.py`, `desk.py`, `console.py` and `main.py`.

The type names follow architecture diagram 12, written the Python way: its `handOver` is `hand_over` here. That diagram is a proposal, and it also shows parts nothing would use yet. Leave out `blockedUntil` and `inspectionBuffer` (Challenge 1), the borrower argument and `wrongCodeTries` (Challenge 2) and `firstResults` (Challenge 4).

#### The model: `Item`

States are `StrEnum` members. A misspelled state then fails at once, and each member prints as the exact word from the domain model.

```python
@dataclass
class Item:
    display_code: str
    name: str
    time_zone: ZoneInfo
    state: ItemState = ItemState.IN_SERVICE

    def pass_inspection(self) -> None:
        self._move("pass inspection", {ItemState.AWAITING_INSPECTION}, ItemState.IN_SERVICE)
    ...
    def _move(self, action: str, allowed_from: set[ItemState], to: ItemState) -> None:
        if self.state not in allowed_from:
            raise Refused(f"{self.display_code} is {self.state}, so it cannot {action}.")
        self.state = to
```

The other seven methods have the same one-line shape: `mark_returned`, `fail_inspection`, `mark_repaired`, `send_to_maintenance`, `report_missing`, `mark_found` and `retire`. Three things worth noticing:

1. **There is no `set_state`.** The only way to change an item is to name an action, and each action lists the states it may start from. The rules sit in the one place that every caller has to pass through.
2. **The check comes before the change.** `_move` either raises or changes the state, never half of each.
3. **An item does not know about loans.** `retire()` accepts an item that is In service, even though the full rule also says "no open loan". That part needs another record, so it belongs to the desk.

`Refused` is an ordinary exception class that carries the reason. Every part of the program says no this way.

#### The model: `Reservation`

A reservation can end in nine ways, and each reason fits only certain steps. That is a table, so write it as one:

```python
# Every way a reservation can end without a loan: (from, to) -> the reasons allowed.
ENDINGS = {
    (ReservationState.PENDING, ReservationState.DECLINED):
        {EndReason.DECLINED, EndReason.SLOT_TAKEN, EndReason.ITEM_UNAVAILABLE},
    ...
    (ReservationState.CONFIRMED, ReservationState.EXPIRED):
        {EndReason.PICKUP_MISSED},
}
```

The class holds an ID, the kind (borrow now, or book for later), `start`, `end`, `pickup_deadline`, `approval_deadline` (book for later only), `pickup_code`, the state and the reason it ended. `decline`, `cancel` and `expire` all call `_end`, which looks in the table:

```python
    def fulfill(self, code: str, now: datetime) -> None:
        if self.state is not ReservationState.CONFIRMED:
            raise Refused(f"{self._now_is()}, so it cannot be handed over.")
        if now < self.start:
            raise Refused(f"{self.id} has not started, so it cannot be handed over yet.")
        if now >= self.pickup_deadline:
            raise Refused(f"The pickup deadline of {self.id} has passed.")
        if code != self.pickup_code:
            raise Refused("That is not the pickup code.")
        self.state = ReservationState.FULFILLED
    ...
    def _end(self, to: ReservationState, reason: EndReason) -> None:
        if reason not in ENDINGS.get((self.state, to), set()):
            raise Refused(f"{self._now_is()}, so it cannot end as {to}: {reason}.")
        self.state = to
        self.end_reason = reason
```

Things worth noticing:

1. **`now` is an argument.** A model never asks what time it is. It is told, so the same call always gives the same answer.
2. **`>=` decides the exact minute.** At 2:30 PM the pickup deadline has passed; at 2:29 it has not. The documents say "the moment it passes", and reading that as "from that minute on" is a choice made here. It applies to every deadline and to the due time.
3. **"Slot taken" exists but no command causes it.** It needs a second request for the same time, which Challenge 1 brings. It is built and tested now.

`confirm(now)` has the same shape: it needs a Pending reservation and a time before the approval deadline.

#### The model: `Loan`

A loan holds its ID, `reservation_id`, `picked_up_at`, `due_at` (the reservation's end), `return_claimed_at`, `closed_at` and its state.

```python
    def is_overdue(self, now: datetime) -> bool:
        return self.state is LoanState.ACTIVE and now >= self.due_at
```

The methods are `claim_return(now)`, `acknowledge(now)`, `dispute()`, `settle(came_back, now)` and `confirm_loss(now)`, each using the same `_move` as `Item`.

1. **Overdue is calculated, never stored.** A stored flag would have to be switched on at 5:00 PM and off at every return, and one day it would be wrong. A fact you can work out from other facts should be worked out.
2. **The loan names its reservation by ID** instead of holding the object, as diagram 12 suggests. This is a choice made here. An ID can be printed, saved or sent to another program, and a Python reference cannot.

#### The model: `ActivityEntry`

BR-17 says every change to a reservation, loan or item appears in the history, and it holds from the first version. Diagram 12 leaves this out, so it is an addition. An entry holds `at`, `who` (owner, borrower, operator or product), `what`, and `record`, which is an ID such as `R-1`. "Product" is who acts when a deadline passes. The dataclass is `frozen=True`, so an entry cannot be edited once made, and the desk only ever appends to the list.

#### The model: `TimeRules`

A frozen dataclass with three durations: `approval_window` (24 hours), `pickup_window` (30 minutes) and `return_answer` (48 hours). The PRD wants the limits to be changeable, so the numbers live here and nowhere else. The approval deadline is 24 hours after the request or the start, whichever comes first.

#### The library: `Clock`

```python
class Clock(Protocol):
    def now(self) -> datetime: ...

class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)
```

`TestClock` has the same `now()`, plus `advance(duration)`, and it stands still until it is told to move. A `Protocol` describes what an object must be able to do; any class with a matching `now()` fits, without inheriting from anything. This is **dependency injection**: the desk is handed its clock instead of reaching for the real one, so a test can pass 48 hours in no time at all.

**Store times in UTC and convert only when reading or printing.** Python adds hours to a local time by moving the hands of the clock, which is wrong on the night the clocks change. "24 hours after the request" must be 24 real hours, and in UTC it always is.

#### The library: `LendingDesk`

The desk owns the records of one item and decides every change to it. Every method has the same shape: catch up, check, change, note.

```python
    def hand_over(self, code: str) -> Loan:
        now = self.apply_deadlines()
        reservation = self._last_reservation()
        self._check_ready()
        reservation.fulfill(code, now)      # the last step that can refuse
        loan = Loan(...)
        self.loans.append(loan)
        self._note(now, "owner", "handed over", reservation.id)
        self._note(now, "owner", "started", loan.id)
        return loan
```

This is how a step that spans records happens **together or not at all**. Everything that can refuse comes first. After `fulfill` succeeds, nothing that follows can fail for a reason in the rules, so there is never a half-finished handover to undo. The other methods follow the same order: `request_later`, `borrow_now`, `approve`, `decline`, `withdraw`, `cancel`, `claim_return`, `acknowledge_return`, `dispute_return`, `settle`, `inspect`, `send_to_maintenance`, `mark_repaired`, `report_missing`, `mark_found`, `confirm_loss` and `retire`.

Deadlines get one method, which every other method calls first:

```python
    def apply_deadlines(self) -> datetime:
        """Apply every deadline that has passed, oldest first. Return the time used."""
        now = self.clock.now()
        while passed := [d for d in self._deadlines() if d[0] <= now]:
            at, take_effect = min(passed, key=lambda d: d[0])
            take_effect(at)
        return now
```

`_deadlines()` yields a time and an action for each thing that is waiting: a Pending reservation, a Confirmed one, and a claimed return. Things worth noticing:

1. **The clock is read once per command.** `apply_deadlines` returns the time it used, and the command uses that same time. Two readings could fall on either side of a deadline and disagree.
2. **The entry gets the deadline's own time**, not the time it was noticed. If you look on Monday, `history` still says the pickup was missed on Saturday at 2:30 PM.
3. **The list is worked out again after each deadline**, because applying one can remove or add another.
4. **The pickup code comes from outside.** `new_code` is a function given to the desk, for the same reason as the clock: chance, like time, must be controllable in a test. The code is made only after the approval has succeeded.
5. **Two situations the tables leave open** are settled here. If the item is Missing and the owner acknowledges the return, the item counts as found. If the return is Disputed, `found` and `confirm-loss` are refused, because only `settle` can end a dispute.

#### The library: `DeskConsole`

The console turns a line into a call on the desk and prints the result. Python's `match` reads like the command table: `case ["handover", code]:` calls `desk.hand_over(code)`.

It catches `Refused` in one place and prints it. It also announces entries made by the product, marked with `*`, so that a deadline never changes something silently. The console holds no rules. If you find yourself writing `if loan.state ...` here to decide what is allowed, it belongs in the desk.

#### Another library: `main.py`

```python
    if "--demo" in sys.argv[1:]:
        clock = TestClock(datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT))
        codes = itertools.count(4821)           # 4821, 4822, ... so a demo repeats exactly
        new_code = lambda: str(next(codes))
    else:
        clock = SystemClock()
        new_code = random_code
```

After this it builds the item, the desk and the console, prints the status, and calls `console.handle(input("> "))` until that returns `False`. `random_code` makes four digits with the `secrets` module, because a pickup code should be hard to guess. This is the only file that chooses which clock and which codes the program gets.

## Run It

You need Python 3.13, and pytest for the tests.

```bash
cd solution
python main.py          # the real clock
python main.py --demo   # starts on Friday, January 8, 2027, 10:00 AM, and adds wait
python -m pytest
```

This is the example loan from architecture diagram 11, run with `--demo`. The lines after `>` are what you type.

```
Fri, Jan 8, 2027, 10:00 AM
EQ-1001 Cordless power drill is In service and ready.
Type help for the commands.
> request 2027-01-09 14:00 17:00
R-1 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
> wait 8h
It is Fri, Jan 8, 2027, 6:00 PM.
> approve
R-1 is Confirmed. Pickup code 4821 works from Sat, Jan 9, 2027, 2:00 PM until Sat, Jan 9, 2027, 2:30 PM.
> handover 4821
Refused: R-1 has not started, so it cannot be handed over yet.
> wait 20h10m
It is Sat, Jan 9, 2027, 2:10 PM.
> handover 4821
R-1 is Fulfilled.
L-1 is Active, due Sat, Jan 9, 2027, 5:00 PM.
> wait 2h50m
It is Sat, Jan 9, 2027, 5:00 PM.
> status
Sat, Jan 9, 2027, 5:00 PM
EQ-1001 Cordless power drill is In service and on loan.
R-1 is Fulfilled.
L-1 is Active and overdue since Sat, Jan 9, 2027, 5:00 PM.
> claim
L-1 is Return claimed. The owner has until Mon, Jan 11, 2027, 5:00 PM to answer.
> wait 5m
It is Sat, Jan 9, 2027, 5:05 PM.
> acknowledge
L-1 is Returned.
EQ-1001 Cordless power drill is Awaiting inspection.
* Sat, Jan 9, 2027, 5:05 PM: EQ-1001 awaiting inspection
> wait 15m
It is Sat, Jan 9, 2027, 5:20 PM.
> pass
EQ-1001 Cordless power drill is In service and ready.
> history
Fri, Jan 8, 2027, 10:00 AM borrower  R-1      requested
Fri, Jan 8, 2027, 6:00 PM  owner     R-1      approved
Sat, Jan 9, 2027, 2:10 PM  owner     R-1      handed over
Sat, Jan 9, 2027, 2:10 PM  owner     L-1      started
Sat, Jan 9, 2027, 5:00 PM  borrower  L-1      said it is back
Sat, Jan 9, 2027, 5:05 PM  owner     L-1      acknowledged the return
Sat, Jan 9, 2027, 5:05 PM  product   EQ-1001  awaiting inspection
Sat, Jan 9, 2027, 5:20 PM  owner     EQ-1001  passed inspection
```

At 5:00 PM exactly the loan shows as overdue, and the claim ends that. In a second run, people are slow and the clock acts for them:

```
> request 2027-01-09 14:00 17:00
R-1 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
> wait 24h
It is Sat, Jan 9, 2027, 10:00 AM.
* Sat, Jan 9, 2027, 10:00 AM: R-1 expired: approval timed out
> approve
Refused: R-1 is Expired (approval timed out), so it cannot be approved.
> borrow 12:00
R-2 is Confirmed. Pickup code 4821 works from Sat, Jan 9, 2027, 10:00 AM until Sat, Jan 9, 2027, 10:30 AM.
> handover 4821
R-2 is Fulfilled.
L-1 is Active, due Sat, Jan 9, 2027, 12:00 PM.
> claim
L-1 is Return claimed. The owner has until Mon, Jan 11, 2027, 10:00 AM to answer.
> wait 48h
It is Mon, Jan 11, 2027, 10:00 AM.
* Mon, Jan 11, 2027, 10:00 AM: L-1 disputed: no answer in time
* Mon, Jan 11, 2027, 10:00 AM: EQ-1001 marked missing
> settle lost
L-1 is Lost.
EQ-1001 Cordless power drill is Retired.
```

R-1 was never answered. The return of R-2's loan went 48 hours without an answer, so it became a dispute for the operator.

## Done When

The PRD's check is: **every allowed step passes a test and every other step is refused.** Take that literally. Do not write tests for the steps you happen to think of. Write down the allowed steps as a table, then let the test try every state with every action:

```python
def check(record, act, expected, record_property):
    before = copy(record)
    if expected:
        act(record)
        record_property("allowed", 1)
        assert record.state is expected
    else:
        with pytest.raises(Refused):
            act(record)
            record_property("allowed", 1)       # reached only if the step was not refused
        record_property("refused", 1)
        assert record == before         # a refused step changes nothing

@pytest.mark.parametrize("state, action", list(product(L, LOAN_ACTIONS)))
def test_loan(state, action, record_property):
    check(loan(state), LOAN_ACTIONS[action], LOAN_ALLOWED.get((state, action)), record_property)
```

`LOAN_ALLOWED` is the loan table from the Product section as a dictionary, for example `(L.ACTIVE, "claim_return"): L.RETURN_CLAIMED`. A pair that is missing from it must be refused. `record_property` belongs to pytest: it writes down what happened, so that a saved result can show the counts of the next table.

| Test | Size | Checks |
|---|---|---|
| Reservation: 6 states × 29 actions | 174 pairs | 12 allowed, 162 refused. The actions are confirm, fulfill, and decline, cancel and expire with each of the 9 reasons |
| Loan: 5 states × 6 actions | 30 pairs | 7 allowed, 23 refused |
| Item: 5 states × 8 actions | 40 pairs | 12 allowed, 28 refused |
| Desk: 16 situations × 21 commands | 336 pairs | 61 allowed, each leading to the right situation with one or more entries for exactly the records that changed; 275 refused, with nothing changed |
| Item and loan together: 5 × 4 | 20 pairs | Follow every allowed command from a new desk. The pairs reached are exactly the ten marked Yes in the table |
| Deadlines | exact minutes | One minute before and at the deadline, for approval, pickup and the 48 hours; a request less than 24 hours ahead; a change of clocks |
| Random steps | 200 runs of 200 steps | At most one open loan (BR-05), one loan per reservation (BR-07), only possible pairs, history in time order |

A **situation** is the item state, the open loan's state and the live reservation's state together. There are only 16 that can happen, so the desk can be tested completely as well.

Several PRD exception rows are marked 2, because they are accepted with real people involved. The part that concerns a single loan should already pass: an owner who never answers a request, a borrower who never collects, borrow now while the item is overdue or awaiting inspection, an owner who cancels, "item not ready" instead of a missed pickup, a fault found while the item is not on loan, a request pending when the item becomes unavailable, a lost item, and an owner who never answers "it is back" for 48 hours.

From Challenge 1 on, "every earlier test still passes" is part of every check.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md).

## What's Missing

- **More than one item, and a calendar.** The program knows one drill and one live reservation. Item listings, availability windows, owner blocks, the inspection buffer and overlapping periods are Challenge 1.
- **People.** Anyone at the keyboard can approve their own request, and `missing` is always recorded as the owner's report, though a borrower may also make one during a loan. Members, permissions, competing requests, turning borrow now on or off, and pausing a listing are Challenge 2.
- **Condition checks and issues.** Notes and accessories at an inspection, damage reports, both sides' accounts of a dispute, and at-risk warnings are Challenge 2.
- **Wrong pickup codes.** A wrong code is refused, and you can try for ever. Counting tries and replacing the code after five is Challenge 2.
- **Two people at once.** Commands arrive one at a time, so nothing can race. Several terminals, and telling the people at them apart, are Challenge 3.
- **Notifications, reminders, search and safe repeats.** The program speaks only when spoken to. A second `handover` is refused and changes nothing, but BR-11 also says a repeated action returns the first result, which needs a key on each request. All of this is Challenge 4.
- **Memory after closing.** Quit, and the loan never happened. Saving is Challenge 5.
- **A limit on open borrowings.** Three per member, from Challenge 18.

## Notes

- **States beat flags.** With separate `is_returned`, `is_lost` and `is_disputed` flags, eight combinations can be written down and most are nonsense. One state from a list of five leaves nothing to contradict.
- **The rules sit in two layers.** A model guards what it can see in itself. The desk guards what takes several records to see. When you add a rule, ask which records it needs.
- **Each item is decided on its own.** The desk never needs to know about another item. It looks like a detail while there is only one, but it is the most valuable property of this design. It lets the product lock one item (Challenge 3), save one item in one transaction (5, 10) and place items on different machines (13). Keep it true.
- **Time is an input.** Treating the time as data that is handed in, not something to look up anywhere, is what makes "48 hours without an answer" an ordinary test.
- **Complete tests are possible when states are few.** Later challenges have too many combinations to list, so they add random tests on top of these tables.

### Toward the final architecture

The names on the right are parts of the finished system in architecture diagram 01.

| Today | Becomes | In challenge |
|---|---|---|
| `LendingDesk`, one desk for one item | Booking commands: one desk per item, then several identical app copies running the same rules | 1, then 9 |
| Records in memory, owned by the desk | Item shards: saved in SQLite, moved to a central Postgres, then split by item | 5, 10, 13 |
| `DeskConsole` and the terminal | Web app | 4 |
| `status` and `history` | Read queries, later served from read replicas and read views | 4, 12, 17 |
| The activity list | An activity history built from the event log | 15 |
| `*` lines on the screen | Notifications in the app, then email through the job queue | 4, 14 |
| `apply_deadlines()` before each command | Expiry that runs by itself, then the reservation workflow | 5, 18 |
| One person playing every part | Members and an operator with separate permissions, then accounts in member data | 2, 4 |
