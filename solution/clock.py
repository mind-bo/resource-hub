import threading
from datetime import UTC, datetime, timedelta
from typing import Protocol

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


def to_utc(local: datetime) -> datetime:
    """Convert a local time to UTC. Refuse a time that the clocks skip."""
    moment = local.astimezone(UTC)
    if moment.astimezone(local.tzinfo).replace(tzinfo=None) != local.replace(tzinfo=None):
        raise Refused(f"{local:%Y-%m-%d %H:%M} does not exist: the clocks skip it that night.")
    return moment
