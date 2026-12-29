import itertools
import secrets
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from catalog import Catalog
from clock import SystemClock, TestClock
from console import DeskConsole
from members import Members
from models import Category, Member

DETROIT = ZoneInfo("America/Detroit")


def random_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def list_first_items(catalog: Catalog, ana: Member, ben: Member) -> None:
    catalog.list_item(
        ana.id,
        name="Cordless power drill", category=Category.POWER_TOOLS,
        description="Cordless drill with carrying case",
        accessories=["two batteries", "charger"], condition_notes="Good",
        general_area="Ann Arbor, MI", pickup_address="12 Example Street, Ann Arbor",
        time_zone=DETROIT)
    catalog.list_item(
        ben.id,
        name="Four-person tent", category=Category.CAMPING,
        description="Dome tent with a rain cover",
        accessories=["poles", "12 pegs"], condition_notes="Good",
        general_area="Ann Arbor, MI", pickup_address="30 Sample Road, Ann Arbor",
        time_zone=DETROIT)


def main() -> None:
    if "--demo" in sys.argv[1:]:
        clock = TestClock(datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT))
        codes = itertools.count(4821)           # 4821, 4822, ... so a demo repeats exactly
        new_code = lambda: str(next(codes))
    else:
        clock = SystemClock()
        new_code = random_code

    members = Members()
    ana, ben, cal = (members.add(name, "Ann Arbor, MI") for name in ("Ana", "Ben", "Cal"))
    catalog = Catalog(clock, new_code)
    list_first_items(catalog, ana, ben)
    console = DeskConsole(catalog, members, ana.id, DETROIT)
    print(console.items())
    print("You are Ana. Type as Ben to switch, and help for the commands.")
    try:
        while console.handle(input(console.prompt)):
            pass
    except EOFError:
        print()


if __name__ == "__main__":
    main()
