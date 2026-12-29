# Challenge 14 — Task Queues

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,175 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-13-sharding`. Next: `challenge-15-kafka-events`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

ResourceHub tells people things only while they look. Ben is reminded an hour before he collects the drill, but the reminder waits in the app, and Ben is in his garden. PRD FR-26 asks for more: "Reminders and important updates are also sent by email."

The simple way would be to send the email inside the booking. Then every booking waits for a mail server that is not ours. If that server is slow, booking is slow. If it is down, do we refuse the booking? And if the booking is rolled back after the letter has left, Ben holds a confirmation of something that never happened.

There is a second thing that we do in a clumsy way. Requests expire and reminders appear because a **sweep** in each copy asks every shard every 10 seconds whether something is due. Three copies ask the same question, and if work on one item fails, nobody writes that down.

Both are work that may happen a little later. A **job** is a note about such work: "look at EQ-1001 at 1 PM", "send notice N-2 by email". A **task queue** is the list of these notes, and a **worker** is a program that takes one after the other and does it.

**A word on terms.** "Message queue" is an umbrella for several things. Two are easy to mix up:

- A **task queue** says: *do this*. Each job goes to one worker, and then it is gone. That is this challenge.
- An **event stream** says: *this happened*. Many readers can react to the same event, and it stays. That is Challenge 15.

The difficult part is a worker that dies in the middle of a job. Somebody has to do the job again, and nobody knows how far the first one came. **So a job can run twice, and this page is mostly about making that harmless.**

## Product

What a member notices: reminders and important updates also come by email. The page Notifications says to which address. In the demo, no letter leaves your computer. They all land at `http://127.0.0.1:8025`, where you can read them.

For whoever runs the product:

| Command | What it does |
|---|---|
| `docker compose up --build` | starts thirteen containers now: `worker1`, `worker2` and `mail` are new |
| `python worker.py [--demo] [--name worker1] [--mail HOST:PORT]` | one worker. Start as many as you like |
| `python jobs.py` | how much is waiting, and which jobs keep failing? |
| `python jobs.py --again` | tries everything that failed once more, now |
| `python explain.py *.log ID` | also explains one job, step by step |

In the demo, `+1 hour` now only moves the clock. The workers find what is due, usually within a second. If you stand on Notifications, the page offers to show what has arrived.

### Which notices go by email?

The PRD says "reminders and important updates" and does not list them. This list is a choice made here:

| By email and in the app | Only in the app |
|---|---|
| all five kinds of reminder | Loan started |
| Reservation requested, confirmed, declined, cancelled, expired | Loan returned |
| Return claimed, return disputed | Issue settled |
| Issue reported, loan lost | |
| Pickup address changed | |

The left side is what somebody must answer, or must plan for. The right side happens while both people stand together, or can wait.

### The strict rules

1. **A booking never waits for a worker or for email.** With `mail` stopped or hanging, and with all workers stopped, everything can still be booked.
2. **A job is saved with the change that needs it,** in one commit. There is no change without its job, and no job for a change that was rolled back.
3. **A deadline counts from the moment it passes** (BR-08), even if no worker looks. The job only writes it down and tells people.
4. **A worker may die at any moment.** Another one takes its job after 60 seconds, and no change is made twice.
5. **Every letter is sent at least once.** In rare cases it is sent twice, see below. It is never lost silently.
6. **A job that fails is tried again,** after pauses that grow from 2 seconds to an hour. After 40 tries, about a day, it is given up. It stays in the table, where `python jobs.py` shows it.
7. **One bad job does not hold up the others.**
8. **A letter says what the notice in the app says,** with the same words and the same time, on the clock of the item. It never has a pickup code or an address in it. The code stays in the app.

### What this delivers

FR-26, and for email QR-06 ("Borrowing when email, search or another supporting part is down: still works"). FR-15 (requests and reservations expire on their own) is done by jobs now. From the PRD's exceptions, the row "Email is unavailable: lets borrowing carry on and sends messages later" (BR-14). BR-08, BR-11 and BR-17 must hold although jobs repeat. It is a further step to milestone M5.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). Here, start with one question for each kind of job: *what if it runs twice?* The answer decides what the table must hold.

### Run-time — What's Actually Happening

![Ana approves R-1. Her browser gets "200 Confirmed" before any letter is sent. In container a, Catalog writes the change and its jobs in one commit, along a green line to shard2. There, a yellow table called jobs holds one row for each job: look at EQ-1001, due Saturday 1 PM; email N-2, due now; and email N-1, due now, after 3 tries, again in 6 seconds. The jobs move with their item. Two new containers, worker1 and worker2, run python worker.py from the same image. They have no port. A worker takes a job for 60 seconds, looks at the item or sends the letter, and then the job is gone. If it is killed, another one takes the job. Workers ask both shards, and speak SMTP to the new container mail, which is Mailpit and keeps all letters at 127.0.0.1:8025. Ben asks for his notifications and finds "Reminder: pickup is near", though nobody had opened the item. At the bottom: a booking never waits for a worker or for the mail server, and a deadline counts at its moment, even if no worker is there.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

One new table in each shard:

```
 item_id | kind  | number |          due           | tries |       try_after        |  error
---------+-------+--------+------------------------+-------+------------------------+----------
    1001 | look  |      0 | 2027-01-09 18:00:00+00 |     0 | 2026-12-24 18:01:57+00 |
    1001 | email |      1 | 2027-01-08 15:00:00+00 |     3 | 2026-12-24 18:02:09+00 | gaierror
    1001 | email |      2 | 2027-01-08 15:00:00+00 |     3 | 2026-12-24 18:02:06+00 | gaierror
```

There are two kinds of job, and each belongs to an item:

- **look**: open the desk of this item at that moment. Opening a desk applies its deadlines and gives its reminders, as it has since Challenge 5. An item needs only one such job, for its *next* moment. The column `wake_at` of `items` said the same until now, so it goes away.
- **email**: send notice N-2. The job holds only the number. The text is in the notice, and the address is looked up in `people` when the letter is sent.

**Why does a job live in the shard of its item?** Because of rule 2: one commit is one database. It also means that a job must move when its bucket moves. So `jobs` joins the list of tables in `move_items.py`, and has a twin in `arriving`.

**Why two times?** `due` is when the work should be done, by the clock of the product. In the demo that clock stands still until you press a button. A pause between two tries must pass by itself, so `try_after` follows the real clock of the database.

**Why a table, and no broker?** A **broker** is a server made for queues, such as RabbitMQ. With one, a booking would write to two systems: the change to Postgres, the job to the broker. Between the two, we could die. Then there is a change without a job, or a job without a change. In one table and one commit, that cannot happen. A broker is worth its price when there are more jobs than the database can carry, or when workers of other products must not see our tables.

#### Process

One round of a worker, for each shard:

1. **Take.** Find the oldest job that is due, and mark it: one more try, and nobody else for 60 seconds. Commit.
2. **Do it.** Open the desk, or send the letter.
3. **It is done:** the row goes away, or gets its next time. **It failed:** note why, and when to try again.
4. If no shard had a job, wait for a second. Then ask again.

**Many workers, one table.** Two workers would find the same oldest job. With a plain lock, the second would wait for the first, and all workers would stand in one line. So the question says `FOR UPDATE SKIP LOCKED`: *lock it for me, and if somebody has it, give me the next one.*

**A worker that dies.** The 60 seconds in step 1 are a **lease**: the job is yours, but only for a while. The worker does not have to give it back, so it may die, freeze or lose its network. When the lease has run out, the job is free again. We could also hold a database lock during the whole job. Then the database would notice a dead worker at once, but a transaction would stay open while we wait for a mail server, and since Challenge 10 our databases end those after 2 seconds.

**Why does "exactly once" not exist here?** A worker has two things to do: the work, and noting that it is done. If they are in different systems, it can die between them. Whichever comes first, one order may do the work twice, and the other may not do it at all. So we choose **at least once**, and make the second time harmless.

![A job runs twice. The row "look at EQ-1001", due Saturday 2:30 PM, is free, then taken for 60 seconds, the lease, with one try. Worker 1 opens the desk, R-1 expires, notices are written, and it is killed before the commit. Postgres rolls back, nothing has happened, and the row still says taken. Worker 2 works on other jobs, and only the end of the lease tells it that somebody must have died. It takes the job, two tries, and one commit makes R-1 Expired, writes two notices and two emails to send, and removes the job. Below, two boxes. A look is one system, so its work happens once: the work and the note that it is done are one commit, and a second time finds nothing due. An email is two systems, so it goes once or twice: is it still mine, send the letter, then a red line, then delete the job and commit. Killed at the red line, the letter is out and the job is still there, so it is sent again with the same Message-ID. The other order would lose letters. At the bottom, a job that fails is tried after 2, 4, 8, 16, 32 seconds and so on up to an hour, and after 40 tries it is given up. The row stays, and python jobs.py shows it.](./concept.png)

**Look, twice: harmless.** The work and the note "it is done" are rows in the same shard, so they are one commit. If the worker dies before it, Postgres rolls back, and nothing has happened. If it dies after it, the job is gone too. And if a frozen worker wakes up late and opens the desk again, the desk finds nothing that is due. So here the *work* happens once, though the *job* may run twice.

**Email, twice: a second letter.** The mail server is not in our transaction. A worker that dies after sending and before the commit leaves a job that looks undone. Another worker sends the letter again. The same happens if the server has the letter but its answer does not reach us, or if a worker freezes for a minute just before it sends. Nothing in ResourceHub changes twice, but Ben gets two letters. We do three things about it:

- The commit comes right after the letter, so the gap is short: about 2 milliseconds in the log of our runs.
- Just before sending, the worker asks whether the job is still its own. If it was frozen, somebody else has it by now, and it does nothing.
- Each letter has a **Message-ID** that is the same at every try, such as `<EQ-1001.N-2@resourcehub.example>`. A mail service or mail program *may* show the two as one. We cannot count on it, and Mailpit shows both.

**What remains, plainly: a crash between sending and noting it sends a second email.** The other order, first delete and then send, would lose the letter instead. Two letters are a small nuisance, and a lost reminder can be a missed pickup.

**A job that fails again and again.** Say Ben's address does not exist any more. The pauses grow: 2 seconds, 4, 8, up to an hour. That gives a server that is ill some rest, and lets other jobs go first. Each pause is also shortened by chance, by up to a half, so that a thousand letters that failed in the same second do not come back in the same second. After 40 tries the job is given up. We do not delete it: it is a promise that we did not keep, and somebody should know.

**Who sees it?** Whoever runs the product, with `python jobs.py`. It names the item, the number of the notice and the kind of error, but no address, as the PRD wants no "names, emails or addresses" in internal records of problems. Ben has the notice in the app all the time.

**When all workers are gone,** nothing is decided wrongly. Every desk applies its deadlines when it is opened, whoever opens it. R-1 cannot be collected at 2:31 PM, and its slot is free. What is late is telling people.

#### Infrastructure

```
   Ben ◄──► 127.0.0.1:8000 ──► door ──► a, b, c ──┬──► people, cache
                                                  │
                                    change + jobs │      ┌──────────┐    ┌──────────┐
                                    in one commit ├─────►│ shard1   ├───►│ replica1 │
                                                  │      │   jobs   │    └──────────┘
                                                  │      └────▲─────┘
                                                  │      ┌────┼─────┐    ┌──────────┐
                                                  └─────►│ shard2   ├───►│ replica2 │
                                                         │   jobs   │    └──────────┘
                                                         └────▲─────┘
                                                              │ take, do, done
                                                    ┌─────────┴──────────┐
                                                    │ worker1    worker2 │
                                                    └─────────┬──────────┘
                                                              │ SMTP
                                                         ┌────▼─────┐
   you  ◄──► 127.0.0.1:8025 ◄────────────────────────────┤   mail   │
                                                         └──────────┘
```

**Infrastructure** grows by three containers, and each has a reason. `worker1` exists because a copy that answers people should not wait for a mail server. `worker2` exists because one worker may die, and it shows that two can share the work. `mail` runs **Mailpit**, a small server that accepts letters like a real one and shows them instead of sending them on. **Data** grows by one table. **Process** changes most: the three sweeps are gone, and a booking now leaves notes for somebody else.

The workers use the image of the copies with another start command. So they have the same `LendingDesk`, and there is still only one place where rules live.

| Stopped | What members notice |
|---|---|
| One worker | nothing. The other one does everything. A job in hand waits for up to a minute |
| Both workers | no letters, and a reminder only when somebody opens the item. Every deadline still counts. The letters come later |
| `mail` | letters come later. The app has every notice |
| One shard | as in Challenge 13. Its jobs wait inside it, and the workers go on with the other one |
| `people` | workers can look up no name and no address, so they try again later |

### Compile-Time — How to Implement It

The run-time asks for a table, a few questions about it, and a loop. `desk.py`, `models.py`, `shards.py` and the screens stay as they are, line for line, but for one sentence on Notifications. No package is added: sending email is in Python's standard library (`smtplib`). `sweep.py` goes away, and so does `split.py`, whose work is done.

#### `shard.sql`: the queue

```sql
CREATE TABLE jobs (                             -- work that may happen a little later, see jobs.py
    item_id    INTEGER NOT NULL REFERENCES items,
    kind       TEXT NOT NULL CHECK (kind IN ('look', 'email')),
    number     INTEGER NOT NULL,                -- of the notice to send. 0 for a look: an item has one at most
    due        TIMESTAMPTZ NOT NULL,            -- when it should be done, by the clock of the product
    tries      INTEGER NOT NULL DEFAULT 0,
    try_after  TIMESTAMPTZ NOT NULL DEFAULT now(),      -- no worker takes it before that, by the clock of this database
    error      TEXT,                            -- why the last try failed
    PRIMARY KEY (item_id, kind, number)
);
CREATE INDEX jobs_by_time ON jobs (kind, due);
```

The primary key says what the job *is*. So the same letter cannot be ordered twice, and an item cannot collect a pile of looks.

#### `catalog.py`: the change and its jobs

At the end of `Catalog.desk`, inside the transaction that has always been there:

```python
                for notice in storage.add_notifications(db, item_id, notices):
                    if by_email(notice):
                        jobs.email(db, item_id, notice.id, notice.sent_at)
                if desk.wake_at != wake_at:
                    jobs.look_at(db, item_id, desk.wake_at)
```

These lines are all that a booking knows of the queue. `by_email` is the list from above and lives beside `NOTICES` in `notifier.py`. `desk.wake_at` is the next moment that matters, as since Challenge 7.

#### `jobs.py`: take, done, put off

```python
TAKE = f"""
UPDATE jobs SET tries = tries + 1, try_after = now() + make_interval(secs => %(lease)s), error = NULL
WHERE (item_id, kind, number) = (
    SELECT j.item_id, j.kind, j.number
    FROM jobs j JOIN buckets b ON b.bucket = j.item_id %% {BUCKETS} AND b.moving_to IS NULL
    WHERE j.kind = %(kind)s AND j.due <= %(now)s AND j.try_after <= now() AND j.tries < {MOST_TRIES}
    ORDER BY j.due LIMIT 1
    FOR UPDATE OF j SKIP LOCKED FOR SHARE OF b SKIP LOCKED)
RETURNING item_id, kind, number, tries"""
```

Things worth noticing:

1. **The lease and the pause are one column.** "In a worker's hands until 5:01" and "resting until 5:01" mean the same for everybody else: not before 5:01.
2. **The try is counted when it begins.** Some jobs may kill their worker, for example by using up all memory. Nobody would be left to count such a try afterwards, and it would go on for ever.
3. **`FOR SHARE OF b`** is the rule of Challenge 13: who changes something of an item holds the row of its bucket. The mover holds that row alone, so the jobs of a bucket on its way are skipped. The worker does not wait for them.
4. **Looks before letters.** `take` asks for a look first, and only then for an email. If the mail server hangs, each letter takes 5 seconds, and a reminder should not stand behind a hundred of them. This costs little: with 100,000 looks that are due later in one shard, the two questions took 0.3 ms together (median of 200).

```python
def done(shards: Shards, job: dict) -> None:
    with shards.writing(job["item_id"]) as db:          # wherever the item is by now
        db.execute(f"DELETE FROM jobs {THIS}", job)


def put_off(shards: Shards, job: dict, error: BaseException) -> None:
    """Try again later: after 2 seconds, 4, 8 and so on, up to an hour. A little chance keeps a thousand jobs from coming back together."""
    pause = min(2 ** job["tries"], LONGEST_PAUSE) * random.uniform(0.5, 1)
    with shards.writing(job["item_id"]) as db:          # not if somebody else has taken it since
        db.execute(f"UPDATE jobs SET try_after = now() + make_interval(secs => %(pause)s), error = %(error)s {THIS} AND tries = %(tries)s",
                   job | {"pause": pause, "error": type(error).__name__})      # its message may hold an address
```

5. **Not the shard where we took it.** While we worked, the bucket may have moved. `Shards.writing` finds the item wherever it is now, as for every booking.
6. **`AND tries = ...`** is the number of *our* try. A worker that was frozen for an hour holds an old number, so its bad news changes nothing. `done` needs no such check: a letter that is out is out, whoever sent it.

#### `worker.py`: the loop

```python
    def do(self, job: dict) -> None:
        """Whatever goes wrong with one job, the next one gets its turn."""
        with tracing(self.log):                     # each job has an ID of its own, like a request
            ...
            try:
                if job["kind"] == "look":
                    self.look(job)
                else:
                    self.email(job)
            except Exception as error:
                note_failure(error)
                with suppress(Unreachable):         # then the lease ends by itself
                    jobs.put_off(self.catalog.shards, job, error)

    def look(self, job: dict) -> None:
        with self.catalog.desk(f"EQ-{job['item_id']}"):
            pass                                    # opening the desk does everything that is due, and sets the time of the next look
```

A look has no `done`. Opening the desk writes the next look, or removes the last one, in the same commit as the changes. A letter needs it:

```python
    def email(self, job: dict) -> None:
        with self.catalog.shards.reading(job["item_id"]) as db:
            notice = db.execute(LETTER, job).fetchone()
        if notice is None:                          # we were away for so long that another worker has it, or has sent it
            return
        self.send(self.letter(job, notice))
        note("sent")
        jobs.done(self.catalog.shards, job)
```

1. **`LETTER` asks for the notice of the job with *our* number of tries.** That one question fetches the text and tells us whether the job is still ours.
2. **No transaction is open while we send.** The mail server may take its time, and nobody waits for a lock of ours.
3. **`send` waits 5 seconds for each answer,** which is one time limit and nothing cleverer. The whole conversation has about eight answers, so it ends within the lease.
4. **Good-bye is not part of the job.** If the server has taken the letter and then fails at `QUIT`, that must not count as a failure, or we would send it again.
5. **SIGTERM ends the loop after the job in hand.** So `docker compose stop` leaves no lease behind. It is only politeness, as killing must be safe anyway.
6. **A worker with the wrong clock does not start.** Without `--demo` it would take the time on your wall for the time of the demo, and end requests that still wait. So it asks the same question as a copy, before it does anything: `This database holds a demo. Give the product one of its own.`

#### `app.js`: the page is quicker than the worker

Ben stands on Notifications and presses `+1 hour`. The page moves the clock and reads its list again. The worker asks once a second, so the reminder often is not there yet. Then Ben would look at a list that lacks the one line he waits for.

The page already knows this case, since an owner can stand there while a request arrives. It looks again two seconds after the button, and then every ten seconds. If something new is there, it says `More notifications have arrived.` with the button "Show them". Nothing moves under the reader. So the queue needs no code of its own here, and the page gets only the sentence with the address:

```js
  return [head("Notifications", `${CLOCKS} Reminders and important updates also go to ${me.email}.`, these), more, list];
```

"Go to", and not "were sent to": the page does not know what the mail server has taken. With `mail` stopped, the notice is in the app at once, and the sentence is still true, as the letter comes later.

#### `move_items.py`, `api.py`, `compose.yaml`

`TABLES` gets `"jobs"`, and `arriving` a table for it. The route behind `+1 hour` loses its line that applied all deadlines. In `compose.yaml`, a worker is a copy with another start:

```yaml
  worker1:                                      # does the jobs that wait in the shards
    <<: *copy
    entrypoint: ["python", "/app/worker.py"]
    command: ["--demo", "--name", "worker1", "--mail", "mail:1025"]
    healthcheck: { disable: true }              # it has no address to ask
```

`a`, `b` and `c` do not get the address of the mail server. They have no use for it, and nothing waits for `mail` to start.

### Build order

1. Copy `challenge-13-lending-desk` to `challenge-14-lending-desk`. Add the table to `shard.sql`, to `TABLES` and to `arriving`. Every test still passes.
2. Replace `wake_at` with the job `look`. Write `take` and a worker that knows only looks. Delete the sweep. All tests of deadlines and reminders pass, now through the queue.
3. Start eight workers at once in a test, and see that they share the work.
4. Write the job `email` with its notice, and send to a small mail server that your test runs. Only then add Mailpit.
5. Make the mail server refuse, hang, and swallow its answer. Write `put_off`, and give up after 40 tries.
6. Kill the worker before every statement, and before and after sending. Compare the data with a run that nobody disturbed. Count the letters.
7. Move a bucket while its jobs wait, and while a letter is on its way.
8. Write `python jobs.py`, and add the three containers.

## Run It

**A new product** needs nothing special. The start took 9 seconds here, with everything downloaded before:

```
$ docker compose up --build -d --wait
```

**With your data of Challenge 13,** the shards have no table `jobs` yet. Stop the copies, and give each shard its queue once. `add_jobs.sql` makes the same table as `shard.sql`, turns each `wake_at` into a look, and drops that column:

```
$ docker compose up -d --wait shard1 shard2
$ docker compose exec -T shard1 psql -U resourcehub -v ON_ERROR_STOP=1 < add_jobs.sql
$ docker compose exec -T shard2 psql -U resourcehub -v ON_ERROR_STOP=1 < add_jobs.sql
$ docker compose up --build -d --wait
```

**One loan.** In the browser, let Ana add a window on Saturday, January 9, from 9 AM to 6 PM. Ben asks for the drill from 2 to 5 PM, and Ana approves. Then:

```
$ python jobs.py
shard 1: 0 items to look at, now or later. 0 emails to send. 0 jobs were tried before
shard 2: 1 items to look at, now or later. 0 emails to send. 0 jobs were tried before
```

Two letters have gone, and the drill waits for its next moment: 1 PM on Saturday. Move the clock there, with one day and three hours. `http://127.0.0.1:8025` now lists four letters: one about the request, one about the confirmation, and "Reminder: pickup is near (EQ-1001)" for both of them. Ben's reads:

```
Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.

Written Sat, Jan 9, 2027, 1:00 PM. An email can be late. Sign in to see how things stand now.
```

Nobody had opened the drill. Each job has an ID in the log of its worker, and `explain.py` knows it:

```
$ docker compose exec a sh -c 'grep taken worker*.log | tail -3'
$ docker compose exec a sh -c 'python /app/explain.py *.log 8805a7a66508dd59'
Request 8805a7a66508dd59 at worker1, Dec 24, 2026, 17:53:02
      0.0 ms  a worker took the job: look at EQ-1001, try 1
      0.7 ms  got a connection to shard 2 and began a transaction
      6.7 ms  has EQ-1001 to itself, and made its desk
     12.7 ms  asked the database to commit
     13.1 ms  committed, 6 rows

The job is done.
```

**Kill a worker in the middle of a job.** Let the mail server hang, so that there is time. Ana cancels R-1 while only `worker1` is there, and within 5 seconds it dies:

```
$ docker compose stop worker2 && docker compose pause mail
                                        (now Ana cancels)
$ docker compose kill worker1
$ docker compose unpause mail && docker compose start worker2
$ python jobs.py | tail -1
shard 2: 0 items to look at, now or later. 1 emails to send. 0 jobs were tried before
$ docker compose exec a sh -c 'grep -h "\"number\": 5" worker*.log'
{"at": "2026-12-24T17:54:09.904+00:00", "id": "0fabc8fac51a73e8", ..., "number": 5, "tries": 1}
{"at": "2026-12-24T17:55:10.587+00:00", "id": "942d22180753fad7", ..., "number": 5, "tries": 2}
```

`worker2` has nothing to do for a minute, because the job still belongs to a dead worker. Then it sends the letter, once.

**See the second letter.** Write `os._exit(1)` in front of `jobs.done` in `worker.py`, stop `worker2`, and run `docker compose up --build -d --no-deps worker1`. When the next notice is due, the worker dies right after sending. Take the line out, start everything again and wait a minute. Mailpit then has the same letter twice, both with `Message-ID: <EQ-1001.N-3@resourcehub.example>` in our run.

**Take the mail server away.** `docker compose start worker1`, then `docker compose stop mail`. Cal asks for the same slot, and Ana approves:

```
$ python jobs.py
shard 1: 0 items to look at, now or later. 0 emails to send. 0 jobs were tried before
shard 2: 1 items to look at, now or later. 4 emails to send. 4 jobs were tried before
  EQ-1001  email of N-6    3 tries, again in 3 s: gaierror
  EQ-1001  email of N-7    3 tries, again in 4 s: gaierror
  EQ-1001  email of N-8    3 tries, again in 2 s: gaierror
  EQ-1001  email of N-9    3 tries, again in 3 s: gaierror
$ docker compose start mail
$ python jobs.py --again
shard 1: 0 jobs will be tried now
shard 2: 4 jobs will be tried now
```

Cal had his confirmation at once. (`gaierror` is Python's word for "I know no server with that name".) Without `--again` the letters would go out by themselves, at their next try. Mailpit keeps its letters only while it runs, so after the stop you find just these four.

**Stop both workers, and move the drill.** `docker compose stop worker1 worker2`, and move the clock by an hour and a half, past Cal's pickup deadline:

```
$ python move_items.py 1 1
Bucket 1 is in shard 1. 1 items with 28 other rows moved in 0.07 s.
```

Ana tries to hand over all the same, and is told: `R-2 is Expired (pickup missed), so it cannot be handed over.` The deadline did not wait for a worker. Now `python jobs.py` shows two emails, in shard 1. Start the workers, and both arrive.

### What did it cost?

Four people at once borrow 400 drills through the door, twice in a row, on one computer with 4 cores. The same script ran against Challenge 13. Your numbers will differ.

| Time to confirm (QR-04, target 500 ms for 95%) | median | 95% |
|---|---|---|
| Challenge 13 | 27 and 28 ms | 67 and 85 ms |
| Now, with two busy workers beside it | 34 and 38 ms | 81 and 82 ms |
| Now, with a mail server that hangs | 28 and 30 ms | 69 and 74 ms |
| Now, without workers | 27 and 29 ms | 64 and 73 ms |

**Writing the jobs costs a booking nothing that we could measure.** The workers cost something, because here they share the four cores with everybody else. A mail server that hangs makes no booking slower. Afterwards, the two workers sent the waiting letters at about 280 a second.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The times under "What did it cost?" are separate measurements, and they are not part of the saved run.

The PRD's check is: **a job stopped halfway is retried with no change made twice, and an email outage doesn't stop borrowing.**

| Area | Test |
|---|---|
| Killed at every point | one look and three letters have 173 points: before every statement, around every commit, before and after sending. Killed at each, and finished by another worker: the data was always the same as without a kill. Every letter arrived, and after 18 of the 173 one of them came twice, always between sending and noting |
| Everything at once | people book, time passes and buckets move, while 25 workers are killed at random. Each of the 103 expiries was written once and each notice given once. Of 1,156 letters none was lost, and 7 came twice |
| In containers | both workers killed 14 times in all while Ben books: no job lost |
| A frozen worker | wakes up after others have done its look and its letter. It changes nothing and sends nothing |
| Many workers | eight at once share 36 letters and 6 items, and nothing is done twice |
| Written together | a change that is rolled back leaves no job |
| No workers | after its deadline a reservation cannot be collected or approved, and its slot is free. A worker that comes late finds the deadline applied and tells nobody twice |
| Email is away | stopped, refusing or hanging: bookings, deadlines and reminders in the app go on. Every letter comes later |
| A job that always fails | other letters go out. After 40 tries nobody takes it, `jobs.py` shows it without the address, and `--again` sends it. So also for a job that kills each worker |
| A bucket that moves | jobs go with it, with their tries and leases. A letter on its way is noted in the new shard. A worker skips a bucket that is just moving |
| What a letter says | the notice, to the address of today, without code or pickup address |
| Letter and page | one loan with all 14 kinds of letter, in Detroit and in Chicago: each of the 50 letters has the words and the time of its notice in the app, and nothing else |
| The open page | in Chrome: Ben stands on Notifications and presses `+1 hour`, and the worker comes after the page was drawn. Within 5 seconds the page offers the reminder. Its letter has the words and the time of the row |
| The wrong clock | a worker or a copy without `--demo` does not start at a demo, and one with `--demo` does not start at real data |
| The way from Challenge 13 | `add_jobs.sql` leaves a shard with the same tables as a new one |

**Every earlier test still passes.** Changed openly: tests that waited for the sweep start a worker, or do what is due themselves; `wake_at` is read from the job; the test that counts transactions stops the workers first, as they have their own. The tests of `split.py` left with it.

## What's Missing

- **A mail server that hangs is asked again for every letter.** Each letter costs a worker 5 seconds. Challenge 16 stops calling a part that fails, for a while (a circuit breaker), and makes the time limits one careful tool.
- **Notices and jobs are written inside the booking.** The booking knows who must be told and what goes by email. In Challenge 15 it only says what happened, and others decide what follows from it.
- **A look is one moment, not a story.** The item's desk finds out each time what is next. Challenge 18 follows each reservation from request to return as one long process, and adds the limit of three borrowings.
- **Nobody is called when a job is given up.** You have to run `python jobs.py`. No challenge fills this gap.
- **Our letters are for a demo.** A real email service wants a sign-in and an encrypted connection, and members want to choose what they get. No challenge fills this. Closing an account is still open too, so letters have no end date.
- **The queue is as available as its shard.** While a shard is away, its reminders wait with its items. That is fair, as nothing can be changed there either.

## Notes

- **Ask of every job: what if it runs twice?** Challenge 4 called an action idempotent if doing it twice is the same as doing it once. There it was for people who press twice, and here it is for workers that die.
- **Put the work and the note "it is done" in one commit,** if you can. If you cannot, choose which mistake you prefer, and say so.
- **A lease is a lock that ends by itself.** It needs no trust in whoever holds it. But the holder may not know that it is over, so check again before you do something that cannot be undone.
- **A queue makes a slow part harmless only if nobody waits for the queue.** Deadlines work here because they never depended on the job.
- **Look at what waits.** An empty queue and a stopped worker look the same from outside. The number of waiting jobs tells them apart.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| A broker, such as RabbitMQ | more jobs a second, and queues that several products share | a second system to write to, and a gap between two commits |
| A ready-made job library | retries, schedules and a web page for free | you would not see the lease, and it would want its own tables or a broker |
| A table of jobs in `people` | one place to ask | a change in a shard and its job would be two commits |
| Postgres wakes the workers (`LISTEN`) | no second of delay | a message is lost if nobody listens, so asking every second is needed anyway |
| Keep finished jobs | a record of what was sent | the table grows for ever. The log has it for a while |
| Give up at once when the server says "never" | fewer useless tries | a second rule. Forty tries cost little |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `jobs` in each shard | Job queue | this is its final form |
| `worker1`, `worker2` | Job workers, "retry with a time limit" | 16 adds the circuit breaker around email |
| Mailpit | Email service, "may be down" | a real one in the real product. In the demo it stays |
| The booking writes the email job | Event consumers write it ("Email update") | 15 |
| The job `look` | Reservation workflow: deadlines, reminders and late returns | 18 |
