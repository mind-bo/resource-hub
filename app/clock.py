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
    """The real time, plus what somebody jumped ahead. That is a row, so all copies read the same time, and a restart cannot take it back."""

    def __init__(self, database: Database, jumps: bool = False):
        self.database, self.jumps = database, jumps         # jumps: does the page offer the buttons?

    def now(self) -> datetime:
        return datetime.now(UTC) + self.database.ask("SELECT ahead FROM demo_clock")[0]["ahead"]

    def advance(self, duration: timedelta) -> None:
        with self.database.writing() as db:
            db.execute("UPDATE demo_clock SET ahead = ahead + %s", (duration,))


def to_utc(local: datetime) -> datetime:
    """Convert a local time to UTC. Refuse a time that the clocks skip."""
    moment = local.astimezone(UTC)
    if moment.astimezone(local.tzinfo).replace(tzinfo=None) != local.replace(tzinfo=None):
        raise Refused(f"{local:%Y-%m-%d %H:%M} does not exist: the clocks skip it that night.")
    return moment
