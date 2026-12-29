from collections.abc import Callable

from clock import Clock
from desk import LendingDesk, TimeRules
from models import Item, Refused


class Catalog:
    """Finds the desk that decides about an item. Holds no lending rule itself."""

    def __init__(self, clock: Clock, new_code: Callable[[], str], rules: TimeRules = TimeRules()):
        self.desks: dict[str, LendingDesk] = {}
        self.clock = clock
        self.new_code = new_code
        self.rules = rules

    def list_item(self, **details) -> LendingDesk:
        """List one physical unit. The details are the fields of Item, without its code and state."""
        code = f"EQ-{1001 + len(self.desks)}"
        desk = LendingDesk(Item(display_code=code, **details), self.clock, self.new_code, self.rules)
        self.desks[code] = desk
        return desk

    def desk(self, display_code: str) -> LendingDesk:
        if display_code not in self.desks:
            raise Refused(f"There is no item {display_code}.")
        return self.desks[display_code]

    def apply_deadlines(self) -> None:
        for desk in self.desks.values():
            desk.apply_deadlines()
