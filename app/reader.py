"""Reads the topic and does one thing with each event. Three readers do three things, each at its own pace.

python reader.py builder [--demo]         writes the views: ready lines for the lists, and the activity history
python reader.py notifier [--demo]        tells people
python reader.py workflow [--demo]        moves the process of a reservation on"""
import argparse
import os
import signal
import threading
from collections.abc import Callable
from contextlib import closing, suppress

from confluent_kafka import Consumer, KafkaException

import rebuild_views
from builder import Builder, open_builder
from database import Unreachable
from events import Event
from log import Log, note, note_failure, tracing
from main import CACHE_URL, check_kind, clock_of, make_catalog, open_shards, random_code
from members import Members
from notifier import Notifier
from shared import Shared
from topic import READERS, Topic, open_topic, understood
from workflow import Workflow

AT_ONCE = 500               # events


class Reader:
    def __init__(self, topic: Topic, group: str, take: Callable[[list[Event]], object], log: Log | None = None):
        self.topic, self.group, self.take, self.log = topic, group, take, log

    def run(self, stopped: threading.Event) -> None:
        self.topic.wait_for(stopped)
        consumer = self.topic.reader(self.group)
        while not stopped.is_set():
            self.work(consumer, stopped)
        consumer.close()                            # says good-bye, so that the next one need not wait for our time to run out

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
                except KafkaException as problem:   # Kafka is away, or thought that we were. Then these come again
                    note("place-not-saved", error=problem.args[0].name())
        return len(messages)

    def done(self, events: list[Event]) -> bool:
        try:
            self.take(events)
        except Unreachable as error:
            note_failure(error)
            return False
        except Exception as error:                  # one of them is bad: find out which, and go on without it
            if len(events) > 1:
                return all([self.done([event]) for event in events])
            note_failure(error)
            note("skipped", item=events[0].item, number=events[0].number)
        return True


def fill(builder: Builder, topic: Topic, stopped: threading.Event) -> None:
    """New views are empty, and somebody may have stopped a rebuild halfway. Make them whole before anything else: until then, nobody reads them."""
    while not stopped.is_set():
        try:
            if builder.views.is_complete() or rebuild_views.run(builder, topic):
                return
        except (Unreachable, KafkaException) as error:
            note_failure(error)
        stopped.wait(1)


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("reader", choices=READERS)
    options.add_argument("--demo", action="store_true", help="use the clock of the demo")
    given = options.parse_args()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())         # finish what is in hand, and go
    try:
        shards = open_shards()
    except Unreachable as error:
        raise SystemExit(f"The database {error} does not answer.") from None
    with closing(shards):
        check_kind(shards.people, given.demo)       # with the wrong clock, notices would have the wrong time, and the workflow would end what is not due
        clock, topic, log = clock_of(shards.people, given.demo), open_topic(), Log(f"{given.reader}.log")
        print(f"ResourceHub, the reader {given.reader}, is at work.", flush=True)
        with suppress(KeyboardInterrupt):
            if given.reader == "builder":
                builder = open_builder(shards, patience=3, answer_within=10)
                topic.wait_for(stopped)
                with tracing(log):
                    fill(builder, topic, stopped)
                take = builder.take
            elif given.reader == "workflow":
                take = Workflow(make_catalog(shards, clock, random_code, Shared(os.environ.get("CACHE_URL", CACHE_URL)))[0]).take
            else:
                take = Notifier(Members(shards.people, clock), shards, clock).tell
            Reader(topic, given.reader, take, log).run(stopped)
        if given.reader == "builder":
            builder.views.database.pool.close()


if __name__ == "__main__":
    main()
