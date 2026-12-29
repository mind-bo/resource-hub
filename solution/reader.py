"""Reads the topic and does one thing with each event. Two readers do two things, each at its own pace.

python reader.py history [--demo]         writes the activity history
python reader.py notifier [--demo]        tells people"""
import argparse
import signal
import threading
from collections.abc import Callable
from contextlib import closing, suppress

from confluent_kafka import Consumer, KafkaException, Message

from database import Unreachable
from events import Event
from history import History
from log import Log, note, note_failure, tracing
from main import check_kind, clock_of, open_shards
from members import Members
from notifier import Notifier
from topic import READERS, Topic, open_topic

AT_ONCE = 500               # events


def understood(message: Message) -> Event | None:
    """One that nobody can read must not hold up the others. It stays in the topic, and the log says where."""
    try:
        return Event.from_json(message.value())
    except Exception as error:
        note_failure(error)
        note("not-understood", partition=message.partition(), offset=message.offset())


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
        check_kind(shards.people, given.demo)       # with the wrong clock, notices would have the wrong time
        clock = clock_of(shards.people, given.demo)
        take = {"history": History(shards.people).add, "notifier": Notifier(Members(shards.people, clock), shards, clock).tell}[given.reader]
        print(f"ResourceHub, the reader {given.reader}, is at work.", flush=True)
        with suppress(KeyboardInterrupt):
            Reader(open_topic(), given.reader, take, Log(f"{given.reader}.log")).run(stopped)


if __name__ == "__main__":
    main()
