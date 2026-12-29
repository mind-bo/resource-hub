# Challenge 2 — Many Items, Many People

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,508 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-01-many-items-one-borrower`. Next: `challenge-03-concurrent-access`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 1 knows which item you mean and when it is free. It does not know who you are. Anyone at the keyboard can request the drill, approve that same request, hand the drill over to themselves and then settle the dispute about it.

So the program can follow a loan, but it cannot protect one. An owner has no way to stay in control of their things, and a borrower has no way to prove their side. There is also nothing to write down when a drill comes back broken, late or not at all.

The question for this challenge is: **who is asking, and may this person do this to this record?**

## Product

The same terminal program, now with people. Three members are given: Ana, who owns the drill, Ben, who owns the tent, and Cal, who owns nothing yet. A fourth person, the **operator**, is not a member at all.

There is still one terminal. `as Ben` says who is typing from now on, and the prompt changes to `Ben>`. There is no password. You play the people honestly, and proving who you are is Challenge 4.

**Every command now has an actor.** The actor is the person who gives the command, and the program compares them with the record. Ana owns EQ-1001, so she may approve requests for it. She does not own EQ-1002, so there she may only ask. "Owner" and "borrower" are therefore not kinds of people. They say what a person is *to one record*, and the same person can be the owner of one item and the borrower of another (FR-03).

These commands are new:

| Who | Command | What it does |
|---|---|---|
| Anyone | `as <name>`, `as operator` | change who is typing |
| | `mine` | everything open that you are part of, with warnings |
| | `condition <item>` | the condition checks and issues you are part of |
| Owner | `edit <item> name=... area=...` | change any part of the listing except its zone |
| | `pause <item>`, `resume <item>` | stop or allow new requests |
| | `borrow-now <item> on`, or `off` | allow or stop borrowing without approval |
| Owner or borrower | `damage <item> "<your account>"` | report damage |
| | `account <item> <I-1> "<your account>"` | add your side to an issue |

And these changed:

| Challenge 1 | Challenge 2 | Why |
|---|---|---|
| `cancel <item> <R-1> owner` | `cancel <item> <R-1>` | the program knows who is asking |
| `handover <item> <R-1> <code>` | the same, then `"<condition>"` | the condition is recorded at pickup |
| `pass <item>`, `fail <item>` | the same, then `"<condition>"` | and at return |
| `missing <item>`, `dispute <item>` | the same, then `"<your account>"` | both sides are kept |

`handover`, `pass` and `fail` may end with `without="charger"`, which names accessories that are not there. Without it, every listed accessory counts as present. All other commands are typed as before. Whoever types `list` becomes the owner of the new item, for good (BR-02).

### Who may do each step

This table is the center of the challenge. "This borrower" is the borrower of the reservation or loan in question.

| Command | Owner | This borrower | Another member | Operator |
|---|---|---|---|---|
| `request`, `borrow` | no (BR-03) | yes | yes | no |
| `withdraw`, `claim` | no | yes | no | no |
| `cancel` | yes | yes | no | no |
| `approve`, `decline`, `handover`, `acknowledge`, `dispute`, `pass`, `fail` | yes | no | no | no |
| `window`, `block`, `remove`, `edit`, `pause`, `resume`, `borrow-now`, `maintenance`, `repaired`, `found`, `confirm-loss`, `retire` | yes | no | no | no |
| `damage`, `missing` | yes, at any time | during the loan | no | no |
| `account` | yes | yes, on their loan | no | no |
| `settle` | no | no | no | yes |

Notice the last column. The operator is not an administrator. The operator can do one thing that nobody else can, and nothing that a member can. The domain model also names the operator beside `found` and `confirm-loss`, "for a dispute". That is what `settle back` and `settle lost` do.

Permission is checked **before every other check**. A stranger gets the same answer whatever state the record is in, so a refusal tells them nothing about it.

### Who may see what

The PRD says members see only the reservations and loans they are part of. It also wants every item page to show a calendar. Together we read that as: everyone sees *when* an item is taken, and only the two sides see *by whom*.

| | Owner | This borrower | Another member | Operator |
|---|---|---|---|---|
| Listing, windows, owner blocks | yes | yes | yes | yes |
| A Pending request | yes | yes | no | no |
| A Confirmed or Fulfilled reservation | yes | yes | only `taken` | only `taken` |
| Pickup code and exact address | no | while it is Confirmed | no | no |
| Loan, its checks and its issues | yes | yes | no | only while it is Disputed |

The owner does not see the code, and that is the point of it. If Ana can type it, Ben must have shown it to her in person. The refusal for a taken slot no longer names a reservation: it is now `The slot is taken for part of that time.`

The PRD also lets the borrower see the exact address until the loan is closed, and Challenge 4 brings that.

### The strict rules

The state tables, the calendar rules and the deadlines are unchanged. What is new:

**Open to requests.** An item is **open to requests** when it is In service or Awaiting inspection, not paused, and has no open damage report. `request` and `borrow` both need it, and `borrow` also needs a ready item and borrow now on.

**The owner's switches.** None of them touches a promise that was already made, except retiring:

| Command | New reservations | Pending requests | Confirmed reservations |
|---|---|---|---|
| `borrow-now off` | only `request` works | unchanged | unchanged, also those made with `borrow` |
| `pause` | none | unchanged; they can still be approved | unchanged |
| `edit` | as before | unchanged | unchanged; the borrower sees the new details |
| `maintenance`, `missing` | none | Declined: item unavailable | kept; the next one is at risk |
| `retire` | none | Declined: item unavailable | Cancelled: item unavailable |

**Issues.** An **issue** is a record of something that went wrong, with what the owner said and what the borrower said. Each side gives one account, and nobody can change it later (a choice made here).

| Issue | Opened by | What it does | Closes when |
|---|---|---|---|
| damage, on loan | `damage`, by either side | stops new reservations and approvals; **the item's state does not change** | the item passes an inspection or is retired |
| damage, back but not inspected yet | `damage`, by the owner | belongs to the loan that has just ended, so its borrower can answer; the state does not change | the same |
| damage, at any other time | `damage`, by the owner | sends an In service item straight to Maintenance | the same |
| loss | `missing` | the item becomes Missing; an open loan stays open | the item is found or the loss is confirmed |
| dispute | `dispute`, or 48 hours without an answer | the item becomes Missing | the operator settles it |

If the item is Awaiting inspection, in Maintenance or Missing when damage is reported, its state stays the same, because it cannot be lent again without passing an inspection. Nobody decides who is right about damage: the report keeps both accounts (FR-24), and the next inspection that the drill passes closes it. An operator settles only disputes about a return.

**Damage found after the return belongs to that loan.** The drill is back, and Ana sees the broken chuck before she inspects it. The report names the loan that has just ended, so Ben can still give his account. This lasts until the inspection of that return. Damage that Ana reports later belongs to no loan, because nobody could say any more who caused it.

**At risk.** The next Confirmed reservation is **at risk** when its item may not be ready in time: the open loan is overdue, damage is reported, the item is in Maintenance or Missing, or the start has come and the item is not ready. Its borrower gets a warning. If the item is still not ready at the pickup deadline, the reservation ends as "item not ready", as in Challenge 0.

**Wrong pickup codes.** They are counted for the current code. At five, the code is replaced and the count starts again. Only the borrower sees the new one.

New refusals:

| Situation | Message |
|---|---|
| The wrong person | `Only the owner of EQ-1001 can approve a request.` / `Only an operator can settle a return.` |
| Not the borrower, or no such reservation or loan | `You have no reservation R-1 on EQ-1001.` / `You have no loan of EQ-1001.` |
| Your own item | `EQ-1001 is yours, so you cannot borrow it.` |
| Not open to requests, or not to `borrow` | `EQ-1001 is paused and takes no requests.` / `EQ-1001 has an open damage report and takes no new reservations.` / `Borrow now is off for EQ-1001. Use request.` |
| A second account | `I-1 already has your account.` |

### What this delivers

FR-03, FR-07, FR-08, FR-12 to FR-15 and FR-19 to FR-24. The rules that start to hold are BR-02 (one owner), BR-03 (not your own item), BR-18 (who may act) and the last part of BR-10 (an open damage report). All 14 exception rows marked 2 must pass; they are listed under Done When.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![The Challenge 1 picture, with people added in yellow. One user at one terminal types "as Ben", then "damage EQ-1001" with an account in quotes. The process loop has one new step: check who is asking. A new Members box holds M-101 Ana, M-102 Ben and M-103 Cal; it sits outside the Catalog, because a person belongs to no single item. Inside the desk for EQ-1001, the Item now names its owner, M-101, the Reservation names its borrower, M-102, and counts one wrong code try, and the Activity entries name who acted. Two new records are a condition check made at pickup and an open damage issue. The desks for EQ-1002 and EQ-1003 have owners too.](./diagram.png)

#### Data

Each line you type now arrives with a second piece of data that you did not type: the actor. It stays the same until the next `as`.

In memory, members are new, and so are two lists on every desk: condition checks and issues. The rest is small. The item gains an owner and two switches, the reservation a borrower and a count, and every activity entry now says exactly who acted.

**Where do the members live?** Not in a desk. A desk holds everything about one item, and Ben has something to do with two of them. If each desk kept its own copy of Ben, the copies could disagree. If the desks shared one Ben and changed him, they would no longer be separate. So the members have a place of their own, and a desk knows only a member's **ID**, such as `M-102`. It compares IDs and never looks a person up. "Each item is decided on its own" is still true, word for word.

#### Process

The loop gains one step, and its last step changes. Steps 1 to 4 are as in Challenge 1: read a line, apply deadlines, split the line, find the desk. Then:

5. **Check that this actor may do this to this record, or refuse.**
6. Check everything else the command needs. If a check fails, refuse and leave every record as it was.
7. Change the records together, and add the activity entries.
8. Print the result, **as far as this actor may see it**, and loop back.

![One slot and the people around it, as four columns: Ana, who owns EQ-1001, Ben, the borrower of R-1, Cal, another member, and the operator. Ben requests 2 to 5 PM and Cal requests 3 to 6 PM. Cal tries to approve his own request and is refused, because only the owner may. Ana approves R-1, and in the same step R-1 becomes Confirmed and R-2 is Declined: slot taken. Then each looks: Ana sees that R-1 is for Ben but not the code, Ben sees the code and the address, Cal sees only that 2:00 to 5:30 PM is taken, and the operator sees nothing. A table below shows who may request, approve, withdraw, cancel and settle.](./concept.png)

Step 8 is where people find out what happened to them. The lines that start with `*` used to show what the product did. They now show everything that *others* did to your records since you last typed, such as `* ... EQ-1001 R-1 cancelled (Ana)`. Nothing is sent to anybody. The console reads the activity list when you are at the keyboard, and it remembers how far each person has read. Notifications and reminders are Challenge 4.

Two things are not even in the activity list. A loan is overdue, and a reservation is at risk, only in the sense that you can work it out *now*. So the program works it out each time someone looks, and stores neither.

#### Infrastructure

Unchanged for the last time: one machine, one process, one terminal, and the drawing in Challenge 0 still fits. This challenge grows **data** (members, checks, issues) and **process** (who is asking, and what they may see).

### Compile-Time — How to Implement It

The run-time asks five new things of the code:

1. Know the people, and who is typing.
2. Check the actor against the record in every command, first.
3. Show each person only their part.
4. Count wrong codes, and replace a code.
5. Keep condition checks and issues, and close each issue at the right moment.

`Loan`, `AvailabilityPeriod`, `TimeRules` and `clock.py` do not change at all.

#### The models: `Member` and `Item`

`Member` is a frozen dataclass with `id`, `name` and `general_area`. Email, password, profile and account status wait for Challenge 4. The operator is not a `Member`, only the constant `OPERATOR = "operator"`, so the program never mistakes one for the other.

`Item` gains `owner_id`, `paused` (starts as no) and `borrow_now` (starts as on; the documents give no starting value). There are no new states. A paused item can be on loan or in the shed, so "paused" is a second fact about the item and not a sixth state.

#### The model: `Reservation`

It gains `borrower_id`, `wrong_code_tries` and `replace_code(code)`. One line in `fulfill` is new:

```python
        if code != self.pickup_code:
            self.wrong_code_tries += 1
            raise WrongCode("That is not the pickup code.")
        self.state = ReservationState.FULFILLED
```

Until now a refusal changed nothing at all. **This is the one exception**, and it has a reason. A limit on guesses only works if the program remembers the guesses, and every guess is a refusal. If a refused handover left no trace, someone could try all 10,000 codes. Everything else about the refusal is as before: no loan, no check, the same state. `WrongCode` is a kind of `Refused`, so nobody else has to know about it.

The code is the last thing compared. A try by the wrong person, outside the pickup times or while the item is not ready is refused before the code is read, and it is not counted.

#### The models: `ConditionCheck` and `Issue`

A `ConditionCheck` has an `id` (`C-1`), `loan_id`, `moment`, the `accessories` that were present, `notes` and `passed`. An `Issue` has an `id` (`I-1`), `type`, `loan_id`, `owner_account`, `borrower_account`, `outcome` and `settled_by`.

1. **A check is frozen and an issue is not.** A check says what someone saw at one moment. An issue has a small life of its own: it opens, collects two accounts and is settled.
2. **`moment` is at pickup, at return, or after a repair or recovery.** `passed` is empty at pickup, because that check only records the condition. `loan_id` is empty after a repair.
3. **An issue is open while its `outcome` is empty.** The domain model lists a status and an outcome. One can be worked out from the other, so we store one.

#### The library: `Members`

It lives in `members.py`, with three methods: `add(name, general_area)`, `find(name)`, which returns the ID to act with, and `name(actor)`, for printing. Only `main.py` and the console use it. `main.py` adds the three members, since creating an account is Challenge 4. The `Catalog` does not need it either: `list_item(actor, ...)` stores the actor's ID as the owner.

#### The library: `LendingDesk`

Every method that changes something now takes the actor first, and its first line after `apply_deadlines` checks that actor:

```python
    def approve(self, actor: str, reservation_id: str) -> Reservation:
        now = self.apply_deadlines()
        self._check_owner(actor, "approve a request")
        reservation = self.find_reservation(reservation_id)
        ...
    def _check_owner(self, actor: str, action: str) -> None:
        if actor != self.item.owner_id:
            raise Refused(f"Only the owner of {self.item.display_code} can {action}.")
```

For a borrower, permission and finding the record are one step:

```python
    def _own_reservation(self, actor: str, reservation_id: str) -> Reservation:
        """The same answer whether the reservation is someone else's or does not exist."""
        for r in self.reservations:
            if r.id == reservation_id and r.borrower_id == actor:
                return r
        raise Refused(f"You have no reservation {reservation_id} on {self.item.display_code}.")
```

Things worth noticing:

1. **The check compares two IDs, not a role.** There is no `member.is_owner`. Such a flag would be true for Ben because of his tent, and would then let him approve requests for Ana's drill.
2. **It lives in the desk, not in the console.** Challenge 4 replaces the console with a web app. A rule in the console would have to be written again there, and could be forgotten.
3. **`cancel` works out its own reason.** The owner's cancellation ends as "cancelled by owner", the borrower's as "cancelled by borrower". Since nobody borrows their own item, the actor can never be both.
4. **Deadlines still come first.** Applying them is not a check. They passed whoever is asking.

There are four such checks beside `_check_owner`: may this person borrow it, is this their reservation, is this their loan, and are they on one side of the open loan (for `damage` and `missing`). `settle` compares the actor with `OPERATOR`.

**The wrong code.** The reservation counts, but only the desk can make a new code. So `hand_over` calls `fulfill` in a `try`, catches `WrongCode`, does the desk's part in `_count_wrong_code`, and raises the same refusal again. That part adds an entry for the try and, at five, replaces the code and adds another entry. The entries never contain a code, because the owner reads them.

**Who sees what** is one question, asked in one place:

```python
    def sees(self, actor: str, record_id: str) -> bool:
        """The owner sees every record of the item, others only those they are part of."""
        if actor == self.item.owner_id:
            return True
        reservation = self._reservation_behind(record_id)
        if reservation is None:
            return False
        if actor == OPERATOR:
            loan = self.open_loan
            return (loan is not None and loan.state is LoanState.DISPUTED
                    and loan.reservation_id == reservation.id)
        return reservation.borrower_id == actor
```

`_reservation_behind` follows the IDs back: from an issue or a check to its loan, and from the loan to its reservation, which knows the borrower. `status`, `mine`, `history`, `condition` and the `*` lines all go through `sees`.

**At risk** is worked out like overdue, from what is true now. `at_risk()` takes the earliest Confirmed reservation, asks the questions from the Product section, and returns that reservation with a reason, or `None`. When the drill comes home, the warning is gone without anybody removing it. Only the *next* reservation gets it, because the PRD warns "the next confirmed borrower".

**Checks and issues** join steps that already exist. `hand_over` saves the check at pickup. `inspect` saves one at return if it is the first inspection after a loan, and otherwise one after a repair or recovery. Each issue opens and closes inside the step named in the issues table. When the 48 hours pass, the product opens the dispute, and the owner's account is empty.

"Together or not at all" works as before: everything that can refuse comes first, then all the changes. The accessories named in `without` are checked before the code, for that reason.

`approve` gains one check: with an open damage report it refuses, and the request stays Pending. It does not check `paused`, because the domain model does not ask for it there, and the PRD says a pause stops *new* requests. `edit` refuses a new time zone. The calendar was typed in the old one, and 9 AM would silently become another hour. That is a choice made here.

#### The library: `DeskConsole`

It holds the current actor, passes it to every call, and replaces IDs with names when it prints. The same reservation now prints differently for its two sides. Ben reads his code and the address, and Ana reads `Ask Ben for the pickup code.` The console decides the words. Whether there is anything to print, it asks the desk.

## Run It

The commands are the same, in the folder `solution`: `python main.py`, `python main.py --demo` and `python -m pytest`.

With `--demo`, Ben and Cal want the drill at the same time:

```
Ana> window EQ-1001 2027-01-09 09:00 18:30
W-1 is open Sat, Jan 9, 2027, 9:00 AM to 6:30 PM.
Ana> as Ben
You are Ben.
Ben> request EQ-1001 2027-01-09 14:00 17:00
R-1 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
Ben> as Cal
You are Cal.
Cal> request EQ-1001 2027-01-09 15:00 18:00
R-2 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
Cal> request EQ-1001 2027-01-09 17:30 18:30
R-3 is Pending. The owner has until Sat, Jan 9, 2027, 10:00 AM to approve it.
Cal> approve EQ-1001 R-2
Refused: Only the owner of EQ-1001 can approve a request.
Cal> as Ana
You are Ana.
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 requested (Ben)
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 requested (Cal)
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-3 requested (Cal)
Ana> approve EQ-1001 R-1
R-1 is Confirmed for Ben, Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. Ask Ben for the pickup code.
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 declined: slot taken
Ana> approve EQ-1001 R-3
R-3 is Confirmed for Cal, Sat, Jan 9, 2027, 5:30 PM to 6:30 PM. Ask Cal for the pickup code.
Ana> as Cal
You are Cal.
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-2 declined: slot taken
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-3 approved (Ana)
Cal> status EQ-1001
Fri, Jan 8, 2027, 10:00 AM
EQ-1001 Cordless power drill is In service and ready.
Power tools. Cordless drill with carrying case. With: two batteries, charger.
Condition: Good. Area: Ann Arbor, MI. Times are America/Detroit.
Owner: Ana. Borrow now is on.
  W-1   open         Sat, Jan 9, 2027, 9:00 AM to 6:30 PM
  -     taken        Sat, Jan 9, 2027, 2:00 PM to 5:30 PM
  R-3   Confirmed    Sat, Jan 9, 2027, 5:30 PM to 6:30 PM, blocks until 7:00 PM (Cal)
```

Ana saw that R-2 was declined at once, and Cal read it when he came back. His `status` shows that 2:00 to 5:30 is taken, not by whom. Now the day itself. Ana mistypes the code, Ben is late, and the drill has had a fall:

```
Cal> as Ben
You are Ben.
* Fri, Jan 8, 2027, 10:00 AM: EQ-1001 R-1 approved (Ana)
Ben> mine
EQ-1001 Cordless power drill is In service and ready.
  R-1 is Confirmed. Pickup code 4821 works from Sat, Jan 9, 2027, 2:00 PM until Sat, Jan 9, 2027, 2:30 PM.
  Pick it up at 12 Example Street, Ann Arbor.
EQ-1002 Four-person tent is In service and ready.
Ben> wait 28h10m
It is Sat, Jan 9, 2027, 2:10 PM.
Ben> as Ana
You are Ana.
Ana> handover EQ-1001 R-1 4812 "Good, one scratch"
Refused: That is not the pickup code.
Ana> handover EQ-1001 R-1 4821 "Good, one scratch"
R-1 is Fulfilled.
L-1 is Active, due Sat, Jan 9, 2027, 5:00 PM. Ben has it.
Ana> wait 2h50m
It is Sat, Jan 9, 2027, 5:00 PM.
Ana> as Cal
You are Cal.
Cal> mine
EQ-1001 Cordless power drill is In service and on loan.
  R-3 is Confirmed. Pickup code 4822 works from Sat, Jan 9, 2027, 5:30 PM until Sat, Jan 9, 2027, 6:00 PM.
  Pick it up at 12 Example Street, Ann Arbor.
  Warning: R-3 is at risk. EQ-1001 has not come back on time.
Cal> as Ben
You are Ben.
* Sat, Jan 9, 2027, 2:10 PM: EQ-1001 R-1 entered a wrong pickup code (Ana)
* Sat, Jan 9, 2027, 2:10 PM: EQ-1001 R-1 handed over (Ana)
* Sat, Jan 9, 2027, 2:10 PM: EQ-1001 L-1 started (Ana)
Ben> damage EQ-1001 "It fell. The chuck is bent."
I-1 (damage) is open. Borrower: "It fell. The chuck is bent."
EQ-1001 Cordless power drill is In service and on loan.
Ben> claim EQ-1001
L-1 is Return claimed. The owner has until Mon, Jan 11, 2027, 5:00 PM to answer.
Ben> as Ana
You are Ana.
* Sat, Jan 9, 2027, 5:00 PM: EQ-1001 I-1 opened: damage (Ben)
* Sat, Jan 9, 2027, 5:00 PM: EQ-1001 L-1 said it is back (Ben)
Ana> acknowledge EQ-1001
L-1 is Returned.
EQ-1001 Cordless power drill is Awaiting inspection.
* Sat, Jan 9, 2027, 5:00 PM: EQ-1001 awaiting inspection
Ana> fail EQ-1001 "Chuck is bent" without=charger
EQ-1001 Cordless power drill is Maintenance.
Ana> condition EQ-1001
C-1 at pickup of L-1: two batteries, charger. "Good, one scratch"
C-2 at return of L-1: two batteries. "Chuck is bent" Failed.
I-1 (damage) is open. Borrower: "It fell. The chuck is bent."
Ana> wait 1h
It is Sat, Jan 9, 2027, 6:00 PM.
* Sat, Jan 9, 2027, 6:00 PM: EQ-1001 R-3 cancelled: item not ready
```

At 5:00 PM Cal is warned that the drill is late. At 6:00 PM, his pickup deadline, it is in Maintenance, so his reservation ends as "item not ready", and it does not count as a missed pickup. The damage report stays open until a repair passes inspection.

In a second run the roles are turned around, and Ana borrows Ben's tent. Start `--demo` again and type these lines first:

```text
as Ben
window EQ-1002 2027-01-08 09:00 18:00
as Ana
borrow EQ-1002 14:00
as Ben
handover EQ-1002 R-1 4821 "Dry, complete"
wait 4h
as Ana
claim EQ-1002
as Ben
```

Ana has now said that the tent is back, and Ben does not agree:

```
Ben> dispute EQ-1002 "There is no tent on my porch."
L-1 is Disputed.
EQ-1002 Four-person tent is Missing.
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 marked missing
Ben> as Ana
You are Ana.
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 L-1 disputed the return (Ben)
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 I-1 opened: dispute (Ben)
Ana> account EQ-1002 I-1 "I left it by the back door."
I-1 (dispute) is open. Owner: "There is no tent on my porch." Borrower: "I left it by the back door."
Ana> settle EQ-1002 back
Refused: Only an operator can settle a return.
Ana> as operator
You are operator.
operator> mine
EQ-1002 Four-person tent is Missing.
  L-1 is Disputed.
  I-1 (dispute) is open. Owner: "There is no tent on my porch." Borrower: "I left it by the back door."
operator> settle EQ-1002 back
L-1 is Returned.
EQ-1002 Four-person tent is Awaiting inspection.
operator> as Ben
You are Ben.
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 I-1 gave their account (Ana)
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 L-1 settled: it came back (operator)
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 I-1 settled: it came back (operator)
* Fri, Jan 8, 2027, 2:00 PM: EQ-1002 found, awaiting inspection (operator)
Ben> pass EQ-1002 "Dry, all pegs there"
EQ-1002 Four-person tent is In service and ready.
```

## Done When

The PRD's check is: **a full borrowing cycle runs, and every exception marked 2 is handled.** There are 14 such rows. Give each its own test, named after the row:

| PRD exception | The test does this, and expects this |
|---|---|
| Owner approves a request whose slot has gone | block the time after the request, approve: Declined, "slot taken". The same for the loser when two people ask for one slot |
| Owner never answers a request | 24 hours pass: Expired, "approval timed out" |
| Borrow now while overdue or awaiting inspection | both situations: refused, "not ready", nothing changed |
| Borrower never collects | the pickup deadline passes: Expired, "pickup missed", and someone else can take the slot |
| Owner cancels a confirmed reservation | Cancelled by owner; the borrower can see the entry; the slot can be requested, and then blocked by the owner |
| Item comes back late | one minute before the due time: nothing. At the due time: overdue, and the next reservation is at risk, with no record changed |
| Still not ready for the next borrower | on loan, awaiting inspection, in Maintenance and Missing: handover refused, then "item not ready" at the deadline |
| Damaged while on loan | reported by each side: issue saved, item and loan states unchanged, next borrower at risk, requests and approvals refused. A failed inspection sends it to Maintenance |
| Fault found while not on loan | by `maintenance` and by `damage`: Maintenance, and both ways of borrowing refused |
| Item is lost | from every state it can be lost in, and on loan by each side: Missing, the loan stays open, then Lost and Retired |
| Request pending when the item leaves service | `maintenance`, `missing` and `retire`: Declined, "item unavailable" |
| Owner and borrower disagree about a return | both accounts saved, requests refused, the owner cannot end it, the operator can, both ways |
| Owner never answers "it is back" | one minute before 48 hours: still Return claimed. At 48: Disputed, and the operator can see it. The reminder after 24 hours belongs to this row too, and is added in Challenge 4 with the other reminders (FR-25) |
| Owner tries to delete an item on loan | `retire` is refused, and there is no command that deletes (BR-13) |

The permission table becomes one test as well. Write each command once, with a situation in which it is allowed and who may give it. Then let every person try it:

```python
# command: (where it is allowed, the call, who may give it)
STEPS = {
    "withdraw": (requested, lambda d, who: d.withdraw(who, "R-1"), "borrower"),
    "cancel": (confirmed, lambda d, who: d.cancel(who, "R-1"), "owner, borrower"),
    ...
}
```

The situation matters. If you try `withdraw` when nothing is Pending, everybody is refused and the test proves nothing about permission. A second small test lists every method of the desk that takes an `actor` and fails if one is not in `STEPS`, so a new command cannot be forgotten.

| Test | Size | Checks |
|---|---|---|
| Who may do each step | 30 steps by 4 people, 120 pairs | 36 allowed; 84 refused for the person, with nothing changed (BR-03, BR-18) |
| Who sees what | 4 people, every command that prints | code and address only for the borrower and only while Confirmed; no name or ID of someone else's reservation; the operator only during a dispute |
| Wrong codes | 5 tries | four wrong and one right works; the fifth wrong one replaces the code; the old code is dead; tries that are not allowed are not counted |
| Checks, issues, switches | each kind | the right moment and loan for every check; each issue closes when it should and not before; pausing, editing and turning borrow now off leave every reservation exactly as it was |
| Random steps | 200 runs of 200 steps | an item with an open damage report is never ready; a dispute is open exactly while its loan is Disputed; no borrower is the owner |

**Every earlier test still passes.** The calls gain an actor, and each is made by the person who may make it. One expectation changed openly: a wrong code changes one number. The random tests of Challenge 1, including the one that keeps items apart, now also use the new commands and a second borrower.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md).

## What's Missing

- **Two people at the same moment.** Ana, Ben and Cal take turns at one keyboard. Several terminals connected to one program are Challenge 3, and so are the three exception rows about races.
- **The next free time.** Cal is told that his slot is taken, but not when the drill is free again. Showing it to someone who lost a slot is Challenge 3 (FR-16).
- **Proof of who you are, and messages.** `as Ana` works for anyone. Accounts and sign-in are Challenge 4 (FR-01, FR-02). You also learn things only when you look. Messages that wait for you, the 24-hour reminder to the owner, and searching are Challenge 4. So are request keys, which make a repeated command give its first answer (BR-11).
- **Memory after closing.** Everything is still lost on `quit`. Saving is Challenge 5.
- **A limit on open borrowings.** Ben can hold as many reservations as he likes until Challenge 18 (FR-18). It counts across items, so no desk can check it alone.

## Notes

- **A role is a relation.** "Owner" is not something Ben *is*. It is something Ben is *to the tent*. Whenever you want to store a role on a person, ask: to which record?
- **Seeing is a permission too.** The program can refuse every wrong command and still give away a pickup code on the screen. Ask "who is looking?" for every line you print.
- **Keep accounts, not verdicts.** When two people disagree, the program does not decide who is right. It stores both sides, stops lending, and waits for the one person who may settle it.

### Looking back at Phase 0

Phase 0 is complete, and with it milestone **M0, the working model**: a full borrowing cycle and its everyday exceptions run in a terminal. It delivers 16 requirements: FR-03 to FR-08, FR-12 to FR-15 and FR-19 to FR-24. Challenge 0 gave the records their states and deadlines. Challenge 1 gave each item a name and a calendar. This one gave every step a person.

All of it rests on one silent assumption: **only one thing happens at a time.** A desk checks that a slot is free, and then confirms it. Nothing can come between those two steps, because the next line has not been read yet. In Challenge 3 several people type at once. Two of them can both pass the check, and both be confirmed. The check is right, the change is right, and the drill is still promised twice. No rule in these three challenges is wrong. They were only ever proven for one command at a time.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `Members` | member data: accounts and sign-in, then also the count of open borrowings | 4, 18 |
| `as <name>` | one person per terminal, then sign-in on the web app | 3, 4 |
| The check on the actor in every desk method | the permission check in booking commands, in every app copy | 4, 9 |
| `sees()`, `mine` and `status` | read queries that return only your own records, then read views such as "My borrowing" and "Incoming requests" | 4, 17 |
| `*` lines per person | notifications, then also email through the job queue | 4, 14 |
| `at_risk()` and `is_overdue()`, asked when someone looks | reminders that are sent when the time is reached, by job workers and the reservation workflow | 4, 14, 18 |
| Condition checks and issues on the desk | saved with the item, in the same item shard as its loans | 5, 13 |
