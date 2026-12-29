"""One file, one connection per thread, and transactions."""
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from log import current, note

HERE = Path(__file__).parent
STEPS = [HERE / "schema.sql", HERE / "schema_2.sql"]        # step n makes version n out of version n - 1


class Database:
    def __init__(self, path: str | Path, patience: float = 5):
        self.path = Path(path)
        self.patience = patience                    # seconds to wait if another program writes in the file
        self.path.touch(mode=0o600)                 # a new file is readable by its owner only
        self.threads = threading.local()
        self.turn = threading.Lock()                # one thread writes, the others wait in line
        self.writer = None                          # the ID of the request that has the turn
        db = self.connection
        db.execute("PRAGMA journal_mode = WAL")     # readers and the writer do not wait for each other
        db.create_function("casefold", 1, str.casefold, deterministic=True)
        with self.writing():                        # all missing steps, or none
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > len(STEPS):
                raise SystemExit(f"{path} has schema {version}, and this program knows {len(STEPS)}.")
            for step in STEPS[version:]:            # a new file has version 0, so it takes every step
                db.executescript(step.read_text())

    @property
    def connection(self) -> sqlite3.Connection:
        """The connection of this thread. It belongs to no other, because a transaction does not either."""
        if not hasattr(self.threads, "db"):
            db = sqlite3.connect(self.path, timeout=self.patience, autocommit=True)    # we say BEGIN ourselves
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA synchronous = FULL")     # a commit returns when the disk has it
            db.execute("PRAGMA foreign_keys = ON")
            self.threads.db = db
        return self.threads.db

    @contextmanager
    def writing(self) -> Iterator[sqlite3.Connection]:
        """One transaction. It is saved if the block ends normally, and never happened if not."""
        db = self.connection
        if db.in_transaction:
            raise RuntimeError("This thread is already in a transaction.")      # or it would wait for itself
        behind = self.writer if self.turn.locked() else None
        with self.turn:
            self.writer = (trace := current.get()) and trace.id
            db.execute("BEGIN IMMEDIATE")           # take the write lock before reading anything
            note("turn", behind=behind)
            before = db.total_changes
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                note("undone")
                raise
            note("saved", rows=db.total_changes - before)

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        """Several SELECTs that all see the same moment."""
        db = self.connection
        db.execute("BEGIN")
        try:
            yield db
        finally:
            db.execute("COMMIT")
