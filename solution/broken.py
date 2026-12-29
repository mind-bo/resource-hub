"""Mistakes and bad moments, so that the tests can show what each part is there for."""
import time
from contextlib import contextmanager

from database import Impatient, ShardDatabase
from shards import Shards


class NoTransactions(ShardDatabase):
    """Saves statement by statement: each is a small transaction of its own, so no lock outlives its statement."""

    @contextmanager
    def writing(self):
        with self.connection() as db:
            yield db


class Careless(Impatient):
    def execute(self, question, values=None, **options):
        return super().execute(question.replace("FOR UPDATE", ""), values, **options)


class NoLock(ShardDatabase):
    """Transactions, but nobody waits for anybody. Only what the database refuses by itself is left."""

    connection_class = Careless


class Slow(ShardDatabase):
    """Everything is decided and nothing is committed yet, for one second: time to stop a copy at the worst moment."""

    @contextmanager
    def writing(self):
        with super().writing() as db:
            yield db
            time.sleep(1)


def drop_constraint(shards: Shards) -> None:
    for shard in shards.shards:
        with shard.connection() as db:
            db.execute("ALTER TABLE reservations DROP CONSTRAINT one_promise_at_a_time")


if __name__ == "__main__":          # python broken.py NoLock --demo --port 8001
    import sys

    import main
    main.ShardDatabase = globals()[sys.argv.pop(1)]
    main.main()
