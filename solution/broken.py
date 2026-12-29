"""Mistakes and bad moments, so that the tests can show what each part is there for."""
import time
from contextlib import contextmanager

from database import Counting, Database


class NoTransactions(Database):
    """Saves statement by statement: each is a small transaction of its own, so no lock outlives its statement."""

    @contextmanager
    def writing(self):
        with self.connection() as db:
            yield db


class Careless(Counting):
    def execute(self, question, values=None, **options):
        return super().execute(question.replace("FOR UPDATE", ""), values, **options)


class NoLock(Database):
    """Transactions, but nobody waits for anybody. Only what the database refuses by itself is left."""

    def __init__(self, url, **options):
        super().__init__(url, **options)
        self.pool.connection_class = Careless


class Slow(Database):
    """Everything is decided and nothing is committed yet, for one second: time to stop a copy at the worst moment."""

    @contextmanager
    def writing(self):
        with super().writing() as db:
            yield db
            time.sleep(1)


def drop_constraint(database: Database) -> None:
    with database.connection() as db:
        db.execute("ALTER TABLE reservations DROP CONSTRAINT one_promise_at_a_time")


if __name__ == "__main__":          # python broken.py NoLock --demo --port 8001
    import sys

    import main
    main.Database = globals()[sys.argv.pop(1)]
    main.main()
