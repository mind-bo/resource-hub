import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

from clock import Clock
from desk import LendingDesk, TimeRules
from models import OPERATOR, Item, Refused


class Catalog:
    """Finds the desk that decides about an item, and lets one thread at a time use it."""

    def __init__(self, clock: Clock, new_code: Callable[[], str], rules: TimeRules = TimeRules(),
                 new_lock: Callable[[], AbstractContextManager] = threading.Lock):
        self.desks: dict[str, LendingDesk] = {}
        self.locks: dict[str, AbstractContextManager] = {}      # one per item, kept beside its desk
        self.clock = clock
        self.new_code = new_code
        self.rules = rules
        self.new_lock = new_lock
        self.list_lock = new_lock()         # for the two dicts above, never for a desk

    def list_item(self, actor: str, **details) -> str:
        """List one physical unit and return its code. Whoever lists it is its owner, for good."""
        if actor == OPERATOR:
            raise Refused("Only a member can list an item.")
        with self.list_lock:
            code = f"EQ-{1001 + len(self.desks)}"
            desk = LendingDesk(Item(display_code=code, owner_id=actor, **details),
                               self.clock, self.new_code, self.rules)
            self.locks[code] = self.new_lock()
            self.desks[code] = desk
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
                raise Refused(f"There is no item {display_code}.")
            desk, lock = self.desks[display_code], self.locks[display_code]
        with lock:
            desk.apply_deadlines()
            yield desk

    def apply_deadlines(self) -> None:
        for code in self.codes():
            with self.desk(code):
                pass                        # opening the desk applies its deadlines
