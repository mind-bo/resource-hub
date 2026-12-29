"""The way to Kafka: one topic, which holds every event. Only the announcer and its readers come here, and no booking does.

python topic.py               how many events has each reader still to do?
python topic.py EQ-1001       every event of one item, as it lies in the topic, and the term of the leader who sent it"""
import os
import sys
import threading
from collections.abc import Callable, Iterator
from time import monotonic

from confluent_kafka import OFFSET_BEGINNING, Consumer, KafkaError, KafkaException, Message, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

from events import Event
from log import note, note_failure

NAME = "item-events"
PARTITIONS = 4              # for good: with another number, an item's next events would go to another partition
KAFKA_URL = "127.0.0.1:9092"
ALL_OF_IT = 10              # seconds for one transaction. Then Kafka throws it away, and the announcer lets go
TO_THE_END = {"enable.auto.commit": False, "enable.partition.eof": True, "fetch.wait.max.ms": 10}       # for tools: no place moves, and no wait for news
READERS = "builder", "notifier", "workflow"


class Topic:
    def __init__(self, url: str, name: str = NAME, **options):
        self.name = name
        self.settings = {"bootstrap.servers": url, "reconnect.backoff.max.ms": 1000, "socket.timeout.ms": 10000, "log_level": 0} | options
        self.producer: Producer | None = None

    def wait_for(self, stopped: threading.Event) -> None:
        """Until Kafka is there, and has the topic. Whoever comes first makes it."""
        admin = AdminClient(self.settings)
        topic = NewTopic(self.name, PARTITIONS, 1, config={"retention.ms": "-1"})       # one broker, and events are kept for good
        while not stopped.is_set():
            try:
                return admin.create_topics([topic], operation_timeout=5, request_timeout=5)[self.name].result()
            except KafkaException as problem:
                if problem.args[0].code() == KafkaError.TOPIC_ALREADY_EXISTS:
                    return
            stopped.wait(0.5)

    # --- for the announcer ---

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

    # --- for its readers ---

    def reader(self, group: str) -> Consumer:
        """Goes on where this group was. Kafka keeps the place, and we say when it moves."""
        consumer = Consumer({"session.timeout.ms": 10000} | self.settings | {
            "group.id": group, "auto.offset.reset": "earliest", "enable.auto.commit": False})
        consumer.subscribe([self.name])
        return consumer

    def from_the_start(self) -> Iterator[list[Message]]:
        """Everything up to now. Belongs to no group, so nobody's place moves."""
        consumer = Consumer(self.settings | TO_THE_END | {"group.id": "nobody"})
        try:
            yield from self._read(consumer, [TopicPartition(self.name, n, OFFSET_BEGINNING) for n in range(PARTITIONS)])
        finally:
            consumer.close()

    def _read(self, consumer: Consumer, places: list[TopicPartition]) -> Iterator[list[Message]]:
        """From these places to the end."""
        consumer.list_topics(self.name, timeout=10)         # an error if Kafka is not there. Below, we would wait for ever
        consumer.assign(places)
        ended = set()
        while len(ended) < PARTITIONS:
            some = consumer.consume(1000, timeout=0.1)
            ended |= {m.partition() for m in some if m.error() and m.error().code() == KafkaError._PARTITION_EOF}
            yield [m for m in some if not m.error()]

    def left(self, group: str) -> list[int]:
        """For each partition: how many events has this group still to do? Counted, because the numbers of messages have gaps: each commit takes one too."""
        consumer = Consumer(self.settings | TO_THE_END | {"group.id": group})
        try:
            places = consumer.committed([TopicPartition(self.name, n) for n in range(PARTITIONS)], timeout=5)
            left = [0] * PARTITIONS
            for messages in self._read(consumer, [TopicPartition(self.name, p.partition, p.offset if p.offset >= 0 else OFFSET_BEGINNING) for p in places]):
                for m in messages:
                    left[m.partition()] += 1
            return left
        finally:
            consumer.close()


def understood(message: Message) -> Event | None:
    """One that nobody can read must not hold up the others. It stays in the topic, and the log says where."""
    try:
        return Event.from_json(message.value())
    except Exception as error:
        note_failure(error)
        note("not-understood", partition=message.partition(), offset=message.offset())


def open_topic() -> Topic:
    return Topic(os.environ.get("KAFKA_URL", KAFKA_URL))


def main() -> None:
    topic = open_topic()
    try:
        match sys.argv[1:]:
            case []:
                for reader in READERS:
                    left = topic.left(reader)
                    print(f"{reader}: {sum(left):,} events to do, by partition: {', '.join(f'{n:,}' for n in left)}")
            case [code]:
                for messages in topic.from_the_start():
                    for m in messages:
                        if m.key() == code.encode():
                            term = dict(m.headers() or []).get("term", b"none")         # none: from before there were leaders
                            print(f"partition {m.partition()}, offset {m.offset()}, term {term.decode()}: {m.value().decode()}")
            case _:
                sys.exit(__doc__)
    except KafkaException as problem:
        sys.exit(f"Kafka does not answer: {problem.args[0].str()}")


if __name__ == "__main__":
    main()
