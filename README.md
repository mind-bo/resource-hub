# Challenge 17 — CQRS

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,279 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-16-timeouts-circuit-breakers`. Next: `challenge-18-workflow-orchestration`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

A member opens the list of items and asks: what is free on Saturday from 2 to 5 PM? No table in the shards has that answer. There are windows, blocks, reservations and loans. For each item, the database puts them together and works out whether the time is free. Then it does the same for the next item.

If many items are free, it stops after 20. If none is, it has to look at all of them. Challenge 7 measured this and left it open. Now two shards share the work, and 200 people use a catalog of 100,000 items. We ran `check.py` against Challenge 16:

| Challenge 16, 100,000 items | 100 people | 200 people | 400 people |
|---|---|---|---|
| 95% of searches (target 300 ms) | 118 ms | **301 ms, missed** | **479 ms, missed** |
| A time when nothing is free, 95% | 405 ms | 743 ms | 1,886 ms |
| Searches that were told to try again | none | 1 in 125 | **every second one** |

The machine, not the code, sets the exact point where it breaks. On another day, the same script at 200 people gave 741 ms, and one search in four was refused. The reason is always the same: **we work the answer out when somebody asks, again and again, although it changes only when somebody books.**

More replicas would share this work, and not make it less. An index does not help either, because the answer is in no row. So we turn it round: work it out once, when something changes, and keep it ready.

## Product

A member sees the same screens, the same lists in the same order, and the same messages. The lists come sooner. Whoever changed something sees it at once, and everybody else a moment later, as before.

Two things are new on the screen:

- **Seven days for each result on Explore.** Seven small bars show when the item is free, taken, kept by the owner or not offered, and a sentence says it in words: "Friday, January 8: not offered. Next free day: Sat, Jan 9." The days begin with today, or with the pickup day of a search. Until now you had to open each item to see this.
- **A sentence where something is missing.** My borrowing can now show a reservation while the database with its pickup code is away. Then the row says: "The pickup code and the address cannot be reached right now." with a button to try again.

For you, there are two tools:

| Command | What it does |
|---|---|
| `python rebuild_views.py` | throws all views away, makes them again from the events in Kafka, and compares them with the shards. People go on meanwhile |
| `python rebuild_views.py --compare` | only compares. If a line is wrong, it names the item, and nobody reads the views until they are made again |
| `python fresh.py` | changes things as one person, and measures how long it takes until another one sees it |

`rebuild_views.py` takes the place of `rebuild_history.py`. The reader `history` is now called `builder`.

### The strict rules

1. **A view decides nothing.** A booking is checked at the desk in its shard, as always. A view may be a moment old, and then the desk refuses (BR-14).
2. **A view can be thrown away** at any moment, all of it or a part, by the tool or by accident. People go on seeing right answers.
3. **A view that is not complete is not read.** Not half of it either.
4. **Your own change is in your next list.** Everybody else sees it within 5 seconds.
5. **An older line never takes the place of a newer one,** however late it comes.
6. **What time alone changes is right without an event** in the lists of those it concerns: a loan is overdue one second after it was due.
7. **No view holds a pickup code, an address or a name.** Whoever reads the views learns what is lent, and not where to fetch it.
8. **The seven days say when, and never who.** They hold no number of a reservation, not even for the owner.

### What this delivers

The rest of **QR-05**: a change shows in search in under 5 seconds. Challenge 11 had the cache's half. **QR-03**, 95% of searches under 300 ms, holds for more people than before. Search and item page (**FR-09**, **FR-10**), paging without repeats or gaps (**FR-11**) and the next free time after a refusal (**FR-16**) must work as before. So must **BR-14**, and with it the PRD's row "Search shows a slot that has just gone: refuses it at confirmation". It is one more step to milestone M5.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). Keep one question in mind: who may be a moment late here, and who may not?

### Run-time — What's Actually Happening

![Ana approves R-1. Her request goes through the door to container a, where changing something means the desk of one item and one transaction in its shard. A green arrow leads to shard2, which now holds R-1 as Confirmed, and the event. She gets "200 Confirmed", and her commit knows nothing of the views. Steps 2 and 3: the announcer takes the event out of the shard to Kafka, and the builder reads "EQ-1001 has changed". Step 4: the builder asks shard2. Step 5: it writes ready lines into the new container views, a Postgres with the tables items, free and borrowings, and history, which was in people until now. Step 6: Cal searches for a time, and gets a list without the drill. Container a has a yellow box for reading a list: has this member done something that is not in the views yet? No: the ready line. Yes, or the views are away, or a deadline has passed since: ask the shards, as until now. Codes and addresses always come from the shard. People, both shards with their replicas, cache, mail, the workers and the notifier are carried over. At the bottom: the write side is shaped by the rules, the read side by the screen.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

Until now, one set of tables served two purposes. For **deciding**, each fact should be there once, with a lock around everything that belongs to one item. For **reading**, the answer should lie there as the screen wants it. No table is good at both. So we keep two, and this has a name: **CQRS**, Command Query Responsibility Segregation. A command changes something, a query asks for something, and each gets a data model of its own. That is all it means.

People often think that CQRS needs a new way to save things: only events, and no tables with the current state. That is **event sourcing**, and it is another idea. Our shards keep their tables, and they remain the truth.

A **view** is what the read side keeps: lines made from the truth, ready to be shown. We need five of them, and three tables hold them:

| Table in `views` | One line is | Serves |
|---|---|---|
| `items` | an item, with all that a line of a list shows | search, My equipment |
| `free` | a period in which an item is free | search by time, next free slot |
| `borrowings` | an open request, reservation or loan | My borrowing, Incoming requests |

A fourth table, `history`, is not new. It is the activity history of Challenge 15, which was made from events in the same way. It has moved from `people` to `views`.

`free` is the one that removes the slow search. The drill is open on Saturday from 9 AM to 6 PM, and Ben has it from 2 to 5 PM:

```
item_id | during
--------+----------------------------------
   1001 | Sat  9:00 AM to  1:30 PM           (30 minutes before 2 PM, for the inspection)
   1001 | Sat  5:30 PM to  6:00 PM           (30 minutes after 5 PM, for the same reason)
```

All rules about time are in these two lines already. A borrowing needs half an hour for the inspection before the next one begins, so the first period ends at 1:30. Now "is it free from 10 to 12?" is only: does one of these periods contain it? The database has an index for exactly this, and if no period fits, it knows after a look at the index and reads no item at all. (Saturday 5:30 to 6:00 is free, but no booking is that short. The program refuses less than an hour before it asks.)

One rule is easy to get wrong here. If one window ends at noon and the next one begins at noon, these are two lines and not one, because a borrowing must fit into *one* window (BR-06).

**What do we pay for ready lines?** The same fact is now in several places, and the copies can be wrong. So each line carries a number that says how old it is, and a tool can throw everything away and make it again.

#### Process

One process is new, the **builder**. It takes the place of the reader `history`.

![One change, and the two sides of the product. Left, the write side, shaped by the rules: Ana approves, and in one transaction shard2 turns R-1 from Pending to Confirmed and writes activity number 4 with its event. Each fact is there once, and one lock guards the item. Good for deciding, bad for "who is free on Saturday?", which is worked out item by item. Right, the read side, shaped by the screens: views holds an item with all that a line shows, free on Saturday from 9:00 to 13:30 and from 17:30 to 18:00, R-1 Confirmed for Ben, and the history. The same fact is there several times, each time as one screen wants it. Good for reading, bad for deciding, because it is a moment old. Cal asks who is free from 2 to 5 PM, and the drill is not in his list. Between the two sides, the builder reads the event. It asks the shard how EQ-1001 is now, writes the lines with the number 4, never an older number over a newer one, gives the searches in the cache a new version, and notes that the event has arrived. Below: Ana opens her lists before the builder is done. She has caused 12 events, and 11 have arrived. One is missing, so the shards answer her, slower and always right. A moment later it is 12 and 12, and the views answer her too. Cal has caused nothing, so he never waits.](./concept.png)

1. Ana approves. One transaction in one shard, as always. Her commit knows nothing of views.
2. The announcer takes the event to Kafka, and the builder reads it: *EQ-1001 has changed, and that was number 4*.
3. The builder **asks the shard** how the drill is now. It does not try to work this out from the event.
4. It writes all lines of this item in one transaction, with the number of the last activity entry. If the lines that are there have a higher number, it leaves them alone.
5. It gives the searches in the cache a new version. Until Challenge 16 the copy did this right after its commit. Now that would be too early: somebody could search in between, find old lines, and keep them under the new version.
6. Last, it adds the event to `history`. The history is also our list of what has arrived.

**Why ask, when the event has just told us something?** An event says who did what. It does not hold the calendar, and events from Challenge 15 will never hold more than they do. By asking, one short rule covers all 18 kinds of events. If an event comes twice, we ask twice and write the same. If ten events of one item come together, we ask once. If they come late, we write what is true now, which is better than what was true then.

The usual alternative is an event that carries the whole state of the item. The builder would never have to ask, so it could work while the shard is away, and the shard would have less to do. But every private field would go through Kafka and stay there for good. A choice made here: ask.

**Who may see an old line?** Everybody has seen lists that are a moment old since Challenge 11. Only your own change must be there. The question for this is the one of Challenge 15, now for every list: how many events has Ana caused in the shards, and how many of hers have arrived in the views? Equal, and the views may answer. If one is missing, the shards answer, in the way of Challenge 16, with replicas and all.

This has one odd effect. Right after your own change, the shards show you the news of others too. A moment later the views answer you again, and they may not have that news yet. So something can appear, go away, and come back, all within the 5 seconds. We measure until it is there to stay.

To let the shards answer is our **old way**, and it is also the way out of all other trouble:

| What happened | Who answers |
|---|---|
| Nothing | the views |
| Your own change has not arrived yet | the shards, for you only |
| `views` is away, or silent | the shards. After half a second, a breaker tells everybody at once |
| The views are being made again | the shards |
| A deadline has passed since a line was written | the shards, for this list |
| A shard is away | the views, with the note that something may be missing: nobody can say what you did there |

So we did not have to write a third way, and none of the old code went away. That is the price: two ways to answer the same question, and a test that they always say the same.

**What about time?** Some things change without anybody doing anything. A loan becomes overdue. A request runs out after 24 hours. No event comes in that second. So every item in the views has a `good_until`: the next moment at which time alone changes something. If it has passed, My borrowing, My equipment, Incoming requests and the next free slot ask the desk. A search does not. It would have to check thousands of items for this, and there is no harm in waiting: a worker saves the deadline within a second or so, that is an event, and the builder corrects the line. What somebody books meanwhile is decided at the desk in any case.

**What is not in the views?** The pickup code and the address. My borrowing takes the ready lines, and then asks the shard for what is missing in a few of them: the code and the address of a Confirmed reservation, and the address of an open loan, because the borrower has to know where to bring the item back. The shard checks once more who is asking. Names are missing too, because a member can change a name without any event about an item. The views hold `M-102`, and the name is looked up when somebody reads.

**The share for searches stays, and so does its size of 5.** We tried other sizes with 400 people. With 5 places, 1.8% of all searches were told to try again. With 10, 2 in 10,000 were, and without a share, none. So the views alone do not need it. But if `views` is away, each search is as heavy as in Challenge 16, and then the share protects the bookings. One size for both cases is enough. At 200 people no search was refused.

#### Infrastructure

```
   change                                                              read
     │                                                                  │
     ▼                                                                  ▼
┌─────────┐   ┌─────────────────┐                               ┌───────────────┐
│ a, b, c │──►│ shard1, shard2  │◄──── only if the views ───────│    a, b, c    │
└─────────┘   │  the truth      │      may not answer           └───────┬───────┘
              └──┬───────────▲──┘      (first their replicas)           │
          events │           │ "how is it now?"                         │
                 ▼           │                                          ▼
           ┌───────────┐   ┌─┴───────┐   ready lines            ┌───────────────┐
           │ announcer │   │ builder ├─────────────────────────►│     views     │
           └─────┬─────┘   └─▲───────┘                          │ items    free │
                 │  ┌───────┐│                                  │ borrowings    │
                 └─►│ kafka ├┘                                  │ history       │
                    └───────┘                                   └───────────────┘
```

**Infrastructure** grows by one container, from 17 to 18, and **data** by three tables. **Process** stays the same in number.

- **Why a Postgres of its own?** The tables could lie in `people`. But then a hundred searches would work on the processor that every sign-in and every request needs. And something that you want to throw away should not lie beside something that you must never lose.
- **Why one builder,** and not one for the views and one for the history? We count arrived events in the history. With one program that writes the lines first and the history last, one number is enough for all lists. With two programs, one could be late while the other says "all here". The architecture draws them as two. One program is a choice made here.
- **What do the replicas still do?** Past lending comes from them, and so does the whole old way. Their work fell from 88 seconds of processor time to 2 in our measurement below. In a new product you might not start them. Here they carry the searches while the views are away.

### Compile-Time — How to Implement It

The run-time asks for: the tables, one function that turns a desk into lines, one that says when an item is free, a class that reads, and a rule for who may answer. `desk.py`, `models.py`, `catalog.py`, `shards.py`, `worker.py`, `announcer.py` and `notifier.py` stay as they are, line for line. So does `web/`, but for one sentence and a strip of seven days on Explore.

#### `read_views.py`: when is it free?

```python
def free_periods(desk: LendingDesk, at: datetime) -> Iterator[tuple[datetime, datetime]]:
    """What is left of each window without the owner's blocks and the promised times. A borrowing also needs its buffer before the next
    promise, so each free period ends that much earlier. Then a time is free if one of these periods holds it, and that is all to ask."""
    taken = sorted([(p.start, p.end) for p in desk.availability if p.kind is PeriodKind.OWNER_BLOCK]
                   + [(r.start - desk.rules.inspection_buffer, r.blocked_until) for r in desk.reservations if r.blocks_calendar])
    for window in desk.availability:
        if window.kind is PeriodKind.WINDOW and window.end > at:
            begin = window.start
            for start, end in [*taken, (window.end, window.end)]:
                if begin < (until := min(start, window.end)) and until > at:
                    yield begin, until
                begin = max(begin, end)
```

Things worth noticing:

1. **This is a second way to say what `desk.py` says already.** Two versions of a rule drift apart, so a test must hold them together: 3,000 random calendars, with eight questions each, and the desk has to give the same answer every time. Take the buffer out, or join two windows that touch, and the test fails.
2. **It never decides.** If it were wrong, a list would be wrong. No slot would be promised twice.

#### `builder.py`: from a desk to lines

```python
class Builder:
    def take(self, events: Sequence[Event]) -> None:
        """First the lines, then the cache, and last the note that these events are here. So whoever finds the note finds the lines too."""
        self.views.replace(self.rows({event.item_id for event in events}))      # ten events of one item cost one question
        self.recent.searches_changed()
        self.history.add(events)

def lines_of(desk: LendingDesk) -> Rows:
    """The desk as its last event left it. So the same events give the same lines, whether we look now or make the views again in a year."""
    item, at = desk.item, desk.activity[-1].at
    ...
    return {
        "items": [{"item_id": item_id, "version": len(desk.activity), "good_until": text(good_until(desk, at)),
                   ...
                   "listed": item.state is not ItemState.RETIRED, "ready": desk.is_ready, "open_to_requests": desk.is_open_to_requests,
                   "line": IDS.item(desk, STRANGER), ...}],
        "free": [... for start, end in free_periods(desk, at)],
        "borrowings": [...]}
```

1. **The order in `take` is the whole protection.** Lines, cache, note. Turn it round, and Ana can read "12 of 12 have arrived" and get a list without her change. If the builder dies between two steps, Kafka gives it the same events again, and doing them twice does no harm.
2. **`"line": IDS.item(desk, STRANGER)`** is the method of Challenge 4 that has always made a line of the list, asked on behalf of a stranger. We did not write it again. So the views show what the shards would show, and nothing that a stranger may not see. A reservation has one thing that only the owner may know: how often a wrong pickup code was typed. The borrower reads the same line, so `lines_of` leaves it out, and the owner reads it on the page of the item.
3. **The lines do not depend on when we look.** `at` is the time of the last event, not the time now. Without this, a comparison would find a difference in every item that waits for a deadline.

#### `read_views.py` and `views.sql`: a number against old lines

```python
            newer = [row["item_id"] for row in db.execute(
                "INSERT INTO items SELECT * FROM jsonb_populate_recordset(NULL::items, %s) ORDER BY item_id ON CONFLICT (item_id) DO UPDATE SET "
                + ", ".join(f"{name} = excluded.{name}" for name in columns) + " WHERE items.version <= excluded.version RETURNING item_id",
                [json.dumps(rows["items"])])]
```

`free` and `borrowings` are then replaced for exactly the items in `newer`, in the same transaction. If a builder sleeps with its lines in hand and another one has done the work since, its old lines find a higher number and change nothing. This needs no lock across two databases.

The search is short, because the work has been done. Put together, a search by time looks like this, with the index that it uses:

```sql
CREATE INDEX free_by_time ON free USING gist (during);

SELECT item_id, owner_id, area_folded, line, calendar FROM items
WHERE listed AND item_id > %(last)s AND area_folded = %(near)s
  AND open_to_requests AND item_id IN (SELECT item_id FROM free WHERE time_zone = %(zone0)s AND during @> tstzrange(%(start0)s, %(end0)s) OR ...)
ORDER BY item_id LIMIT 21
```

1. **`TSTZRANGE` is a period as one value,** and `@>` means "contains". A usual index sorts values in a line, which does not help with periods that overlap. **GiST** is an index of Postgres for things with an extent, and it comes with every Postgres.
2. **The places for paging are those of the shards:** `near` or `far`, and the item's number. So a walk can take its first page from the views and its second from the shards, with no line twice and none missing (FR-11).
3. **A trap.** After five uses, psycopg prepares a statement, and Postgres may then keep one plan for all values. For a time when nothing is free, that plan read the whole table: 40 ms where 4 are enough. A search differs from call to call, so this one question is sent with `prepare=False`. You see this only if you repeat your measurement more than five times.

#### `read_views.py`: seven days, without the numbers

`items` has the calendar of each item, for My equipment. A search now selects this column too, and cuts seven days out of it:

```python
def week(row: dict, start: datetime | None, now: datetime) -> list[dict]:
    """Seven days of the calendar, from the day that was asked for or from today. When, and never which reservation: anybody may read this."""
    first = (start or now.astimezone(ZoneInfo(row["line"]["time_zone"]))).date()
    begin, end = first.isoformat(), (first + timedelta(days=7)).isoformat()
    return [{name: period[name] for name in ("what", "start", "end")} for period in row["calendar"]
            if period["start"] < end and period["end"] > begin and datetime.fromisoformat(period["end"]) > now]
```

1. **The calendar is kept as the owner sees it.** A taken time has the number of its reservation there, such as `R-1`. A stranger must not get it. So `week` does not take numbers away. It names the three things that may go out, and whatever somebody adds to the calendar later stays inside.
2. **Nobody gets more, not even the owner.** Then the answer is the same for everybody, and the cache may keep one for all.
3. **No new question, table or index.** The day is that of the item: "today" can be another day in Chicago than in Detroit.

A test takes 200 random steps, and compares the seven days of each item with the calendar on its own page.

#### `gather.py`: who may answer?

```python
    def _ready_made[T](self, who: str, ask: Callable[[], T | None]) -> tuple[T | None, bool]:
        """What the views say, or None if they may not answer for this member now. And is a shard away, so that we cannot know that?"""
        answer = caused = None
        try:
            there = self.history.count(who)             # first what has arrived, then what happened: so equal means that nothing is missing
            caused = self._caused_by(who)
            if caused in (there, None):
                answer = ask()
        except Unreachable:                             # away, or just being made
            pass
        note("views", ready=answer is not None)
        return answer, caused is None
```

Search, free, equipment, borrowing, requests and activity all go through this method, and each has its old way below it. The cache keeps only what the views say, because that is the same for everybody. An answer of the old way is made for one member and is not kept.

My equipment and My borrowing used to answer with everything that an item page shows. Now they answer with what their screens show.

#### `app.js`: what is missing is said

**A code that cannot be reached.** Take the shard with the drill away. In Challenge 16 the drill was then missing in My borrowing. Now the views still have the reservation, and only the code and the address are missing, because no view holds them. A row leaves out what is empty. So Ben would read "Confirmed", find no code, and not know why. The page now says it:

```js
// The code and the address are in no view. The database of the item gives them, and that one can be away while the rest of the row is here.
const notReached = what => msg("warn", "", `${what} cannot be reached right now.`,
  el("div", { class: "actions" }, el("button", { type: "button", class: "btn sec", onclick: () => draw(true) }, "Try again")));
```

The row of a loan uses it too, for the address to bring the item to.

**The seven days.** The bars are those of My equipment, drawn by `calendar.js`, which did not change. Below the name, the row says the first day in words, and the next one with free time. For a screen reader the strip is one sentence, and not seven times three small things. An item that takes no requests shows seven times "Not offered", whatever its calendar says, and the reason.

**When the shards answer, there is no strip.** A line has no `calendar` then, and the row stands without it. Above the list, the page says: "Free days are not shown at this moment. Each item has its calendar." Two other ways were possible, and we chose neither. The page could ask for each item: 20 more questions for one search, and the limit is 100 in 10 seconds. Or the shards could make the strip: they would open 20 desks for each search, and that is the work which this challenge takes away.

The strip is as old as the list. It helps you to choose. The page of the item and the desk decide.

#### `database.py`: thrown away while somebody reads

`rebuild_views.py` drops all tables and creates them again, in one transaction. A search asks two or three questions. If the tables went away between them, it could find new, empty ones, and say "nothing is free" with great confidence. So whoever uses the views first takes part:

```python
TAKE_PART = "LOCK TABLE counters IN ACCESS SHARE MODE"      # of views: many at once, but nobody while it starts again

    def start_again(self) -> None:
        """New and empty tables, in one step. Whoever is in the middle of something finishes first, and whoever comes finds the new ones."""
        with super().writing() as db:
            db.execute("LOCK TABLE counters")
            db.execute("DROP SCHEMA public CASCADE")
            db.execute("CREATE SCHEMA public")
            db.execute((HERE / self.schema).read_text())
```

The new tables come with a row that says `views are not complete`. Only a comparison without any difference removes it. A new and empty container has that row too, so a volume that somebody deletes does no harm: the shards answer until the views are made. The builder makes them by itself when it starts and finds that row.

`views` gets the short waits of a replica, half a second for a connection and two for an answer. Whoever has another way should not wait long for the first.

### Build order

1. Copy `challenge-16-lending-desk` to `challenge-17-lending-desk`. Let `check.py` also open My borrowing, and measure before you change anything.
2. Write `free_periods`, and compare it with the desk for thousands of random calendars. No database yet.
3. Write `views.sql` and `lines_of`. Test that old lines never replace new ones, and that no code, address or name gets into any line.
4. Write `ReadViews`: search, free, equipment, borrowing, requests. In a random test, let sometimes the views and sometimes the shards answer. Both must say what the desks say.
5. Give the reader `history` its new name and its new work. Kill it at every step.
6. Send every list through `_ready_made`. Stop the builder, and see that you still find your own change at once.
7. Write `rebuild_views.py`. Kill it at every statement, break a line by hand, and rebuild while people book.
8. Add the containers, measure again, and run `fresh.py`.

## Run It

```
$ REQUEST_LIMIT=1000000 docker compose up --build -d --wait --remove-orphans
```

`fresh.py` and `twice.py` ask faster than a person, so the limit for one person is high here. `--remove-orphans` takes the old container `history` away. If you have data from Challenge 16, the builder makes the views from Kafka before it does anything else. The table `history` in `people` is no longer used, and you may drop it.

**See the lines.** In the browser, Ana opens EQ-1001 on Saturday from 9 AM to 6 PM, Ben asks for 2 to 5 PM, and Ana approves. Then look into the views:

```
$ docker compose exec views psql -U resourcehub -c "SELECT item_id,
      lower(during) AT TIME ZONE 'America/Detroit' AS start,
      upper(during) AT TIME ZONE 'America/Detroit' AS until FROM free"
 item_id |        start        |        until
---------+---------------------+---------------------
    1001 | 2027-01-09 09:00:00 | 2027-01-09 13:30:00
    1001 | 2027-01-09 17:30:00 | 2027-01-09 18:00:00
```

Nobody computes anything when Cal searches now. For 10 AM to noon he finds the drill, and for 2 to 5 PM he finds nothing. The log shows where his answer came from. (Take the ID of a search from your own log.)

```
$ docker compose exec a python /app/explain.py a.log b.log c.log 964f20f110b9bf36
Request 964f20f110b9bf36 at b, Dec 25, 2026, 04:23:27
      0.1 ms  GET /api/items, with category, end, start
      5.8 ms  a thread took it: M-103 is signed in
     15.7 ms  no kept answer, so ask the database
     24.8 ms  the database found 0 lines
     25.4 ms  the views had it ready
     26.7 ms  answered 200
```

**Break a line by hand.** We delete what the views know about the free times of the drill:

```
$ docker compose exec views psql -U resourcehub -c "DELETE FROM free WHERE item_id = 1001"
DELETE 2
```

After four seconds the cache has forgotten too, and Cal no longer finds the drill for 10 AM to noon. **Nothing notices this by itself.** A wrong line stays wrong until the item changes again or somebody compares. No booking is in danger, but Ana loses a borrower. So compare:

```
$ docker compose exec builder python /app/rebuild_views.py --compare
WRONG for 1 items: EQ-1001. The shards answer now, until the views are made again
$ docker compose exec builder python /app/rebuild_views.py
Made from 5 events of 2 items in 1.1 s
2 items and 5 lines of history compared with the shards: all the same. 0 events are not announced yet
```

Cal finds the drill right after the first command, because the shards answer him. After the second, the views do.

**Take the views away.** `docker compose stop views`, and search again. The first searches at each copy take half a second longer, and then a breaker opens. The answers are the same, and the log says why:

```
      5.0 ms  the views are away, or miss something that this member did or that time changed, so ask the shards
     12.7 ms  the database found 0 lines
     13.2 ms  read from the replica of shard 1, which had everything
     22.3 ms  the database found 0 lines
     22.9 ms  read from the replica of shard 2, which had everything
     24.6 ms  answered 200
```

**How late are the others?** Start `views` again. `fresh.py` makes one change, asks as another member through the door until six answers in a row have it, and does so 20 times for each list. Here 60 others search meanwhile:

```
$ python fresh.py --searching 60
milliseconds until others see it    median     95%  longest   of 20
  My equipment                         282     330      331
  My borrowing                         170     258      268
  Incoming requests                    170     276      299
  next free slot                       134     321      334
  search                               151     335      343
QR-05, 5 seconds: met
```

Most of this is waiting. The announcer looks for new events every 0.2 seconds, and the builder needs about 10 ms once it has one. If you forget `REQUEST_LIMIT`, `fresh.py` stops and tells you so, because it would only measure its own waiting.

### What did it cost, and what did it buy?

We filled the shards with 100,000 items and a million past reservations, and ran `check.py` for a minute, on one computer with 4 cores. The same script ran against both challenges. Your numbers will differ.

| | 100 people: 16 | now | 200 people: 16 | now | 400 people: 16 | now |
|---|---|---|---|---|---|---|
| 95% of searches (target 300 ms) | 118 ms | 53 ms | 301 ms, missed | 51 ms | 479 ms, missed | 119 ms |
| Searches told to try again | none | none | 0.8% | none | 49.7% | 1.8% |
| A time when nothing is free, median | 311 ms | 13 ms | 449 ms | 12 ms | 359 ms | 22 ms |
| A rare word, median | 44 ms | 53 ms | 67 ms | 52 ms | 166 ms | 81 ms |
| My borrowing, 95% | 48 ms | 22 ms | 144 ms | 21 ms | 874 ms | 107 ms |
| 95% of confirmations (target 500 ms) | 21 ms | 17 ms | 43 ms | 17 ms | 322 ms | 89 ms |

**The search that finds nothing is quick on this data.** It was the slowest, and now it is as quick as any other. QR-03 is met at 100 people and at 200. At 400 it is met too, but one search in 55 is told to try again. The page of Challenge 16 names 741 ms for 200 people, measured on a slower day. Compare only numbers from the same day.

**The rare word is not.** The database still reads 100,000 names for it. With few people it takes as long as before.

**Where did the work go?** At 200 people, all containers together needed 178 seconds of processor time in Challenge 16, and now 89. The replicas went from 88 to 2, the shards from 16 to 10. The views took 20, and the builder 1. We added a database and a program, and the whole product works half as much, because most of the work was the same answer again and again.

**What do the seven days cost?** On December 27, 2026 we measured the searches before and after the strip, twice in turn, for a minute each, with nothing else on the machine. These are not the data of the table above. In the new catalog every third item is offered each week for half a year, so an item has ten periods in its calendar, and the items lie in five time zones.

| 95% of searches (target 300 ms) | without the strip | with it |
|---|---|---|
| 100 people, first and second time | 88 and 92 ms | 98 and 104 ms |
| 200 people, first and second time | 205 and 212 ms | 289 and 166 ms |

At 100 people the strip costs about 11 ms. At 200, two runs of the same program differ by more than that, so we cannot say. The target was met each time, once with little room. An answer with 20 lines grows from 7 to 10 KB. We keep the strip, because it saves opening the items one by one.

**The same measurement shows a limit.** In this catalog, a time when nothing is free took about 400 ms (median), with and without the strip, and not 13. `EXPLAIN` says why: for two of the zones, Postgres expected 3,510 free periods at such a time, and there was none. So it chose a plan that reads all 980,000. It guesses from what it knows about the whole table, and with many periods and many zones it guesses badly.

**Without `views`,** at 200 people and on the same data, 95% of searches took 572 ms, and 13.5% were told to try again. That is no better than Challenge 16, and QR-03 is missed. But bookings stay quick: 95% of confirmations took 122 ms. This is what the share of 5 is for.

**A change** showed for others after 158 ms (median) on this large catalog with 200 people, and after 340 ms at most. **Making all lines again** took one builder 3 ms for each item, so about five minutes for 100,000 items.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The tables of times above are separate measurements, and they are not part of the saved run.

The PRD's check is: **A view can be deleted and rebuilt correctly, and changes appear within 5 seconds.**

| Area | Test |
|---|---|
| Changes appear in time | in containers, through all three copies, with the cache in between: search, next free slot, My borrowing, My equipment and Incoming requests, each alone and while people race and search. The longest in all our runs took 1.7 seconds, for My borrowing while people raced |
| Deleted and made again | while people book, three times in a row. Afterwards each item and each line of the history is the same as in the shards |
| People see right answers all the time | Ben books and withdraws while the views are made again and again, and after each step he finds exactly what he did |
| Killed in the middle | the rebuild dies at each of its 149 statements. The views are whole or nobody reads them, and the next run finishes |
| Broken by hand | one view emptied, one dropped, a wrong line, a line too many, one missing. The comparison names the item, the shards answer, a rebuild mends it |
| `views` stopped, silent, or thrown away with its volume | all five lists are right at every moment, also while it comes back |
| Free periods | the same as `is_available` and `next_free` for 3,000 random calendars |
| Views and shards say the same | after each of thousands of random steps, for each member and list, and for a walk that changes between the two from page to page |
| Old lines | a builder that slept, events that come twice, and a builder killed at every point |
| Your own changes | in every list at once, while the builder stands still. A stranger still sees the old line |
| Time | a loan is overdue one second after it was due, with no worker and no builder |
| Nothing private | no code, address, name or email in any of the four tables, after each of 200 random steps |
| Bookings | QR-04 with `views` silent, and with it all other helpers |
| A code that cannot be reached | in Chrome, on a phone: the database with the drill is away. My borrowing shows the reservation and says what is missing. "Try again" shows the code and the address when it is back |
| The seven days | after each of 200 random steps, in three time zones and while the clocks change, the strip is the calendar on the item's page, cut to seven days. It holds no number of a reservation, whoever asks |
| The seven days on the screen | in Chrome, on a phone and on a desktop: free, taken, kept by the owner, paused, and an item in Chicago. The picture and the words say the same |
| No strip without the views | the shards give the same lines without the seven days, and the page says so in one line |

**Every earlier test still passes.** Changed openly: a test in which a *stranger* sees a change at once now lets the builder work first, because this is where he sees it from. My equipment and My borrowing are compared with what their screens show. The lines of a search are compared without the seven days, which have a test of their own. And one test of Challenge 12 lost its reason: what a replica says is no longer kept in the cache, so an old answer cannot be kept either.

## What's Missing

- **A time when nothing is free can still be slow.** It depends on the catalog, as measured above. In our mix one search in twenty asks for such a time, and QR-03 was met. If more did, the search could first ask `free` alone whether there is any period at all.
- **Nothing follows a reservation from request to return.** A deadline is a job, a reminder is another one, and nobody holds the whole story. Challenge 18 adds a long process for each reservation, and the limit of three open borrowings. That limit must not be checked in a view: a view is a moment old, and three phones can be faster than that.
- **One announcer, and nothing makes sure of it.** If it stops, all views stand still, and nobody notices but you. Challenge 19.
- **One builder has an end.** It needed 3 ms for an item here, nearly all of it for loading the desk. The topic has four partitions, so four builders could share the work, each with its own items. We start one: at 3 ms for each, it gets through about 300 items in a second.
- **A search for a rare word still looks at all names,** about 40 ms in the views with 100,000 items. Postgres can index parts of words (`pg_trgm`), which would be one more thing to keep up to date on every change. We met the target without it.
- **A rebuild of a large product takes minutes,** and meanwhile the shards do all the work again. Large products make the new views beside the old ones and then switch. That is the same idea with twice the room.

## Notes

- **Work out an answer when it changes, or when somebody asks?** Views pay on every change, and searches cost little. That is worth it here, because people look many times before they book once. In a product where everybody writes and nobody reads, it would be the wrong way round.
- **A view can only be thrown away if something else is the truth.** Here, that is the shards. Ask of every table: could I lose it? If you can, say so in its first line, and test it.
- **"Eventually" needs a number.** The usual word is *eventual consistency*: the copies agree at some point. A member cannot do anything with "at some point". We promise 5 seconds to others, and "at once" to yourself, and measure both.
- **Keep the slow and right way.** It is the net below every fast one, and the reference for every test.
- **An event should say what happened, not what to do about it.** The announcer did not change today, although a new reader came.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| Event sourcing: save only events, and work out everything else | the full past, and views of any past day | the shards would need a new way to save everything. CQRS does not need it, and our history is already kept |
| Events with the whole state of an item | the builder never asks the shard | private fields in Kafka for good, and old events would still not have them |
| One table for each of the five views | each screen has exactly its own | the same facts five times. Two screens can share a table if they ask by different columns |
| Views inside Postgres (`MATERIALIZED VIEW`) | no builder | it is made again as a whole each time, and cannot reach over two shards |
| A search engine | typing errors, and words that mean the same | the PRD does not ask for it. It would be fed in the same way, as one more reader |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `views` with `items`, `free`, `borrowings` and `history` | Read views: "Search, next free slot, My borrowing, My equipment and Incoming requests, plus the activity history" | this is its final form |
| `builder` and `notifier` | Event consumers | 18 adds `workflow` |
| `AllLists`, which asks the views first | Read queries, with "Own recent changes, pickup code, address" from the item shards | this is its final form |
| Replicas for past lending and the old way | Read replicas | this is their final form |
| The job `look` | Reservation workflow | 18 |
| One announcer that you start by hand | Leader election for the event relay | 19 |
