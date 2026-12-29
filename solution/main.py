import itertools
import os
import secrets
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

import uvicorn
from fastapi import FastAPI

from api import make_app
from catalog import Catalog
from clock import Clock, SystemClock, TestClock
from members import Members
from models import Category, Member
from notifications import Notifications
from notifier import Notifier
from sessions import Sessions

DETROIT = ZoneInfo("America/Detroit")
PORT = 8000
DEMO_PASSWORD = "demo-password"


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


def build(clock: Clock, new_code: Callable[[], str], operator_key: str, demo: bool = False) -> FastAPI:
    """Wire everything together. Only a demo starts with people and items in it."""
    members, notifications = Members(clock), Notifications()
    catalog = Catalog(clock, new_code, tell=Notifier(members, notifications).tell)
    accounts = []
    if demo:
        people = [members.sign_up(name, f"{name.lower()}@example.com", DEMO_PASSWORD, "Ann Arbor, MI")
                  for name in ("Ana", "Ben", "Cal")]
        list_first_items(catalog, *people[:2])
        accounts = [member.email for member in people]
    app = make_app(catalog, members, Sessions(clock), notifications, operator_key, accounts)
    app.state.catalog = catalog             # so that tests can look at the records
    return app


def main() -> None:
    demo = "--demo" in sys.argv[1:]
    if demo:
        app = build(TestClock(datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT)), counted_codes(4821),
                    "demo-operator", demo=True)
        print(f"Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with {DEMO_PASSWORD}")
    else:
        operator_key = os.environ.get("OPERATOR_KEY") or secrets.token_urlsafe(16)
        app = build(SystemClock(), random_code, operator_key)
        print(f"The operator's key for settle.py is {operator_key}")
    print(f"ResourceHub is open on http://127.0.0.1:{PORT}. Ctrl+C closes it, and everything is forgotten.")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning", proxy_headers=False)   # a visitor cannot say where they come from


if __name__ == "__main__":
    main()
