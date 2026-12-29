"""Tells Kafka what happened: takes the events that wait in the shards, sends them, and only then notes that they are out.
Start it twice. One of them leads and does the work, and the other one is there in case it stops.

python announcer.py [--name announcer]"""
import argparse
import signal
import threading
from collections.abc import Callable
from contextlib import suppress

from confluent_kafka import KafkaException

from database import ShardDatabase, Unreachable
from leader import Lease
from log import Log, note, note_failure, tracing
from main import open_shards
from shards import BUCKETS, Shards
from topic import Topic, open_topic

IDLE = 0.2                  # seconds to wait when no event waits, or when another one leads
AT_ONCE = 500               # events

# By item and number: so an event is never sent while an earlier one of its item stays behind.
WAITING = "SELECT item_id, id, event::text AS event FROM activity WHERE event IS NOT NULL ORDER BY item_id, id LIMIT %s"

# A bucket that is just moving is left out. Its events were copied as they were, so they are sent once more from their new shard.
SENT = f"""
WITH ours AS (SELECT bucket FROM buckets WHERE moving_to IS NULL AND bucket IN (SELECT unnest(%(items)s::integer[]) %% {BUCKETS})
              ORDER BY bucket FOR SHARE SKIP LOCKED)
UPDATE activity SET event = NULL FROM unnest(%(items)s::integer[], %(numbers)s::integer[]) AS sent(item, number)
WHERE item_id = item AND id = number AND item_id %% {BUCKETS} IN (SELECT bucket FROM ours)"""


class Announcer:
    """One of several, of which only one works: the leader. The others wait for its lease to end."""

    def __init__(self, shards: Shards, topic: Topic, lease: Lease, log: Log | None = None):
        self.shards, self.topic, self.lease, self.log = shards, topic, lease, log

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

    def work(self, go_on: Callable[[], bool]) -> bool:
        """Some events of each shard. Were there any?"""
        found = False
        for shard in self.shards.shards:
            with tracing(self.log):
                try:
                    found |= go_on() and self.announce(shard, go_on)
                except Unreachable as error:                        # this shard is away, the others go on
                    note_failure(error)
        return found

    def announce(self, shard: ShardDatabase, go_on: Callable[[], bool]) -> bool:
        rows = shard.ask(WAITING, [AT_ONCE])
        if not rows or not self.topic.send([(f"EQ-{row['item_id']}", row["event"]) for row in rows], self.lease.term, go_on):
            return False
        with shard.writing() as db:         # Kafka has them, whoever leads by now. So this is true at any time
            noted = db.execute(SENT, {"items": [row["item_id"] for row in rows], "numbers": [row["id"] for row in rows]}).rowcount
        note("announced", database=shard.name, events=len(rows), term=self.lease.term)
        return noted > 0


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--name", default="announcer", help="its name as the leader, and of its log")
    given = options.parse_args()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    try:
        shards = open_shards(patience=1, answer_within=2)           # shorter than the lease, or a silent shard would cost us the lead
        lease = Lease(shards.people, "announcer", given.name)
    except Unreachable as error:
        raise SystemExit(f"The database {error} does not answer.") from None
    print(f"ResourceHub, {given.name}, is ready to announce what happens.", flush=True)
    with suppress(KeyboardInterrupt):
        Announcer(shards, open_topic(), lease, Log(f"{given.name}.log")).run(stopped)
    shards.close()


if __name__ == "__main__":
    main()
