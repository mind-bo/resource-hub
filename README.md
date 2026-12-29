# Challenge 19 — Leader Election

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,366 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-18-workflow-orchestration`. Next: `challenge-20-raft-consensus`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Every change in the product becomes an event, and one program carries the events from the shards to Kafka: the announcer. There is one of it, because you started one. If it stops, bookings go on, but Ben gets no notice, the lists of other people stand still, and no process moves on by an event. It stays like that until somebody looks.

"Then start two!" Both run the same loop: ask a shard which events wait, send them, note that they are out. Between the question and the sending there is a moment, and in this moment the other one asks too. We took the code of Challenge 18, and froze one of two announcers exactly there. The other one worked on, and Ben cancelled R-1. Then the first one woke up. This is the topic afterwards:

```
partition 2, offset 0 | 1 listed EQ-1001
partition 2, offset 1 | 2 added W-1 EQ-1001
partition 2, offset 2 | 3 requested R-1
partition 2, offset 3 | 4 approved R-1
partition 2, offset 4 | 5 cancelled R-1
partition 2, offset 7 | 1 listed EQ-1001
partition 2, offset 8 | 2 added W-1 EQ-1001
partition 2, offset 9 | 3 requested R-1
partition 2, offset 10 | 4 approved R-1
```

Everything is there twice, and the last word about R-1 is "approved". Our own three readers survive this. They remember which events they know, or ask the desk what is true. But imagine a fourth reader that believes the newest event: a partner who shows which items are free. For him, the drill is taken for ever. And the topic is kept for good, so this wrong end stays in it for everybody who reads it later.

So we want two contradictory things. There must always be **somebody** who announces, and there must never be **two**. The programs have to agree on one of them, the **leader**, and on a new one when it stops. This is called **leader election**.

## Product

Members see no difference. This challenge is optional, and the PRD says that it adds no requirement. For you, there is one new tool, and one that says more:

| Command | What it does |
|---|---|
| `python leader.py` | who leads, in which term, since when |
| `python topic.py EQ-1001` | the events of an item, and now also the term of the leader who sent each one |
| `python topic.py` | how many events each reader still has to do. It no longer says "8 of 8 done": see "The numbers have gaps now" |

### The strict rules

1. **Two announcers run, and one works.** Which one does not matter.
2. **A leader that stops is replaced**, whether it is killed, frozen, or told to stop. A change must still show within 5 seconds (QR-05), so there is not much time.
3. **An old leader can do no harm when it returns.** In each partition, no event of an earlier leader ever comes after one of a later leader.
4. **No event is lost**, and the first arrival of each item's events is in order, as since Challenge 15. An event may still come twice, but only if something went wrong between sending it and noting that it is out.
5. **No booking knows of any of this.** Without a leader, everything can be borrowed. The events wait in the shards.

### What this delivers

No FR, BR or exception of the PRD belongs to this challenge. It must keep what is there: BR-14 (nothing that is late decides who gets an item), QR-05 (a change shows in under 5 seconds) and QR-06 (borrowing works when a supporting part is down). It is the first half of milestone **M6, Coordination**.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries). This time, ask at every line: what if I fall asleep right here, and wake up in a world where somebody else has my job?

### Run-time — What's Actually Happening

![Ana approves R-1 of EQ-1001 and gets "200 Confirmed". Container a writes the reservation and event number 4 in one commit into shard2. Below, two announcer containers. announcer-b is the leader in term 2: it takes the waiting events, sends them to Kafka, all or none, and notes in the shard that they are out. Every second it renews its lease, a new table with one row in the container people: holder announcer-b, term 2, ends in 3 seconds. announcer-a, in red, led in term 1 and froze in the middle of a line. Now it wakes up, does not know that it slept, and sends. Kafka refuses it with _FENCED, because Kafka takes events only from the newest who said "I am the announcer". In each of the four partitions there is never a term 1 after a term 2. The builder, the notifier and the workflow read as before, and Ben sees "Reservation confirmed". At the bottom: the lease finds a new leader quickly. The term makes sure that the old one can do no harm.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested. The inside of a copy is as shown in Challenge 8.

#### Data

There is one new table in `people`, with one row:

```
   name    |   holder    | term |        since        |       ends_at
-----------+-------------+------+---------------------+---------------------
 announcer | announcer-b |    2 | 13:45:07            | in 3 seconds
```

And each message in Kafka now carries the `term` of its sender in a **header**, a small note beside the event. The event itself does not change.

#### Process

We get there in three steps. Each step is right, and each one shows what is still missing.

**Step 1: a lock.** We have one already. In Challenge 10, the first copy to start held an advisory lock of Postgres while it made the tables. Two announcers could ask for such a lock, and whoever has it leads. The lock belongs to the connection, so if the leader dies, its connection breaks and the other one gets the lock at once.

But a leader does not only die. It can also **freeze**: the machine is overloaded, a virtual machine is moved, or you type `docker compose pause`. We tried that. A container held the lock, and we froze it. After 60 seconds it still had the lock, because its connection was still there. Nobody was wrong here. The database cannot see the difference between "it works on something long" and "it will never answer".

**Step 2: a lock that ends by itself.** This is a **lease**. It is yours for 3 seconds, and if you are still there, you renew it every second. If you are not, it ends without your help. You know this idea from the jobs of Challenge 14, where a dead worker's letter came back after a minute.

*Whose 3 seconds?* Only one clock counts, the one of the database `people`. The clocks of two machines never agree exactly, so nobody compares his own clock with a time in the row. The product's `Clock` is no help either, since in the demo you can move it by a day.

Each time somebody new takes the lease, the **term** grows by one. It counts the leaderships: the first, the second, the third.

**Step 3: the old leader wakes up.** It checked its lease a moment ago, and all was well. Now it is in the middle of the next line, with four events in its hands, and it does not know that it slept for ten seconds. *Then let it check right before sending?* It can fall asleep after that check, too. However many checks we write, there is always a line behind the last one.

![Two announcers along a clock of nine seconds. A holds the lease in term 1, renewed at 0 and at 1, so it ends at 4. At 1.4 seconds A has just heard that the lease is still its own, has taken events 1 to 4, and freezes. B asks five times a second whether the lease is over, and hears no. At 4.2 it takes the lease, with term 2. Then, in this order, it tells Kafka to refuse everyone before it, asks people again whether the lease is still its own, and sends 1 to 4, and then 5. At 6.4 A wakes up and sends its four events; for A, no time has passed. Kafka refuses them. The partition stays 1 2 3 4 5. A lets go and waits, like B before. Below: why step 2? Because A could also freeze before its step 1, and be the newest for Kafka when it wakes up. The order is: A tells Kafka, before A asks again and hears "still mine", before B takes the lease, before B tells Kafka. So whoever is allowed to send has told Kafka before its successor did.](./concept.png)

So the check has to be at a place that does not sleep together with the leader: at the receiver. Kafka must know that this message comes from somebody who is out of date. A number for this purpose is called a **fencing token**, because it puts up a fence behind each new leader.

Kafka has this built in. A producer may have a name, the `transactional.id`. Both announcers use the same one. When a producer says `init_transactions()`, Kafka gives it a number that is higher than all numbers before it, and from then on refuses every older producer of that name. The library calls this error `_FENCED`.

The same setting gives us **transactions** in Kafka: up to 500 events are sent, and then committed together. Until the commit, no reader sees them. If the old leader had sent half of its events before it froze, the `init_transactions()` of the new one throws that half away.

**The order matters.** Imagine that A takes the lease, and freezes *before* it has said a word to Kafka. B takes over and works. Then A wakes up and says `init_transactions()`. Now A is the newest for Kafka, and B is refused! So each new leader does three things in this order:

1. take the lease,
2. shut out everybody else with `init_transactions()`,
3. **look again** whether the lease is still its own. Only then send.

Why is that enough? Take a leader A and one that comes after it, B, and suppose that both send something. A was allowed to, so its second look said "still mine":

```
A shuts out others   <   A looks again: "mine"   <   B takes the lease   <   B shuts out others
```

The one in the middle holds because the lease could not be A's any more after B took it. So A's word to Kafka came before B's. Kafka goes by that order, and from the moment on which B was the newest, nothing from A gets in. No clock appears in this argument. If a clock runs wrong, we get a new leader too early or too late, but Kafka still takes events from one only.

And B, who was refused by the late A although it had done nothing wrong? It lets go of its lease, and one of the two begins a new term. That costs a second, and is very rare.

**The loop**, once all this is said:

1. *Not the leader:* ask five times a second whether the lease is over. If so, take it.
2. Shut out others, look again.
3. *The leader:* renew the lease, if the last time was a second ago. Is it lost? Back to 1.
4. For each shard: ask which events wait, send them to Kafka in one transaction, note in the shard that they are out. Go to 3.
5. Kafka refuses, or does not answer for 10 seconds: let go of the lease, and back to 1.
6. Told to stop (SIGTERM): give the lease back, so that the other one can begin at once.

**What about the note in the shard?** An old leader that wakes up between step "send" and step "note" can still write there, and nobody refuses it. Is this a hole? It marks exactly those events that it has sent *and* that Kafka has committed. They are out, whoever leads by now, so the note is true at any time. If the bucket has moved to another shard meanwhile, the note finds nothing to mark, and the events go out once more, as in Challenge 15. A fence is needed only where an old leader could do something that is no longer right.

#### Infrastructure

```
        a, b, c, workers                             people
              │ a change and its event,            ┌─────────────────────────────┐
              │ in one commit                      │ leases: announcer-b, term 2 │
              ▼                                    └──▲───────────────────────▲──┘
      ┌────────────────┐                              │ renew,                │ is it
      │ shard1, shard2 │   take, and note "is out"    │ every second          │ over?
      │ waiting events │◄────────────────────┐        │                       │
      └────────────────┘                     │        │                       │
                                         ┌───┴────────┴───┐          ┌────────┴───────┐
                                         │  announcer-b   │          │  announcer-a   │
                                         │  leads         │          │  waits         │
                                         └───────┬────────┘          └────────┬───────┘
                                                 │ events, term 2             ┊ events, term 1:
                                                 ▼                            ▼ refused
      ┌───────────────────────────────────────────────────────────────────────────────────┐
      │ kafka: takes events only from the newest producer of this name                    │
      └───────────────────────┬───────────────────────────────────────────────────────────┘
                              ▼
                 builder, notifier, workflow: unchanged
```

**Data** grows by one row. **Process** grows by one, a second announcer, and so **infrastructure** grows by one container, from 19 to 20. No new image, database or package.

- **The second announcer** is forced by the problem: somebody must be there when the first one stops. Two are enough, and you could start five. They do not vote, because `people` decides.
- **The row** is forced by the freeze: something outside both of them has to end the lease.

### Compile-Time — How to Implement It

The run-time asks for: a lease, a way to Kafka that shuts out others, and an announcer that uses both in the right order. `leader.py` is new, `announcer.py` and `topic.py` change. The desk, the copies, the workers and the three readers stay as they are.

#### The model: `leases`

```sql
CREATE TABLE IF NOT EXISTS leases (
    name     TEXT PRIMARY KEY,          -- of the job
    holder   TEXT NOT NULL,             -- who has it, or had it last
    term     INTEGER NOT NULL,          -- grows by one with each new leader
    since    TIMESTAMPTZ NOT NULL,
    ends_at  TIMESTAMPTZ NOT NULL)
```

The announcer makes this table and its row itself when it starts, so data from Challenge 18 need no script. The row is never deleted. If it were, the terms would begin again at 1.

#### `leader.py`: the lease

```python
LENGTH = 3                  # seconds. A leader that is silent for so long is replaced
RENEW = 1                   # second. So one renewal may be late, and nothing happens

TAKE = """UPDATE leases SET holder = %(holder)s, term = term + 1, since = now(), ends_at = now() + make_interval(secs => %(length)s)
          WHERE name = %(name)s AND ends_at <= now() RETURNING term"""
RENEWED = "UPDATE leases SET ends_at = now() + make_interval(secs => %(length)s) WHERE name = %(name)s AND term = %(term)s RETURNING term"
GIVEN_BACK = "UPDATE leases SET ends_at = now() WHERE name = %(name)s AND term = %(term)s RETURNING term"

class Lease:
    ...
    def renew(self) -> bool:
        """Is it still ours? Then it is for the whole length again."""
        self.renew_at = monotonic() + RENEW
        if self._ask(RENEWED):
            return True
        self.renew_at = 0.0                 # lost, so ask again the next time too, and hear no again
        return False

    def holds(self) -> bool:
        """For the leader at work, who asks this all the time. Without people it goes on: nobody else can take the lease there now."""
        if monotonic() >= self.renew_at:
            with suppress(Unreachable):
                return self.renew()
        return True
```

Things worth noticing:

1. **Each question is one statement.** "Is it over? Then it is mine" must not be two, or two announcers would both hear yes. If five ask at once, Postgres lets them change the row one after the other. The second one finds a new `ends_at`, and changes nothing.
2. **The term is the proof, not the name.** `announcer-a` may be killed and started again. The new process has the same name, but it knows no term, so it has to wait like everybody else.
3. **There are two ways to ask.** `holds()` may answer from memory for a second, and says yes if `people` is away. That is good enough for the loop, because the fence protects us. The second look of a new leader needs a real answer, so it calls `renew()`, and an error means "do not send".
4. **Lost is lost.** Our first version had no `self.renew_at = 0.0`. A leader woke up, heard "no longer yours", and one line later `holds()` said yes from its memory. All our tests passed. The real containers showed it, when we froze the leader again and again. Kafka refused, and nothing happened. A fence also protects you from your own mistakes.

#### `topic.py`: shut out others, and send all or nothing

```python
ALL_OF_IT = 10              # seconds for one transaction. Then Kafka throws it away, and the announcer lets go

    def shut_out_others(self, go_on: Callable[[], bool]) -> bool:
        """A new producer, under the one name that all announcers share. From now on, Kafka refuses every older one of that name."""
        self.producer = Producer(self.settings | {
            "transactional.id": self.name, "transaction.timeout.ms": ALL_OF_IT * 1000, "message.timeout.ms": ALL_OF_IT * 1000})
        return self._patiently(self.producer.init_transactions, go_on)

    def send(self, events: list[tuple[str, str]], term: int, go_on: Callable[[], bool]) -> bool:
        """All of them or none, each with its key and our term. True when Kafka has them on its disk, and readers may see them."""
        self.producer.begin_transaction()
        for key, event in events:
            try:
                self.producer.produce(self.name, event, key, headers={"term": str(term)})
            except KafkaException as problem:
                if problem.args[0].code() != KafkaError._FATAL:
                    raise
                break                       # shut out while we were sending. This error does not say so, but the commit below does
        return self._patiently(self.producer.commit_transaction, go_on)

    def _patiently(self, ask: Callable[[float], None], go_on: Callable[[], bool]) -> bool:
        """In steps of half a second, for a leader has to renew its lease meanwhile. An error if Kafka does not do it in time, or refuses us."""
        over = monotonic() + ALL_OF_IT
        while True:
            try:
                ask(0.5)
                return True
            except KafkaException as problem:
                if not problem.args[0].retriable() or monotonic() > over:
                    raise
            if not go_on():
                return False
```

1. **The producer does not give up quietly.** `init_transactions` and `commit_transaction` may be called again after a time limit, and then go on where they were. `retriable()` says whether that makes sense. For `_FENCED` it does not. The library may also notice in the middle of the events that we are shut out. Then `produce` only says `_FATAL`, "something is wrong for good", so we ask for the commit, which fails and gives the reason.
2. **The term in the header does not protect anything.** The fence is Kafka's own number, which grows together with ours. The header is for people and tests, who can read it and check that the terms never go down.
3. **The numbers have gaps now.** Each commit takes an offset of its own, which no reader sees. So offsets no longer count events, and "how far is the builder?" cannot be answered by subtracting. `left()` in this file reads from the reader's place to the end, and counts.
4. **No reader changed.** The library hands out only committed messages, unless you ask for others.

#### `announcer.py`: the right order

```python
    def run(self, stopped: threading.Event) -> None:
        self.topic.wait_for(stopped)
        while not stopped.is_set():
            with tracing(self.log), suppress(Unreachable):          # without people nobody can become the leader
                if self.lease.take():
                    self.lead(stopped)
            stopped.wait(IDLE)

    def lead(self, stopped: threading.Event) -> None:
        """One term. Whatever goes wrong with Kafka, we let go: perhaps the other one can do it, and else it is our turn again."""
        def go_on() -> bool:
            return not stopped.is_set() and self.lease.holds()

        note("leads", term=self.lease.term)
        try:
            # First shut out everyone before us, and only then look whether we are still the one. The other way round,
            # we could sleep in between, and then shut out the one who came after us.
            if self.topic.shut_out_others(go_on) and self.lease.renew():
                while go_on():
                    if not self.work(go_on):
                        stopped.wait(IDLE)
        except KafkaException as problem:                           # nothing is noted, so these events are sent again
            note("not-sent", error=problem.args[0].name())
        note("gave-back" if self.lease.give_back() else "replaced", term=self.lease.term)
```

1. **One way out for all troubles.** Refused, too slow, replaced, told to stop: the leader lets go and begins again from the start. `give_back` changes nothing if somebody else has the lease by now.
2. **The lease is renewed by the loop that works.** A thread beside it would be easier. But if the work hangs, the thread would go on renewing, and we would have a leader that does nothing and is never replaced.
3. **Who cannot reach Kafka lets go.** The leader is there and `people` hears from it, but it cannot do its job. Perhaps only its own cable is broken, and the other one's is not. If Kafka itself is away, the two take turns every 10 seconds until it is back. It costs nothing, since the events wait in the shards.
4. **Without `people`, the leader goes on.** There can be no new leader, and even if we are wrong, there is the fence. Members notice little of this, because without `people` nobody is signed in. But the views stay fresh while it starts again.
5. **`main` gives the shards less time than the copies do:** `open_shards(patience=1, answer_within=2)`. It is the rule of Challenge 16, the inner limit is shorter than the outer one. A shard that hangs would otherwise cost us 4 seconds, and with them the lease.

#### `compose.yaml`

```yaml
  announcer-a: &announcer                       # takes the events from the shards to Kafka, if it is the leader
    <<: *copy
    entrypoint: ["python", "/app/announcer.py"]
    command: ["--name", "announcer-a"]
    environment: &with-kafka { <<: *addresses, KAFKA_URL: "kafka:9092" }
    healthcheck: { disable: true }

  announcer-b:                                  # the same. It waits, in case the leader stops
    <<: *announcer
    command: ["--name", "announcer-b"]
```

`kafka` needs two more settings, `KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR: 1` and `KAFKA_TRANSACTION_STATE_LOG_MIN_ISR: 1`. Kafka notes in a topic of its own who may send, and wants three servers for that. We have one, and without these settings `init_transactions` never succeeds.

### Build order

1. Copy `challenge-18-lending-desk` to `challenge-19-lending-desk`. Write the test of the first section: one announcer sleeps between question and sending, another one works, and the first wakes up. It shows 1 2 3 4 5 1 2 3 4.
2. Write `leader.py` with `take`, `renew` and `give_back`. Test it with twenty who ask at once. Exactly one leads, and the terms grow by one.
3. Let the announcer take the lease before it works. Kill the leader, and the other one takes over. Run the first test again: still 1 2 3 4 5 1 2 3 4. The lease alone does not help who sleeps.
4. Add the two settings to `kafka`, and change `send` to transactions. Repair `topic.py` and every test that computed with offsets.
5. Add `shut_out_others` before the first `send`. The test shows 1 2 3 4 5.
6. Freeze a new leader before `shut_out_others`. Its events come after those of its successor. Add the second look.
7. Freeze a real process at every statement and every word with Kafka, let another one work, and let the first go on. Then add the second container, and freeze it by hand.

## Run It

If Challenge 18 is still running, stop it in its own folder first, with `docker compose down`. This keeps the data. Its announcer has no term, and nobody could shut it out. Then:

```
$ docker compose up --build -d --wait
```

In the browser, Ana opens the drill for Saturday, 9 AM to 6 PM, Ben asks for 2 to 5 PM, and Ana approves. Who told Ben?

```
$ docker compose exec a python /app/leader.py
announcer: announcer-a leads in term 1, since Dec 25, 13:44:51 UTC. Its lease ends in 2.5 s
```

**Freeze the leader.** (If yours is `announcer-b`, change the names.) Ben cancels, and gets his answer at once. A few seconds later his cancellation is in Ana's notifications too, although the leader still sleeps:

```
$ docker compose pause announcer-a
$ docker compose exec a python /app/leader.py
announcer: announcer-b leads in term 2, since Dec 25, 13:45:07 UTC. Its lease ends in 2.6 s
$ docker compose unpause announcer-a
$ docker compose exec a python /app/leader.py
announcer: announcer-b leads in term 2, since Dec 25, 13:45:07 UTC. Its lease ends in 2.6 s
```

The old leader is back, and does not get its job back. What is in the topic now? (`cut` only keeps the lines short.)

```
$ docker compose exec builder python /app/topic.py EQ-1001 | cut -c1-65
partition 2, offset 0, term 1: {"item": "EQ-1001", "number": 1, "
partition 2, offset 2, term 1: {"item": "EQ-1001", "number": 2, "
partition 2, offset 3, term 1: {"item": "EQ-1001", "number": 3, "
partition 2, offset 4, term 1: {"item": "EQ-1001", "number": 4, "
partition 2, offset 6, term 2: {"item": "EQ-1001", "number": 5, "
```

Offsets 1 and 5 are commits. Each term is one line of thought in the log, so `explain.py` can tell its story. Find its ID first:

```
$ docker compose exec a grep leads announcer-a.log
{"at": "2026-12-25T13:44:51.714+00:00", "id": "bdba1b65d288f4d6", "ms": 6.1, "event": "leads", "term": 1}
$ docker compose exec a python /app/explain.py announcer-a.log bdba1b65d288f4d6
Request bdba1b65d288f4d6 at announcer-a, Dec 25, 2026, 13:44:51
      6.1 ms  leads the announcers now, in term 1
 20,449.3 ms  its lease was over, and somebody else has it now

It was replaced. The new leader sends what it left.
```

**See the fence.** Your leader slept while it had nothing to do, so it looked at its lease first when it woke up. To freeze it in the middle of a line by hand takes luck. But you can play both parts yourself:

```
$ docker compose exec builder python
>>> import sys; sys.path.insert(0, "/app")
>>> from topic import open_topic
>>> old, new = open_topic(), open_topic()
>>> old.shut_out_others(lambda: True)
True
>>> new.shut_out_others(lambda: True)
True
>>> old.send([("EQ-1001", "{}")], 1, lambda: True)
...
cimpl.KafkaException: KafkaError{FATAL,code=_FENCED,val=-144,str="Failed to add partitions to transaction: Local: This instance has been fenced by a newer instance"}
```

You have also shut out the real leader, as an old one would that wakes up too late. It notices when it wants to send the next event. We tried this on a fresh start, while `announcer-a` led in term 1. After the next change, `leader.py` said `announcer-b leads in term 2`, and the event had arrived. The log of `announcer-a` says why:

```
Request 2a782ab77d792a2c at announcer-a, Dec 25, 2026, 13:57:57
     17.7 ms  leads the announcers now, in term 1
  9,770.1 ms  Kafka refused its events, for somebody newer has shut it out. They are not marked as sent
  9,771.3 ms  gave its lease back, so another one can lead at once

It let go of its lease.
```

### How long is there no leader?

Ben borrowed and cancelled all the time, and we stopped the leader 15 times in each way. This is the longest time in which no event went out, on one computer with 4 cores. Your numbers will differ.

| The leader is | median | longest |
|---|---|---|
| killed (`docker compose kill`) | 2.7 s | 3.4 s |
| frozen (`pause`) | 3.1 s | 3.8 s |
| told to stop (`stop`) | 0.4 s | 0.8 s |

After a kill or a freeze, what is left of the 3 seconds has to pass first. Then the other one asks within 0.2 seconds, and its first `init_transactions` takes about half a second. A shorter lease would find a new leader sooner, but it would also replace one that was only slow for a moment. With the fence, such a mistake costs half a second and does no harm. Without it, we would have to choose a long lease and hope.

With `people` frozen or stopped for 20 seconds, the leader went on. An event was out after 0.11 seconds (median), and after 3.1 at most, when the leader was just waiting for `people`.

And on a normal day? `fresh.py` measures how long a change takes until others see it, 20 rounds, twice for each challenge. For 95% of the changes it took 292 to 348 ms in Challenge 18, and 303 to 332 ms now. We cannot see a difference.

## Done When

The PRD's check is: **A paused leader is replaced, and can't undo the new one's work when it returns.**

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The saved run stops the leader 3 times in each way. The table above, with 15 stops each, is from a longer run, and it is not part of the saved run.

| Area | Test |
|---|---|
| Frozen at every point | a real announcer freezes before each statement, around each commit, and before and after each word with Kafka, at 53 points. Another one takes over, sends its events and a new one, and the bucket moves. Then the first goes on. 21 times Kafka refused it, and 29 times it asked `people` first. The other 3 times it was done before it came to that point. Each time all events were there, in order, and in no partition did a term go down |
| Killed at every point | the same with a kill, at 50 points. The next announcer does the rest |
| Random stops | two and then five announcers are frozen, killed and stopped for 25 seconds each time, while people book and buckets move. 636 events reached the topic, 7 of them twice, from 27 leaders, and none was missing |
| In containers | the leader is frozen, killed and stopped, three times each, while Ben books without a pause. Events go out again within 5 seconds, and when it returns, the new one goes on leading. Afterwards the views, made again from the topic, are the same as the shards |
| Mistakes put in on purpose | without the fence, the topic is 1 2 3 4 5 1 2 3 4. Without the second look, the events of term 1 come after those of term 2 |
| Shut out in the middle of sending | the log still gives the right reason, also if the library first says only `_FATAL` |
| The lease | twenty ask at once, five times: one leads. An old leader can neither renew nor give back what is not its own any more |
| The lock of step 1 | gone when its holder is killed, still there when it is frozen |
| Kafka away for longer than a transaction may take | the two take turns, and nothing is lost |
| `people` away | events go on, and nobody else begins |
| Data of Challenge 18 | the table and its row are there after the first start |

**Every earlier test still passes.** Changed openly: tests that let an announcer work make it the leader first. Tests that compared offsets with the end of the topic count events. And the test of Challenge 15 that let two announcers send everything twice has turned around, because the second one is refused now.

## What's Missing

- **The whole choice hangs on one place.** `people` says who leads. If its machine is gone, the old leader goes on, but if that one stops too, nobody can be chosen. We could keep a second `people`. But who says which of the two is right, when each one believes that the other is dead? That is the same question again, one floor higher. Can machines agree without such a place? Challenge 20 looks at this, in a small program of its own.
- **One Kafka.** It keeps the fence, and it keeps the events. If it is away, everybody waits. If its disk is lost, `add_events.py` has to fill it again from the shards.
- **The spare can be missing.** An announcer that starts while `people` is away says so and ends, as all our programs do since Challenge 13. Nothing starts it again except you, with `docker compose up -d`. Until then, one announcer is alone, and nobody notices. Our own test showed this, after it had killed everything in turn.
- **Nobody is alarmed** when leaders change every minute. `leader.py` shows a term that grows quickly, but you have to look. No challenge covers this.

## Notes

- **You cannot tell "dead" from "slow".** From outside, both look the same: no answer. So every way to replace a leader is sometimes wrong, and has to be harmless when it is.
- **The lease is for speed, the fence is for safety.** The lease may be wrong because of a clock or a slow machine. The fence uses no clock, only an order.
- **Between a check and an action there is always time to fall asleep.** Whoever receives the action must check. It is the same idea as in Challenge 18, where the frozen copy found the "no" at the desk.
- **Say it in the right order.** Shut out others, then look, then act. With the first two exchanged, a late sleeper could shut out its own successor.

### When not to elect

Leaders are fashionable, and most jobs need none. The two workers run side by side, because each job is taken by one of them, and a job done twice does no harm. Deadlines need none, because every desk applies them itself. Two builders would simply share the partitions. The announcer is different because of the *order*: event 5 must not overtake event 4, and an old one must not come after a new one. If each item had its own announcer, that would hold, too. It is what you would do with many shards: one leader for each shard, and one row for each in `leases`. With two shards and a few thousand events, one leader is enough.

### What we chose not to do

| Idea | What it buys | Why not here |
|---|---|---|
| An advisory lock | no renewing, no length to choose | a frozen leader keeps it for as long as it is frozen |
| A lease in Redis | quicker than Postgres, and many people use it | our `cache` may forget everything at any time, by design. The next leader would find no term |
| Let Kafka choose, with a consumer group and one partition | no lease of our own, and `people` is not needed | by default, a Kafka broker does not accept a time limit under 6 seconds for a group, and we have 5. And the second look would still be ours to write |
| A tool for this, such as etcd or ZooKeeper | leases and growing numbers, kept by several machines that agree among themselves | at least three more servers, for one row. If you have such a tool already, use it |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `announcer-a`, `announcer-b` and `leases` | the way from the item shards to the Event log. The architecture draws only the arrow | this is its final form |
| `people` decides who leads | a group of machines that agree | 20 looks at it, outside the product. Nothing here changes |
| `kafka`, one server | a real one has at least three | no challenge |

The product itself was complete with Challenge 18. What is new here cannot be seen by any member, and that is a good sign.
