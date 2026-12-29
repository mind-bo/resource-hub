import threading
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager

from psycopg import Connection
from psycopg.errors import ExclusionViolation

import events
import jobs
import storage
from clock import Clock
from database import Unreachable
from desk import LendingDesk, TimeRules
from log import mark, note, note_failure
from models import Item, NotFound, Notification, NotUnderstood, Refused, ReservationState
from notifier import give
from places import Places
from shards import ALONE, Shards
from storage import item_number

LISTING = 11                # the number of the lock for listing, the same in every copy


class Catalog:
    """The way to the desk of an item. The desk is made from its rows, and lives as long as the with block."""

    def __init__(self, shards: Shards, clock: Clock, new_code: Callable[[], str],
                 rules: TimeRules = TimeRules(),
                 remind: Callable[[LendingDesk], list[Notification]] = lambda desk: [],
                 changed: Callable[[str], None] = lambda code: None):
        self.shards = shards
        self.places = Places(shards.people)
        self.clock = clock
        self.new_code = new_code
        self.rules = rules
        self.remind = remind                # makes the reminders of one item, see Notifier
        self.changed = changed              # called after a commit that changed an item, see Recent
        self.listing = threading.Lock()     # one listing at a time in this copy, so that few connections wait for the next

    def list_item(self, actor: str, key: str | None = None, **details) -> str:
        """List one physical unit and return its code. The same key again returns the same code.
        The number is saved with the key first, in people. If we die before the shard has the item, the same key finishes it."""
        with self.listing, self.shards.people.one_at_a_time(LISTING):
            item_id = self._number_for(actor, key, repr(details))
            while not self._save_new(item_id, actor, details):
                item_id = self._number_for(actor, key, repr(details), new=True)
        self.changed(f"EQ-{item_id}")
        return f"EQ-{item_id}"

    def _number_for(self, actor: str, key: str | None, asked: str, new: bool = False) -> int:
        with self.shards.people.writing() as db:
            first = db.execute("SELECT asked, item_id FROM listing_keys WHERE actor = %s AND key = %s", (actor, key)).fetchone()
            note("key", mark=mark(actor, key or ""), repeated=first is not None)
            if first and first["asked"] != asked:
                raise NotUnderstood("That request key already belongs to a different request.")
            if first and not new:
                return first["item_id"]
            item_id = storage.next_number(db, "items")
            if key:
                db.execute("INSERT INTO listing_keys VALUES (%s, %s, %s, %s) ON CONFLICT (actor, key)"
                           " DO UPDATE SET item_id = excluded.item_id", (actor, key, asked, item_id))
            return item_id

    def _save_new(self, item_id: int, actor: str, details: dict) -> bool:
        """False if this number can no longer be used: the item is not there, and somebody may have seen a higher number."""
        [last] = self.shards.people.ask("SELECT last FROM counters WHERE name = 'items'")
        with self.shards.writing(item_id, ALONE) as db:         # so a first try that is still on its way has ended
            if db.execute("SELECT id FROM items WHERE id = %s", (item_id,)).fetchone():
                return True
            if item_id < last["last"]:
                return False
            item = Item(display_code=f"EQ-{item_id}", owner_id=actor, **details)
            self._save(db, item_id, {}, LendingDesk(item, self.clock, self.new_code, self.rules), 0, actor)
            note("decided", record=item.display_code, state=item.state)
        return True

    def codes(self, owner: str | None = None) -> list[str]:
        rows = self.shards.ask_each("SELECT id FROM items WHERE %(owner)s::text IS NULL OR owner_id = %(owner)s", {"owner": owner})
        return [f"EQ-{id}" for id in sorted(row["id"] for row in rows)]

    def is_part_of(self, display_code: str, member_id: str) -> bool:
        """Does this person own the item, or have they ever asked for it?"""
        with self.shards.reading(item_number(display_code)) as db:
            return bool(db.execute(
                "SELECT id FROM items WHERE display_code = %(code)s AND (owner_id = %(who)s OR EXISTS"
                " (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = %(who)s))",
                {"code": display_code, "who": member_id}).fetchone())

    def must_exist(self, display_code: str) -> None:
        with self.shards.reading(item_number(display_code)) as db:
            if not db.execute("SELECT id FROM items WHERE display_code = %s", (display_code,)).fetchone():
                raise NotFound("There is no item {}.", typed=display_code)

    def waiting(self, display_code: str, reservation_id: str, owner: str) -> str | None:
        """Who waits for this owner to approve? None if nobody does, or if the item is somebody else's."""
        with self.shards.reading(item_number(display_code)) as db:
            row = db.execute("SELECT borrower_id FROM reservations r JOIN items ON items.id = r.item_id"
                             " WHERE display_code = %s AND r.id = %s AND r.state = %s AND owner_id = %s",
                             (display_code, reservation_id, ReservationState.PENDING, owner)).fetchone()
        return row and row["borrower_id"]

    def give_back(self, item_id: int, places: Collection[str]) -> None:
        """After the commit that made them free. If people does not answer, or we die before it, the workflow does it later."""
        try:
            self.places.give_back(item_id, places)
        except Unreachable:
            note("not-given-back")

    @contextmanager
    def desk(self, display_code: str, who: str | None = None) -> Iterator[LendingDesk]:
        """The desk of one item, to change it. One transaction in one shard, and one at a time per item, whichever copy it is in.
        If somebody asked for the change, it counts as theirs."""
        try:
            with self.shards.writing(item_number(display_code)) as db:
                desk, item_id = storage.load(db, display_code, self.clock, self.new_code, self.rules, to_change=True)
                note("loaded", item=display_code, locked=True)
                before, wake_at, known, in_use = storage.rows_of(desk), desk.wake_at, len(desk.activity), desk.places
                opened = desk.apply_deadlines()
                yield desk
                reminders = self.remind(desk)
                desk.wake_at = desk.next_moment(after=opened)
                after = self._save(db, item_id, before, desk, known, who)
                give(db, item_id, reminders)
                if desk.wake_at != wake_at:
                    jobs.look_at(db, item_id, desk.wake_at)
        except ExclusionViolation:          # the second guard. Nobody comes here while the lock does its work
            raise Refused("The slot is taken for part of that time.") from None
        if after != before:                 # the commit is done, and nobody has been answered yet
            self.changed(display_code)
        if ended := in_use - desk.places:
            self.give_back(item_id, ended)

    def _save(self, db: Connection, item_id: int, before: storage.Rows, desk: LendingDesk, known: int, who: str | None) -> storage.Rows:
        """The change and its events, in one commit. An event waits in the row of its activity entry until the announcer has sent it."""
        after, new = storage.rows_of(desk), events.since(desk, known, who)
        for event in new:
            after["activity", event.number]["event"] = event.to_json()
        storage.save(db, item_id, before, after)
        if who and new:
            storage.count_events(db, who, len(new))
        return after

    @contextmanager
    def look(self, display_code: str) -> Iterator[LendingDesk]:
        """A copy of the desk, only to look at. Passed deadlines count in it, and nothing is saved."""
        with self.shards.reading(item_number(display_code)) as db:
            desk, _ = storage.load(db, display_code, self.clock, self.new_code, self.rules)
        note("loaded", item=display_code, locked=False)
        desk.apply_deadlines()
        yield desk

    def apply_deadlines(self, member_id: str | None = None) -> None:
        """Save every deadline that has passed and give every reminder that is due. For one member: on their items, before they read
        their history. The workers do the same for everybody, job by job."""
        due = self.shards.ask_each(
            "SELECT display_code FROM items JOIN jobs ON item_id = items.id AND kind = 'look' WHERE due <= %(now)s"
            " AND (%(who)s::text IS NULL OR owner_id = %(who)s OR EXISTS (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = %(who)s)) ORDER BY due",
            {"now": self.clock.now(), "who": member_id})
        for row in due:
            try:
                with self.desk(row["display_code"], member_id):
                    pass                        # opening the desk applies its deadlines
            except Exception as error:
                note_failure(error)
