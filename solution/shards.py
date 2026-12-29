"""Where does an item live? Every item has a bucket, and every bucket is in one shard. The shards know which they have."""
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count
from time import monotonic, sleep

from breaker import pause
from database import Counting, Database, ShardDatabase, Unreachable
from log import note

BUCKETS = 1000              # so an item's last three digits are its bucket. For good: another number would scatter all items
GIVE_UP = 2                 # seconds until we stop looking for a bucket that no shard has

# Is this bucket ours? Whoever changes an item holds this row until the commit, together with others. The mover wants it alone.
OURS = "SELECT bucket FROM buckets WHERE bucket = %s AND moving_to IS NULL"
TOGETHER, ALONE, ONLY_LOOK = " FOR SHARE", " FOR UPDATE", ""


class Moved(Exception):
    """The shard that we remembered does not have this bucket any more."""


class Shards:
    """All databases. What crosses items is in people, and everything about one item is in one shard."""

    def __init__(self, people: Database, shards: list[ShardDatabase]):
        self.people = people
        self.shards = shards                # shard 1 comes first. The order stays, and a new one is added at the end
        self.where: dict[int, ShardDatabase] = {}               # bucket -> shard, as we last heard. It may be old
        self._give_out()
        self.look_round()

    def _give_out(self) -> None:
        """Once, when everything is new: the buckets go round the shards. Never again, or a lost shard would come back empty."""
        with self.people.alone() as db:
            if db.execute("SELECT last FROM counters WHERE name = 'shards'").fetchone():
                return
            for n, shard in enumerate(self.shards):
                with shard.writing() as there:
                    there.execute("INSERT INTO buckets SELECT n FROM generate_series(0, %s - 1) n WHERE n %% %s = %s ON CONFLICT DO NOTHING",
                                  (BUCKETS, len(self.shards), n))
            db.execute("INSERT INTO counters VALUES ('shards', %s)", (len(self.shards),))

    def look_round(self) -> None:
        """Ask every shard which buckets it has. For a shard that does not answer, keep what we knew."""
        found = {}
        for shard in self.shards:
            try:
                found |= {row["bucket"]: shard for row in shard.ask("SELECT bucket FROM buckets WHERE moving_to IS NULL")}
            except Unreachable:
                found = {bucket: there for bucket, there in self.where.items() if there is shard} | found
        self.where = found

    @contextmanager
    def writing(self, item_id: int, lock: str = TOGETHER) -> Iterator[Counting]:
        """One transaction, in the one shard that has this item."""
        with self._at(item_id, lambda shard: shard.writing(), lock) as db:
            yield db

    @contextmanager
    def reading(self, item_id: int) -> Iterator[Counting]:
        """Several SELECTs that all see the same moment of this item."""
        with self._at(item_id, lambda shard: shard.reading(), ONLY_LOOK) as db:
            yield db

    @contextmanager
    def _at(self, item_id: int, opened, lock: str) -> Iterator[Counting]:
        """Go where we think it is, and let the shard say whether that is right. If not, look round and go again."""
        bucket, over = item_id % BUCKETS, monotonic() + GIVE_UP
        for tries in count():
            shard, inside = self.where.get(bucket), False
            try:
                if shard is None:
                    raise Moved
                with opened(shard) as db:
                    if not db.execute(OURS + lock, [bucket]).fetchone():
                        note("moved", database=shard.name, bucket=bucket)
                        raise Moved
                    inside = True
                    yield db
                    return
            except (Moved, Unreachable) as problem:
                if inside:
                    raise
                self.look_round()
                if self.where.get(bucket) is shard:         # nobody else has it. Either its shard is away, or it is on its way
                    if monotonic() > over or shard and shard.breaker.open:
                        raise problem if isinstance(problem, Unreachable) else Unreachable(f"bucket {bucket}") from None
                    sleep(pause(tries, 0.02, 0.25))

    def ask_each(self, question: str, values: dict | None = None) -> list[dict]:
        """One SELECT in every shard that answers. For work that can wait, not for a list that a person reads."""
        rows = []
        for shard in self.shards:
            try:
                rows += shard.ask(question, values)
            except Unreachable:
                pass
        return rows

    def close(self) -> None:
        for database in (self.people, *self.shards):
            database.pool.close()
