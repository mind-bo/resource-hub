"""Recent answers, kept for a few seconds. They may be old, so they never decide."""
import threading
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import monotonic
from typing import Any

from clock import Clock
from log import note

KEEP_FOR = timedelta(seconds=5)


@dataclass(frozen=True)
class Entry:
    made_at: datetime           # when we began to read, so never later than what the answer shows
    kept_since: float           # the same moment on a clock that never stands still. The clock of the demo does
    answer: Any


class Cache:
    """A dictionary of answers that forgets: what has changed, what is old, and what is too much."""

    def __init__(self, clock: Clock, limit: int, turns: int = 1):
        self.clock = clock
        self.limit = limit
        self.entries: dict[Hashable, Entry] = {}        # oldest first
        self.changes = 0                    # how often something was forgotten because it had changed
        self.lock = threading.Lock()        # for the three above, held for a moment
        self.turns = [threading.Lock() for _ in range(turns)]       # who makes an answer? The others wait for it

    def get(self, key: Hashable, make: Callable[[], Any]) -> Any:
        """The answer kept under this key. If there is none, make it and keep it."""
        if found := self._find(key):
            note("cache", kept=True)
            return found.answer
        with self.turns[hash(key) % len(self.turns)]:       # the same key always means the same turn
            found = self._find(key)                 # someone else may have made it while we waited
            note("cache", kept=bool(found))
            if found:
                return found.answer
            changes, made_at, since = self.changes, self.clock.now(), monotonic()
            answer = make()                         # reads the database, and takes its time
            self._keep(key, Entry(made_at, since, answer), changes)
            return answer

    def forget(self, key: Hashable) -> None:
        with self.lock:
            self.changes += 1
            self.entries.pop(key, None)

    def forget_all(self) -> None:
        with self.lock:
            self.changes += 1
            self.entries.clear()

    def _find(self, key: Hashable) -> Entry | None:
        now = self.clock.now()
        with self.lock:
            entry = self.entries.get(key)
        if entry and entry.made_at <= now < entry.made_at + KEEP_FOR and monotonic() < entry.kept_since + KEEP_FOR.total_seconds():
            return entry
        return None

    def _keep(self, key: Hashable, entry: Entry, changes: int) -> None:
        with self.lock:
            if self.changes != changes:
                return                              # it was read before a change, so it may be old already
            self.entries.pop(key, None)             # so that a new entry goes to the end
            self.entries[key] = entry
            if len(self.entries) > self.limit:
                del self.entries[next(iter(self.entries))]          # the oldest


class Recent:
    """What anyone may see: item pages by item code, search results by filters. Nothing about one person."""

    def __init__(self, clock: Clock):
        self.pages = Cache(clock, limit=1000)               # one at a time: a desk is many small reads
        self.searches = Cache(clock, limit=1000, turns=64)  # one long read each: a quick one must not wait for a slow one

    def item_changed(self, code: str) -> None:
        """An item can enter or leave any search result, so all of them go."""
        self.pages.forget(code)
        self.searches.forget_all()
