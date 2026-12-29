"""One list from all shards. Each gives its first lines, and we put them together. Decides nothing."""
from collections import Counter
from collections.abc import Callable
from dataclasses import astuple, dataclass
from itertools import count
from time import monotonic, sleep

import views
from breaker import pause
from cache import Recent
from clock import Clock
from database import ReplicaDatabase, Unreachable
from desk import TimeRules
from history import History
from lists import Filters, Lists, Page, cut
from log import note
from members import Members
from models import ReservationState
from read_views import ReadViews
from replica import Replica
from shards import BUCKETS, GIVE_UP, Shards
from storage import item_number

EVERY_BUCKET = range(BUCKETS)


type Look = Callable[[list[str]], list[dict]]       # opens the desks of these items, one after the other, and says what a list shows of them


@dataclass(frozen=True)
class Gathered:
    rows: list
    missing: bool = False   # some items could not be asked


@dataclass(frozen=True)
class Found:
    lines: list             # as the screen wants them
    next: str | None = None
    missing: bool = False


class AllLists:
    """The lists of the whole product. The routes ask here, and never one shard. Search and what is open come from the views, unless
    something is missing there that this member did, or a line has run out. Then the shards answer: slower, and always right."""

    def __init__(self, shards: Shards, members: Members, views: ReadViews, recent: Recent, clock: Clock,
                 replicas: list[ReplicaDatabase] = [], may_lag: float = 4, rules: TimeRules = TimeRules()):
        self.members, self.views, self.recent = members, views, recent
        self.history = History(views.database)
        self.shards = [Replica(Lists(shard, clock, rules), replica, may_lag)
                       for shard, replica in zip(shards.shards, replicas or [None] * len(shards.shards), strict=True)]

    # --- the ready-made ones ---

    def _ready_made[T](self, who: str, ask: Callable[[], T | None]) -> tuple[T | None, bool]:
        """What the views say, or None if they may not answer for this member now. And is a shard away, so that we cannot know that?"""
        answer = caused = None
        try:
            there = self.history.count(who)             # first what has arrived, then what happened: so equal means that nothing is missing
            caused = self._caused_by(who)
            if caused in (there, None):
                answer = ask()
        except Unreachable:                             # away, or just being made
            pass
        note("views", ready=answer is not None)
        return answer, caused is None

    def search(self, who: str, filters: Filters, near: str, after: str | None = None) -> Found:
        """Each line with the owner of its item. What the views say about a search is the same for everybody, so the cache may keep it."""
        answer, away = self._ready_made(who, lambda: self.recent.search([*astuple(filters), near, after],
                                                                        lambda: self.views.search(filters, near, after)))
        if answer:
            return Found(*answer, away)
        found = self._gather(lambda lists: lists.search(filters, near, after), who)
        found.rows.sort(key=lambda row: (row["area_folded"] != near, row["id"]))
        page = cut(found.rows, lambda row: ("near" if row["area_folded"] == near else "far", row["id"]))
        return Found([(row["owner_id"], views.found(row)) for row in page.lines], page.next, found.missing)

    def free(self, who: str, code: str) -> tuple | None:
        """The zone of an item, whether it is open to requests, and when it is free. None: ask its desk."""
        return self._ready_made(who, lambda: self.views.free(item_number(code)))[0]

    def equipment(self, who: str, after: str | None, look: Look) -> Found:
        page, away = self._ready_made(who, lambda: self.views.equipment(who, after))
        if page is None:
            page, found = self._newest_first(self._gather(lambda lists: lists.equipment(who, after)), lambda row: (row["id"],))
            return Found(look([row["display_code"] for row in page.lines]), page.next, found.missing)
        private = self._private(who, [row["item_id"] for row in page.lines])
        address = {row["item_id"]: row["pickup_address"] for row in private.rows}
        return Found([row["line"] | {"mine": True, "calendar": row["calendar"], "warning": row["warning"],
                                     "pickup_address": address.get(row["item_id"])} for row in page.lines], page.next, away or private.missing)

    def borrowing(self, who: str, look: Look) -> Found:
        rows, away = self._ready_made(who, lambda: self.views.borrowing(who))
        if rows is None:
            codes, found = self._codes(lambda lists: lists.borrowing(who))
            return Found(look(codes), None, found.missing)
        private = self._private(who, [row["item_id"] for row in rows if row["state"] == ReservationState.CONFIRMED or row["record"].startswith("L-")])
        secrets = {(row["item_id"], row["record"]): {name: row[name] for name in ("pickup_code", "pickup_address") if row[name]} for row in private.rows}
        mine, items = {"borrower": self.members.name(who), "mine": True}, {}
        for row in rows:
            item = items.setdefault(row["item_id"], {"code": row["line"]["item"], "state": row["item_state"], "warning": None, "reservations": [], "loan": None})
            line = row["line"] | mine | secrets.get((row["item_id"], row["record"]), {})
            if row["record"].startswith("R-"):
                item["reservations"].append(line)
                item["warning"] = item["warning"] or row["warning"]
            else:
                item["loan"] = line
        return Found(list(items.values()), None, away or private.missing)

    def requests(self, who: str, look: Look) -> Found:
        rows, away = self._ready_made(who, lambda: self.views.requests(who))
        if rows is None:
            codes, found = self._codes(lambda lists: lists.requests(who))
            return Found(look(codes), None, found.missing)
        names = self.members.names({row["borrower_id"] for row in rows})
        return Found([row["line"] | {"borrower": names[row["borrower_id"]]} for row in rows], None, away)

    def activity(self, who: str, code: str | None = None, after: str | None = None) -> tuple[Page, Gathered]:
        item_id = code and item_number(code)
        page, away = self._ready_made(who, lambda: self.history.page(who, item_id, after))
        found = Gathered([], away)
        if page is None or away and code:               # for one item, its own shard can still tell, if that one is there
            page, found = self._newest_first(self._gather(lambda lists: lists.activity(who, code, after), who, [item_id % BUCKETS] if code else EVERY_BUCKET),
                                             lambda row: (row["at"], row["item_id"], row["id"]))
        names = self.members.names({row["who"] for row in page.lines})
        return Page([row | {"name": names[row["who"]]} for row in page.lines], page.next), found

    # --- from the shards ---

    def _private(self, who: str, items: list[int]) -> Gathered:
        """What is in no view: pickup codes and addresses, for the few lines that show them. The shard has the last word on who may read them."""
        return self._gather(lambda lists: lists.private(who, items), buckets={item % BUCKETS for item in items}) if items else Gathered([])

    def past(self, who: str, after: str | None = None) -> tuple[Page, Gathered]:
        page, found = self._newest_first(self._gather(lambda lists: lists.past(who, after), who),
                                         lambda row: (row["start"], row["item_id"], row["reservation"]))
        names = self.members.names({row["borrower_id"] for row in page.lines})
        return Page([row | {"borrower": names[row["borrower_id"]]} for row in page.lines], page.next), found

    def notices(self, who: str, after: str | None = None) -> tuple[Page, Gathered]:
        return self._newest_first(self._gather(lambda lists: lists.notices(who, after)),
                                  lambda row: (row["sent_at"], row["item_id"], row["id"]))

    def unread(self, who: str) -> int:
        return sum(row["unread"] for row in self._gather(lambda lists: lists.unread(who)).rows)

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
            rows, had, away = [], Counter(), False
            for shard in self.shards:
                make = lambda lists: lists.at_one_moment(ask)
                try:
                    some, ours = shard.read(who, make) if old_is_fine else make(shard.main)
                except Unreachable:
                    away = True
                    continue
                rows += some
                had.update(ours)
            times = [had[bucket] for bucket in buckets]
            if set(times) == {1}:
                return Gathered(rows)
            if max(times) <= 1 and (away or monotonic() > over):
                note("missing", buckets=times.count(0))
                return Gathered(rows, missing=True)
            if monotonic() > over:
                raise Unreachable("a bucket is in two shards")      # cannot happen, and then no answer is better than a wrong one
            old_is_fine = False                                     # a replica may not know yet that the bucket moved
            sleep(pause(tries, 0.02, 0.25))

    def _newest_first(self, found: Gathered, place: Callable) -> tuple[Page, Gathered]:
        return cut(sorted(found.rows, key=place, reverse=True), place), found

    def _codes(self, ask: Callable[[Lists], list]) -> tuple[list[str], Gathered]:
        found = self._gather(ask)
        return [row["display_code"] for row in sorted(found.rows, key=lambda row: row["id"])], found
