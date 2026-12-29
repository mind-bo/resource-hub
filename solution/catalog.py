from collections.abc import Callable

from clock import Clock
from desk import LendingDesk, TimeRules
from models import OPERATOR, Item, Refused


class Catalog:
    """Finds the desk that decides about an item. Holds no lending rule itself."""

    def __init__(self, clock: Clock, new_code: Callable[[], str], rules: TimeRules = TimeRules()):
        self.desks: dict[str, LendingDesk] = {}
        self.clock = clock
        self.new_code = new_code
        self.rules = rules

    def list_item(self, actor: str, **details) -> LendingDesk:
        """List one physical unit. Whoever lists it is its owner, for good."""
        if actor == OPERATOR:
            raise Refused("Only a member can list an item.")
        code = f"EQ-{1001 + len(self.desks)}"
        desk = LendingDesk(Item(display_code=code, owner_id=actor, **details),
                           self.clock, self.new_code, self.rules)
        self.desks[code] = desk
        return desk

    def desk(self, display_code: str) -> LendingDesk:
        if display_code not in self.desks:
            raise Refused(f"There is no item {display_code}.")
        return self.desks[display_code]

    def apply_deadlines(self) -> None:
        for desk in self.desks.values():
            desk.apply_deadlines()
