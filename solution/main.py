import itertools
import secrets
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from clock import SystemClock, TestClock
from console import DeskConsole
from desk import LendingDesk
from models import Item

DETROIT = ZoneInfo("America/Detroit")


def random_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def main() -> None:
    if "--demo" in sys.argv[1:]:
        clock = TestClock(datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT))
        codes = itertools.count(4821)           # 4821, 4822, ... so a demo repeats exactly
        new_code = lambda: str(next(codes))
    else:
        clock = SystemClock()
        new_code = random_code

    item = Item("EQ-1001", "Cordless power drill", DETROIT)
    console = DeskConsole(LendingDesk(item, clock, new_code))
    print(console.status())
    print("Type help for the commands.")
    try:
        while console.handle(input("> ")):
            pass
    except EOFError:
        print()


if __name__ == "__main__":
    main()
