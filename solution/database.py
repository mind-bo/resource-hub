"""A pool of connections to one database, transactions, and what to do without an answer. Which database? See shards.py."""
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import monotonic

import psycopg
from psycopg.errors import IdleInTransactionSessionTimeout, InterfaceError, OperationalError, TransactionTimeout
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from log import note

HERE = Path(__file__).parent
SETTING_UP = 10             # the number of the lock for the setup. Any number, the same in every copy
LEAVE_ALONE = 5             # seconds without a question to a shard, after one that got no answer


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


class Impatient(Counting):
    """A connection that does not wait for a server that hangs. If that was a commit, only the same request key will tell."""
    patience = 2            # seconds, for each answer
    silent = False          # did we wait that long, and got none?

    def wait(self, answer, *given, **options):
        try:
            return super().wait(answer, timeout=self.patience)
        except OperationalError:
            if self.info.transaction_status == psycopg.pq.TransactionStatus.ACTIVE:
                self.silent = True
                self.close()                        # its answer may still come, and nobody must take it for the next one
            raise


class Database:
    connection_class = Counting
    schema = "people.sql"
    longest = 8             # seconds for one transaction

    def __init__(self, url: str, patience: float = 3, size: int = 10, name: str = "people"):
        self.url = url
        self.name = name
        self.threads = threading.local()
        self._set_up()
        limit = f"{patience * 1000:.0f}"            # milliseconds
        self.pool = ConnectionPool(
            url, connection_class=self.connection_class, min_size=1, max_size=size, timeout=patience, reconnect_timeout=patience,
            open=True, check=self._is_alive,                        # is this one still there? Ask before using it
            kwargs={"autocommit": True, "row_factory": dict_row, "connect_timeout": 3, "tcp_user_timeout": limit,
                    "options": f"-c timezone=UTC -c lock_timeout={limit} -c idle_in_transaction_session_timeout=2000"
                               f" -c transaction_timeout={self.longest * 1000:.0f}"        # also for a copy that froze in the middle of its questions
                               " -c jit=off -c random_page_cost=1.1"})  # for short questions, and a disk without a moving arm

    def _set_up(self) -> None:
        with self.alone() as db:                    # three copies may start at the same moment
            if db.execute("SELECT to_regclass('counters')").fetchone()[0] is None:
                db.execute((HERE / self.schema).read_text())      # several statements in one call are one transaction

    def _is_alive(self, db: Counting) -> None:
        db.execute("")                              # an error if not, and the pool takes another one

    @contextmanager
    def alone(self) -> Iterator[psycopg.Connection]:
        """However many copies start at once, one at a time runs this block. If one dies in it, its lock goes with it."""
        try:
            db = psycopg.connect(self.url, autocommit=True, connect_timeout=3)
        except OperationalError as error:
            raise Unreachable(self.name) from error
        with db:
            db.execute("SELECT pg_advisory_lock(%s)", [SETTING_UP])     # closing the connection gives it back
            yield db

    @contextmanager
    def one_at_a_time(self, number: int) -> Iterator[Counting]:
        """Whoever else asks for this lock waits, at any copy. It belongs to the connection, and is gone when that breaks."""
        with self.connection() as db:
            db.execute("SELECT pg_advisory_lock(%s)", [number])
            try:
                yield db
            finally:
                if not db.closed:
                    db.execute("SELECT pg_advisory_unlock(%s)", [number])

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
            raise Unreachable(self.name) from error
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
                    note("began", database=self.name)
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


class ReplicaDatabase(Database):
    """The replica is only read. It gets its tables from its shard, and may be away, also when we start."""
    connection_class = Impatient
    answer_within = 2       # seconds

    def __init__(self, url: str, patience: float = 0.5, **options):       # seconds, to get a connection that works
        super().__init__(url, patience, **options)

    def _set_up(self) -> None:
        pass

    def _is_alive(self, db: Impatient) -> None:
        """An empty question takes no time, so a server that is silent for half a second hangs."""
        db.patience = 0.5
        db.execute("")
        db.patience = self.answer_within


class ShardDatabase(ReplicaDatabase):
    """One shard decides about its items. If it is away, the other shards go on, so nobody may wait long for this one."""
    schema = "shard.sql"

    def __init__(self, url: str, patience: float = 3, answer_within: float | None = None, **options):
        self.answer_within = answer_within or patience + 1      # longer than the wait for a lock, which the shard ends itself
        self.longest = 2 * self.answer_within
        self.away = False
        self.ask_again_at = 0.0
        super().__init__(url, patience, **options)

    def _set_up(self) -> None:
        try:
            Database._set_up(self)
        except Unreachable:
            pass                                    # a copy starts without it. See Shards.give_out for the very first start

    @contextmanager
    def connection(self) -> Iterator[Counting]:
        """As above. But if we cannot get one that works, or it falls silent, then for 5 seconds only one request tries, and others are told at once."""
        ours = getattr(self.threads, "db", None)
        if not ours:
            if monotonic() < self.ask_again_at:
                raise Unreachable(self.name)
            if self.away:
                self.ask_again_at = monotonic() + LEAVE_ALONE
        try:
            with super().connection() as db:
                ours = db
                if self.away:
                    self.away, self.ask_again_at = False, 0.0
                    note("shard-back", database=self.name)
                yield db
        except Unreachable:
            if not ours or ours.silent:             # a line that only broke is no reason: the next request gets another line
                self.ask_again_at = monotonic() + LEAVE_ALONE
                if not self.away:
                    self.away = True
                    note("shard-away", database=self.name)
            raise
