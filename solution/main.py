import argparse
import itertools
import os
import secrets
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import uvicorn

from api import make_app
from cache import Recent
from catalog import Catalog
from clock import Clock, DemoClock, SystemClock
from database import Database
from lists import Lists
from log import Log
from members import Members
from models import Category, Member
from notifications import Notifications
from notifier import Notifier
from sessions import Sessions
from sweep import start_sweep
from tracing import Tracing

DETROIT = ZoneInfo("America/Detroit")
DEMO_START = datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT)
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


def next_code(database: Database) -> int:
    """A demo that starts again goes on counting where it stopped."""
    last = "SELECT max(CAST(pickup_code AS INTEGER)) FROM reservations"
    return (database.connection.execute(last).fetchone()[0] or 4820) + 1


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


def add_demo(catalog: Catalog, members: Members) -> list[str]:
    """Three people and two items, unless the file already has them. Returns the accounts."""
    emails = [f"{name.lower()}@example.com" for name in ("Ana", "Ben", "Cal")]
    if not catalog.codes():
        people = [members.sign_up(email.split("@")[0].title(), email, DEMO_PASSWORD, "Ann Arbor, MI")
                  for email in emails]
        list_first_items(catalog, *people[:2])
    return emails


def build(database: Database, clock: Clock, new_code: Callable[[], str], operator_key: str,
          log: Log | None = None) -> Tracing:
    """Wire everything together. Everything worth keeping is in the database, and the cache may be lost."""
    members = Members(database, clock)
    recent = Recent(clock)
    catalog = Catalog(database, clock, new_code, tell=Notifier(members).tell, changed=recent.item_changed)
    accounts = add_demo(catalog, members) if isinstance(clock, DemoClock) else []
    app = make_app(catalog, members, Sessions(database, clock), Notifications(database),
                   Lists(database, clock), recent, operator_key, accounts, log)
    app.state.catalog, app.state.members, app.state.recent = catalog, members, recent
    return app


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--demo", action="store_true", help="invented people, and a clock you can move")
    options.add_argument("--file", help="where to save (resourcehub.db, or demo.db with --demo)")
    options.add_argument("--host", default="127.0.0.1", help="who can reach it: 127.0.0.1 is this machine only")
    options.add_argument("--port", type=int, default=8000)
    options.add_argument("--no-log", action="store_true", help="only to measure what the log costs")
    given = options.parse_args()
    file = given.file or ("demo.db" if given.demo else "resourcehub.db")
    database, log = Database(file), None if given.no_log else Log(Path(file).with_suffix(".log"))
    if given.demo:
        app = build(database, DemoClock(database, DEMO_START), counted_codes(next_code(database)), "demo-operator", log)
        print(f"Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with {DEMO_PASSWORD}")
    else:
        operator_key = os.environ.get("OPERATOR_KEY")
        if not operator_key:                    # one that you chose is never printed: Docker keeps what we print
            operator_key = secrets.token_urlsafe(16)
            print(f"The operator's key for settle.py is {operator_key}")
        app = build(database, SystemClock(), random_code, operator_key, log)
    start_sweep(app.state.catalog, log=log)
    print(f"ResourceHub is open on http://{given.host}:{given.port} and saves in {file}. Ctrl+C closes it.", flush=True)
    uvicorn.run(app, host=given.host, port=given.port, log_level="warning", proxy_headers=False)   # a visitor cannot say where they come from


if __name__ == "__main__":
    main()
