from collections.abc import Callable, Iterator
from contextlib import contextmanager

import storage
from clock import Clock
from database import Database
from desk import LendingDesk, TimeRules
from log import mark, note, note_failure
from models import Item, Notification, NotUnderstood


class Catalog:
    """The way to the desk of an item. The desk is made from the file, and lives as long as the with block."""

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
            first = db.execute("SELECT asked, display_code FROM listing_keys JOIN items ON items.id = item_id"
                               " WHERE actor = ? AND key = ?", (actor, key)).fetchone()
            note("key", mark=mark(actor, key or ""), repeated=first is not None)
            if first and first["asked"] != repr(details):
                raise NotUnderstood("That request key already belongs to a different request.")
            if first:
                return first["display_code"]
            item_id = db.execute("SELECT coalesce(max(id), 1000) + 1 FROM items").fetchone()[0]
            item = Item(display_code=f"EQ-{item_id}", owner_id=actor, **details)
            desk = LendingDesk(item, self.clock, self.new_code, self.rules)
            storage.save(db, item_id, {}, storage.rows_of(desk))
            if key:
                storage.insert(db, "listing_keys", {"actor": actor, "key": key, "asked": repr(details),
                                                    "item_id": item_id})
            note("decided", record=item.display_code, state=item.state)
        self.changed(item.display_code)
        return item.display_code

    def codes(self) -> list[str]:
        rows = self.database.connection.execute("SELECT display_code FROM items ORDER BY id")
        return [row["display_code"] for row in rows]

    def is_part_of(self, display_code: str, member_id: str) -> bool:
        """Does this person own the item, or have they ever asked for it?"""
        return self.database.connection.execute(
            "SELECT EXISTS (SELECT * FROM items WHERE display_code = :code AND (owner_id = :who OR EXISTS"
            " (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = :who)))",
            {"code": display_code, "who": member_id}).fetchone()[0] == 1

    @contextmanager
    def desk(self, display_code: str) -> Iterator[LendingDesk]:
        """The desk of one item, to change it. One transaction: all of it is saved, or nothing."""
        with self.database.writing() as db:
            desk, item_id = storage.load(db, display_code, self.clock, self.new_code, self.rules)
            note("loaded", item=display_code)
            before = storage.rows_of(desk)
            opened = desk.apply_deadlines()
            yield desk
            for notice in self.tell(desk):
                storage.add_notification(db, notice)
            desk.wake_at = desk.next_moment(after=opened)
            after = storage.rows_of(desk)
            storage.save(db, item_id, before, after)
        if after != before:                 # the commit is done, and nobody has been answered yet
            self.changed(display_code)

    @contextmanager
    def look(self, display_code: str) -> Iterator[LendingDesk]:
        """A copy of the desk, only to look at. Passed deadlines count in it, and nothing is saved."""
        with self.database.reading() as db:
            desk, _ = storage.load(db, display_code, self.clock, self.new_code, self.rules)
        note("loaded", item=display_code)
        desk.apply_deadlines()
        yield desk

    def apply_deadlines(self, member_id: str | None = None) -> None:
        """Save every deadline that has passed and send every reminder that is due. For one member: on their items."""
        due = self.database.connection.execute(
            "SELECT display_code FROM items WHERE wake_at <= :now AND (:who IS NULL OR owner_id = :who OR EXISTS"
            " (SELECT * FROM reservations WHERE item_id = items.id AND borrower_id = :who)) ORDER BY wake_at",
            {"now": storage.to_column(self.clock.now()), "who": member_id}).fetchall()
        for code, in due:
            try:
                with self.desk(code):
                    pass                        # opening the desk applies its deadlines
            except Exception as error:
                note_failure(error)
        if due:
            note("swept", items=len(due))
