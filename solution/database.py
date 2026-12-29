"""One database for every copy of the program: a pool of connections, transactions, and what to do without an answer."""
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.errors import IdleInTransactionSessionTimeout, InterfaceError, OperationalError, TransactionTimeout
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from log import note

SCHEMA = Path(__file__).parent / "schema.sql"
SETTING_UP = 10             # the number of the lock for the setup. Any number, the same in every copy


class Unreachable(Exception):
    """No answer from the database, or it gave up on us. During a commit, we cannot know whether it was saved."""


class Counting(psycopg.Connection):
    """A connection that counts the rows it wrote, for the log."""
    written = 0

    def execute(self, question, values=None, **options):
        answer = super().execute(question, values, **options)
        if answer.statusmessage and answer.statusmessage.startswith(("INSERT", "UPDATE", "DELETE")):
            self.written += answer.rowcount
        return answer


class Database:
    def __init__(self, url: str, patience: float = 3, size: int = 10, longest: int = 8):
        """longest: seconds for one transaction. 0 is for a tool that needs its time."""
        self.url = url
        self.threads = threading.local()
        with self.alone() as db:                    # three copies may start at the same moment
            if db.execute("SELECT to_regclass('items')").fetchone()[0] is None:
                db.execute(SCHEMA.read_text())      # several statements in one call are one transaction
        limit = f"{patience * 1000:.0f}"            # milliseconds
        self.pool = ConnectionPool(
            url, connection_class=Counting, min_size=1, max_size=size, timeout=patience, reconnect_timeout=patience,
            open=True, check=ConnectionPool.check_connection,       # is this one still alive? Ask before using it
            kwargs={"autocommit": True, "row_factory": dict_row, "connect_timeout": 3, "tcp_user_timeout": limit,
                    "options": f"-c timezone=UTC -c lock_timeout={limit} -c idle_in_transaction_session_timeout=2000"
                               f" -c transaction_timeout={longest}s"        # also for a copy that froze in the middle of its questions
                               " -c jit=off -c random_page_cost=1.1"})  # for short questions, and a disk without a moving arm

    @contextmanager
    def alone(self) -> Iterator[psycopg.Connection]:
        """However many copies start at once, one at a time runs this block. If one dies in it, its lock goes with it."""
        try:
            db = psycopg.connect(self.url, autocommit=True, connect_timeout=3)
        except OperationalError as error:
            raise SystemExit(f"The database does not answer: {error}") from None
        with db:
            db.execute("SELECT pg_advisory_lock(%s)", [SETTING_UP])     # closing the connection gives it back
            yield db

    @contextmanager
    def connection(self) -> Iterator[Counting]:
        """A connection for this thread. Whoever has one keeps it, so no thread ever waits for a second one."""
        if held := getattr(self.threads, "db", None):
            yield held
            return
        try:
            with self.pool.connection() as self.threads.db:
                yield self.threads.db
        except (OperationalError, InterfaceError, IdleInTransactionSessionTimeout, TransactionTimeout) as error:
            raise Unreachable from error
        finally:
            self.threads.db = None

    @contextmanager
    def writing(self) -> Iterator[Counting]:
        """One transaction. It is saved if the block ends normally, and never happened if not."""
        with self.connection() as db:
            self._not_twice(db)
            before = db.written
            committing = False
            try:
                with db.transaction():              # BEGIN, and at the end COMMIT or ROLLBACK
                    note("began")
                    yield db
                    committing = True
                    note("committing")
            except BaseException as error:
                note("unsure" if committing and isinstance(error, OperationalError) else "undone")
                raise
            note("saved", rows=db.written - before)

    @contextmanager
    def reading(self) -> Iterator[Counting]:
        """Several SELECTs that all see the same moment."""
        with self.connection() as db:
            self._not_twice(db)
            db.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
            try:
                yield db
            finally:
                db.execute("COMMIT")

    def ask(self, question: str, values: dict | list | None = None) -> list[dict]:
        """One SELECT, all its rows. Inside writing() it sees what this transaction has changed."""
        with self.connection() as db:
            return db.execute(question, values).fetchall()

    def _not_twice(self, db: Counting) -> None:
        if db.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            raise RuntimeError("This thread is already in a transaction.")
