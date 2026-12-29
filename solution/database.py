"""One file, one connection per thread, and transactions."""
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = Path(__file__).parent / "schema.sql"
SCHEMA_VERSION = 1


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.touch(mode=0o600)                 # a new file is readable by its owner only
        self.threads = threading.local()
        self.turn = threading.Lock()                # one thread writes, the others wait in line
        db = self.connection
        db.execute("PRAGMA journal_mode = WAL")     # readers and the writer do not wait for each other
        match db.execute("PRAGMA user_version").fetchone()[0]:
            case 0:
                db.executescript(f"BEGIN IMMEDIATE; {SCHEMA.read_text()} COMMIT;")
            case version if version != SCHEMA_VERSION:
                raise SystemExit(f"{path} has schema {version}, and this program needs {SCHEMA_VERSION}.")

    @property
    def connection(self) -> sqlite3.Connection:
        """The connection of this thread. It belongs to no other, because a transaction does not either."""
        if not hasattr(self.threads, "db"):
            db = sqlite3.connect(self.path, timeout=30, autocommit=True)    # we say BEGIN ourselves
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
        with self.turn:
            db.execute("BEGIN IMMEDIATE")           # take the write lock before reading anything
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise

    @contextmanager
    def reading(self) -> Iterator[sqlite3.Connection]:
        """Several SELECTs that all see the same moment."""
        db = self.connection
        db.execute("BEGIN")
        try:
            yield db
        finally:
            db.execute("COMMIT")
