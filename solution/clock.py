import threading
from datetime import UTC, datetime, timedelta
from typing import Protocol

from database import Database
from models import Refused


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class TestClock:
    __test__ = False    # tells pytest this is not a test class

    def __init__(self, start: datetime):
        self._now = start.astimezone(UTC)
        self._lock = threading.Lock()

    def now(self) -> datetime:
        with self._lock:
            return self._now

    def advance(self, duration: timedelta) -> None:
        with self._lock:
            self._now += duration


class DemoClock:
    """The clock of a demo. Its time is in the file, so a restart cannot take it back."""

    def __init__(self, database: Database, start: datetime):
        self.database = database
        with database.writing() as db:
            db.execute("INSERT INTO demo_clock SELECT ? WHERE NOT EXISTS (SELECT * FROM demo_clock)",
                       (start.astimezone(UTC).isoformat(),))

    def now(self) -> datetime:
        return datetime.fromisoformat(self.database.connection.execute("SELECT now FROM demo_clock").fetchone()[0])

    def advance(self, duration: timedelta) -> None:
        with self.database.writing() as db:
            db.execute("UPDATE demo_clock SET now = ?", ((self.now() + duration).isoformat(),))


def to_utc(local: datetime) -> datetime:
    """Convert a local time to UTC. Refuse a time that the clocks skip."""
    moment = local.astimezone(UTC)
    if moment.astimezone(local.tzinfo).replace(tzinfo=None) != local.replace(tzinfo=None):
        raise Refused(f"{local:%Y-%m-%d %H:%M} does not exist: the clocks skip it that night.")
    return moment
