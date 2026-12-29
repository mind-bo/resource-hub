"""One list from all shards. Each gives its first lines, and we put them together. Decides nothing."""
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from time import monotonic, sleep

from breaker import pause
from clock import Clock
from database import ReplicaDatabase, Unreachable
from desk import TimeRules
from history import History
from lists import Filters, Lists, Page, cut
from log import note
from members import Members
from replica import Replica
from shards import BUCKETS, GIVE_UP, Shards
from storage import item_number

EVERY_BUCKET = range(BUCKETS)


@dataclass(frozen=True)
class Gathered:
    rows: list
    complete: bool          # it holds everything that was committed when we began, see Replica
    missing: bool = False   # some items could not be asked


class AllLists:
    """The lists of the whole product. The routes ask here, and never one shard."""

    def __init__(self, shards: Shards, members: Members, history: History, clock: Clock, replicas: list[ReplicaDatabase] = [],
                 may_lag: float = 4, rules: TimeRules = TimeRules()):
        self.members, self.history = members, history
        self.shards = [Replica(Lists(shard, clock, rules), replica, may_lag)
                       for shard, replica in zip(shards.shards, replicas or [None] * len(shards.shards), strict=True)]

    # --- the lists ---

    def search(self, who: str, filters: Filters, near: str, after: str | None = None) -> tuple[Page, Gathered]:
        found = self._gather(lambda lists: lists.search(filters, near, after), who)
        found.rows.sort(key=lambda row: (row["area_folded"] != near, row["id"]))
        return cut(found.rows, lambda row: ("near" if row["area_folded"] == near else "far", row["id"])), found

    def activity(self, who: str, code: str | None = None, after: str | None = None) -> tuple[Page, Gathered]:
        """From the history. But if an event of this member is still on its way there, from the originals in the shards."""
        item_id = code and item_number(code)
        there = self.history.count(who)                 # first what has arrived, then what happened: so equal means that nothing is missing
        caused = self._caused_by(who)
        away = caused is None                           # then we cannot know. For one item, its own shard still can
        if ready := there == caused if not away else there is not None and code is None:
            page, found = self.history.page(who, item_id, after), Gathered([], True, missing=away)
        else:
            page, found = self._newest_first(self._gather(lambda lists: lists.activity(who, code, after), who, [item_id % BUCKETS] if code else EVERY_BUCKET),
                                             lambda row: (row["at"], row["item_id"], row["id"]))
        note("history", ready=ready)
        names = self.members.names({row["who"] for row in page.lines})
        return Page([row | {"name": names[row["who"]]} for row in page.lines], page.next), found

    def past(self, who: str, after: str | None = None) -> tuple[Page, Gathered]:
        page, found = self._newest_first(self._gather(lambda lists: lists.past(who, after), who),
                                         lambda row: (row["start"], row["item_id"], row["reservation"]))
        names = self.members.names({row["borrower_id"] for row in page.lines})
        return Page([row | {"borrower": names[row["borrower_id"]]} for row in page.lines], page.next), found

    def equipment(self, who: str, after: str | None = None) -> tuple[Page, Gathered]:
        return self._newest_first(self._gather(lambda lists: lists.equipment(who, after)), lambda row: (row["id"],))

    def notices(self, who: str, after: str | None = None) -> tuple[Page, Gathered]:
        return self._newest_first(self._gather(lambda lists: lists.notices(who, after)),
                                  lambda row: (row["sent_at"], row["item_id"], row["id"]))

    def unread(self, who: str) -> int:
        return sum(row["unread"] for row in self._gather(lambda lists: lists.unread(who)).rows)

    def borrowing(self, who: str) -> tuple[list[str], Gathered]:
        return self._codes(lambda lists: lists.borrowing(who))

    def requests(self, who: str) -> tuple[list[str], Gathered]:
        return self._codes(lambda lists: lists.requests(who))

    def disputes(self) -> tuple[list[str], Gathered]:
        return self._codes(Lists.disputes)

    def _caused_by(self, who: str) -> int | None:
        """How many events has this member caused, in all shards? None if one of them does not answer."""
        try:
            return sum(row["last"] for shard in self.shards
                       for row in shard.main.database.ask("SELECT last FROM counters WHERE name = %s", [f"changes of {who}"]))
        except Unreachable:
            return None

    # --- how they are put together ---

    def _gather(self, ask: Callable[[Lists], list], who: str | None = None, buckets=EVERY_BUCKET) -> Gathered:
        """Ask every shard. For whom may an answer be a moment old? Without a name, only the main databases are asked.
        The answers count if they come from each bucket exactly once. During a move they may not, and then we ask again."""
        over, old_is_fine = monotonic() + GIVE_UP, who is not None
        for tries in count():
            rows, had, complete, away = [], Counter(), True, False
            for shard in self.shards:
                make = lambda lists: lists.at_one_moment(ask)
                try:
                    (some, ours), all_there = shard.read(who, make) if old_is_fine else (make(shard.main), True)
                except Unreachable:
                    away = True
                    continue
                rows, complete = rows + some, complete and all_there
                had.update(ours)
            times = [had[bucket] for bucket in buckets]
            if set(times) == {1}:
                return Gathered(rows, complete)
            if max(times) <= 1 and (away or monotonic() > over):
                note("missing", buckets=times.count(0))
                return Gathered(rows, False, missing=True)
            if monotonic() > over:
                raise Unreachable("a bucket is in two shards")      # cannot happen, and then no answer is better than a wrong one
            old_is_fine = False                                     # a replica may not know yet that the bucket moved
            sleep(pause(tries, 0.02, 0.25))

    def _newest_first(self, found: Gathered, place: Callable) -> tuple[Page, Gathered]:
        return cut(sorted(found.rows, key=place, reverse=True), place), found

    def _codes(self, ask: Callable[[Lists], list]) -> tuple[list[str], Gathered]:
        found = self._gather(ask)
        return [row["display_code"] for row in sorted(found.rows, key=lambda row: row["id"])], found
