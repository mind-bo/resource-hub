# Challenge 18 — Workflow Orchestration

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,348 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-17-cqrs`. Next: `challenge-19-leader-election`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Ben asks for the drill on Friday, and gives it back on Saturday evening. In between, a lot has to happen: Ana approves or does not, a code is used or runs out, two reminders go out, a loan is closed. Each of these steps works. But no part of the product knows how far *this* reservation has come. The answer is spread over a state here, a job there and a reminder somewhere else. That was enough as long as one shard could finish every step alone.

Now comes a rule that no shard can finish alone. The PRD gives every member at most **three open borrowings** (FR-18). The drill lies in shard 2, a kayak in shard 1, and each desk knows only its own item. So Challenge 17 has no such rule, and Ben can borrow everything in the neighborhood.

The rule looks easy: count, and then book. But the count is in one database and the booking in another, and they have no common commit. Whatever we do first, the program can die before the second. Then Ben either has a fourth borrowing, or he has lost one of his three places for good. **Something must remember what was begun, and finish it or undo it.** For a rule that takes milliseconds this is a new problem, and for a loan that takes days it is the same one.

## Product

| You do | What happens |
|---|---|
| Borrow now, with two open borrowings | Confirmed. My borrowing says `3 of 3 places used.` |
| Borrow now, with three | `You already have 3 open borrowings, the most at one time.` |
| Ask for later, with three | Pending, as always. A request holds nothing, so it does not count |
| Ana approves it while Ben has three | `The request stays Pending. The borrower already has 3 open borrowings, the most at one time.` |
| Ben cancels one, or Ana acknowledges a return | his place is free at once, and she can approve |

The page says it before it matters, and where it matters:

- **My borrowing** says how many places are used, and what counts: "A confirmed reservation or an open loan uses one. A request uses none."
- **Reserve** says how many places are free. At three, a request can still be sent, and the page says that the owner has to wait. *Borrow now* can be pressed, too. The refusal has a link to My borrowing.
- **Pickup and return** says to the borrower that a disputed or missing item still uses a place, and at the end that the place is free.
- **Incoming requests** says nothing to Ana before she presses *Approve*. After a refusal the request stays there with both buttons and its deadline.

For you, there are two tools:

| Command | What it does |
|---|---|
| `python workflow.py` | says how far all reservations are, and checks that every open borrowing has a place, and no place is held by anything else |
| `python workflow.py --mend` | brings every process and every place up to date at once. People go on meanwhile |
| `python add_workflow.py` | once, for the data of Challenge 17 |

### The strict rules

1. **At most three open borrowings.** Open means Confirmed, or collected with a loan that is not closed. A reservation and its loan count as one.
2. **Whoever claims a place is the borrower,** also when the owner presses the button. Approving costs Ana nothing.
3. **A request at the limit stays Pending.** The domain model allows approving only if the "member is under the limit", and gives no other ending for it. So Ana can approve it later, until its deadline.
4. **A place is free when the borrowing ends:** cancelled, expired, return acknowledged or settled, or loss confirmed. The inspection does not matter. The drill may still be dirty, but Ben no longer has it.
5. **The desk speaks first.** If the time is taken, you hear that, and not something about your places.
6. **Who had more than three before this rule keeps them,** and gets no new one until two are left.
7. **Every reservation finishes, or is cleanly undone,** whatever stops, and whenever.
8. **A deadline counts from the moment it passes** (BR-08), as before, also if every program that follows reservations is stopped.

In the refusal to Ana, the number is all that she learns, and she learns it only when she approves. Which items they are, and from whom, is Ben's business.

### What this delivers

**FR-18**, the last requirement of the PRD. FR-15 (requests and reservations end on their own), FR-25 and FR-26 (reminders) now hang on one process. BR-08, BR-11 and BR-14 must hold as before. The PRD's exception table has no row for this challenge. With it, milestone **M5, Resilient**, and Phase 4 are complete.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). Ask one question at every line: if we die right here, who goes on, and how do they know where?

### Run-time — What's Actually Happening

![Ben borrows the drill EQ-1001 now. His request goes through the door to container a, which has a yellow box "To confirm a reservation". Step 2: claim a place for the borrower in the container people, and commit. There a table places says that Ben now has 3 of 3. Step 3, green: confirm at the desk of the item in shard2, and commit. If the shard refuses, the place is given back. Two commits, one after the other, and no transaction waits for both. Ben gets 200 Confirmed. Steps 4 to 6: the announcer takes the event to Kafka, and the new container workflow reads it and moves the process of R-1 one step on, in the new table processes of shard2, and looks after its place in people. The two workers do the same step when a time has come, and they ask what became of a place that was claimed. Step 7: Ana approves Ben's request for her ladder, which would be his fourth, and gets 409: the request stays Pending. The views, cache, mail, replicas, builder and notifier are carried over. At the bottom: two databases, two commits, and we can stop in between. So every step that was done can be finished or undone. Who may undo a claim? Only the shard knows whether the booking came, so it is asked first, under the lock of the item.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

**The places** are a new table in `people`, because that is the one database that all items share. One row is one place:

```
 item_id |  name                 | member_id | ask_at
---------+-----------------------+-----------+----------
    1001 | M-102 6f1c... (a key) | M-102     | in an hour
    1002 | M-102 b20a...         | M-102     | in an hour
```

A number, `Ben: 2`, would be shorter. But a number cannot be repeated safely. If a claim comes twice, 2 becomes 4, and if a give-back comes twice, 2 becomes 0. A row has a name. Adding it twice leaves one, and deleting it twice leaves none. The **name** is who asked and the request key of Challenge 4, so the same press on the same button always means the same place. The reservation in the shard notes this name too, in a new column `place`. That is the thread between the two databases.

**The processes** are a new table in the shards, one row per reservation: `R-1` and what it waits for. It lies beside its item and moves with it from shard to shard.

#### Process

![Above: one loan along the clock, as the steps of one process. Friday 10:00, Ben asks for 2 to 5 PM: waits for the approval. Friday 18:00, Ana approves: waits for the pickup. Saturday 14:10, handover with the code: waits for the return. Saturday 17:00, Ben says it is back: waits for the owner to confirm the return. Saturday 17:05, Ana confirms: gives the place back, and then finished. Below each step stands what a worker does if only time passes: Expired after 24 hours, a reminder at 13:00 and Expired at 14:30, a reminder at 16:00 and a late return from 17:00 with a warning to the next borrower, a reminder after 24 hours and an operator after 48. A red box: every program is killed on Saturday at 15:00. The row still says "waits for the return", so whoever starts next looks at the desk, sees what is true now, and goes on. Below: the place. 1, in people: claim a place, and commit. 2, in shard2: confirm R-1 with the name of its place, and commit. It stays in use until the borrowing ends. 3, in people: give it back, also after a refusal. If the copy is killed between 1 and 2, a worker asks the shard after 30 seconds whether this booking came. Yes: the place is in use and stays. No: the shard first writes "no" as the answer to this request, and only then the place goes back. If the copy was only frozen and wakes up, it finds the "no". So there is never a fourth.](./concept.png)

**The short story: claim, confirm, give back.**

1. Ben presses *Borrow now*. The copy opens a transaction in `people`, locks Ben's row, and counts his places. There are two, so it adds a third with the name of this request, and commits.
2. It opens the desk of the drill, as always, and hands it the name of the place. The desk checks its own rules. All is well, so R-1 is Confirmed, with that name. Commit.
3. If the desk says no, the copy goes back to `people` and deletes the place. Commit. Ben hears the reason.

Many steps, each with a commit of its own, and for each step another one that takes it back: this is a **saga**. The step that takes back is called a **compensation**. It is not a rollback. For a moment everybody could see that Ben had three places in use, and that was true. It was just undone afterwards.

*Why this order?* If we confirmed first and counted later, there could be a fourth borrowing, and we would have to take away what Ben was already promised (BR-12). If we claim first and then die, Ben has one place too few for half a minute. That one we can mend without breaking a promise.

*Why not one commit for both?* There is a way, **two-phase commit**: all databases say "I could", and then all are told "do it". If the program dies in between, both sit there with their locks and wait for it. We would couple the drill to `people`, and one frozen copy would block both. We do not even keep a transaction open in one database while we wait for the other.

**When something dies in between.** A new place is under suspicion for 30 seconds: `ask_at` is when a worker should ask what became of it. No request takes that long, because the browser gives up after 10. So after 30 seconds the copy is dead, or as good as dead.

The simple idea is now: look whether R-1 exists, and if not, delete the place. We built that first, with a test that freezes a copy. This is what happened:

```
   Ben's fourth request, in a frozen copy        everybody else
   ──────────────────────────────────────        ──────────────────────────────────
   claims the third place, and freezes
                                                 30 s later: no reservation, so
                                                 the place is given back
                                                 Ben borrows another item: 3 open
   wakes up, and confirms: 4 open
```

The frozen copy is not wrong. It did claim a place, and nobody told it that the place was gone. We cannot reach it, but we know where it has to go next: to the desk of the drill. So the worker goes there first. Under the lock of the item, it writes "no" as the *first answer* to this request key. Only then does it delete the place. Since Challenge 5, the desk gives the first answer to every repeat of a key (BR-11). When the copy wakes up and wants to confirm, it finds that its question has been answered, and passes on the "no". It is the same trick as with locks: **the undoing must be decided in the same place as the doing.**

| Stopped after | What is there | Who finishes |
|---|---|---|
| the claim | a place, no reservation | a worker, after 30 seconds: "no", then the place goes back |
| the confirmation, before the answer | both | nobody has to. Ben's phone asks again with the same key and gets the first answer |
| a refusal, before the give-back | a place, and a "no" | the same worker |
| the end of the borrowing, before the give-back | a place, and a reservation that has ended | `workflow` a moment later, through the event |

**The long story: one process per reservation.** A process that lasts for days cannot be a thread that sleeps. The next deployment would kill it. So it is a row, and it runs only for a few milliseconds at a time:

1. Something wakes it. Either somebody did something, then there is an **event**. Or a **time** has come, then there is the job `look` of Challenge 14.
2. It opens the desk of the item. That applies every deadline that has passed, writes the reminders that are due, and sets the time of the next look. All of this is the old code.
3. It looks at the records, and notes for each reservation what it waits for now. This is in the same commit.
4. After the commit it looks after the places: what is open holds its place, and what has ended gives it back. Then it notes `finished`.

It never asks "what was I going to do next?", only "what is true now, and what follows from it?" So a step can run twice, late, or in two programs at once. This is also why a kill does no harm. There is nothing in the memory of the program that would be lost.

**It decides nothing.** The rules are in `desk.py`, and everybody who opens the desk applies the deadlines first. If the workflow and both workers were stopped for a day, an expired reservation would still not block the drill for a second. The reminders would be late, but no answer would be wrong.

**And if Kafka is away?** We kept the alarm, `look`, where Challenge 14 put it: it is written in the commit of the change itself. So a reservation that is requested, approved and collected while Kafka is stopped gets its reminders and deadlines on time, because a worker looks at the time that the shard knows. Only its row in `processes` comes later: with the first look, or when Kafka is back. The event is the fast way to notice a change, and the clock is the one that never fails.

*We could write that row in the booking's own commit, too.* Then no event would be needed to begin a process. The architecture starts it from the event log, and since nothing that people see waits for the row, we do it as drawn.

#### Infrastructure

```
     Ben, Ana                                  a time has come
        │                                             │
        ▼                                             ▼
  ┌───────────┐  event  ┌───────┐  ┌──────────┐  ┌─────────┐
  │  a, b, c  ├────────►│ kafka ├─►│ workflow │  │ workers │
  └──┬─────┬──┘         └───────┘  └──┬────┬──┘  └──┬───┬──┘
     │     │                          │    │        │   │
     │     └──── 2 confirm ───────┐   │    └────────┼─┐ │    both do the same step:
     │                            ▼   ▼             ▼ │ │    look at the desk, note it,
     │                   ┌──────────────────────────┐ │ │    then look after the places
     │ 1 claim           │ shard1, shard2           │ │ │
     │ 3 or give back    │ reservations, processes  │ │ │
     │                   └──────────────────────────┘ │ │
     ▼                                                ▼ ▼
  ┌─────────────────────────────────────────────────────┐
  │ people: members, places                             │
  └─────────────────────────────────────────────────────┘
```

**Data** grows by two tables and a column. **Process** grows by one, the reader `workflow`, and so **infrastructure** grows by one container, from 18 to 19. There is no new database and no new package.

- **`places`** is forced by FR-18: no shard can count over all items.
- **`processes`** is forced by the "done when": to finish or undo something after a stop, it must be written down how far it was.
- **`workflow`** makes the events move the processes. The workers alone would get there as well, but a place that a dead copy did not give back could stay in use until the next look. An event brings it back within a second. Nothing new can stop a booking, because `people` was needed before, for the session.

### Compile-Time — How to Implement It

The run-time asks for: a class that claims and gives back, a desk that knows the name of a place, and one function that moves an item on. `jobs.py`, `announcer.py`, `builder.py`, `notifier.py`, `gather.py` and `shards.py` stay as they are.

#### `places.py`: claim and give back

```python
CLAIMED = 30                # seconds. No request takes that long, so after that its copy may be dead, and a worker asks what became of it
AGAIN = 3600                # seconds. A place that is in use is asked for again now and then, whatever we think we know
WAIT = 1                    # second for another claim of the same member. It takes milliseconds, and the item's lock may take 3 more

    def claim(self, member_id: str, item_id: int, name: str, asked: str) -> str | None:
        """The name of the place, or None if all are in use. The same request has the same name, so it claims only once."""
        with self.people.writing() as db:
            db.execute(f"SET LOCAL lock_timeout = '{WAIT}s'")
            db.execute("SELECT id FROM members WHERE id = %s FOR NO KEY UPDATE", [member_id])       # one claim at a time for each member
            [others] = db.execute("SELECT count(*) FROM places WHERE member_id = %s AND (item_id, name) <> (%s, %s)",
                                  (member_id, item_id, name)).fetchone().values()
            if free := others < MOST_BORROWINGS:
                db.execute("INSERT INTO places VALUES (%s, %s, %s, %s, now() + make_interval(secs => %s))"
                           " ON CONFLICT (item_id, name) DO UPDATE SET ask_at = excluded.ask_at", (item_id, name, member_id, asked, CLAIMED))
        note("place", claimed=free, others=others)
        return name if free else None
```

Things worth noticing:

1. **The lock is on the member, not on the places.** Twenty phones of Ben come one after the other, and the count that each one reads is true until its commit. Cal does not notice, because he has a row of his own. If Ben asks for five things in the same second, a claim that will be refused in the shard counts as well for a moment, so he can end up with two and has to press again. In our test with twenty phones, this happened in 80 of 1,000 rounds.
2. **It counts the *others*.** If the same request comes again, its own place does not count against it. Without this, a repeat of the third booking would be refused.
3. **`ask_at` is in the future from the first moment.** So there is no place that nobody will ever ask for. Writing this down *before* the risky step is what makes the rest possible.
4. **The waits must fit.** The door gives up after 5 seconds (Challenge 16). One second here and three for the item's lock are four.

#### `desk.py`: the desk cannot count, so it is told

```python
    def _check_place(self, place: str | None, who_has: str) -> None:
        if place is None:
            raise Refused(f"{who_has} {MOST_BORROWINGS} open borrowings, the most at one time.")

    def is_open(self, r: Reservation) -> bool:
        """An open borrowing: Confirmed, or collected and its loan not closed. Both together count as one."""
        return r.state is ReservationState.CONFIRMED or bool(self.open_loan and self.open_loan.reservation_id == r.id)

    @property
    def places(self) -> set[str]:
        """The places that the open borrowings of this item have."""
        return {r.place for r in self.reservations if r.place and self.is_open(r)}
```

`borrow_now` and `approve` have one more parameter, `place`, and call `_check_place` last. `None` says that there was none left. The desk still knows nothing of other items or of databases, and still says yes or no. When a borrowing ends, it has always known.

#### `api.py` and `catalog.py`: the three commits

```python
    def confirm(change: Change, code: str, body: Body | None, borrower: str | None, act: Callable[[LendingDesk, str | None], Any]) -> Response:
        """A change that may confirm a reservation. First a place for the borrower, in people. Then the decision, in the shard."""
        place = borrower and catalog.places.claim(borrower, item_number(code), f"{change.who} {change.key}", asked(change, body))
        return decide(change, code, body, lambda desk: act(desk, place), place)
```

`decide` is the function that has made every change since Challenge 4. It has two new lines after its `with` block, so after the commit. The other half is in `Catalog.desk`, through which every change of an item goes. It compares the places before and after:

```python
        if place and place not in desk.places:      # in decide: it was not needed after all
            catalog.give_back(item_number(code), [place])
        ...
        if ended := in_use - desk.places:           # in Catalog.desk
            self.give_back(item_id, ended)
```

1. **There is no list of endings here.** Cancelled, expired, settled, lost: whatever ends a borrowing, the difference shows it. An ending that somebody invents next year will show, too.
2. **The answer does not wait for a give-back that fails.** If `people` is away at that moment, `give_back` notes it in the log and Ben gets his answer. The workflow does the rest.
3. **Before we claim, we ask the shard** whether the item exists, or, for an approval, who is waiting. So if a shard is away, the request fails before it takes a place.

#### `workflow.py`: one step

```python
def step_of(desk: LendingDesk, r: Reservation) -> Step:
    """The records say it, not our memory. So a step that runs twice, or late, or after others, finds the right one."""
    if r.state is ReservationState.PENDING:
        return Step.APPROVAL
    if r.state is ReservationState.CONFIRMED:
        return Step.PICKUP
    if desk.is_open(r):
        loan = desk.open_loan
        return {LoanState.RETURN_CLAIMED: Step.ANSWER, LoanState.DISPUTED: Step.OPERATOR}.get(
            loan.state, Step.LATE_RETURN if loan.is_overdue(desk.clock.now()) else Step.RETURN)
    return Step.GIVE_BACK if r.place else Step.FINISHED         # one that was never confirmed had no place

    def advance(self, item_id: int) -> None:
        """One step for every process of this item."""
        with self.catalog.desk(f"EQ-{item_id}") as desk:            # applies deadlines, gives reminders and sets the next look, as always
            for r in desk.reservations:
                ...
                if desk.steps.get(r.id) != Step.FINISHED:
                    desk.steps[r.id] = step_of(desk, r)
            in_use = {r.place: r.borrower_id for r in desk.reservations if desk.is_open(r)}
            ending = {r.id: r.place for r in desk.reservations if desk.steps[r.id] == Step.GIVE_BACK}
        ...
        if in_use:
            self.places.hold(item_id, in_use)
        if ending:                                                  # the note says so already. If we stop here, whoever comes next goes on
            self.places.give_back(item_id, ending.values())
            with self.catalog.shards.writing(item_id) as db:
                db.execute("UPDATE processes SET step = %s WHERE item_id = %s AND id = ANY(%s)", (Step.FINISHED, item_id, list(ending)))
```

1. **First note what you are going to do, then do it, then note that it is done.** `gives the place back` is saved before the place goes, and `finished` after it. Whoever finds the first note without the second does it again, and twice is harmless.
2. **All reservations of an item move together.** They share one lock and one desk, so one by one would only cost more.
3. **The reader and the workers call the same function.** `reader.py workflow` calls it for each item of its events, and `worker.py` for each `look`. Its body for this job is now one line.

#### `workflow.py`: what became of a place?

```python
    def settle(self, claim: dict) -> None:
        """What became of this place? Only the shard knows, and only under the lock of the item is its answer final."""
        name, item_id = claim["name"], claim["item_id"]
        who, key = name.split(" ", 1)
        with self.catalog.desk(f"EQ-{item_id}") as desk:
            in_use = name in desk.places
            if not in_use and (who, key) not in desk.first_results:             # the booking never came. This answer is now its first one, so it cannot come any more
                desk.first_results[who, key] = FirstResult(claim["asked"], TOO_LATE)
        note("settled", item=f"EQ-{item_id}", in_use=in_use)
        if in_use:
            self.places.hold(item_id, {name: claim["member_id"]})
        else:
            self.places.give_back(item_id, [name])
```

`places` keeps the request word for word in `asked`, because the desk compares it when a key comes again. If Ben really gets this answer, it says: `ResourceHub stopped in the middle of this, and nothing was booked. Try again.`

After each round of jobs, a worker takes one place whose `ask_at` has passed. `take_due` moves `ask_at` on by 30 seconds first, so a second worker does not take the same one, and if this one dies, the next one gets it. That is the lease of Challenge 14, without a new queue.

#### `app.js`: say it, and leave the button on

One new question, `GET /api/places`, answers `{"used": 2, "most": 3}`. Two screens ask it, together with their first question, so nobody waits longer:

```js
// How many of the three places this person uses, or null if nobody can say it now. It is an extra, so no screen fails without it.
const askPlaces = () => get("/api/places").catch(() => null);
const allUsed = places => places && places.used >= places.most;
```

It would be easy to switch *Borrow now* off at three. We do not, for the number on the screen is as old as the screen. Ben may have cancelled something on his phone a minute ago. Then a button that is off would be wrong, and he could do nothing about it. A button that is on can only lead to a refusal, and the refusal is true. So the page informs, and the server decides (BR-14). *Send request* has another reason to stay on: a request needs no place.

A refusal can have many reasons: the time is taken, the item was paused, a program died in the middle. Only for one of them does it help to go to My borrowing. The page could look for words in the sentence, but then nobody could change the sentence any more. It asks for the number again:

```js
      if (kind === "Borrow now" && refusal.status === 409) {    // is it because of the places? The number knows, and nobody has to read the sentence
        const places = await askPlaces();
        tellPlaces(places);
        if (allUsed(places)) refusal.way = link("borrowing", "Go to My borrowing");
      }
```

`tellPlaces` also corrects what Reserve says, if a place went or came while the page was open. My borrowing and Reserve now ask two questions each, and a refused *Borrow now* one more. All other screens ask as much as before. A quick person makes about 80 requests in 10 seconds, and the limit is 100.

"Your place is free" is said from the state of the loan. If `people` is away at that moment, the place itself comes back a few seconds later.

### Build order

1. Copy `challenge-17-lending-desk` to `challenge-18-lending-desk`. Write the test in which one member with twenty phones borrows from both shards. It fails: he gets everything.
2. Add `places` and `claim`. Give the desk its parameter, and write `confirm`. The test passes, but every place that is given up is lost.
3. Give places back, after a refusal and in `Catalog.desk`. Now cancelling helps.
4. Kill a copy at every statement of a booking. Write the simple version of `settle`, which only looks and deletes. Then freeze a copy instead of killing it, and see the fourth borrowing. Write "no" into the shard first.
5. Add `processes` and `step_of`, and follow one loan through all its steps with a clock that you move.
6. Let `worker.py` call `advance`, and add the reader `workflow`. Stop them at every step.
7. Show the number on My borrowing and Reserve, and give the refusals their link. Then take the number away, and see that both screens still work.
8. Write `add_workflow.py`, run it on data from Challenge 17, and add the container. Kill everything at random while people borrow.

## Run It

If you have data from Challenge 17, stop the product and give every open reservation its process and its place first:

```
$ docker compose build
$ docker compose up -d --wait people shard1 shard2 cache
$ docker compose run --rm --no-deps --entrypoint python a /app/add_workflow.py
5 processes, 4 places in use
```

In this run all four places were Ben's, from the time before the rule. He keeps them, and My borrowing says `4 of 3 places used.` Then start everything. Without old data, this is all you need:

```
$ docker compose up --build -d --wait
```

**Three, and not four.** In the browser, Ana lists a ladder (EQ-1003), a kayak (EQ-1004) and a projector (EQ-1005), and opens them and the drill for borrow now. Ben borrows the kayak, the projector and the drill, and My borrowing says `3 of 3 places used.` He tries the ladder, too, and is refused, with a link to My borrowing. Then he asks for the ladder for Saturday, 2 to 5 PM. That is Pending. Ana wants to approve it, and reads that the borrower already has three. The request stays in her list. How far is everybody?

```
$ docker compose exec workflow python /app/workflow.py
waits for the approval                          1
waits for the pickup                            3
places in use                                   3   by 1 member
Every open borrowing has its place, and no place is left over
$ docker compose exec shard2 psql -U resourcehub -c "SELECT item_id, id, step FROM processes"
 item_id | id  |          step
---------+-----+------------------------
    1001 | R-1 | waits for the pickup
    1003 | R-1 | waits for the approval
    1005 | R-1 | waits for the pickup
```

The kayak is not in this list, because EQ-1004 lives in shard 1. Now Ben cancels it, and Ana presses *Approve* again: Confirmed. The log shows a booking and its two commits. (Take an ID from your own log.)

```
$ docker compose exec a python /app/explain.py a.log b.log c.log 9900b349253ed666
Request 9900b349253ed666 at b, Dec 25, 2026, 06:55:07
      ...
      8.6 ms  got a connection to people and began a transaction
     10.9 ms  asked the database to commit
     11.6 ms  committed, 1 row
     11.6 ms  the borrower has 2 other places in use, so claimed one
     12.1 ms  got a connection to shard 2 and began a transaction
      ...
     18.0 ms  decided: R-1 is Confirmed
     25.6 ms  asked the database to commit
     26.3 ms  committed, 5 rows
     30.4 ms  answered 200
```

**A copy that died at the worst moment.** You will not hit the moment between the two commits by hand. But you can write what such a copy leaves behind: a place for the kayak, and no booking. (Let Ben cancel the projector first, so that he has two.)

```
$ docker compose exec people psql -U resourcehub -c "INSERT INTO places
      VALUES (1004, 'M-102 dead', 'M-102', 'POST ...', now() + interval '30 seconds')"
```

My borrowing says 3 of 3. Half a minute later it says 2 of 3. Look for `settled` in the logs of the workers, and let one tell you why:

```
$ docker compose exec a python /app/explain.py worker1.log worker2.log eddcc1faf91591e9
Request eddcc1faf91591e9 at worker1, Dec 25, 2026, 06:55:56
      0.4 ms  got a connection to shard 1 and began a transaction
      ...
      9.8 ms  committed, 1 row
     12.6 ms  asked EQ-1004 about a place: nobody has it, and nobody can take it any more
     15.1 ms  got a connection to people and began a transaction
      ...
     16.7 ms  committed, 1 row
     16.8 ms  gave 1 place back
```

First the shard, then `people`. The one row in the first commit is the "no".

**Without Kafka.** `docker compose stop kafka workflow`. Cal asks for the projector for Saturday, 2 to 5 PM, and Ana approves. No event of this gets through, and no process knows of it. Now move the clock by one day and three hours, and look at Cal's notifications: `Reminder: pickup is near` is there, at 1 PM on Saturday. But `Reservation confirmed` is not, because that notice is made from an event. It comes when you start both containers again. `workflow.py` says at every moment that all places are right.

### What did it cost?

A booking now waits for one more commit, and after a refusal its place has to go back, too. We ran `twice.py` with 300 rounds against both challenges, twice each, in turns: three people want the same drill, and each round has one winner. This is the time until they are told yes or no, on one computer with 4 cores. Your numbers will differ.

| | 17: median | 95% | 18: median | 95% |
|---|---|---|---|---|
| Nobody else is there | 20 and 25 ms | 41 and 49 ms | 25 and 30 ms | 45 and 56 ms |
| 60 others search | 30 and 30 ms | 74 and 70 ms | 36 and 39 ms | 77 and 86 ms |
| 60 others search, and mail, cache, replicas and views are frozen (in 18 `workflow`, too) | 28 and 28 ms | 59 and 63 ms | 33 and 30 ms | 69 and 64 ms |

So the rule costs about 5 ms, and QR-04 with its 500 ms is far away. In none of these runs was a drill promised twice, or a confirmation lost.

## Done When

The PRD's check is: **The process is stopped at every step, and each reservation still finishes or is cleanly undone.**

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The table of times above is a separate measurement, and it is not part of the saved run.

| Area | Test |
|---|---|
| Stopped at every step | five stories of a loan: in time, late and disputed, missed, lost, taken back. In each, a program is stopped once around every commit and at the start of every transaction that saves something, 1,196 stops in all. Each time, records, history, reminders and places end up exactly as without a stop |
| Random stops | 10 random weeks of six items: missed pickups, late returns, disputes, losses, retirement. About every fiftieth step, a program ends in the middle. At the end every reservation is finished, no reminder came twice, and all places are back |
| A booking, killed at every point | a real copy is killed before each statement and around each commit, at 195 points for borrow now, borrow a taken item, approve and cancel. Afterwards Ben can fill up to three again, and never to four |
| The same, but frozen | the copy sleeps, its place is taken back, others use it, and then it wakes up. For borrow now and for approving. With the simple `settle` this test finds four open borrowings, with ours three |
| Twenty phones of one member | 1,000 rounds for items in both shards, while their buckets move. Never more than three |
| One loan on the clock | the steps and reminders of architecture diagram 11, at their times. (Here Ben is five minutes early.) |
| Without Kafka | a reservation requested, approved and collected meanwhile gets its deadlines and reminders on time |
| Events twice, late, in another order | nothing changes |
| No program at all | an expired request cannot be approved, and the desk frees the place of a missed pickup (BR-08) |
| More than three from Challenge 17 | they stay, and there is no new one before two are left |
| `people` away while a borrowing ends | Ben gets his answer, and the place comes back later |
| The tool | finds a missing place and one too many, and mends both |
| In containers | ten people grab five drills each at the same moment, eight times, while each program and each database is killed at least once. Each time, each of them got three. In the end 240 processes were finished, and no place was left over |
| Bookings | QR-04 with mail, cache, replicas and views frozen one by one, and all of them together with `workflow` |
| What a person reads | in Chrome, on a phone. With three places used, *Send request* works and *Borrow now* is refused with a link to My borrowing. After one is cancelled it works. An approval that is refused leaves the request with its buttons. Without the number, both screens work and say nothing of it |

**Every earlier test still passes.** Changed openly: tests in which one member borrows more than three things now cancel in between, or use more members. Approving opens a transaction in `people` too, and so does the end of a loan. And a reminder can now also come with an event, because the workflow opens the desk for it.

**Two tests are patient on purpose.** Twenty phones race for places, and in containers everything is killed while people borrow. In both, a slow computer can lead to something that is not a fault. A cancellation can be told "try again" (503), and then the borrowing is still there in the next round: the first test counts this as late. A borrowing can be told "try again" too, and its place then stays claimed until a worker has asked. No worker runs in the first test, so it does that work itself, as a worker would half a minute later. And a move can break off halfway, with a drill in neither shard: the first test then runs it again before it counts, as `move_items.py` tells you to. Another test breaks a move off on purpose, and sees that the hidden borrowing keeps its place. A program that starts in the very second in which `people` is dead ends at once: the second test reads in its log that this was the reason, and starts it again. What they check about the places is as strict as before: never more than three, and none left over.

## What's Missing

- **One announcer, and nothing makes sure of it.** If it stops, processes move on by the clock only, views and notices stand still, and nobody notices but you. If two run, events come twice. That does no harm here, because every reader expects it. Challenge 19 chooses one announcer, and replaces it when it stops.
- **For half a minute, a place can be lost.** If a copy dies right after the claim, or a shard does not answer in time, Ben has one place too few until a worker has asked. If the shard is away, he waits until it is back, because nobody else can answer.
- **Nobody is alarmed** when `workflow.py` finds something wrong, or when a process waits for an operator. You have to look. No challenge covers this.

## Notes

- **A long process is a row, not a thread.** A thread remembers where it is, until it dies. A row remembers it as long as the database lives.
- **Ask what is true, not what you were doing.** Every step of ours could be the first one of a program that has just started. That is why we did not have to write a word about restarting.
- **Claim first, promise second.** When two commits cannot be one, put the one first that you can take back without hurting anybody.
- **Events are quick, clocks are sure.** Each covers the weakness of the other: an event can be late, and a clock does not know that something has just happened.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| **Two-phase commit** | both databases change together | locks in two databases that wait for a program that may be dead |
| **An engine for workflows,** such as Temporal | you write the process as one function with "wait 24 hours" in it, and the engine remembers the line. Retries, timers and a screen with all processes are ready | one more server with its own database, for one kind of process with eight steps. We have timers, retries and events already. With twenty kinds of processes, take the engine |
| **Choreography:** each reader reacts to events, and nobody holds the story | no part in the middle | "how far is R-1?" has no answer, and what nobody reacts to is forgotten. With a process that has a name and a row, we can ask and we can mend. This is **orchestration** |
| Counting in the view `borrowings` | the view is there already | it is a moment old, and three phones are faster than that (BR-14) |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `places` in `people` | Borrowing counts: "The limit of three open borrowings (FR-18) counts across items" | this is its final form |
| `workflow`, `processes` and the job `look` | Reservation workflow: "one long process that survives a stop at any step" | this is its final form |
| `builder`, `notifier` | Event consumers | this is their final form |
| One announcer that you start by hand | Leader election for the event relay | 19 |

### Phase 4 is complete

It began with a product that ran in three copies on one database. Challenge 12 added replicas for reading, and 13 split the items over two shards, so that no database has to hold everything. In 14, work that can wait moved to workers, and in 15 every change became an event that others can react to. Then came the care for bad days: 16 lets a slow part fail without taking the others along. 17 made the lists ready before anybody asks. And 18 follows each reservation to its end. This is milestone **M5, Resilient**: "Slow or failed parts don't stop borrowing. Release 2 meets every requirement here."

Does it? Here is every requirement of the PRD, and the challenge in which it first worked:

| Requirement | Challenge |
|---|---|
| **FR-01, FR-02** account, sign-in, profile | 4 |
| **FR-03** lend and borrow with one account | 2 |
| **FR-04 to FR-06** listing, a code for each unit, windows and blocks | 1 |
| **FR-07, FR-08** borrow now on or off; edit, pause, retire | 2 |
| **FR-09, FR-10** search; item page with calendar and next free slot | 4, faster in 7 and 17 |
| **FR-11** lists page by page | 7 |
| **FR-12 to FR-15** borrow now, book for later, withdraw and cancel, expire | 2, by jobs since 14 |
| **FR-16** the next free time after a refusal | 3 |
| **FR-17** the same request twice | 4 |
| **FR-18** three open borrowings | 18 |
| **FR-19 to FR-23** pickup code, condition checks, who has it, return, inspection | 2 |
| **FR-24** damage and loss, both accounts kept | 2 |
| **FR-25** notifications and reminders in the app | 4, from events since 15 |
| **FR-26** email | 14 |
| **FR-27** past lending and borrowing, history of an item | 4 |
| **QR-01** no double booking, in any test | 3, and again in 10 with three copies |
| **QR-02** nothing confirmed is lost in a crash | 5 |
| **QR-03** 95% of searches under 300 ms | 8 with 100 people, 17 with 200 |
| **QR-04** 95% of confirmations under 500 ms | 8, and with a part that hangs 16 |
| **QR-05** a change shows in search within 5 seconds | 11 and 17 |
| **QR-06** borrowing works when another part is down | 11, 14, 16 |
| **QR-07** phone and desktop | 4 |

**What is not there.** Two things, plainly:

- **The public demo.** The PRD wants a private sandbox for each visitor, reset on a schedule, with situations to trigger. We have one demo that everybody shares, with a clock you can move.
- **Going online.** Release 1 and Release 2 "go live" in the PRD. Ours runs on your computer. It has no address, no HTTPS, no backups that are tested, and no mail service that delivers.

Challenges 19 and 20 are optional. They look at how machines agree on something, and add no requirement. What members see is finished here.
