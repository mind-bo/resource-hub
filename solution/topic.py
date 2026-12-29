"""The way to Kafka: one topic, which holds every event. Only the announcer and its readers come here, and no booking does.

python topic.py               how many events are there, and how far are the readers?
python topic.py EQ-1001       every event of one item, as it lies in the topic"""
import os
import sys
import threading
from collections.abc import Iterator

from confluent_kafka import OFFSET_BEGINNING, Consumer, KafkaError, KafkaException, Message, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic

from events import Event
from log import note, note_failure

NAME = "item-events"
PARTITIONS = 4              # for good: with another number, an item's next events would go to another partition
KAFKA_URL = "127.0.0.1:9092"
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

    def send(self, events: list[tuple[str, str]], stopped: threading.Event) -> bool:
        """Each with its key. True when Kafka has them all on its disk. Without Kafka, wait for it, as long as it takes."""
        if self.producer is None:
            self.producer = Producer(self.settings | {
                "enable.idempotence": True, "enable.gapless.guarantee": True,       # tries again without changing the order
                "message.timeout.ms": 0})                                           # and never gives up one event to send the next
        failed = []
        for key, event in events:
            self.producer.produce(self.name, event, key, on_delivery=lambda error, _: error and failed.append(error))
        while self.producer.flush(0.5):
            if stopped.is_set():
                return False
        if failed:
            self.producer = None                    # a new one begins with a clean order
            raise KafkaException(failed[0])
        return True

    # --- for its readers ---

    def reader(self, group: str) -> Consumer:
        """Goes on where this group was. Kafka keeps the place, and we say when it moves."""
        consumer = Consumer({"session.timeout.ms": 10000} | self.settings | {
            "group.id": group, "auto.offset.reset": "earliest", "enable.auto.commit": False})
        consumer.subscribe([self.name])
        return consumer

    def from_the_start(self) -> Iterator[list[Message]]:
        """Everything up to now. Belongs to no group, so nobody's place moves."""
        consumer = Consumer(self.settings | {"group.id": "nobody", "enable.auto.commit": False, "enable.partition.eof": True})
        consumer.list_topics(self.name, timeout=10)         # an error if Kafka is not there. Below, we would wait for ever
        consumer.assign([TopicPartition(self.name, n, OFFSET_BEGINNING) for n in range(PARTITIONS)])
        ended = set()
        try:
            while len(ended) < PARTITIONS:
                some = consumer.consume(1000, timeout=0.1)
                ended |= {m.partition() for m in some if m.error() and m.error().code() == KafkaError._PARTITION_EOF}
                yield [m for m in some if not m.error()]
        finally:
            consumer.close()

    def places(self, group: str) -> list[tuple[int, int]]:
        """For each partition: how many events has this group done, and how many are there?"""
        consumer = Consumer(self.settings | {"group.id": group, "enable.auto.commit": False})
        try:
            done = consumer.committed([TopicPartition(self.name, n) for n in range(PARTITIONS)], timeout=5)
            return [(max(0, place.offset), consumer.get_watermark_offsets(place, timeout=5)[1]) for place in done]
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
                    places = topic.places(reader)
                    print(f"{reader}: {sum(done for done, _ in places):,} of {sum(there for _, there in places):,} events done, by partition: "
                          + ", ".join(f"{done:,}/{there:,}" for done, there in places))
            case [code]:
                for messages in topic.from_the_start():
                    for m in messages:
                        if m.key() == code.encode():
                            print(f"partition {m.partition()}, offset {m.offset()}: {m.value().decode()}")
            case _:
                sys.exit(__doc__)
    except KafkaException as problem:
        sys.exit(f"Kafka does not answer: {problem.args[0].str()}")


if __name__ == "__main__":
    main()
