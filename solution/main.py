import itertools
import secrets
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from catalog import Catalog
from clock import SystemClock, TestClock
from console import DeskConsole
from members import Members
from models import Category, Member
from server import DeskServer

DETROIT = ZoneInfo("America/Detroit")
PORT = 8000


def random_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def counted_codes(first: int) -> Callable[[], str]:
    """4821, 4822, ... so a demo repeats exactly. Two desks may ask at the same moment."""
    codes, lock = itertools.count(first), threading.Lock()

    def new_code() -> str:
        with lock:
            return str(next(codes))
    return new_code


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
        new_code = counted_codes(4821)
    else:
        clock = SystemClock()
        new_code = random_code

    members = Members()
    ana, ben, cal = (members.add(name, "Ann Arbor, MI") for name in ("Ana", "Ben", "Cal"))
    catalog = Catalog(clock, new_code)
    list_first_items(catalog, ana, ben)
    server = DeskServer(lambda: DeskConsole(catalog, members, DETROIT), PORT)
    print(f"The lending desk is open on 127.0.0.1:{PORT}. Join it with: python client.py Ana")
    print("Ctrl+C closes it, and everything is forgotten.")
    try:
        server.run()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
