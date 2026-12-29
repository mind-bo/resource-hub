"""python stopping_reader.py POINT ROLE KAFKA TOPIC [SIGSTOP]: the announcer, or the reader builder, notifier or workflow. It does all there is to do, and kills itself at
this point. Points are before every statement, around every commit, and before and after each word with Kafka. Without a kill, it prints its points.
With SIGSTOP it only freezes there."""
import os
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import database
import leader
import topic
from announcer import Announcer
from builder import open_builder
from leader import Lease
from log import Log, tracing
from main import clock_of, make_catalog, open_shards
from members import Members
from notifier import Notifier
from reader import Reader
from shared import Shared
from workflow import Workflow

leader.LENGTH = 1
last, passed = int(sys.argv[1]), []
role, url, name, *how = sys.argv[2:]


def point(name):
    passed.append(name)
    if len(passed) == last:
        os.kill(os.getpid(), signal.Signals[how[0]] if how else signal.SIGKILL)


def around(name, function):
    def run(*given, **options):
        point(f"before {name}")
        answer = function(*given, **options)
        point(f"after {name}")
        return answer
    return run


class Watched:
    """A producer or a consumer, with a point before and after some of its words."""
    def __init__(self, real, *words):
        self.real, self.words = real, words

    def __getattr__(self, name):
        return around(name, getattr(self.real, name)) if name in self.words else getattr(self.real, name)


shards, stopped = open_shards(), threading.Event()
clock = clock_of(shards.people, True)
where = topic.Topic(url, name, **{"session.timeout.ms": 1000, "heartbeat.interval.ms": 300})
execute, note, producer = database.Counting.execute, database.note, topic.Producer


def statement(*given, **options):
    point("before a statement")
    return execute(*given, **options)


def commit(*given, **options):
    point("around a commit")
    return note(*given, **options)


if role == "announcer":
    topic.Producer = lambda settings: Watched(producer(settings), "init_transactions", "begin_transaction", "produce", "commit_transaction")
    one = Announcer(shards, where, Lease(shards.people, name, "the program"))
    database.Counting.execute, database.note = statement, commit
    while not one.lease.take():                     # whoever was killed here has it for another moment
        if how:
            sys.exit()                              # frozen before it had the lease, and now somebody else leads
        time.sleep(0.05)
    work, one.work = one.work, lambda go_on: work(go_on) or stopped.set()       # until nothing waits
    said = Log(name := f"/tmp/{os.getpid()}.log")
    with tracing(said):
        one.lead(stopped)
else:
    take = {"builder": lambda: open_builder(shards).take, "notifier": lambda: Notifier(Members(shards.people, clock), shards, clock).tell,
            "workflow": lambda: Workflow(make_catalog(shards, clock, str, Shared(os.environ["CACHE_URL"]))[0]).take}[role]()
    one, consumer = Reader(where, f"{name}-{role}", take), where.reader(f"{name}-{role}")
    database.Counting.execute, database.note = statement, commit
    while any(where.left(f"{name}-{role}")):
        one.work(Watched(consumer, "commit"), stopped)
    consumer.close()
print(",".join(passed))
if role == "announcer":
    print(Path(name).read_text(), file=sys.stderr)
    os.remove(name)
