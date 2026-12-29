"""Two ways to lose bookings, so that crash.py can show it would notice."""
import sqlite3
import threading
import time
from contextlib import contextmanager

from database import Database


class NoTransactions(Database):
    """Saves record by record: every statement is a small transaction of its own."""

    @contextmanager
    def writing(self):
        yield self.connection


class LateCommit(Database):
    """Answers first. One commit every 50 ms for everybody, because a commit is slow."""

    def __init__(self, path):
        super().__init__(path)
        self.shared = sqlite3.connect(path, autocommit=True, check_same_thread=False,
                                      cached_statements=0)       # two threads must not share a statement
        self.shared.row_factory = sqlite3.Row
        threading.Thread(target=self.commit_now_and_then, daemon=True).start()

    @property
    def connection(self):
        return getattr(self, "shared", None) or super().connection

    def commit_now_and_then(self):
        while True:
            time.sleep(0.05)
            with self.turn:
                if self.shared.in_transaction:
                    self.shared.execute("COMMIT")

    @contextmanager
    def writing(self):
        if not hasattr(self, "shared"):         # the file is still being made
            with super().writing() as db:
                yield db
            return
        with self.turn:
            if not self.shared.in_transaction:
                self.shared.execute("BEGIN IMMEDIATE")
            yield self.shared

    @contextmanager
    def reading(self):
        with self.turn:
            yield self.shared


if __name__ == "__main__":          # python broken.py NoTransactions --demo --file ... --port ...
    import sys

    import main
    main.Database = globals()[sys.argv.pop(1)]
    main.main()
