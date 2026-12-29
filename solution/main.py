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
from database import Database, ReplicaDatabase, ShardDatabase, Unreachable, ViewsDatabase
from gather import AllLists
from limit import Limit
from log import Log
from members import Members
from models import Category, Member
from notifications import Notifications
from notifier import Notifier
from read_views import ReadViews
from sessions import Sessions
from shards import Shards
from shared import Shared
from tracing import Tracing

DETROIT = ZoneInfo("America/Detroit")
DEMO_START = datetime(2027, 1, 8, 10, 0, tzinfo=DETROIT)
DEMO_PASSWORD = "demo-password"
PEOPLE_URL = "postgresql://resourcehub:demo@127.0.0.1:5432/resourcehub"
SHARD_URLS = ("postgresql://resourcehub:demo@127.0.0.1:5433/resourcehub"            # shard 1
              " postgresql://resourcehub:demo@127.0.0.1:5434/resourcehub")           # shard 2. A new one goes to the end
VIEWS_URL = "postgresql://resourcehub:demo@127.0.0.1:5435/resourcehub"             # nobody there? The shards answer
CACHE_URL = "redis://127.0.0.1:6379"                 # nobody there? It works without


def random_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def open_shards(**options) -> Shards:
    """All databases that the environment names."""
    people = Database(os.environ.get("PEOPLE_URL", PEOPLE_URL))
    urls = os.environ.get("SHARD_URLS", SHARD_URLS).split()
    return Shards(people, [ShardDatabase(url, name=f"shard {n}", **options) for n, url in enumerate(urls, start=1)])


def open_views(clock: Clock, **options) -> ReadViews:
    return ReadViews(ViewsDatabase(os.environ.get("VIEWS_URL", VIEWS_URL), name="views", **options), clock)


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


def clock_of(people: Database, demo: bool) -> Clock:
    return DemoClock(people, DEMO_START) if demo else SystemClock()


def make_catalog(shards: Shards, clock: Clock, new_code: Callable[[], str], shared: Shared) -> tuple[Catalog, Members, Recent]:
    """What the copies and the workers have in common."""
    members, recent = Members(shards.people, clock), Recent(shared, clock)
    remind = Notifier(members, shards, clock).reminders
    return Catalog(shards, clock, new_code, remind=remind, changed=recent.item_changed), members, recent


def build(shards: Shards, views: ReadViews, clock: Clock, new_code: Callable[[], str], operator_key: str,
          log: Log | None = None, cache_url: str = CACHE_URL, most_requests: int = 100,
          replica_urls: list[str] = [], may_lag: float = 4) -> Tracing:
    """Wire everything together. Everything worth keeping is in the databases, and the cache may be lost."""
    people = shards.people
    shared = Shared(cache_url)
    catalog, members, recent = make_catalog(shards, clock, new_code, shared)
    accounts = []
    if isinstance(clock, DemoClock):
        with people.alone():                    # three copies start together, and one of them adds the people
            accounts = add_demo(catalog, members)
    lists = AllLists(shards, members, views, recent, clock, [ReplicaDatabase(url, name=f"replica {n}") for n, url in enumerate(replica_urls, start=1)], may_lag)
    app = make_app(catalog, members, Sessions(people, clock), Notifications(shards),
                   lists, recent, Limit(shared, most_requests), operator_key, accounts, log)
    app.state.catalog, app.state.members, app.state.recent, app.state.lists = catalog, members, recent, lists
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
    try:
        shards = open_shards()
    except Unreachable as error:                # people must be there, and at the very first start every shard too
        raise SystemExit(f"The database {error} does not answer.") from None
    people = shards.people
    try:
        check_kind(people, given.demo)
    except SystemExit:
        shards.close()                          # its threads would hold us for a minute
        raise
    limits = {"cache_url": os.environ.get("CACHE_URL", CACHE_URL),
              "most_requests": int(os.environ.get("REQUEST_LIMIT", 100)),      # of one person in 10 seconds
              "replica_urls": os.environ.get("REPLICA_URLS", "").split(),      # one for each shard, or none at all
              "may_lag": float(os.environ.get("REPLICA_MAY_LAG", 4))}          # seconds
    clock = clock_of(people, given.demo)
    if given.demo:
        app = build(shards, open_views(clock), clock, demo_codes(people), "demo-operator", log, **limits)
        print(f"Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with {DEMO_PASSWORD}")
    else:
        operator_key = os.environ.get("OPERATOR_KEY")
        if not operator_key:                    # one that you chose is never printed: Docker keeps what we print
            operator_key = secrets.token_urlsafe(16)
            print(f"The operator's key for settle.py is {operator_key}")
        app = build(shards, open_views(clock), clock, random_code, operator_key, log, **limits)
    print(f"ResourceHub, copy {given.name}, is open on http://{given.host}:{given.port}. Ctrl+C closes it.", flush=True)
    uvicorn.run(app, host=given.host, port=given.port, log_level="warning", proxy_headers=False)   # a visitor cannot say where they come from
    app.state.lists.views.database.pool.close()
    shards.close()


if __name__ == "__main__":
    main()
