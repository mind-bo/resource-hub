"""Tells Kafka what happened: takes the events that wait in the shards, sends them, and only then notes that they are out.

python announcer.py [--name announcer]"""
import argparse
import signal
import threading
from contextlib import suppress

from confluent_kafka import KafkaException

from database import ShardDatabase, Unreachable
from log import Log, note, note_failure, tracing
from main import open_shards
from shards import BUCKETS, Shards
from topic import Topic, open_topic

IDLE = 0.2                  # seconds to wait when no event waits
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
    def __init__(self, shards: Shards, topic: Topic, log: Log | None = None):
        self.shards, self.topic, self.log = shards, topic, log

    def run(self, stopped: threading.Event) -> None:
        self.topic.wait_for(stopped)
        while not stopped.is_set():
            if not self.work(stopped):
                stopped.wait(IDLE)

    def work(self, stopped: threading.Event) -> bool:
        """Some events of each shard. Were there any?"""
        found = False
        for shard in self.shards.shards:
            with tracing(self.log):
                try:
                    found |= self.announce(shard, stopped)
                except (Unreachable, KafkaException) as error:      # nothing is noted, so they are sent again
                    note_failure(error)
        return found

    def announce(self, shard: ShardDatabase, stopped: threading.Event) -> bool:
        rows = shard.ask(WAITING, [AT_ONCE])
        if not rows or not self.topic.send([(f"EQ-{row['item_id']}", row["event"]) for row in rows], stopped):
            return False
        with shard.writing() as db:
            noted = db.execute(SENT, {"items": [row["item_id"] for row in rows], "numbers": [row["id"] for row in rows]}).rowcount
        note("announced", database=shard.name, events=len(rows))
        return noted > 0


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--name", default="announcer", help="the name of its log")
    given = options.parse_args()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    try:
        shards = open_shards()
    except Unreachable as error:
        raise SystemExit(f"The database {error} does not answer.") from None
    print("ResourceHub announces what happens.", flush=True)
    with suppress(KeyboardInterrupt):
        Announcer(shards, open_topic(), Log(f"{given.name}.log")).run(stopped)
    shards.close()


if __name__ == "__main__":
    main()
