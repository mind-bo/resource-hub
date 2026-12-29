from collections.abc import Callable, Iterator
from contextlib import contextmanager

from psycopg.errors import ExclusionViolation

import storage
from clock import Clock
from database import Database
from desk import LendingDesk, TimeRules
from log import mark, note, note_failure
from models import Item, Notification, NotUnderstood, Refused


class Catalog:
    """The way to the desk of an item. The desk is made from its rows, and lives as long as the with block."""

    def __init__(self, database: Database, clock: Clock, new_code: Callable[[], str],
                 rules: TimeRules = TimeRules(),
                 tell: Callable[[LendingDesk], list[Notification]] = lambda desk: [],
                 changed: Callable[[str], None] = lambda code: None):
        self.database = database
        self.clock = clock
        self.new_code = new_code
        self.rules = rules
        self.tell = tell                    # makes the notifications of one item, see Notifier
        self.changed = changed              # called after a commit that changed an item, see Recent

    def list_item(self, actor: str, key: str | None = None, **details) -> str:
        """List one physical unit and return its code. The same key again returns the same code."""
        with self.database.writing() as db:
            db.execute("SELECT * FROM counters WHERE name = 'items' FOR UPDATE")        # one listing at a time
            first = db.execute("SELECT asked, display_code FROM listing_keys JOIN items ON items.id = item_id"
                               " WHERE actor = %s AND key = %s", (actor, key)).fetchone()
            note("key", mark=mark(actor, key or ""), repeated=first is not None)
            if first and first["asked"] != repr(details):
                raise NotUnderstood("That request key already belongs to a different request.")
            if first:
                return first["display_code"]
            item_id = storage.next_number(db, "items")
            item = Item(display_code=f"EQ-{item_id}", owner_id=actor, **details)
            desk = LendingDesk(item, self.clock, self.new_code, self.rules)
            storage.save(db, item_id, {}, storage.rows_of(desk))
            if key:
                storage.insert(db, "listing_keys", {"actor": actor, "key": key, "asked": repr(details),
                                                    "item_id": item_id})
            storage.count_change(db, actor)
            note("decided", record=item.display_code, state=item.state)
        self.changed(item.display_code)
        return item.display_code

    def codes(self, owner: str | None = None) -> list[str]:
        return [row["display_code"] for row in self.database.ask(
            "SELECT display_code FROM items WHERE %(owner)s::text IS NULL OR owner_id = %(owner)s ORDER BY id", {"owner": owner})]

    def is_part_of(self, display_code: str, member_id: str) -> bool:
        """Does this person own the item, or have they ever asked for it?"""
        return bool(self.database.ask(
            "SELECT id FROM items WHERE display_code = %(code)s AND (owner_id = %(who)s OR EXISTS"
            " (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = %(who)s))",
            {"code": display_code, "who": member_id}))

    @contextmanager
    def desk(self, display_code: str, who: str | None = None) -> Iterator[LendingDesk]:
        """The desk of one item, to change it. One transaction, and one at a time per item, whichever copy it is in.
        If somebody asked for the change, it counts as theirs."""
        try:
            with self.database.writing() as db:
                desk, item_id = storage.load(db, display_code, self.clock, self.new_code, self.rules, to_change=True)
                note("loaded", item=display_code, locked=True)
                before = storage.rows_of(desk)
                opened = desk.apply_deadlines()
                yield desk
                notices = self.tell(desk)
                desk.wake_at = desk.next_moment(after=opened)
                after = storage.rows_of(desk)
                storage.save(db, item_id, before, after)
                if who and after != before:
                    storage.count_change(db, who)
                storage.add_notifications(db, notices)
        except ExclusionViolation:          # the second guard. Nobody comes here while the lock does its work
            raise Refused("The slot is taken for part of that time.") from None
        if after != before:                 # the commit is done, and nobody has been answered yet
            self.changed(display_code)

    @contextmanager
    def look(self, display_code: str) -> Iterator[LendingDesk]:
        """A copy of the desk, only to look at. Passed deadlines count in it, and nothing is saved."""
        with self.database.reading() as db:
            desk, _ = storage.load(db, display_code, self.clock, self.new_code, self.rules)
        note("loaded", item=display_code, locked=False)
        desk.apply_deadlines()
        yield desk

    def apply_deadlines(self, member_id: str | None = None) -> None:
        """Save every deadline that has passed and send every reminder that is due. For one member: on their items."""
        due = self.database.ask(
            "SELECT display_code FROM items WHERE wake_at <= %(now)s AND (%(who)s::text IS NULL OR owner_id = %(who)s OR EXISTS"
            " (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = %(who)s)) ORDER BY wake_at",
            {"now": self.clock.now(), "who": member_id})
        for row in due:
            try:
                with self.desk(row["display_code"], member_id):
                    pass                        # opening the desk applies its deadlines
            except Exception as error:
                note_failure(error)
        if due:
            note("swept", items=len(due))
