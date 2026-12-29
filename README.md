# Challenge 1 — Many Items, One Borrower

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,318 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-00-one-item-one-borrower`. Next: `challenge-02-many-items-many-people`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 0 can follow one loan of one drill. Two things are missing before it can lend anything real.

First, it cannot tell items apart. It says "the drill", and a neighborhood has many drills, and tents too. An owner with three identical drills must know which one is out.

Second, it has no calendar. It allows one live reservation at a time, so a booking for next Saturday stops anyone from borrowing today. It also lets a borrower take the drill at 3 AM, because the owner has no way to say when it may leave the house.

So the question for this challenge is: **which item, and does this period fit into its calendar?**

## Product

The same terminal program, now with many items. You list items, give each one a calendar, and make as many future reservations as fit. It is still one person at the keyboard playing every part, and everything is still forgotten when the program closes.

There are two new ideas.

**Identity.** Each physical unit is listed on its own and gets a **display code**, such as `EQ-1001`. Three identical drills are three items with three codes. Every command about an item now starts with its code, and a command about a reservation adds the reservation's ID.

**The calendar.** Three different kinds of time decide whether a period can be borrowed:

| Kind of time | Meaning | What it does |
|---|---|---|
| **Window** | the owner allows the item to be out | a borrowing period must fit inside one |
| **Owner block** | the owner keeps the item for themselves | a borrowing period must stay outside every one |
| **Blocked period** | a Confirmed or Fulfilled reservation, from its start to its end plus the **inspection buffer** of 30 minutes | no two may overlap |

The owner makes the first two. The third is never typed: it follows from the reservations.

The program starts with two items, `EQ-1001 Cordless power drill` and `EQ-1002 Four-person tent`, both with an empty calendar. These commands are new:

| Who | Command | What it does |
|---|---|---|
| Owner | `list name=... category=... ...` | list one item; the program picks the code |
| | `window <item> <start> <end>` | allow the item to be out in this period |
| | `window <item> <start> <end> weekly 11` | make 11 windows, one per week, at the same local time |
| | `block <item> <start> <end>` | keep the item for yourself |
| | `remove <item> <W-1 or B-1>` | take back one window or owner block |
| Anyone | `items` | show every item and its state |

And these changed, because they now say which record they mean:

| Challenge 0 | Challenge 1 |
|---|---|
| `request`, `borrow` | `request <item> <start> <end>`, `borrow <item> <end>` |
| `approve`, `decline`, `withdraw` | `approve <item> <R-1>`, and so on |
| `cancel owner`, `handover <code>` | `cancel <item> <R-1> owner`, `handover <item> <R-1> <code>` |
| `settle back`, `settle lost` | `settle <item> back`, `settle <item> lost` |
| `claim`, `acknowledge`, `dispute`, `pass`, `fail`, `maintenance`, `repaired`, `missing`, `found`, `confirm-loss`, `retire`, `status`, `history` | the same word, then `<item>` |

`help`, `quit` and the demo's `wait` are unchanged. The return commands need no loan ID, because an item has at most one open loan (BR-05).

A listing has all the fields of FR-04: `name`, `category` (from a fixed list), `description`, `accessories` (separated by commas), `condition`, `area`, `address` and `zone`. The pickup address is private, so it is printed only with a Confirmed reservation. Until then the program shows the area.

### The strict rules

The tables of allowed changes from Challenge 0 all still hold. "One reservation at a time" is gone. What replaces it:

- **A period is available** when it lasts at least one hour, fits inside one window, touches no owner block, and its own blocked period (with buffer) overlaps no other. This is checked on `request`, on `borrow`, and again on `approve`, since the calendar may have changed in between.
- **Touching is not overlapping.** A reservation may start at the exact minute the previous buffer ends.
- **One window, not two.** Windows of 9 to 12 and 12 to 6 do not add up to one of 9 to 6.
- **The buffer may run past the window's end**, says the PRD. It may also run into an owner block. The documents have no sentence for that second case, but BR-06 only keeps the *borrowing period* outside owner blocks, so that is how we read it here. It makes sense: during the buffer the item is already home with its owner.
- **A Pending request holds nothing.** Any number may ask for the same time. When one is confirmed, every Pending request that overlaps it is declined at once as "slot taken".
- **A change to the calendar never overrides a promise** (BR-15). A window cannot be removed, or a block added, against a Confirmed reservation. The owner must cancel it first. A block may still cover a Pending request, which was promised nothing; approving that request then declines it as "slot taken".
- **An early return frees the rest of the slot**, but only once the inspection passes.

New refusals, in the same style as before:

| Situation | Message |
|---|---|
| Not inside one window | `EQ-1001 has no window that holds the whole period.` |
| Touches an owner block | `The owner keeps EQ-1001 for part of that time (B-1).` |
| Overlaps a blocked period | `The slot is taken: R-1 blocks part of that time.` |
| A block against a reservation | `R-1 is Confirmed for that time, so the owner cannot block it.` |
| Removing a window it needs | `R-1 is Confirmed and needs W-1, so it cannot be removed.` |
| A code or ID that does not exist | `There is no item EQ-9999.` / `EQ-1001 has no reservation R-9.` |
| An incomplete listing | `A listing also needs: category, zone.` |

### What this delivers

FR-04 (list an item), FR-05 (each unit has its own code) and FR-06 (windows, weekly repeat, blocks). The business rules that start to hold are BR-01 (own identity), BR-04 (blocked periods never overlap), BR-06 (one window, outside owner blocks), BR-15 (no override) and BR-16 (times in the item's time zone, now that each item has its own). No row of the PRD's exception table is marked 1.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![The Challenge 0 picture, grown. The user types "handover EQ-1001 R-1 4821", where the item code and reservation ID are new. The process loop has one new step: find the desk by code. In memory, a new Catalog surrounds three LendingDesks. The desk for EQ-1001 still holds its Item, Reservation, Loan and Activity, and now an Availability list with a window and an owner block; the reservation has a new "blocked until 5:30". The desks for EQ-1002, a tent, and EQ-1003, a second drill, each have their own calendar, reservations and loans. One Clock serves every desk.](./diagram.png)

#### Data

The lines of text now carry names: `approve EQ-1001 R-1` says which item and which reservation. Without them the process could not know what you mean.

IDs such as `R-1` and `W-1` are counted **per item**, so EQ-1001 and EQ-1003 can both have an `R-1`. The full name of a reservation is the item code and the ID together. This is a choice made here. One count for the whole program would look tidier, but it would be one thing all items share, and we want them to share nothing.

In memory there is a new list per item, its availability periods, and each reservation gains one time: **blocked until**. For every period we now keep two ends apart. The borrower brings the drill back by `end`. The calendar is free from `blocked_until`. The picture shows why both matter:

![A day from 9 AM to 6:30 PM, with one window for the whole day and one Confirmed reservation, R-1, from 2 to 5 PM, which blocks 2:00 to 5:30. Seven requests are tested against it, each drawn as a solid borrowing period and a dashed 30-minute buffer. 9 to 12, 9 to 1 and 9 to 1:30 fit; the buffer of the last one ends at 2:00 exactly. 9 to 1:31 is refused by one minute, and 9 to 3 and 3 to 4 are refused too. 5:30 to 6:30 fits, with its buffer running past the window. Below, another day has an owner block from 12 to 2 PM: 9 to 12 fits because only its buffer is in the block, and 11 to 1 is refused.](./concept.png)

#### Process

The loop of Challenge 0 gains a step, marked in bold:

1. Read a line from stdin.
2. Apply every deadline that has passed, on every item. Print what that changed, in time order.
3. Turn the line into a command, an item code and the other values.
4. **Find the desk with that code, or refuse.** Everything after this concerns one item.
5. Check everything the command needs. If a check fails, refuse, and leave every record as it was.
6. Change the records together, and add the activity entries.
7. Print the result and loop back.

Step 2 visits every item, but only so that you see each deadline on the screen. An item's own desk applies its deadlines before it decides anything, so no answer depends on that visit. The order in which the items are visited does not matter either, because no item can affect another.

One step got bigger. Confirming a reservation can now change several: the winner becomes Confirmed and the overlapping Pending ones become Declined, in the same step.

#### Infrastructure

Unchanged: one machine, one process, one terminal, and the drawing in Challenge 0 still fits. This challenge grows **data** (codes, a calendar per item) and **process** (find the desk, check the calendar).

### Compile-Time — How to Implement It

The run-time asks four new things of the code:

1. Hold many items, and find one by its code.
2. Hold windows and owner blocks, and make weekly ones.
3. Decide whether a period is available.
4. Keep the calendar right when a reservation is confirmed, when the owner changes it, and when an item comes back early.

`Loan`, `ActivityEntry` and `TestClock` need almost nothing. `TimeRules` gains `inspection_buffer`, 30 minutes. There is one new model, `AvailabilityPeriod`, one new library, `Catalog` in `catalog.py`, and new methods on the desk. (Do not name a file `calendar.py`. Python has a module with that name, and yours would hide it.)

#### The model: `AvailabilityPeriod`

```python
@dataclass(frozen=True)
class AvailabilityPeriod:
    id: str
    kind: PeriodKind
    start: datetime
    end: datetime

    def holds(self, start: datetime, end: datetime) -> bool:
        return self.start <= start and end <= self.end
```

`PeriodKind` is `WINDOW` or `OWNER_BLOCK`. The domain model uses one record for both, and so do we. The class is frozen: to change a window, add a new one and remove the old one. Windows may overlap each other, so an owner can do that even while a reservation needs the old window.

Next to it goes the smallest and most important function of this challenge:

```python
def overlaps(start: datetime, end: datetime, other_start: datetime, other_end: datetime) -> bool:
    """True if the two periods share any time. Touching at one end is not sharing."""
    return start < other_end and other_start < end
```

Things worth noticing:

1. **One line covers every case.** Two periods can overlap from the left, from the right, or with one inside the other. Instead of listing those, ask when they do *not* overlap: one ends before the other starts. The line above is the opposite of that.
2. **`<` decides the exact minute.** A period includes its start and not its end. With `<`, a buffer that ends at 2:00 and a reservation that starts at 2:00 do not overlap, which is what the PRD wants. With `<=`, the 1:30 PM request would be refused.

#### The model: `Item`

The states and methods are unchanged. The class gains the remaining fields of FR-04: `category`, `description`, `accessories`, `condition_notes`, `general_area` and `pickup_address`. `Category` is a `StrEnum` of the seven kinds of equipment the PRD names. The owner, `paused` and the borrow now switch wait for Challenge 2.

#### The model: `Reservation`

One new field and two new members:

```python
    blocked_until: datetime                     # end plus the inspection buffer, or earlier
    ...
    @property
    def blocks_calendar(self) -> bool:
        return self.state in (ReservationState.CONFIRMED, ReservationState.FULFILLED)

    def free_rest(self, now: datetime) -> None:
        if self.state is not ReservationState.FULFILLED:
            raise Refused(f"{self._now_is()}, so its slot cannot be freed early.")
        self.blocked_until = min(self.blocked_until, now)
```

1. **`blocks_calendar` is worked out from the state**, like overdue in Challenge 0. Cancelling or expiring a reservation frees its slot with no extra code, because the state is no longer one of these two.
2. **Why is `blocked_until` stored, then?** Because it cannot always be worked out. After an early return it no longer equals the end plus 30 minutes.
3. **`end` never moves.** It is what the two people agreed on, and the history should keep it.

`Loan` gains one question, `came_back_early()`: it is Returned, and it closed before its due time. That is our reading of "early return". It matches architecture diagram 11, where a drill that is back at 5:00 PM and passes inspection at 5:20 still blocks its slot until 5:30.

#### The library: `Clock`

The clock itself is unchanged. The same file gains `to_utc(local)`, which turns a typed local time into UTC and refuses one that never happens: on March 14, 2027, the clocks in Detroit jump from 2:00 to 3:00 AM, so there is no 2:30. In November one hour happens twice, and we take the first. Both are choices made here.

#### The library: `LendingDesk`

The desk still decides about one item and knows no other. It gets a list called `availability` and this check:

```python
    def _why_not_available(self, start: datetime, end: datetime) -> str | None:
        if not in_one_window(self.availability, start, end):
            return f"{self.item.display_code} has no window that holds the whole period."
        for p in self.availability:
            if p.kind is PeriodKind.OWNER_BLOCK and overlaps(start, end, p.start, p.end):
                return f"The owner keeps {self.item.display_code} for part of that time ({p.id})."
        blocked_until = end + self.rules.inspection_buffer
        for r in self.reservations:
            if r.blocks_calendar and overlaps(start, blocked_until, r.start, r.blocked_until):
                return f"The slot is taken: {r.id} blocks part of that time."
        return None
```

`in_one_window` is true if a single window holds the whole period. Read which end each check uses. The window and the owner block are compared with `end`, the borrowing period alone. The reservations are compared with `blocked_until`, buffer included on both sides. Mixing these up is the easiest mistake to make here.

It returns a reason instead of raising, because its callers do different things with it. `request_later` and `borrow_now` refuse with that reason. `approve` does not refuse:

```python
    def approve(self, reservation_id: str) -> Reservation:
        now = self.apply_deadlines()
        reservation = self.find_reservation(reservation_id)
        waiting = reservation.state is ReservationState.PENDING
        if waiting and self._why_not_available(reservation.start, reservation.end):
            reservation.decline(EndReason.SLOT_TAKEN)
            self._note(now, "owner", "tried to approve, declined: slot taken", reservation.id)
            return reservation
        reservation.confirm(now)            # the only step that can refuse
        reservation.pickup_code = self.new_code()
        self._note(now, "owner", "approved", reservation.id)
        self._decline_overlapping(reservation, now)
        return reservation
```

The domain model lists "approve, when the time is no longer available" as an allowed step that ends in *Declined: slot taken*. It is an answer to the request, not an error. `_decline_overlapping` goes through the Pending requests and declines each one whose blocked period overlaps the winner's. `borrow_now` calls it too.

**Weekly windows.** Challenge 0 stores every time in UTC. Suppose the owner opens Saturdays from 9 AM to 6 PM. On March 13, 9 AM in Detroit is 14:00 UTC. The clocks change that night, and on March 20 9 AM is 13:00 UTC. If you add seven days to the UTC time you get 14:00 again, which is 10 AM, and the owner's window has moved by an hour. So the repeat is made in local time, and each result is then converted:

```python
        local_start = start.astimezone(self.item.time_zone)
        local_end = end.astimezone(self.item.time_zone)
        times = []
        for n in range(weeks):
            later = timedelta(weeks=n)
            times.append((to_utc(local_start + later), to_utc(local_end + later)))
```

1. **This is the opposite of Challenge 0, on purpose.** Python adds to a local time by moving the hands of the clock. That was wrong for "24 hours after the request", which is a length of time. It is right for "every Saturday at 9", which is a place on the clock.
2. **One period per week**, as the domain model says. Ten windows are ten records, and one can be removed without the others. The owner gives the number of weeks, at most 52. The documents set no limit, so that is a choice made here.
3. **All or nothing.** The times are worked out, and may be refused, before any window is added.

**Changes to the calendar.** `add_block` and `remove_period` ask one question first: is there a reservation that still needs this time? `remove_period` builds the calendar as it would be without the period, and checks that every such reservation still fits inside one window. Checking the result, not the change, is simpler and safer: if another window still holds the reservation, the removal is fine. The reservations asked about are the Confirmed and Fulfilled ones whose borrowing period is not over. BR-15 names only confirmed ones. An item that is out on loan deserves the same care, so we include it.

**Early return.** `inspect(passed=True)` ends with one new call, which frees the slot of the last loan if that loan came back early, and notes it. The drill is back at 3:00 PM and the inspection passes at 3:20: the calendar is free from 3:20, not from 5:30. Without the inspection nothing is freed, because nobody knows yet if the drill still works.

Listing an item and changing its calendar add activity entries too, because the domain model counts both as events.

#### The library: `Catalog`

```python
class Catalog:
    def __init__(self, clock: Clock, new_code: Callable[[], str], rules: TimeRules = TimeRules()):
        self.desks: dict[str, LendingDesk] = {}
        ...
    def list_item(self, **details) -> LendingDesk:
        code = f"EQ-{1001 + len(self.desks)}"
        desk = LendingDesk(Item(display_code=code, **details), self.clock, self.new_code, self.rules)
        self.desks[code] = desk
        return desk
```

`desk(display_code)` returns the desk with that code, or refuses. Things worth noticing:

1. **The desk hardly noticed.** It was written for one item, and it still is. We did not teach the desk about many items; we made many desks. If your desk needs to know its neighbors, something went wrong.
2. **Counting is safe for codes** because equipment is retired, never deleted (BR-13). For windows it is not: they can be removed, so the desk counts how many were ever made and never uses an ID twice.
3. **The Catalog is not in architecture diagram 12**, which stops at one item. It is an addition.

#### The library: `DeskConsole`

It is now given the catalog. It takes the item code out of the line, finds the desk, and runs the rest of the command on it. Two new jobs: read the `name="..."` parts of a listing with Python's `shlex`, which understands quotes, and convert times with the zone of the item in question instead of one zone for the whole program. `status <item>` prints the calendar from now on, in time order.

`main.py` builds the catalog, lists the two first items, and is otherwise unchanged.

## Run It

The commands are the same as before, in the folder `solution`: `python main.py`, `python main.py --demo` and `python -m pytest`.

This session uses `--demo`, which starts on Friday, January 8, 2027, at 10:00 AM. It opens the drill for Saturday, books 2 to 5 PM, and tries the PRD's two exact-minute requests. They can be typed one after the other, because Pending requests do not hold the slot.

```
EQ-1001 Cordless power drill is In service and ready.
EQ-1002 Four-person tent is In service and ready.
Type help for the commands.
> window EQ-1001 2027-01-09 09:00 18:30
W-1 is open Sat, Jan 9, 2027, 9:00 AM to 6:30 PM.
> request EQ-1001 2027-01-09 14:00 17:00
R-1 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
> request EQ-1001 2027-01-09 13:00 15:00
R-2 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
> approve EQ-1001 R-1
R-1 is Confirmed. Pickup code 4821 works from Sat, Jan 9, 2027, 2:00 PM until Sat, Jan 9, 2027, 2:30 PM.
Pick it up at 12 Example Street, Ann Arbor.
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 declined: slot taken
> request EQ-1001 2027-01-09 09:00 13:30
R-3 is Pending. The owner has until Sat, Jan 9, 2027, 9:00 AM to approve it.
> request EQ-1001 2027-01-09 09:00 13:31
Refused: The slot is taken: R-1 blocks part of that time.
> request EQ-1001 2027-01-09 17:30 18:30
R-4 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
> block EQ-1001 2027-01-09 12:00 15:00
Refused: R-1 is Confirmed for that time, so the owner cannot block it.
> status EQ-1001
Fri, Jan 8, 2027, 10:00 AM
EQ-1001 Cordless power drill is In service and ready.
Power tools. Cordless drill with carrying case. With: two batteries, charger.
Condition: Good. Area: Ann Arbor, MI. Times are America/Detroit.
  W-1   open         Sat, Jan 9, 2027, 9:00 AM to 6:30 PM
  R-3   Pending      Sat, Jan 9, 2027, 9:00 AM to 1:30 PM
  R-1   Confirmed    Sat, Jan 9, 2027, 2:00 PM to 5:00 PM, blocks until 5:30 PM
  R-4   Pending      Sat, Jan 9, 2027, 5:30 PM to 6:30 PM
```

R-2 lost its slot the moment R-1 was confirmed. R-4 fits although its buffer runs to 7:00 PM, past the window. In the same session, a second drill is listed, and the first one comes back early:

```
> list name="Cordless power drill" category="Power tools" description="The same drill, second unit" accessories="two batteries, charger" condition=Good area="Ann Arbor, MI" address="12 Example Street, Ann Arbor" zone=America/Detroit
EQ-1003 Cordless power drill is listed. Nobody can borrow it until you add a window.
> window EQ-1003 2027-01-09 09:00 18:30 weekly 11
W-1 to W-11 are open, first Sat, Jan 9, 2027, 9:00 AM to 6:30 PM, last Sat, Mar 20, 2027, 9:00 AM to 6:30 PM.
> request EQ-1003 2027-01-09 14:00 17:00
R-1 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
> approve EQ-1003 R-1
R-1 is Confirmed. Pickup code 4822 works from Sat, Jan 9, 2027, 2:00 PM until Sat, Jan 9, 2027, 2:30 PM.
Pick it up at 12 Example Street, Ann Arbor.
> wait 28h10m
It is Sat, Jan 9, 2027, 2:10 PM.
* Sat, Jan 9, 2027, 9:00 AM: EQ-1001 R-3 expired: approval timed out
* Sat, Jan 9, 2027, 10:00 AM: EQ-1001 R-4 expired: approval timed out
> handover EQ-1001 R-1 4821
R-1 is Fulfilled.
L-1 is Active, due Sat, Jan 9, 2027, 5:00 PM.
> wait 50m
It is Sat, Jan 9, 2027, 3:00 PM.
* Sat, Jan 9, 2027, 2:30 PM: EQ-1003 R-1 expired: pickup missed
> acknowledge EQ-1001
L-1 is Returned.
EQ-1001 Cordless power drill is Awaiting inspection.
* Sat, Jan 9, 2027, 3:00 PM: EQ-1001 awaiting inspection
> pass EQ-1001
EQ-1001 Cordless power drill is In service and ready.
* Sat, Jan 9, 2027, 3:00 PM: EQ-1001 R-1 freed the rest of its slot
> borrow EQ-1001 17:00
R-5 is Confirmed. Pickup code 4823 works from Sat, Jan 9, 2027, 3:00 PM until Sat, Jan 9, 2027, 3:30 PM.
Pick it up at 12 Example Street, Ann Arbor.
```

The two drills are both called "Cordless power drill" and both had an `R-1` from 2 to 5 PM, and neither was in the other's way. At the end the first drill is home at 3:00 PM, and `pass` opens the calendar for the next borrower. Before that, `borrow` would be refused.

## Done When

The PRD's check has two parts: **the worked example passes, and thousands of random bookings never overlap.**

The worked example is a table of seven requests, so write the test as one: a start, an end, and whether it fits. Each row gets a new desk with one Confirmed reservation from 2 to 5 PM. A row that fits must be accepted and then approved. A row that does not must be refused, with nothing changed. The two rows that matter most are 1:30 PM and 1:31 PM.

The random test needs something to compare with. If the test calls `overlaps()` to check the desk, and `overlaps()` is wrong, both are wrong together and the test passes. So write a second calendar that works in a completely different way: slowly, by coloring in minutes on paper.

```python
def minutes(start, end):
    """Every minute of a period, as a set of whole numbers. The end minute is not included."""
    return set(range(int(start.timestamp()) // 60, int(end.timestamp()) // 60))

class PaperCalendar:
    ...
    def is_free(self, start, end):
        borrowing, with_buffer = minutes(start, end), minutes(start, end + 30 * MINUTE)
        return (len(borrowing) >= 60 and any(borrowing <= window for window in self.windows.values())
                and not any(borrowing & block for block in self.blocks.values())
                and not any(with_buffer & taken for taken in self.taken.values()))
```

It has no comparison of times, so it cannot contain the same mistake. Before each random request, ask the paper; then the desk must give the same answer. Choose the random times on quarter hours, sometimes one minute beside them, so that periods often touch exactly. After every step, count: no minute may be blocked twice.

| Test | Size | Checks |
|---|---|---|
| Worked example | 7 requests | the PRD's answers, including 1:30 and 1:31 PM |
| Random bookings | 100 runs of 100 requests | 10,000 requests, mixed with approvals, cancellations and owner blocks. Desk and paper always agree (BR-04, BR-06) |
| Random loans | 200 runs of up to 200 steps | whole loans with the clock running, late and early returns, windows added and removed. Blocked periods never overlap, and every promise keeps its window (BR-15) |
| Windows and blocks | exact minutes | one minute inside and outside; two windows that touch; the buffer in an owner block |
| Clock change | 11 weekly windows | all 9 AM to 6 PM local, across March 14, 2027 (BR-16) |
| Items apart | 100 runs of 300 commands | mix commands for three items, then give each item only its own again. Its records must come out identical |

The last test is the one to protect. It is how you will notice if one item ever starts to affect another.

**Every earlier test still passes**, with changes only where the design changed. Each test desk is given a window for the whole year. In the table of 16 situations by 21 commands, three pairs that were refused are now allowed, because "one reservation at a time" is gone: a second request while one is Pending (In service, or Awaiting inspection), and borrow now while one is Pending. That makes 64 allowed and 272 refused.

Some exception rows marked 2 now work further than before. An owner who approves a request whose slot has gone sees it declined as "slot taken". A missed pickup and a cancellation really free the slot. When an item comes back late, the next reservation is cancelled as "item not ready" at its own pickup deadline.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md).

## What's Missing

- **People.** Items have no owner yet, and nobody is stopped from approving their own request. Members, permissions, two people competing for a slot, editing and pausing a listing, and turning borrow now on or off are Challenge 2.
- **Warnings and problems.** The next borrower is not warned when an item is late. At-risk warnings, condition checks, issues and wrong pickup codes are also Challenge 2.
- **Two people at the same moment.** Between "is it available?" and "confirm it", nothing can happen, because there is one loop and one keyboard. With several terminals that stops being true, and two people can both see a free slot. That is Challenge 3.
- **The next free time.** A refusal says the slot is taken, but not when the item is free again. Showing it to someone who lost a slot is Challenge 3 (FR-16), and on every item page Challenge 4 (FR-10). So is searching by name, area and time.
- **Memory after closing.** The whole catalog is lost on `quit`. Saving is Challenge 5.

## Notes

- **Name the thing.** Challenge 0 had "the drill". A code in front of every command is a small change to type and a large one in design: from now on the code decides which desk handles the command.
- **Make more, not bigger.** Many items did not need a bigger desk. They needed many small ones and a way to find them.
- **Available is about time, ready is about the item.** The drill can be free next Saturday while it is out today, and it can sit in the shed today while it is promised. A request needs the first, a handover the second, and borrow now needs both.
- **A length of time and a place on the clock are different things.** "In 24 hours" is counted in UTC. "Every Saturday at 9" is counted in local time. Ask which one you have before you add.
- **Test with a second opinion.** A slow and obvious method is a good judge for a fast and clever one. The database constraint of Challenge 10 can be judged by the same paper calendar.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| "Each item is decided on its own" | a lock per item, then a transaction per item, then the key that decides which shard holds it | 3, 5 and 10, 13 |
| `Catalog.desk(code)` | the step that sends a booking command to the right one of the item shards | 13 |
| `_why_not_available()` | the check inside booking commands, and a database that itself refuses overlapping bookings | 10 |
| The `availability` list in memory | saved with the item, then in the same item shard as its reservations and loans | 5, 13 |
| `items` and `status` | read queries, a shared cache for recent item pages, then ready-made read views | 4, 11, 17 |
