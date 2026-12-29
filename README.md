# Challenge 13 — Sharding

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,144 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-12-read-replicas`. Next: `challenge-14-task-queues`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 12 took nine tenths of the reading off the main database, and none of the writing. Every booking still goes to one database, and every replica must repeat every one of them. Ten replicas would mean ten machines that each do all the writing. And each of them holds all the data, so the day the data no longer fits on one machine, it fits on none of them.

To divide writing and data, we must divide the items: some live in one database, some in another. A database that holds a part of the items is called a **shard**.

**Does ResourceHub need this? No, and it is better to say so first.** Our large catalog has 100,000 items and a million past reservations. It fits into memory, and one Postgres needed 82 seconds of processor time for a minute with 200 people, on a computer that has 240 to give. A larger machine is the right answer for a long time, because it costs one evening, and sharding costs something every day after. The time for shards comes when the largest machine that you can sensibly rent is busy with writing alone, or when a backup, a new index or a move to another machine takes longer than you can wait. For a product like ours that would be many millions of items and thousands of bookings a second. You build it here on purpose, on two small shards, to see what it asks of a design.

One thing has been true since Challenge 1: **each item is decided on its own.** The desk of EQ-1001 has never looked at another item. In 3 this became a lock per item, in 5 and 10 a transaction per item. Here it pays once more, because whatever a booking needs can be in one place.

## Product

A member sees one new sentence, and a button for each notice. For whoever runs the product:

| Command | What it does |
|---|---|
| `docker compose up --build` | starts ten containers now: `people`, `shard1`, `shard2` and `replica1`, `replica2` instead of `db` and `replica` |
| `python split.py OLD_URL` | brings the database of Challenge 12 over, and counts every row |
| `python move_items.py` | which shard has which buckets, and how many items? |
| `python move_items.py 1 1` | moves bucket 1 with all its items to shard 1, while people go on booking |
| `python move_items.py --finish` | only finishes a move that was stopped halfway |
| `python explain.py *.log` | also says how many transactions each database had |

`DATABASE_URL` and `REPLICA_URL` become `PEOPLE_URL`, `SHARD_URLS` and `REPLICA_URLS`. The last two are lists, with shard 1 first.

### The strict rules

1. **An item and everything about it are in one shard:** its availability, reservations, loans, checks, issues and activity, and each request key with its first result.
2. **Each booking is one transaction in one shard.** Nothing that decides may need two databases.
3. **A shard refuses what is not its own.** It says so itself, in the same transaction, whatever the copy believes.
4. **A move loses nothing and doubles nothing,** also if the tool is killed at any point. Running it again finishes the move or repeats it.
5. **A list shows every item exactly once, or says that some are missing.** If a shard does not answer, the page says: `Some items cannot be reached right now, so a list may lack them.` If a list has no line at all then, the page does not say that you have nothing.
6. **If a shard is away, only its own items wait.** They get the 503 of Challenge 10. All others can be booked.
7. **Members see their own changes at once,** as in Challenge 12. That is now asked in every shard.
8. **A new item never appears below one that somebody has already seen** (Challenge 10), although its number and its row are now in two databases.

### What this delivers

The PRD lists no new FR for this challenge. The work is to "split the data by item, keeping everything about an item together". BR-04 (no two promises for one moment), BR-11 (a request twice has one result), BR-12 (what was confirmed survives) and BR-14 stay true with three databases. QR-06 gets a stricter reading: a part of the *data* can now be away while the rest goes on. It is the second step to milestone M5.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). In this challenge, that order matters more than ever. Decide on paper what lives where, then how a request finds it, then what one booking touches, then how a list is put together, and last how something moves.

### Run-time — What's Actually Happening

![Ben sends a POST that books EQ-1001. Cal searches for a drill. Both go through the door to three identical copies. Inside copy a, a new part called Shards works out that 1001 modulo 1000 is bucket 1, and remembers that bucket 1 is in shard 2. One green line goes from there to the new container shard2, which has the odd buckets and holds the drill with its windows, R-1 Confirmed, the request key, its activity and its notices. The container shard1 has the even buckets, with the tent and everything about it. Each shard has its own replica, which repeats it a moment later and answers lists only. The new container people holds members, sessions and the last item number given out, and decides no booking. A second new part, AllLists, asks every shard for 21 lines, sorts them and shows the first 20, and counts the answer only if every bucket answered exactly once. The cache keeps an answer only if every shard gave its part. If shard2 stops, the tent can still be booked, and lists lack the drill and say so.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

**What lives where?** Ask of every table: does a row belong to one item?

| Database | Tables | Why |
|---|---|---|
| `shard1`, `shard2` | items, availability, reservations, loans, checks, issues, activity, first results, reminders sent, notifications, the counters `changes of M-102`, and `buckets` | each row belongs to one item, or counts what happened in this shard |
| `people` | members, sessions, wrong sign-ins, the last number of items and members, the request keys for listing, the demo clock | belongs to a person, or is needed before there is an item |

Both shards have the same tables, with both guards of Challenge 10 in each.

Notifications were a real question. A notice belongs to a member, and members are in `people`. But it must be saved in the same commit as the change that it tells about, and one commit is one database. So it lives with the item. Its number is counted per item now, as with R-1.

**Which shard has an item?** Three ways:

| Way | What happens when a third shard comes |
|---|---|
| item number modulo number of shards | two of three items must move, because `% 3` gives another answer than `% 2` |
| a row for each item: "EQ-1001 is in shard 2" | nothing has to move. But the list is as long as the catalog, and must be read before every booking |
| a fixed number of **buckets**, and a short note where each one is | a third of the buckets move, and the note has 1,000 lines, whatever the size of the catalog |

We take the third. A **bucket** is a group of items that always stay together: `bucket = item number % 1000`, which is simply the last three digits. EQ-1001, EQ-2001 and EQ-57001 are in bucket 1 for good. What can change is where bucket 1 is. At the first start, the buckets go round the shards, so shard 1 has the even ones and shard 2 the odd ones.

**Why 1,000?** A choice made here, and measured. We began with 64. With the large catalog, a bucket then had 1,563 items with 158,000 other rows, and moving it took 5 seconds. That is longer than a booking waits, so people were refused. With 1,000 buckets, a bucket has 100 items and moves in 0.6 seconds. The number can never change later, since almost every item would then belong to another bucket.

**Who knows where a bucket is?** The shards themselves. Each has a table `buckets` with one row for each bucket that it owns:

```
 bucket | moving_to
--------+-----------
      1 |
      3 |
      5 |
    ...
```

Every copy asks all shards at its start and remembers the answers. This memory may be old, and like the cache it never decides.

#### Process

**A booking** of EQ-1001, step by step:

1. The copy finds out who asks, from `people`, as always.
2. `1001 % 1000 = 1`, and it remembers: bucket 1 is in shard 2.
3. It begins a transaction in shard 2 and asks: *is bucket 1 yours?* That question locks the row of the bucket, together with others (`FOR SHARE`). Many bookings can hold it at the same time.
4. It locks the item, builds the desk, decides, saves, and commits. This is Challenge 10, unchanged.

Nobody can take the bucket away between step 3 and the commit, because the mover wants the same row for itself (`FOR UPDATE`), and must wait.

**If the memory is old,** the answer at step 3 is no. The copy rolls back, having done nothing, asks every shard which buckets it has, and goes to the right one. So an old memory costs a detour, and not a wrong booking.

![A row of small boxes stands for the 1,000 buckets, white ones in shard 1 and yellow ones in shard 2. EQ-1001 is in bucket 1 for good. If a third shard comes, 333 of 1,000 buckets move there; with 1001 modulo 3, two of three items would move. Below, bucket 1 moves from shard 2 to shard 1 in five steps. 1, lock it: the mover holds the row of bucket 1, so new bookings of its items wait and those of other buckets go on. 2, copy the rows into tables called arriving in shard 1, where no question looks. 3, give it away: shard 2 deletes the rows and notes "to 1" in one commit. 4, take it: shard 1 puts the rows into its real tables and owns bucket 1, in one commit, and bookings go on. 5, shard 2 forgets the note. If the mover is killed before the commit in step 3, nothing has happened. After it, nobody has bucket 1 and its items wait. After step 4, shard 1 goes on. Running it again finishes it or repeats it. At the bottom, copy b still remembers shard 2, is told no, asks all shards, and goes to shard 1. Ben's booking touches one transaction in shard 1: the bucket, the item, its reservation, activity, key and notices.](./concept.png)

**A list** has to ask everybody. "All drills" needs 20 lines, and the first 20 could all be in one shard:

1. Ask each shard for its first 21 lines after the place where the last page ended.
2. Put the up to 42 lines in order, show the first 20, and keep the last one as the next place.

A place names the last line that was seen (Challenge 7), and it means the same in every shard. So pages have no repeats and no gaps. Names of people are looked up in `people` afterwards, with one question for the whole page.

A bucket may move while we ask. Shard 1 answers before it has the drill, shard 2 after it gave the drill away, and the list would lack an item that exists. So each shard says, from the same moment as its lines, **which buckets it had**. The answers count only if all 1,000 buckets are there exactly once. If not, we ask again. The check is needed: without it, 85 of 300 answers were wrong in a test where one bucket went to and fro.

**A move** has five steps, drawn above. The heart of it is step 3. Two databases cannot commit together, so one commit has to be *the* decision. It is the one in the old shard: before it, the old shard owns the bucket and the copies in the new one mean nothing. After it, the bucket belongs to the new shard, even if that one has not noticed yet. For the moment in between, nobody has the bucket, and its items wait. We chose this over the other order, in which both could have it for a moment.

**There is no two-phase commit.** Postgres could do it: both databases promise first, and then both commit. But if the program dies between promise and commit, the locks stay in both databases until somebody comes and decides. We would need it only if one booking touched two shards, and none does.

#### Infrastructure

```
        ┌──────────────────────────────────────────────────────────────────────────┐
        │                        Your Machine + OS + Docker                        │
        │            ┌─ network ────────────────────────────────────────────────┐  │
        │            │ ┌────────┐   ┌─────────────┐    ┌──────────┐             │  │
  Ben   │ 127.0.0.1  │ │  door  │ ┌►│ container a │◄─┬►│ people   │             │  │
   O  ◄─┼─► :8000 ───┼►│ nginx  │ │ └─────────────┘  │ └──────────┘             │  │
  /|\   │            │ │        │ │ ┌─────────────┐  │ ┌──────────┐ ┌──────────┐│  │
        │            │ │ to the │─┼►│ container b │◄─┼►│ shard1   ├►│ replica1 ││  │
        │            │ │ next   │ │ └─────────────┘  │ └──────────┘ └──────────┘│  │
  Cal   │            │ │ living │ │ ┌─────────────┐  │ ┌──────────┐ ┌──────────┐│  │
   O  ◄─┼─► :8000 ───┼►│ copy   │ └►│ container c │◄─┼►│ shard2   ├►│ replica2 ││  │
  /|\   │            │ └────────┘   └─────────────┘  │ └──────────┘ └──────────┘│  │
        │            │                               └► cache (Redis)           │  │
        │            └──────────────────────────────────────────────────────────┘  │
        └──────────────────────────────────────────────────────────────────────────┘
          each Postgres has a volume of its own; the copies read lists from the replicas
```

**Infrastructure** grows by three databases, and each has a reason. The second shard is the subject. `people` exists because a member belongs to no item, and one shard that also has the people would be a special one that everything depends on. Each shard needs its own replica, because a replica repeats one log. `people` gets none: it is asked small questions by key. **Data** does not grow. It is the same rows, in three places, plus one row per bucket. **Process** grows most: every list is now a question to all shards. No rule in `LendingDesk` changes.

**What happens when one of them stops?**

| Stopped | What members notice |
|---|---|
| One shard | its items get 503. The other items can be booked. Lists show what the other shard has, with the sentence of rule 5. The number beside "Notifications" does not go down |
| One replica | nothing. Its shard reads the lists itself, as in Challenge 12 |
| `people` | every request that needs to know who you are gets 503 |
| The tool that moves items | nothing, or its bucket waits until somebody runs the tool again |

A list could also fail as a whole when a shard is away. We show the part, because half a catalog is more use to a borrower than none, and nothing is decided by a list. But a list that lacks something must say so, and it is never kept in the cache.

This also shows an effect that is easy to miss. With two shards, *something* is broken about twice as often as with one database. But only half of the items suffer from it. `people` is still a single one, as `db` was.

### Compile-Time — How to Implement It

The run-time asks for one class that finds the shard, one that puts lists together, and one tool that moves a bucket. `desk.py`, `models.py`, `notifier.py` and `cache.py` stay as they are, line for line, and no package is added.

#### `people.sql` and `shard.sql`: one schema becomes two

The tables of `schema.sql` go to one file or the other, as in the table above. What is new in a shard:

```sql
CREATE TABLE buckets (                          -- the buckets that this shard has. A bucket is an item number modulo 1000
    bucket     INTEGER PRIMARY KEY,
    moving_to  INTEGER                          -- the shard that it was given to, until that one has it. NULL: it is ours
);
...
-- Rows that come from another shard wait here, where no question looks, until their bucket is ours. See move_items.py.
CREATE SCHEMA arriving;
CREATE TABLE arriving.items (LIKE items);
```

**What is lost:** `owner_id` and `borrower_id` can no longer say `REFERENCES members`, as no database can check a row in another one. What replaces it: these IDs come only from a session, a session does reference a member, and members are never deleted. That is a weaker promise than before. It rests on our code now, and no longer on the database.

#### `shards.py`: where does an item live?

```python
OURS = "SELECT bucket FROM buckets WHERE bucket = %s AND moving_to IS NULL"
TOGETHER, ALONE, ONLY_LOOK = " FOR SHARE", " FOR UPDATE", ""
```

```python
    @contextmanager
    def _at(self, item_id: int, opened, lock: str) -> Iterator[Counting]:
        """Go where we think it is, and let the shard say whether that is right. If not, look round and go again."""
        bucket, over = item_id % BUCKETS, monotonic() + GIVE_UP
        while True:
            shard, inside = self.where.get(bucket), False
            try:
                if shard is None:
                    raise Moved
                with opened(shard) as db:
                    if not db.execute(OURS + lock, [bucket]).fetchone():
                        note("moved", database=shard.name, bucket=bucket)
                        raise Moved
                    inside = True
                    yield db
                    return
            except (Moved, Unreachable) as problem:
                if inside:
                    raise
                self.look_round()
                ...
```

`writing(item_id)` and `reading(item_id)` call it. Things worth noticing:

1. **The question and the work are one transaction.** Asking first and booking in a second transaction would leave a gap for the mover.
2. **`inside`.** Once the block has begun, an error belongs to the caller. Going round again would run a booking twice.
3. **While a bucket is on its way,** no shard has it. The `...` waits up to 2 seconds for it and then says 503.
4. **At the very first start** `_give_out` spreads the buckets, once, and writes that down in `people`. If a shard later comes back with an empty volume, it has no buckets, and the product says that those items are away. It does not start a second, empty EQ-1001.

`Catalog.desk`, the one transaction that decides, changes in one line:

```python
            with self.shards.writing(item_number(display_code)) as db:
                desk, item_id = storage.load(db, display_code, self.clock, self.new_code, self.rules, to_change=True)
```

#### `gather.py`: one list from all shards

`Lists` of Challenge 7 now answers for one shard and returns rows. `AllLists` puts them together:

```python
    def search(self, who: str, filters: Filters, near: str, after: str | None = None) -> tuple[Page, Gathered]:
        found = self._gather(lambda lists: lists.search(filters, near, after), who)
        found.rows.sort(key=lambda row: (row["area_folded"] != near, row["id"]))
        return cut(found.rows, lambda row: ("near" if row["area_folded"] == near else "far", row["id"])), found
```

```python
        while True:
            rows, had, complete, away = [], Counter(), True, False
            for shard in self.shards:
                make = lambda lists: lists.at_one_moment(ask)
                try:
                    (some, ours), all_there = shard.read(who, make) if old_is_fine else (make(shard.main), True)
                except Unreachable:
                    away = True
                    continue
                rows, complete = rows + some, complete and all_there
                had.update(ours)
            times = [had[bucket] for bucket in buckets]
            if set(times) == {1}:
                return Gathered(rows, complete)
            ...
            old_is_fine = False                                     # a replica may not know yet that the bucket moved
            sleep(0.02)
```

1. **`shard.read` is `Replica.read` of Challenge 12,** once per shard. The number `changes of M-102` is counted in the shard where the change was made, and compared with that shard's own replica.
2. **`at_one_moment`** reads the buckets and the lines in one `REPEATABLE READ` transaction. If they came from two moments, the check would prove nothing.
3. **Two shards may be at two moments.** Within one item everything fits together, as always. Between two items, a list may show the later change and not yet the earlier one.
4. **We ask one shard after the other.** With two, that is the simple way. With twenty, you would ask them at the same time, and the slowest would decide how long the page takes.

#### `move_items.py`: a bucket moves

```python
        with source.writing() as old:
            old.execute(OURS + ALONE, [bucket])                                     # 1. from here on, bookings in this bucket wait
            with target.writing() as new:                                           # 2. copy, to where nobody looks
                empty(new)
                copied = {table: copy(old, new, table, bucket) for table in TABLES}
            for table in reversed(TABLES):                                          # 3. give it away: this commit decides
                gone = old.execute(f"DELETE {part_of(table)}", [bucket]).rowcount
                if gone != copied[table]:
                    raise RuntimeError(f"{table}: {copied[table]} rows were copied and {gone} deleted. Nothing was moved.")
            old.execute("UPDATE buckets SET moving_to = %s WHERE bucket = %s", (to, bucket))
        finish(shards)
```

`finish` does steps 4 and 5 for every bucket that has a note:

```python
            with shards.shards[given["moving_to"] - 1].writing() as new:            # 4. take it: from here on, bookings go on
                if not new.execute("SELECT bucket FROM buckets WHERE bucket = %s", bucket).fetchone():
                    for table in TABLES:
                        new.execute(f"INSERT INTO {table} SELECT * FROM arriving.{table}")
                    new.execute("INSERT INTO buckets VALUES (%s)", bucket)
                empty(new)
            with source.writing() as old:                                           # 5. the note is not needed any more
                old.execute("DELETE FROM buckets WHERE bucket = %s", bucket)
```

1. **Every move calls `finish` first.** So the cure for a killed mover is to run it again. No log and no plan have to survive: the rows in the two shards say how far it got.
2. **Doing step 4 twice changes nothing,** because it looks first whether the bucket is there.
3. **One mover at a time.** A lock in each shard sees to it. It belongs to *the connection that writes*. If a mover freezes and the shards give it up after 2 seconds, it loses the lock and the right to write in the same moment, and cannot do harm when it wakes up.
4. **Replicas hear of a move later than their shards.** For a moment, both of them or neither may show the bucket. The count of buckets notices this too, and then the shards themselves are asked.

#### `catalog.py`: a listing touches two databases

A new item needs a number from `people` and a row in its shard. The number comes first, and is saved together with the request key:

- **Killed between the two?** A number without an item is a gap, and gaps do no harm. The same key again finds the number and finishes the listing.
- **But a late finish could appear below higher numbers** that somebody has already seen. Then it takes a new number.
- **One listing at a time,** in the whole product, by a lock in `people`. Listing is rare, and this keeps the numbers in order.

#### `notifications.py`: "read" means what you saw

The button said "mark all as read up to N-7". With two shards, a notice can appear *below* the newest one, because the other shard committed a little later. It would be marked as read, and Ana would never see it. So the page now sends exactly the notices it has shown, and the button says "Mark these as read". And each notice has a button of its own, because the page can now name one: `{"shown": [{"item": "EQ-1001", "id": "N-21"}]}`. `N-21` alone names nothing, because every item counts its own.

The lines change in their place. All pages that you have loaded stay, and so does your position. That is one request, where the page needed two before: the change, and the list again.

#### `app.js`: which list lacks something?

The server marks an answer with the header `X-Partial`. In our first version, the page showed the sentence for every answer with this header, and that was wrong in three ways. The number beside "Notifications" is a list from all shards too, so the sentence stood on the page of the tent, which lacked nothing. Ben's page said "Nothing is open", although he had three requests in the lost shard. And his three unread notices became none.

Now the mark goes to the list that was made from the answer, and the sentence stands above the screen while something on it has that mark:

```js
// Marks what is on the screen because of an answer that lacks something. The mark stays with it, also on the way back from an item.
const marked = (answer, element) => {
  if (lacking.has(answer)) element.setAttribute("data-lacks", "");
  return element;
};
```

1. **"Nothing" is a claim.** It is only true if everybody answered. If not, the page says "Nothing to show right now", why, and "Try again".
2. **A number is a claim too.** While a shard is away, the number of unread notices can go up and not down.
3. **The mark stays until the list is made anew.** Say the first page came without shard 2, and then shard 2 came back. "Show more" goes on after the last line, and the missing items lie before it. With 52 items, the list ended with 32.

#### `door.conf`: one word would tie all items together

The door asks no other copy after a 503, since Challenge 10. There the reason was the files of the page. Here a second one comes: a 503 now mostly means "that shard is away", and every copy says the same. When we tried it with the door asking on after a 503, and with many people, three such answers were enough: the door gave up on all three copies, and people who wanted a tent in a healthy shard got a bare 502. **One word in the door's file, `http_503`, would tie all items together again.** The price is the one of Challenge 10: a copy that alone loses its connections shows its 503, and the person presses again.

`@again` stays as it is in Challenge 10. It is for a 502, which nginx says itself when it finds no copy, and not for the 503 of a copy. So a question that met a dead copy begins once more, and a question about a shard that is away does not.

#### `database.py` and `compose.yaml`

`ShardDatabase` is the `Impatient` connection of Challenge 12, now also for writing. If a shard gives no connection, or falls silent, it is left alone for 5 seconds, and then one request tries. In `compose.yaml`, the three databases share one block, and `replica.sh` learns from `$FOLLOWS` which shard to repeat. The ports 5432 to 5434 are open on your own machine only, for the tools.

### Build order

1. Copy `challenge-12-lending-desk` to `challenge-13-lending-desk`. Split the schema into two files, and start `people` and *one* shard with all 1,000 buckets. Every test of a booking passes, with `Shards.writing` as the only way in.
2. Look up names in `people`, and move the notifications to their items.
3. Start the second shard. Bookings work at once. Lists show half of the catalog, until you write `AllLists`.
4. Write `move_items.py` without a thought for being killed. Move a bucket, and watch a copy that has not heard of it being refused.
5. Kill the tool before every statement, and run it again each time. Write `finish`.
6. Let eight people book while buckets move. Search all the time, and watch items vanish from lists. Add the count of buckets.
7. Stop a shard while many people want its items. Add the header, the sentence and the 5 seconds. Try the door with `http_503` and without it. Stop a program between the two halves of a listing.
8. Write `split.py`, and bring your data over.

## Run It

A new product needs nothing special. This took 7.1 seconds here, with everything downloaded before:

```
$ docker compose up --build -d --wait
$ python move_items.py
shard 1: 500 buckets, 1 items: 0 2 4 6 8 10 12 14 16 18 ...
shard 2: 500 buckets, 1 items: 1 3 5 7 9 11 13 15 17 19 ...
```

**Move the drill,** with the product running. Then let Ana add a window to it, and ask the log about her request:

```
$ python move_items.py 1 1
Bucket 1 is in shard 1. 1 items with 8 other rows moved in 0.05 s.
$ docker compose exec a sh -c 'python /app/explain.py *.log 94e4df52366d98c9'
Request 94e4df52366d98c9 at c, Dec 24, 2026, 15:43:19
      0.1 ms  POST /api/items/EQ-1001/windows
      4.3 ms  a thread took it: M-101 is signed in
      5.6 ms  got a connection to shard 2 and began a transaction
      6.6 ms  shard 2 no longer has bucket 1, so ask every shard which it has
      6.9 ms  rolled back, nothing is saved
      9.4 ms  got a connection to shard 1 and began a transaction
     22.5 ms  has EQ-1001 to itself, and made its desk
     23.2 ms  a new request key
     23.6 ms  decided: EQ-1001 is In service
     28.2 ms  asked the database to commit
     28.8 ms  committed, 5 rows
     30.1 ms  answered 200

It got what it asked for.
```

The next request at this copy goes to shard 1 at once.

**Stop a shard.** Move the drill back with `python move_items.py 1 2`, and then, with the cookie of a signed-in browser:

```
$ docker compose stop shard2
$ curl -si -b cal.jar http://127.0.0.1:8000/api/items | grep -i "http/\|partial"
HTTP/1.1 200 OK
x-partial: yes
$ curl -s -o /dev/null -w "%{http_code} %{time_total}\n" -b cal.jar http://127.0.0.1:8000/api/items/EQ-1001
503 3.014639
```

The list has the tent and lacks the drill. In the browser, the sentence of rule 5 stands above it. The 3 seconds are the one request that tries.

Open the drill in the browser: `This page did not load. No answer. Try again.`, with a button. The tent can be borrowed all the while. A request for the drill ends after four tries with `No answer. Your request may have arrived. Press again: it will not be done twice.` Start the shard again with `docker compose start shard2`, and press "Try again", or the same button once more. There is one reservation.

**Kill the mover** at the worst moment, right after step 3. To hit it, put `os.kill(os.getpid(), 9)` in front of the second `finish(shards)` for a moment:

```
$ python move_items.py 1 1
Killed
$ python move_items.py
shard 1: 500 buckets, 1 items: 0 2 4 6 8 10 12 14 16 18 ...
shard 2: 499 buckets, 0 items: 3 5 7 9 11 13 15 17 19 21 ...
  bucket 1 was given to shard 1, which does not have it yet. Finish it: python move_items.py --finish
```

The drill is in no shard now, and its page says 503. Take the line out again and run `python move_items.py --finish`. Shard 1 then has 501 buckets and 2 items, and the page is back.

**Bring your data over.** Stop Challenge 12 with `docker compose down`, without `-v`, so its volume stays. Start that volume beside the new databases:

```
$ docker run -d --name old -p 127.0.0.1:5439:5432 -v resourcehub_db-data:/var/lib/postgresql postgres:18-alpine
$ docker compose up -d --wait people shard1 shard2
$ python split.py postgresql://resourcehub:demo@127.0.0.1:5439/resourcehub
items             100,000   = 50,000 + 50,000
reservations    1,021,856   = 511,410 + 510,446
activity        6,252,567   = 3,125,455 + 3,127,112
...
Every row arrived.
$ docker rm -f old && docker compose up -d --wait
```

These are lines from the large catalog, which took 3 minutes and 27 seconds. The old volume is only read.

### What did it change?

As in Challenge 12: the large catalog, 200 people with about 2 seconds between two clicks, 60 seconds, one run each on the same day, on one computer with 4 cores. Your numbers will differ.

| `python check.py --people 200` | Challenge 12 | Now |
|---|---|---|
| Processor time of what decides | `db` 13.8 s | shard 1 **4.3 s**, shard 2 **4.6 s**, `people` 3.9 s |
| Processor time of the replicas | 104.5 s | 51.8 s and 53.7 s |
| Processor time of the three copies | 44.8 s | 51.6 s |
| Searches (QR-03, target 300 ms), median and 95% | 36 and 314 ms | 48 and 267 ms |
| Confirmations (QR-04, target 500 ms), median and 95% | 16 and 38 ms | 19 and 45 ms |
| Answers with 5xx | 0 | 0 |

**Each shard does about a third of what `db` did,** and holds half of the data. That is the point of this challenge: with four shards it would be less again, for writing too. **Nothing got faster for a person,** and one computer cannot show more, because all databases share 4 cores. The median search got slower, since it now asks two databases and waits for both. (The 95% lies near the target and jumps between runs. An earlier run of ours, still with 64 buckets, had 333 ms.)

**How long do bookings wait for a move?** We asked for items of bucket 1 all the time, from four connections, and moved it three times: 100 items with about 10,600 other rows in 0.55 to 0.62 seconds. The longest booking of those items took 634 ms, and the longest in another bucket of the same shard 71 ms. With the 200 people of `check.py` on top, four moves took between 0.8 and 3.7 seconds, the longest booking 2.5 seconds, and 4 of 899 were told to try again. So move buckets when it is quiet.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The tables of times above, and the times of a move under load, are separate measurements, and they are not part of the saved run.

The PRD's check is: **each booking uses one part only, and moving items between parts loses nothing.**

| Area | Test |
|---|---|
| One part only | through the door, each of 10 bookings raises the transaction counter of one Postgres server by one, and those of the other two by none. (The demo counts its pickup codes in `people`, which adds one there for every 33rd code. Real codes are random.) In the log, every step of a whole loan begins one transaction, in the shard of its item |
| Killed at every point | the mover has 61 points: before every statement and around every commit. Killed at each: 36 times the old shard still had the bucket, 18 times nobody, 7 times the new one, and never two. After the next run, every row was there once |
| Moves under load | eight people at two copies book and cancel on six items while their buckets move 20 times: 2,476 confirmed, and exactly these are in the database. 213 walks through all items at the same time, none with a gap or a repeat |
| In containers | 600 rounds of the race while buckets move and the mover is killed: one winner in each round |
| Two movers, a frozen one | the second is refused. The frozen one loses its locks after 2 seconds, and when it wakes up it can write nowhere |
| A late copy | is refused by the old shard and books in the new one. Without the question "is it yours?", it finds no such item |
| Lists | every test of Challenge 7, against two shards. Without the count of buckets, a list is wrong while a bucket moves |
| A shard stopped or frozen | the other items are booked, while many people ask for the lost ones. Lists carry the note, are not cached, and are whole again afterwards |
| What a person reads | in Chrome, with the drill's database away: the sentence stands on the six lists and on no other screen, nobody reads that they have nothing, and the number of unread notices stays. "Try again" shows everything when the shard is back. The page of the drill says that it did not load, and one press before and one after make one reservation |
| One notice | in Chrome: of 25, the pressed one is marked, and nothing moves. With two pages loaded, "Mark these as read" marks what is on the page, and not the one that came meanwhile |
| A copy killed | 15 times, and the next six questions through the door are answered each time |
| A copy starts without a shard | it serves the rest, and finds the shard later. A shard that comes back empty gets no buckets |
| A listing killed in the middle | the same key finishes it, once. If higher numbers were given meanwhile, it gets a new one |
| Own changes (Challenge 12) | 600 random steps with replicas that stand still, checked for each shard |
| `split.py` | a database left by the program of Challenge 12 arrives row by row, people go on where they were, and a second try after a stop works |

**Every earlier test still passes.** Changed openly: the tests open three databases instead of one, notices are marked one by one, the tests of `move.py` left with it, and a list is compared with its replica for each shard.

## What's Missing

- **A move is started by hand,** one bucket at a time. For a third shard, add a container and an address at the end of `SHARD_URLS`, restart the copies, and move every third bucket in a loop. Nothing here notices that one shard is fuller or busier than the other.
- **One very popular item stays in one shard.** Sharding divides items, and never the work on one item.
- **Jobs that belong to an item,** such as deadlines, reminders and emails, are still found by a sweep in every copy that asks every shard. Challenge 14 gives them a queue.
- **Activity and notifications belong to people, and live with items.** So each page of them asks every shard. Challenge 15 gives the activity history a home of its own, built from events. Notifications stay with their item.
- **"Leave it alone for a while" now exists three times,** for Redis, replicas and shards, each written by hand. A frozen shard can hold up a first request for some seconds. Challenge 16 makes one careful tool of them.
- **Every list asks every shard.** With 20 shards, one search would be 20 questions, and the slowest decides. Challenge 17 keeps ready-made views.
- **"At most three borrowings at once" would cross shards,** as Ben's three items can be in different ones. It is the first rule that one transaction cannot check. Challenge 18 takes it up.
- **`people` is a single one,** and nobody takes over for a lost shard. A replica could, but choosing a leader safely is the subject of 19 and 20, on other examples. Backups are still open, and are harder now: three backups are three different moments.

## Notes

- **Shard by what you decide on.** Our rules look at one item, so the item is the key. If a rule had looked at one borrower, this design would be wrong.
- **What a transaction covers must live together.** Look for the transactions first, and the cut shows itself.
- **The one who has the data says so.** Directories and memories may be old. The shard answers in the same transaction in which it writes.
- **When two databases must change, make one commit the decision,** and make everything after it something that can be repeated.
- **An answer from many places needs a check that it is whole.**

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| Two-phase commit | one change in two databases | no booking needs it, and a crash in between leaves locks that wait for a person |
| A directory of buckets in `people` | one place to look | it could disagree with the shards. With hundreds of shards, asking all of them would cost too much, and it would be right |
| Copy first and catch up, then lock | a shorter wait during a move | a second kind of copying. Smaller buckets were one number |
| An error for a list if a shard is away | no list with gaps | half of the product would hide the other half |
| Shards by area, such as Ann Arbor | a nearby search asks one shard | an item can change its area, and a big city makes a full shard |
| A ready-made product that spreads tables | much of this page for free | you would not see what it does, and it asks for the same choice of a key |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `shard1`, `shard2` with everything about an item, its request keys and first results | Item shards | this is their final form |
| `replica1`, `replica2` | Read replicas, "copies, seconds behind" | this is their final job |
| `AllLists` asks every shard | Read queries on Read views | 17 |
| A sweep per copy asks every shard | Background jobs | 14 |
| `activity` in the shards, read by asking every shard | Activity history, built from the Event log | 15 |
| `notifications` in the shards | written by a reader of the Event log, and still in the shards | 15 |
