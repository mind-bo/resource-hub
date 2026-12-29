import argparse
import os
import secrets
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

import uvicorn

from api import make_app
from cache import Recent
from catalog import Catalog
from clock import Clock, DemoClock, SystemClock
from database import Database, ReplicaDatabase
from limit import Limit
from lists import Lists
from log import Log
from members import Members
from models import Category, Member
from notifications import Notifications
from notifier import Notifier
from replica import Replica
from sessions import Sessions
from shared import Shared
from sweep import start_sweep
from tracing import Tracing

DETROIT = ZoneInfo("America/Detroit")
DEMO_START = datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT)
DEMO_PASSWORD = "demo-password"
DATABASE_URL = "postgresql://resourcehub:demo@127.0.0.1:5432/resourcehub"        # docker compose up db
CACHE_URL = "redis://127.0.0.1:6379"                 # nobody there? It works without


def random_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def demo_codes(database: Database) -> Callable[[], str]:
    """4821, 4822, ... so a demo repeats exactly. All copies draw from one sequence."""
    return lambda: str(database.ask("SELECT nextval('demo_codes') AS code")[0]["code"])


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
    """Three people and two items, unless the database already has them. Returns the accounts."""
    emails = [f"{name.lower()}@example.com" for name in ("Ana", "Ben", "Cal")]
    if not catalog.codes():
        people = [members.sign_up(email.split("@")[0].title(), email, DEMO_PASSWORD, "Ann Arbor, MI")
                  for email in emails]
        list_first_items(catalog, *people[:2])
    return emails


def build(database: Database, clock: Clock, new_code: Callable[[], str], operator_key: str,
          log: Log | None = None, cache_url: str = CACHE_URL, most_requests: int = 100,
          replica_url: str | None = None, may_lag: float = 4) -> Tracing:
    """Wire everything together. Everything worth keeping is in the database, and the cache may be lost."""
    members = Members(database, clock)
    shared = Shared(cache_url)
    recent = Recent(shared, clock)
    catalog = Catalog(database, clock, new_code, tell=Notifier(members).tell, changed=recent.item_changed)
    accounts = []
    if isinstance(clock, DemoClock):
        with database.alone():                  # three copies start together, and one of them adds the people
            accounts = add_demo(catalog, members)
    lists = Lists(database, clock)
    replica = Replica(lists, ReplicaDatabase(replica_url) if replica_url else None, may_lag)
    app = make_app(catalog, members, Sessions(database, clock), Notifications(database),
                   lists, replica, recent, Limit(shared, most_requests), operator_key, accounts, log)
    app.state.catalog, app.state.members, app.state.recent, app.state.replica = catalog, members, recent, replica
    return app


def check_kind(database: Database, demo: bool) -> None:
    """The people of a demo all have a known password, so a demo never becomes the real product by accident."""
    was_demo, used = database.ask("SELECT EXISTS (SELECT * FROM demo_clock) AS demo, EXISTS (SELECT * FROM members) AS used")[0].values()
    if used and was_demo != demo:
        raise SystemExit("This database holds a demo. Give the product one of its own." if was_demo else
                         "This database holds real data. Give the demo one of its own.")


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--demo", action="store_true", help="invented people, and a clock you can move")
    options.add_argument("--name", default="resourcehub", help="the name of this copy, and of its log")
    options.add_argument("--host", default="127.0.0.1", help="who can reach it: 127.0.0.1 is this machine only")
    options.add_argument("--port", type=int, default=8000)
    options.add_argument("--no-log", action="store_true", help="only to measure what the log costs")
    given = options.parse_args()
    log = None if given.no_log else Log(f"{given.name}.log")
    database = Database(os.environ.get("DATABASE_URL", DATABASE_URL))
    try:
        check_kind(database, given.demo)
    except SystemExit:
        database.pool.close()                   # its threads would hold us for a while
        raise
    limits = {"cache_url": os.environ.get("CACHE_URL", CACHE_URL),
              "most_requests": int(os.environ.get("REQUEST_LIMIT", 100)),      # of one person in 10 seconds
              "replica_url": os.environ.get("REPLICA_URL"),                    # none? Then the main one reads everything
              "may_lag": float(os.environ.get("REPLICA_MAY_LAG", 4))}          # seconds
    if given.demo:
        app = build(database, DemoClock(database, DEMO_START), demo_codes(database), "demo-operator", log, **limits)
        print(f"Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with {DEMO_PASSWORD}")
    else:
        operator_key = os.environ.get("OPERATOR_KEY")
        if not operator_key:                    # one that you chose is never printed: Docker keeps what we print
            operator_key = secrets.token_urlsafe(16)
            print(f"The operator's key for settle.py is {operator_key}")
        app = build(database, SystemClock(), random_code, operator_key, log, **limits)
    start_sweep(app.state.catalog, log=log)
    print(f"ResourceHub, copy {given.name}, is open on http://{given.host}:{given.port}. Ctrl+C closes it.", flush=True)
    uvicorn.run(app, host=given.host, port=given.port, log_level="warning", proxy_headers=False)   # a visitor cannot say where they come from
    database.pool.close()


if __name__ == "__main__":
    main()
