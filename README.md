# Challenge 15 — Event-Driven Architecture (Kafka)

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,212 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-14-task-queues`. Next: `challenge-16-timeouts-circuit-breakers`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

When Ana approves R-1, one transaction does four things today. It confirms the reservation, writes a line of activity, makes a notice for Ben, and puts a job for an email into the queue. Only the first two are the booking. The other two are *reactions* to it.

Each new reaction makes the booking longer. If we want statistics tomorrow, we open the code of the booking again. It has to know everybody who cares.

The second problem is the activity history. It lives in the shards, with the items, but people read it by person. So since Challenge 13 each page of it asks every shard and puts the answers together.

This challenge turns the direction around. The booking says **what happened**, once, and nothing else. Whoever cares reads that and reacts. Such a statement is an **event**: "R-1 of EQ-1001 was approved by Ana at 10:00 AM." It is a fact in the past, so it never changes, and nobody can refuse it.

This is the second half of the word "message queue" from Challenge 14. A **job** says *do this*, one worker does it, and then it is gone. An **event** says *this happened*, any number of readers may react to it, and it stays.

The difficult part is again a gap between two systems. The booking is in Postgres and the events go to Kafka. An event must not get lost, it must not tell of a booking that was rolled back, and we will see that it may come twice.

## Product

What a member notices: nothing new, and one thing is a moment later. Other people's changes reach you a fraction of a second after they happened, not in the same instant. That is true for notices, for letters, and for other people's lines in your Activity.

If you have Notifications open, the page offers to show what has arrived: "More notifications have arrived.", with "Show them". It asks every 10 seconds, so it is this question that you wait for, and not the event. The time on a notice is the moment when you were told, on the clock of the item. Activity has the moment when it happened.

**What must not be a moment late**, and is not:

| At once, as before | A moment later now |
|---|---|
| The page of an item, and everything that is decided there | A notice about what somebody did |
| My borrowing, requests, equipment, past loans | The letter that goes with it |
| Your own changes, in your own Activity | Other people's lines in your Activity |
| Deadlines, and reminders | |

For whoever runs the product:

| Command | What it does |
|---|---|
| `docker compose up --build` | starts seventeen containers now: `kafka`, `announcer`, `history` and `notifier` are new |
| `python announcer.py` | takes events from the shards to Kafka |
| `python reader.py history [--demo]` | reads the events, and writes the activity history |
| `python reader.py notifier [--demo]` | reads the same events, and tells people |
| `python topic.py [EQ-1001]` | how many events are there, and how far are the readers? Or: all events of one item |
| `python rebuild_history.py` | throws the history away, makes it again from the events, and compares it with the originals |
| `python add_events.py` | makes the events for older data, once |

Kafka has no address outside Docker, so the tools run inside: `docker compose exec history python /app/topic.py`.

### The strict rules

1. **No change without its event, and no event without its change.** Both are one commit.
2. **A booking never waits for Kafka.** With `kafka` stopped, everything can be booked. The events wait and come later.
3. **The events of one item stay in order.** Between two items there is no order, and nobody may rely on one.
4. **An event may come twice, and that does no harm:** one line in the history, one notice, one letter ordered.
5. **You see your own changes at once,** in your Activity too, however far behind the readers are.
6. **An event decides nothing.** No reader changes a reservation, a loan or the state of an item (BR-14).
7. **The history can be thrown away and made again. Notices cannot.** The domain model says that notifications "are kept for good and are not rebuilt from events". A reader that starts from the beginning tells nobody anything twice.
8. **An event that nobody can read does not hold up the others.**
9. **No event holds a pickup code, an address, an account of a dispute or the name of a person.** Everybody who can read the topic can read all of it, for as long as it exists.

### What this delivers

The product's requirements stay the same, and are now met in another way: FR-25 (notifications of every change that affects you), FR-27 (review past lending and borrowing, here the activity), and BR-17 ("Every change to a reservation, loan or item appears in the activity history"). BR-11 and BR-14 must hold although events repeat and arrive late. QR-06 ("Borrowing when email, search or another supporting part is down: still works") now covers Kafka too. It is a further step to milestone M5.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). Four questions lead through this page. What does an event say? How does it leave the shard without loss? Where does each reader keep its place? Why does a repeat do no harm?

### Run-time — What's Actually Happening

![Ana approves R-1 and gets "200 Confirmed". The booking says only what happened, and knows no notice, no letter and no Kafka. In container a, Catalog writes the change and its event in one commit, along a green line to shard2. There, the table activity has a line and its event: line 3, requested, is sent, and line 4, approved, still holds its event, which waits there until Kafka has it. Below, a new container, the announcer, takes waiting events, sends them to the new container kafka, and then notes that they are out. Kafka holds the topic item-events, kept for good, with four partitions: events 1002.1 and 1002.2 lie in partition 0, and 1001.1 to 1001.4 in partition 2. Two new containers read it, each at its own pace. history writes one line for each event into a new table in container people. notifier tells people and orders their letters, in shard2. A moment later Ben asks for his notifications and finds "Reservation confirmed". His own page of the drill never waits for it. The workers, cache, mail and replicas are as before. At the bottom: stop Kafka, and everything can still be booked. Send an event twice: one line in the history, one notice. Throw the history away: the topic makes it again.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

**What does an event say?** This is the approval of R-1, as it lies in Kafka:

```
{"item": "EQ-1001", "number": 4, "kind": "Reservation confirmed", "at": "2027-01-08T15:00:00+00:00",
 "who": "M-101", "what": "approved", "record": "R-1",
 "about": {"item_name": "Cordless power drill", "time_zone": "America/Detroit", "owner": "M-101", "borrower": "M-102",
           "start": "2027-01-09T19:00:00+00:00", "end": "2027-01-09T22:00:00+00:00", ...},
 "asked_by": "M-101"}
```

A reader must be able to do its work with this alone. If the notifier had to ask the shard "when does R-1 end?", it would get the answer of *now*, and not of the moment of the approval. So `about` holds what readers need, as it was at the commit.

- **The ID is item and number together:** EQ-1001, 4. The number is that of the line in the item's activity, so we get it for free.
- **`kind`** is one of the 18 names in the domain model. A few lines of our activity are none of the 18, for example "handed over" or a wrong pickup code. BR-17 wants them in the history all the same, so they are events of the kind `Other`. That name is a choice made here.
- **People are M-101, never "Ana".** An event cannot be changed later, and a name can. Whoever shows a line looks the name up.
- **What is missing is missing on purpose** (rule 9). The notice says that the code is under My borrowing. It does not say the code.

**Where does an event wait?** The usual answer is a table called **outbox**: the change and a row for the event are saved in one commit, and somebody carries the rows away later. We already have such a row. Since Challenge 0, each change writes a line of activity in its own transaction. So the outbox here is one more column:

```
 id |   what    | record  |                            event
----+-----------+---------+--------------------------------------------------------------
  1 | listed    | EQ-1001 |
  2 | added W-1 | EQ-1001 |
  3 | requested | R-1     |
  4 | approved  | R-1     |
  5 | cancelled | R-1     | {"item": "EQ-1001", "number": 5, "kind": "Reservation cancel
```

Rows 1 to 4 are out, and row 5 waits. When Kafka has it, `event` becomes empty again and the line stays. A small index holds only the rows that wait, so finding them costs the same after a million bookings. And because `activity` moves with its bucket, waiting events move too.

**A new table `history` in `people`** holds one line for each event, with the owner and the borrower on it. So a page of Activity asks one database and not every shard. Its primary key is item and number.

**Kafka** holds the third copy, and needs some new words:

- **Kafka** is a program that keeps a list of messages on disk. One running Kafka server is a **broker**. We have one.
- A **topic** is a list with a name: `item-events`. New events go to its end. Nothing in it changes, and reading takes nothing away.
- A topic is cut into **partitions**. Each is a list of its own, so different readers can share the work. Order holds only *inside* a partition. We have four, a choice made here.
- The **key** of a message chooses its partition. Our key is the item code, so all events of EQ-1001 are in one partition, in order. This is the same thought as buckets in Challenge 13, and it has the same trap: with five partitions, the next event of EQ-1001 could go to another one than the last. So the number four stays for good.
- The **offset** is the position of a message in its partition: 0, 1, 2 and so on.
- **Retention** is how long Kafka keeps a message. The default is seven days. We say: for ever.

#### Process

The way of one event:

1. **The booking** saves the change, its line and its event in one commit, and answers Ana. It is done.
2. **The announcer** finds the waiting events, ordered by item and number, sends them to Kafka, and waits until Kafka says that it has them all on disk. If nothing waits, it asks again after 0.2 seconds.
3. **The announcer** empties `event` in those rows. Commit.
4. **Each reader** gets the event from Kafka, and does its one thing: write a line, or tell people. Commit.
5. **Each reader** tells Kafka: "my next offset is 6". Then it asks for more.

**Where does a reader keep its place?** Kafka keeps it, under the name of a **consumer group**. Our two groups are `history` and `notifier`. Each gets every event, and each has a place of its own, so a slow notifier does not hold up the history. If you start a second program in the *same* group, the two share the partitions. We do not need that.

![One event from commit to effect. First box: one commit in the shard saves that R-1 is Confirmed, activity line 4, and its event. No change without its event, no event for a change that was rolled back, and Kafka is not asked. Second box, the announcer: it asks which events wait, sends them and waits for the answer. Then comes a red line, and then it notes that they are out. Killed at the red line, the events still wait and are sent again: never lost, sometimes twice, and for one item always in order. Third box, a reader: it takes the next events, does its work and commits. Then a red line, and then it tells Kafka its place. Killed at the red line, it gets the same events again. In the middle, one partition with offsets 0 to 7. Events 1001.3 and 1001.4 lie there twice, at offsets 3 and 4 and again at 5 and 6. The notifier's next offset is 3, and the reader called history is at 7. Below: history gets 1001.4 again, INSERT ... ON CONFLICT DO NOTHING, and the line stays as it is. The notifier gets 1001.4 again, UPDATE items SET told = 4 WHERE told < 4 changes 0 rows, and nothing is written.](./concept.png)

**Killed between steps 2 and 3,** the announcer has sent events that still look unsent. It sends them again. The other order, first note and then send, would lose them. That is the choice of Challenge 14 once more: **at least once**, and then make the second time harmless.

**Killed between steps 4 and 5,** a reader has done its work, and Kafka does not know. The next one gets the same events again.

**So each reader must know what it has done already.** It is not enough to remember offsets, because an event that was sent twice has two of them. The ID is the same, though. Each reader keeps it *in the same commit as its result*:

- **history:** the line has the ID as its primary key. If it is there, the event is done. Lines can come in any order and any number of times, and the result is the same.
- **notifier:** each item has a number `told`, the last event that its people were told about. Notices, jobs for letters and the new number are one commit. An event with a lower or equal number changes nothing.

`told` is one number and not a list, so it needs order: if event 5 came before event 4, then 4 would be taken for old. The key gives us that order. A repeat cannot break it either: when an event is sent again, all events of the item from there on follow again.

**Your own changes at once.** The history is a moment behind now, and Ben has just cancelled. His Activity must show it. Challenge 12 had the same problem with a replica, and solved it with a number for each member. We use that number again. Each shard counts the events that Ben caused, in the commit that causes them. The history has them too, in the column `asked_by`. If he caused 7 events and 7 have arrived, his Activity comes from the history. If only 6 have arrived, it comes from the originals in the shards, the old way. That is slower and always right. We compare *how many*, and not the highest number. Partitions are independent, so Ben's last change can arrive before the one that he made just before it.

**An event that nobody can read,** say from a mistake in our own code, comes back at each try. If the reader insisted, everything behind it would wait for ever. So it writes the partition and the offset into its log and goes on. The event stays in the topic, and after the mistake is mended, a rebuild brings the line back. A notice that was missed in this way stays missed.

**A shard that is away** is a different case. The event is good, only its shard does not answer. The notifier waits, and asks every second. All events behind it wait too, also those of the other shard. This costs some people a late notice. Going on instead would lose notices, or need a list of what was left out.

**Rebuilding.** `rebuild_history.py` empties the table, reads the topic from offset 0 (this is a **replay**) and compares each line with its original in the shards. People go on booking meanwhile. A mark in `people` says "not complete", and as long as it is there, everybody's Activity comes from the shards. The mark goes away only when everything is the same.

**What does a booking do now, and what no longer?**

| | Challenge 14 | Now |
|---|---|---|
| Change, line of activity | yes | yes |
| Event, as JSON in that line | | yes |
| Names of both people, notices, jobs for the letters | yes | |
| Reminders that are due | yes | yes |

Reminders stay because a reminder is not an event: nothing has changed, only time has passed. The domain model says the same. They are still made when a look opens the desk.

#### Infrastructure

```
 Ben ◄──► 127.0.0.1:8000 ──► door ──► a, b, c ──┬──► people, cache
                                                │
                                change + event  │    ┌────────────┐
                                in one commit   ├───►│  shard1    ├──► replica1
                                                │    ├────────────┤
                                                └───►│  shard2    ├──► replica2
                                                     │   activity │
                                                     └─┬────────▲─┘
                                         which events  │        │ notices,
                                         are waiting?  │        │ jobs for letters
                                              ┌────────▼──┐  ┌──┴───────┐
                                              │ announcer │  │ notifier │     history ──► people
                                              └────────┬──┘  └──▲───────┘        ▲
                                                       │        │                │
                                                ┌──────▼────────┴────────────────┴──┐
                                                │ kafka      topic item-events      │
                                                └───────────────────────────────────┘
```

**Infrastructure** grows by four containers and one volume, and each has a reason. `kafka` keeps the events for any number of readers. Its volume `kafka-data` exists because the events must outlive the container. `announcer` exists because no booking may wait for Kafka, so somebody else must carry the events there. `history` and `notifier` are two containers with one program, because one that stands still must not hold up the other. The workers and `mail` stay as they are.

**Data** grows by one column and one table. **Process** changes most: what was one transaction is now a chain of three programs, each with a commit of its own.

| Stopped | What members notice |
|---|---|
| `kafka` or `announcer` | no new notices or letters about changes, and others' lines are missing in Activity. All of it comes later. Reminders go on |
| `history` | others' lines come later. Your own are there |
| `notifier` | notices and their letters come later |
| One shard | as in Challenge 13. Activity across items may lack its newest lines, and says so. Notices wait until it is back, for all items |
| `people` | nobody can sign in, as before. Both readers wait |

Do we need Kafka for a product of this size? No. Two readers could read the shards' `activity` themselves. Kafka is worth its place when there are several readers, written by different people, that must not touch your tables or slow down your database. We take it here to learn it, and because Challenge 17 adds more readers.

### Compile-Time — How to Implement It

The run-time asks for an event type, a program that sends, a program that reads, and two effects that can be repeated. `desk.py`, `models.py`, `shards.py`, `jobs.py`, `worker.py`, `move_items.py` and the screens stay as they are, line for line. One package is new: `confluent-kafka` 2.16.2, the Python client from the company behind much of Kafka.

#### `events.py`: what happened

```python
@dataclass(frozen=True)
class Event:
    """A fact, for good. Item and number together are its ID, and the number is that of its activity entry."""
    item: str                               # EQ-1001
    number: int                             # 1, 2, 3, ... for this item
    kind: str
    at: datetime
    ...
    about: About
    asked_by: str | None = None             # whose request it came from, see History.count
```

Things worth noticing:

1. **It is made from the activity line.** `KINDS` is a table from "R, approved" to `Reservation confirmed`, and so on. The desk does not know that events exist.
2. **`who` and `asked_by` can differ.** If Ben opens the drill and a request expires by that, `who` is the product and `asked_by` is Ben. He expects to see the line, so it counts as his.
3. **`from_json` leaves out fields that it does not know.** Then an event can get a new field later without breaking a reader that is older. An old field must never change its meaning, as the old events are still there.

#### `catalog.py`: the change and its events

```python
        after, new = storage.rows_of(desk), events.since(desk, known, who)
        for event in new:
            after["activity", event.number]["event"] = event.to_json()
        storage.save(db, item_id, before, after)
        if who and new:
            storage.count_events(db, who, len(new))
```

`known` is how many lines the desk had when it was opened. This is all that a booking knows of events. The lines that made notices and jobs are gone from here, except for reminders.

#### `topic.py`: the way to Kafka

```python
        if self.producer is None:
            self.producer = Producer(self.settings | {
                "enable.idempotence": True, "enable.gapless.guarantee": True,       # tries again without changing the order
                "message.timeout.ms": 0})                                           # and never gives up one event to send the next
        failed = []
        for key, event in events:
            self.producer.produce(self.name, event, key, on_delivery=lambda error, _: error and failed.append(error))
        while self.producer.flush(0.5):
            ...
```

1. **`produce` only puts the event into a buffer.** A thread of the library sends it. `flush` waits until Kafka has answered for each one, and says how many are still open.
2. **Order needs help.** The library sends several packets at once. If the first is lost and tried again, it could arrive behind the second. `enable.idempotence` numbers the packets, so the broker takes them in order and each only once. That covers the repeats of the *library*. If the announcer dies and starts again, it is a new sender, and its repeats are ours to handle.
3. **`message.timeout.ms: 0`** means: never give up. The default gives up an event after five minutes, and then event 5 could go out without event 4.

The topic is made with `"retention.ms": "-1"`, for ever. `compose.yaml` turns off the automatic making of topics, or a wrong name would silently make another one with a single partition.

#### `announcer.py`: send, then note

```python
WAITING = "SELECT item_id, id, event::text AS event FROM activity WHERE event IS NOT NULL ORDER BY item_id, id LIMIT %s"

    def announce(self, shard: ShardDatabase, stopped: threading.Event) -> bool:
        rows = shard.ask(WAITING, [AT_ONCE])
        if not rows or not self.topic.send([(f"EQ-{row['item_id']}", row["event"]) for row in rows], stopped):
            return False
        with shard.writing() as db:
            noted = db.execute(SENT, {"items": [row["item_id"] for row in rows], "numbers": [row["id"] for row in rows]}).rowcount
        note("announced", database=shard.name, events=len(rows))
        return noted > 0
```

1. **Can an event become visible out of order?** This is the usual trap of an outbox: transaction 7 commits before transaction 6, the announcer sends 7, and 6 comes late. With one numbering for the whole table it happens all the time. Our numbers are per item, and the row of the item is locked while one is given out. So when 5 can be seen, 4 can be seen too. Between items there may be any order, and we promise none.
2. **No transaction is open while we wait for Kafka.** Kafka may be away for an hour.
3. **A bucket on the move.** `SENT` holds the rows of the buckets, as whoever writes must since Challenge 13. A bucket that is just moving is skipped (`SKIP LOCKED`). Its events were copied while they still waited, so they are sent once more from the new shard. That is a repeat, and we can deal with repeats.
4. **Two announcers by mistake,** or a frozen one that wakes up, send events twice. No harm. We start only one, and nothing makes sure of it.

#### `reader.py`: do it, then move on

```python
    def work(self, consumer: Consumer, stopped: threading.Event) -> int:
        """Do what comes, and only then move our place. Killed in between, we get the same events again."""
        messages = [m for m in consumer.consume(AT_ONCE, timeout=0.1) if not m.error()]
        if messages:
            with tracing(self.log):
                events = [event for m in messages if (event := understood(m))]
                while not self.done(events):        # a database is away. All events behind these wait too
                    if stopped.wait(1):
                        return 0
                try:
                    consumer.commit(asynchronous=False)
```

1. **`enable.auto.commit` is off.** By default the library moves our place every five seconds, whether we have done the work or not. A crash could then lose events.
2. **`commit` here is Kafka's word** for saving the place. It has nothing to do with a commit in Postgres, and the two cannot be one. That is why the result itself says what is done.
3. **`auto.offset.reset` is `earliest`.** A group without a place begins at the start. The default is the end, and would skip everything before.
4. **A reader that is killed is missed after 10 seconds,** a time that we chose. Until then, Kafka keeps its partitions for it, and its successor gets nothing. After a normal stop, `consumer.close()` says good-bye and the next one starts at once.
5. **The wrong clock is refused first.** The notifier writes the time on each notice. So before it touches the clock, `main` asks `check_kind`, as the workers and the copies do. Without `--demo` at a demo, or with `--demo` at real data, no reader starts.

The two effects are small. First `history.py`, then `notifier.py`:

```python
            new = db.execute("INSERT INTO history SELECT * FROM jsonb_populate_recordset(NULL::history, %s)"
                             " ORDER BY item_id, number ON CONFLICT DO NOTHING", [json.dumps(lines)]).rowcount

            with self.shards.writing(event.item_id) as db:
                new = db.execute("UPDATE items SET told = %s WHERE id = %s AND told < %s",
                                 (event.number, event.item_id, event.number)).rowcount
                if new:
                    give(db, event.item_id, notices)
```

**Why do notices stay in the shards?** They could move to `people` like the history. But a reminder is written in the commit of its look, and a letter needs its notice beside it. If notices lived in `people`, both would be split over two databases, and `people` would need a queue of its own. So the notifier writes them where they always were, and only the activity history has moved.

#### `gather.py`: which of the two may answer?

```python
        there = self.history.count(who)                 # first what has arrived, then what happened: so equal means that nothing is missing
        caused = self._caused_by(who)
```

The order of these two lines matters. The other way round, Ben could cancel something between the two questions on his phone, and the numbers would look equal by accident. `count` also says `None` while the history is being made. If a shard is away, nobody knows what Ben caused there. Then the history answers, with the note of Challenge 13 that something may be missing.

### Build order

1. Copy `challenge-14-lending-desk` to `challenge-15-lending-desk`. Write `events.py`, and test that each line of activity has its kind, and that no event has a code or an address in it.
2. Add the column `event`, and write events in `Catalog._save`. Every test still passes, as nobody reads them yet.
3. Start one Kafka in a test. Write `topic.py` and the announcer. Kill it between sending and noting, and look at the topic.
4. Write the table `history`, the reader and `rebuild_history.py`. Compare with the originals.
5. Let Activity read the history, with the two counts. Test it with a reader that stands still.
6. Take the notices out of the booking and give them to the second reader. Many earlier tests must now pass events on first.
7. Deliver everything twice. Kill each program at every step. Move a bucket while events wait. Stop Kafka.
8. Add the four containers.

## Run It

**A new product** needs nothing special. The start took 8 seconds here, with everything downloaded before:

```
$ docker compose up --build -d --wait
```

**With your data of Challenge 14,** the old lines have no events yet. Stop the product, make them once, start, and build the history. Ours had 1,240 drills, each borrowed once:

```
$ docker compose stop                                    (in the folder of Challenge 14, then change to the new one)
$ docker compose up -d --wait people shard1 shard2
$ python add_events.py
shard 1: 1,861 events wait for the announcer
shard 2: 1,861 events wait for the announcer
$ docker compose up --build -d --wait
$ docker compose exec history python /app/rebuild_history.py
3,722 lines made from the events in 0.5 s
3,722 lines compared with the shards: all the same. 0 events are not announced yet
```

**One change, from commit to notice.** In the browser, let Ana add a window on Saturday, January 9, from 9 AM to 6 PM. Ben asks for the drill from 2 to 5 PM, and Ana approves. Then look at the topic:

```
$ docker compose exec history python /app/topic.py
history: 5 of 5 events done, by partition: 1/1, 0/0, 4/4, 0/0
notifier: 5 of 5 events done, by partition: 1/1, 0/0, 4/4, 0/0
```

The four events of the drill are in partition 2, because they have the same key: "listed", "added W-1", "requested" and "approved". The one in partition 0 is the listing of the tent, EQ-1002.

**Take Kafka away.** Ben cancels R-1:

```
$ docker compose stop kafka
                                        (now Ben cancels)
```

Ben is told "Cancelled" at once. His Activity shows it too, read from the shards. In Ana's Activity the newest line is still "approved", and she has no notice. But the page of the drill shows her that the slot is free, since that page never comes from events. The event waits in its row, as shown under Data.

Now `docker compose start kafka`. In our run, Ana had her notice 1.3 seconds later.

After a stop of more than a few seconds it took 10 to 11 seconds. Kafka remembers the readers that it had before the stop. They come back under new names, and it gives them nothing until the old names have been silent for 10 seconds (see point 4 of `reader.py`). And if the clock had moved on by an hour while Kafka was away, the notice would say so: Ben asks at 10:00 AM, and Ana is told at 11:00 AM. In Activity it stays 10:00 AM.

**Send everything twice.** This reads the whole topic, and sends each event once more:

```
$ docker compose exec -w /app announcer python -c "
import threading, topic
there = topic.open_topic()
old = [(m.key(), m.value()) for some in there.from_the_start() for m in some]
print(len(old), 'sent again:', there.send(old, threading.Event()))"
6 sent again: True
$ docker compose exec history python /app/topic.py
history: 12 of 12 events done, by partition: 2/2, 0/0, 10/10, 0/0
notifier: 12 of 12 events done, by partition: 2/2, 0/0, 10/10, 0/0
```

Twelve events lie in the topic now, for six things that happened. `history.log` says `"events": 6, "new": 0`, and nobody got a second notice.

**Throw the history away:**

```
$ docker compose exec history python /app/rebuild_history.py
6 lines made from the events in 1.0 s
6 lines compared with the shards: all the same. 0 events are not announced yet
```

### What did it cost?

Four people at once borrow 400 drills through the door, on one computer with 4 cores. The same script ran three times in a row against Challenge 14 and against this one. Your numbers will differ.

| Time to confirm (QR-04, target 500 ms for 95%) | median | 95% |
|---|---|---|
| Challenge 14 | 35, 34 and 34 ms | 88, 82 and 77 ms |
| Now | 28, 28 and 30 ms | 71, 73 and 74 ms |
| Now, with Kafka stopped | 23, 23 and 19 ms | 63, 66 and 49 ms |

**The booking became a little quicker, because it does less.** With Kafka stopped it is quicker still, but that is no advice: the readers then do nothing, and here they share the four cores with the booking.

**How late is a moment?** Ben borrowed 100 drills, one after the other, with nothing else to do for the computer. His notice was in the shard after 104 ms (median), 137 ms for 95%, and 272 ms at the longest. The line in the history took 132 ms (median). Some of it is plain waiting, as the announcer asks only five times a second.

**What does it cost to keep the topic for good?** In our run, 7,742 events took 3.4 MB on disk, and a rebuild from all of them took 0.6 seconds. The disk is not the problem. The promise is: an event can never be corrected or taken back. If a member closes the account one day, "M-102 cancelled" stays. That is why no names are in it. And every reader of the future must understand the oldest event.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The times under "What did it cost?" are separate measurements, and they are not part of the saved run.

The PRD's check is: **History rebuilt from the events matches the original, and repeated events do no harm.**

| Area | Test |
|---|---|
| The history is the original | random bookings, loans, returns, disputes and issues. Built from the events, line by line the same as in the shards. Also when rebuilt while people book, and after a rebuild that was killed |
| A wrong line is found | one line changed by hand: the comparison names the item, and people go on reading the originals |
| Everything twice | each event delivered again, one by one and all from the start: no second line, notice or letter |
| Killed at every point | each program once before every statement, around every commit, before and after sending, before and after saving its place: 40 points for the announcer, 7 for `history`, 54 for the notifier. The result was always the same. The announcer sent events twice after 9 of its 40 |
| Everything at once | people book, time passes and buckets move, while the three programs are killed at random: 24 kills, 391 events, 173 of them sent again. No event lost, no line or notice twice |
| In containers | the three programs and Kafka itself killed 16 times while people race: 905 lines, all the same as in the shards |
| Kafka is away | stopped and frozen: everything can be booked, the page of an item is right, reminders come. Afterwards all events arrive, in order |
| What two people read | in Chrome: Ben asks for the drill while the event is held back. Ana finds the request under Incoming requests, her notifications are empty, and no screen speaks of a fault. When the event has come, her open page offers "Show them", and she has one notice. The same event once more changes nothing |
| A frozen program | an announcer that wakes up late, two announcers at once, and a reader that Kafka had given up: harmless repeats |
| A bucket that moves | while events wait, and between sending and noting. Nothing is lost, and the order of each item holds |
| Together or not at all | a change that is rolled back leaves no event |
| An event that nobody can read | is noted in the log, and the ones behind it arrive |
| Your own changes | with a reader that stands still, the member sees them at once, and others do not yet. A walk through the pages has no repeats and no gaps when the reader catches up in the middle |
| What an event says | no code, no address, no account of a dispute, no name |
| Notices made again | all notices taken away, and an hour later the notifier begins at the start of the topic: the same words, for a drill in Detroit and a saw in Chicago, each on its own clock |
| The wrong clock | a reader without `--demo` does not start at a demo, and one with `--demo` does not start at real data |
| From Challenge 14 | `add_events.py` gives old data its events. The same after the topic was lost |

**Every earlier test still passes.** Changed openly: tests that look for a notice, or for somebody else's line in Activity, let the readers work first. The tests of the replica read the shards directly, because Activity no longer does so by itself. The test of `add_jobs.sql` left with that file.

## What's Missing

- **"Leave it alone for a while" is still written by hand** for each part, and Kafka adds waiting times of its own. Challenge 16 makes time limits, repeats and the circuit breaker one careful tool.
- **Only the activity is a ready-made view.** Search, My borrowing, equipment and requests still ask every shard. Challenge 17 builds them from the same events, with more readers.
- **Nothing follows a reservation from request to return.** An event says what happened, and nobody waits for what should happen next. Challenge 18 adds that long process, and the limit of three borrowings.
- **One announcer, and nothing makes sure of it.** If its machine dies, a person starts another. Two at once are harmless here, but choosing exactly one is a problem of its own, and Challenge 19 takes it up.
- **One broker.** If its disk is lost, the topic is lost, and `add_events.py` has to make it again from the shards. A real Kafka keeps each partition on three brokers. The project does not go there.

## Notes

- **Say what happened, not what to do.** "R-1 was cancelled" stays right, whoever listens. "Send Ana a letter" is right only until somebody wants something else.
- **Never write to two systems and hope.** Write to one, in one commit, and let somebody carry it to the other. An outbox is a promise in the same envelope as the change.
- **Never lost and never twice cannot both be had** between two systems. Choose never lost, give each event an ID, and let the result remember the ID.
- **Order is expensive, so ask how much of it you need.** Here it is the order of one item, and the lock on the item gave it to us long ago.
- **A place in a list is not proof of work done.** The offset only says where to go on. The row in the history says what is done.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| Send to Kafka inside the booking | no announcer | two systems and no common commit. Booking would stop with Kafka |
| A separate table for the outbox | the usual form. It can hold events that are not activity | the same fact would be in two tables of the same shard |
| A program that reads the log of Postgres (change data capture) | no asking every 0.2 seconds | one more product to run, and it tells of rows, not of what happened |
| Transactions of Kafka | exactly once, from topic to topic | our results are in Postgres, where they do not reach |
| A schema registry | nobody can send an event of a wrong form | one more server. One program writes our events |
| Notices in `people` | one question instead of two for the list | see above: a second queue |
| Our state made from events only (event sourcing) | the past can be replayed for everything | each booking would need a fresh answer from a list. The shards decide |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| Topic `item-events`, 18 kinds and `Other` | Event log | this is its final form |
| `announcer` | "Committed changes" from Item shards to Event log | 19 chooses one copy to do it, and replaces it when it stops |
| `history` and its table | Event consumers, and the activity history in Read views | 17 adds the other views |
| `notifier` | Event consumers: "Add notice", "Email update" | this is its final form |
| `notifications` in the shards | Notifications, "kept, never rebuilt" | stay with their item |
| The job `look` makes reminders | Reservation workflow, through the Job queue | 18 |

### Where Phase 4 stands

Four challenges have each taken one thing away from the single database. In 12, reading moved partly to copies. In 13, the items were divided. In 14, work that can wait went to a queue. In 15, the reactions left the booking. What stayed is the middle: one item, one lock, one commit, and the rules in `desk.py`, which has not changed since.

The price is on the table too. Seventeen containers run where one did before, and "it happened" and "everybody knows it" are no longer the same moment.

Milestone M5 is not complete. Challenge 16 looks at parts that are slow and not dead, which is the worse case. Challenge 17 gives each screen its own ready-made list, fed by the events of this page. Challenge 18 follows a reservation through days, over several shards, and checks the first rule that no single commit can check.
