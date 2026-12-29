"""Many people want one slot at the same moment. How often is it promised twice?

python race.py [people] [rounds]"""
import sys
import threading
import time
from contextlib import nullcontext
from datetime import datetime, timedelta

from catalog import Catalog
from clock import TestClock
from main import DETROIT
from models import Category, Refused, ReservationState

START = datetime(2027, 1, 9, 14, 0, tzinfo=DETROIT)
END = START + timedelta(hours=3)
DRILL = dict(name="Cordless power drill", category=Category.POWER_TOOLS, description="A drill",
             accessories=["charger"], condition_notes="Good", general_area="Ann Arbor, MI",
             pickup_address="12 Example Street", time_zone=DETROIT)


def slow_code() -> str:
    """A pickup code that takes 1 ms. The desk asks for it after the check and before the change."""
    time.sleep(0.001)
    return "4821"


def new_slot(new_lock, new_code) -> tuple[Catalog, str]:
    """A fresh drill with room for exactly one reservation."""
    catalog = Catalog(TestClock(START), new_code, new_lock=new_lock)
    code = catalog.list_item("M-100", **DRILL)
    with catalog.desk(code) as desk:
        desk.add_window("M-100", START, END)
    return catalog, code


def race(people: int, rounds: int, new_lock, new_code=lambda: "4821") -> list[int]:
    """Everyone borrows the same slot, once per round. Return the number of winners of each round."""
    slots = [new_slot(new_lock, new_code) for _ in range(rounds)]
    gate = threading.Barrier(people)

    def borrow(who: str) -> None:
        for catalog, code in slots:
            gate.wait()                     # nobody starts until everybody is here
            try:
                with catalog.desk(code) as desk:
                    desk.borrow_now(who, END)
            except Refused:
                pass

    threads = [threading.Thread(target=borrow, args=(f"M-{101 + n}",)) for n in range(people)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return [sum(r.state is ReservationState.CONFIRMED for r in catalog.desks[code].reservations)
            for catalog, code in slots]


def main() -> None:
    people = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
    usual, eager = sys.getswitchinterval(), 0.000001        # seconds before Python changes threads
    print(f"{people} people, one slot")
    for name, new_lock, switch, more in [           # nullcontext fits where a lock does, and stops nobody
            ("no lock", nullcontext, usual, {}),
            ("no lock, eager switching", nullcontext, eager, {}),
            ("no lock, slow code", nullcontext, usual, {"new_code": slow_code}),
            ("one lock per item", threading.Lock, usual, {}),
            ("one lock, eager switching", threading.Lock, eager, {}),
            ("one lock, slow code", threading.Lock, usual, {"new_code": slow_code})]:
        sys.setswitchinterval(switch)
        winners = race(people, rounds, new_lock, **more)
        double = sum(n > 1 for n in winners)
        print(f"{name:<26} double booked in {double:>4} of {rounds} rounds, most winners: {max(winners)}")


if __name__ == "__main__":
    main()
