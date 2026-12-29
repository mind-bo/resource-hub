import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

from clock import Clock
from desk import LendingDesk, TimeRules
from models import FirstResult, Item, NotFound, NotUnderstood


class Catalog:
    """Finds the desk that decides about an item, and lets one thread at a time use it."""

    def __init__(self, clock: Clock, new_code: Callable[[], str], rules: TimeRules = TimeRules(),
                 new_lock: Callable[[], AbstractContextManager] = threading.Lock,
                 tell: Callable[[LendingDesk], None] = lambda desk: None):
        self.desks: dict[str, LendingDesk] = {}
        self.locks: dict[str, AbstractContextManager] = {}      # one per item, kept beside its desk
        self.clock = clock
        self.new_code = new_code
        self.rules = rules
        self.new_lock = new_lock
        self.tell = tell                    # writes the notifications of one item, see Notifier
        self.listed: dict[tuple[str, str], FirstResult] = {}    # by member and request key
        self.list_lock = new_lock()         # for the three dicts above, never for a desk

    def list_item(self, actor: str, key: str | None = None, **details) -> str:
        """List one physical unit and return its code. The same key again returns the same code."""
        with self.list_lock:
            first = self.listed.get((actor, key))
            if first and first.asked != repr(details):
                raise NotUnderstood("That request key already belongs to a different request.")
            if first:
                return first.answer
            code = f"EQ-{1001 + len(self.desks)}"
            desk = LendingDesk(Item(display_code=code, owner_id=actor, **details),
                               self.clock, self.new_code, self.rules)
            self.locks[code] = self.new_lock()
            self.desks[code] = desk
            if key:
                self.listed[actor, key] = FirstResult(repr(details), code)
        return code

    def codes(self) -> list[str]:
        """The codes of all items at this moment. A copy, so nobody holds a lock while using it."""
        with self.list_lock:
            return list(self.desks)

    @contextmanager
    def desk(self, display_code: str) -> Iterator[LendingDesk]:
        """The desk of one item, for this thread alone until the with block ends."""
        with self.list_lock:
            if display_code not in self.desks:
                raise NotFound(f"There is no item {display_code}.")
            desk, lock = self.desks[display_code], self.locks[display_code]
        with lock:
            desk.apply_deadlines()
            try:
                yield desk
            finally:
                self.tell(desk)             # still inside the lock, also after a refusal

    def apply_deadlines(self) -> None:
        for code in self.codes():
            with self.desk(code):
                pass                        # opening the desk applies its deadlines
