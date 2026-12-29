"""Which database reads this list? The replica repeats the main one, and may be a moment behind it. It never decides."""
from collections.abc import Callable
from time import monotonic

import psycopg

from database import Database, Unreachable
from lists import Lists
from log import note
from models import NotFound

LEAVE_ALONE = 5         # seconds without a question, after one that got no answer

# How far is the main database? It answers for one member, and for its whole log.
MAIN = """
SELECT coalesce((SELECT last FROM counters WHERE name = %(name)s), 0) AS number,
       pg_current_wal_flush_lsn() AS position, clock_timestamp() AS now"""

# And the replica? Has it this member's changes, has it everything, and if not, how old is what it has?
REPLICA = """
SELECT coalesce((SELECT last FROM counters WHERE name = %(name)s), 0) >= %(number)s AS has_own,
       pg_last_wal_replay_lsn() >= %(position)s::pg_lsn AS complete,
       extract(epoch FROM %(now)s - pg_last_xact_replay_timestamp())::float AS age"""


class Replica:
    def __init__(self, lists: Lists, database: Database | None = None, may_lag: float = 4):
        self.main = lists
        self.replica = database and Lists(database, lists.clock, lists.rules)     # the same questions, another database
        self.may_lag = may_lag              # seconds
        self.away = False
        self.ask_again_at = 0.0

    def read[T](self, who: str, make: Callable[[Lists], T]) -> tuple[T, bool]:
        """The list, and whether it holds everything that was committed when we began."""
        if not self.replica:
            return make(self.main), True
        there = self._how_far(who)
        why = self._why_not(there)
        if not why:
            try:
                answer = make(self.replica)
                note("read", where="replica", age=0 if there["complete"] else round(there["age"], 1))
                return answer, there["complete"]
            except NotFound:                # perhaps it is only not there yet
                why = "not there"
            except (Unreachable, psycopg.Error):
                why = "gave up"
        note("read", where="main", why=why)
        return make(self.main), True

    def _how_far(self, who: str) -> dict | None:
        """What the replica has, compared with the main one at this moment. None if it does not answer."""
        if monotonic() < self.ask_again_at:
            return None
        if self.away:
            self.ask_again_at = monotonic() + LEAVE_ALONE       # one request tries, the others go on
        values = {"name": f"changes of {who}"}
        [main] = self.main.database.ask(MAIN, values)           # first the main one: what it has now must be there
        try:
            [there] = self.replica.database.ask(REPLICA, values | main)
        except (Unreachable, psycopg.Error):
            there = None
        self.ask_again_at = 0.0 if there else monotonic() + LEAVE_ALONE
        if self.away != (there is None):    # one line when it goes, and one when it is back
            self.away = there is None
            note("replica-away" if self.away else "replica-back")
        return there

    def _why_not(self, there: dict | None) -> str | None:
        """The reason not to read from the replica now, if there is one."""
        if there is None:
            return "away"
        if not there["has_own"]:
            return "own change"
        if not there["complete"] and (there["age"] is None or there["age"] > self.may_lag):
            return "too old"
