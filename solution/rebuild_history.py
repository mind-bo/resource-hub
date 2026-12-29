"""Throws the activity history away, makes it again from the events in Kafka, and compares it with the originals in the shards,
line by line. People may go on booking: until it is ready, they read the originals. Stopped halfway? Run it again.

python rebuild_history.py"""
import sys
from collections.abc import Iterator
from contextlib import closing
from time import perf_counter, sleep

from confluent_kafka import KafkaException

from history import History
from main import open_shards
from reader import understood
from shards import Shards
from topic import Topic, open_topic

AT_ONCE = 500               # items
PATIENCE = 20               # times that we ask again, half a second apart, for a line that may be on its way


def rebuild(shards: Shards, topic: Topic) -> int:
    history, count = History(shards.people), 0
    history.clear()
    for messages in topic.from_the_start():
        if events := [event for m in messages if (event := understood(m))]:
            count += history.add(events)            # its reader goes on beside us, with new events. A line is written once
    return count


def lines(shards: Shards, items: list[int]) -> tuple[dict, dict]:
    """The lines of these items: those in the history, and the originals that are announced, or were when we began."""
    built = shards.people.ask("SELECT item_id, number, at, who, what, record FROM history WHERE item_id = ANY(%s)", [items])
    original = shards.ask_each("SELECT item_id, id AS number, at, who, what, record, event IS NULL AS announced"
                               " FROM activity WHERE item_id = ANY(%s)", [items])
    key = lambda row: (row["item_id"], row["number"])
    return ({key(row): (row["at"], row["who"], row["what"], row["record"]) for row in built},
            {key(row): ((row["at"], row["who"], row["what"], row["record"]), row["announced"]) for row in original})


def compare(shards: Shards, items: list[int]) -> tuple[int, int, set[int]]:
    """How many lines are the same, how many are not announced yet, and which items differ."""
    built, original = lines(shards, items)
    waiting = {key for key, (_, announced) in original.items() if not announced and key not in built}
    expected = {key: line for key, (line, _) in original.items() if key not in waiting}
    differ = {key[0] for key in built.keys() | expected.keys() if built.get(key) != expected.get(key)}
    return len(built), len(waiting), differ


def check(shards: Shards) -> tuple[int, int, set[int]]:
    same, waiting, open_ = 0, 0, set()
    everything = sorted({row["id"] for row in shards.ask_each("SELECT id FROM items")}
                        | {row["item_id"] for row in shards.people.ask("SELECT DISTINCT item_id FROM history")})
    for some in batches(everything):
        count, not_yet, differ = compare(shards, some)
        same, waiting, open_ = same + count, waiting + not_yet, open_ | differ
    for _ in range(PATIENCE):                       # sent, but not read yet. Or the item was just moving
        if open_:
            sleep(0.5)
            open_ = {item for some in batches(sorted(open_)) for item in compare(shards, some)[2]}
    return same, waiting, open_


def batches(items: list[int]) -> Iterator[list[int]]:
    for n in range(0, len(items), AT_ONCE):
        yield items[n:n + AT_ONCE]


def run(shards: Shards, topic: Topic) -> bool:
    began = perf_counter()
    print(f"{rebuild(shards, topic):,} lines made from the events in {perf_counter() - began:.1f} s", flush=True)
    same, waiting, differ = check(shards)
    if differ:
        print(f"DIFFERENT for {len(differ):,} items: {' '.join(f'EQ-{item}' for item in sorted(differ)[:20])}. People go on reading the originals")
        return False
    History(shards.people).is_complete()
    print(f"{same:,} lines compared with the shards: all the same. {waiting:,} events are not announced yet")
    return True


if __name__ == "__main__":
    try:
        with closing(open_shards()) as shards:
            sys.exit(not run(shards, open_topic()))
    except KafkaException as problem:
        sys.exit(f"Kafka does not answer: {problem.args[0].str()}")
