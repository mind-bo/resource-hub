"""Throws the views away, all five and the activity history, makes them again from the events in Kafka, and compares them with the shards.
People may go on: until the views are ready, the shards answer. Stopped halfway? Run it again.

python rebuild_views.py              all of it
python rebuild_views.py --compare    only compare. If something is wrong, the shards answer until you make the views again"""
import argparse
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from time import perf_counter, sleep

from confluent_kafka import KafkaException
from psycopg.types.json import Jsonb

from builder import Builder, open_builder
from main import open_shards
from topic import Topic, open_topic, understood

AT_ONCE = 500               # items
PATIENCE = 20               # times that we ask again, half a second apart, for a line that may be on its way

DIFFERENT = """
WITH there AS (SELECT * FROM {table} WHERE item_id = ANY(%(items)s)),
     expected AS (SELECT * FROM jsonb_populate_recordset(NULL::{table}, %(rows)s))
SELECT item_id FROM ((TABLE there EXCEPT TABLE expected) UNION ALL (TABLE expected EXCEPT TABLE there)) AS wrong"""


def fill(builder: Builder, topic: Topic) -> tuple[int, int]:
    """The history from all events, and then the lines of each item once. The builder goes on beside us with new events, and no line
    takes the place of a newer one."""
    count, items = 0, set()
    for messages in topic.from_the_start():
        if events := [event for m in messages if (event := understood(m))]:
            builder.history.add(events)
            count, items = count + len(events), items | {event.item_id for event in events}
    for some in batches(sorted(items)):
        builder.views.replace(builder.rows(some))
    return count, len(items)


def wrong_lines(builder: Builder, items: list[int]) -> set[int]:
    """Which of these items have other lines than their desks would give now?"""
    found, expected = set(), builder.rows(items)
    with builder.views.database.reading() as db:
        for table, rows in expected.items():
            found |= {row["item_id"] for row in db.execute(DIFFERENT.format(table=table), {"items": items, "rows": Jsonb(rows)})}
    return found


def wrong_history(builder: Builder, items: list[int]) -> tuple[int, Counter, set[int]]:
    """How many lines are there, how many events of which items are not announced yet, and which items have other lines than their shard?"""
    key = lambda row: (row["item_id"], row["number"])
    line = lambda row: (row["at"], row["who"], row["what"], row["record"])
    built = {key(row): line(row) for row in builder.views.database.ask(
        "SELECT item_id, number, at, who, what, record FROM history WHERE item_id = ANY(%s)", [items])}
    original = builder.shards.ask_each("SELECT item_id, id AS number, at, who, what, record, event IS NULL AS announced"
                                               " FROM activity WHERE item_id = ANY(%s)", [items])
    waiting = {key(row) for row in original if not row["announced"]} - built.keys()
    expected = {key(row): line(row) for row in original if key(row) not in waiting}
    return len(built), Counter(item for item, _ in waiting), {item for (item, _), _ in built.items() ^ expected.items()}


def compare(builder: Builder) -> tuple[int, int, int, set[int]]:
    """Items, lines of the history, events that are not announced yet, and the items that are wrong."""
    everything = sorted({row["id"] for row in builder.shards.ask_each("SELECT id FROM items")}
                        | {row["item_id"] for row in builder.views.database.ask("SELECT item_id FROM items UNION SELECT item_id FROM history")})
    lines, waiting, wrong = 0, 0, set()
    for some in batches(everything):
        count, not_yet, differ = look_at(builder, some)
        lines, waiting, wrong = lines + count, waiting + not_yet, wrong | differ
    for _ in range(PATIENCE):                       # sent, but not read yet. Or the item was just changing
        if wrong:
            sleep(0.5)
            wrong = {item for some in batches(sorted(wrong)) for item in look_at(builder, some)[2]}
    return len(everything), lines, waiting, wrong


def look_at(builder: Builder, items: list[int]) -> tuple[int, int, set[int]]:
    count, waiting, differ = wrong_history(builder, items)
    return count, waiting.total(), differ | wrong_lines(builder, items) - waiting.keys()        # an item with news on its way may be old


def batches(items: list[int]) -> Iterator[list[int]]:
    for n in range(0, len(items), AT_ONCE):
        yield items[n:n + AT_ONCE]


def run(builder: Builder, topic: Topic, only_compare: bool = False) -> bool:
    began = perf_counter()
    if not only_compare:
        builder.views.clear()
        events, items = fill(builder, topic)
        print(f"Made from {events:,} events of {items:,} items in {perf_counter() - began:.1f} s", flush=True)
    items, lines, waiting, wrong = compare(builder)
    builder.views.now_complete(not wrong)
    if wrong:
        print(f"WRONG for {len(wrong):,} items: {' '.join(f'EQ-{item}' for item in sorted(wrong)[:20])}. The shards answer now, until the views are made again", flush=True)
        return False
    print(f"{items:,} items and {lines:,} lines of history compared with the shards: all the same. {waiting:,} events are not announced yet", flush=True)
    return True


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--compare", action="store_true", help="change nothing, only look")
    given = options.parse_args()
    try:
        with closing(open_shards()) as shards:
            builder = open_builder(shards, patience=3, answer_within=600)
            with closing(builder.views.database.pool):
                sys.exit(not run(builder, open_topic(), only_compare=given.compare))
    except KafkaException as problem:
        sys.exit(f"Kafka does not answer: {problem.args[0].str()}")


if __name__ == "__main__":
    main()
