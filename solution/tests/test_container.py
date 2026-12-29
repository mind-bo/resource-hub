"""The whole product in twenty containers, from a clean copy of the folder. Needs Docker, Chrome, and ports 8000, 8025 and 5432 to 5434 free."""
import hashlib
import json
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import psycopg
import pytest
from playwright.sync_api import expect

import fresh
import twice
from explain import faster_than
from test_browser import PHONE, chrome, now_form, press, says, show
from twice import Person, not_saved, prepare, promised_twice, race, saved, searching, winners
from helpers import open_database
from shards import BUCKETS
from test_shards import check_places
from web import DEMO_PASSWORD, programs
from workflow import OPEN

HERE = Path(twice.__file__).parent
DOOR = "http://127.0.0.1:8000"
PEOPLE, *SHARDS = DATABASES = [f"postgresql://resourcehub:demo@127.0.0.1:{port}/resourcehub" for port in (5432, 5433, 5434)]
SECRET = "a-key-that-must-not-travel"
KAYAK = twice.DRILL | {"name": "Kayak"}

pytestmark = pytest.mark.skipif(not shutil.which("docker"), reason="needs Docker")


class Machine:
    """A folder with our files and nothing on the PATH but docker: no Python, no packages."""

    def __init__(self, folder: Path):
        self.folder = folder / "resourcehub"
        shutil.copytree(HERE, self.folder, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.log"))
        for name in ("mine.db", "mine.log", "mine.log.1", ".env"):      # what a used folder has in it
            (self.folder / name).write_text(f"OPERATOR_KEY={SECRET}\n")
        with (self.folder / ".env").open("a") as env:
            env.write("REQUEST_LIMIT=1000000\n")                      # the tests ask more than a person
        only = folder / "bin"
        only.mkdir()
        (only / "docker").symlink_to(shutil.which("docker"))
        self.env = {"PATH": str(only), "HOME": str(Path.home())}

    def docker(self, *words: str, ok: bool = True) -> str:
        done = subprocess.run(["docker", *words], cwd=self.folder, env=self.env, capture_output=True, text=True)
        assert done.returncode == 0 or not ok, done.stderr
        return done.stdout + done.stderr

    def compose(self, *words: str, ok: bool = True) -> str:
        return self.docker("compose", "-p", "resourcehub-test", *words, ok=ok)

    def python(self, code: str, ok: bool = True) -> str:
        return self.compose("exec", "-T", "a", "python", "-c", code, ok=ok).strip()

    def up(self) -> None:
        """Docker calls a copy unhealthy after a pause, until it asks again. That takes up to 10 seconds."""
        for _ in range(15):
            if "unhealthy" not in self.compose("ps"):
                break
            time.sleep(1)
        self.compose("up", "-d", "--wait")


@pytest.fixture(scope="module")
def machine(tmp_path_factory):
    machine = Machine(tmp_path_factory.mktemp("new"))
    machine.docker("image", "rm", "-f", "resourcehub")
    machine.compose("down", "-v")
    machine.compose("up", "--build", "-d", "--wait")                # the one command, on a machine that has nothing
    yield machine
    machine.compose("down", "-v")


@pytest.fixture
def product(machine):
    machine.up()                                                    # whatever the last test stopped
    return machine


def test_one_command_starts_everything_on_a_new_machine(product, record_property):
    item = Person("Ana", [DOOR]).ask("GET", "/api/items/EQ-1001")[1]["name"]
    record_property("Ana reads", item)
    assert item == "Cordless power drill"
    assert saved([PEOPLE], "SELECT name FROM members WHERE name IN ('Ana', 'Ben', 'Cal') ORDER BY id") == [("Ana",), ("Ben",), ("Cal",)]
    published = [one for one in product.compose("ps", "--format", "{{.Ports}}").replace(",", " ").split() if ":" in one]
    record_property("open ports", ", ".join(sorted(published)))
    assert sorted(published) == [f"127.0.0.1:{port}->5432/tcp" for port in (5432, 5433, 5434)] + ["127.0.0.1:8000->8000/tcp", "127.0.0.1:8025->8025/tcp"]        # this machine only


INSIDE = """import hashlib, sys, urllib.error, urllib.request
kept = {}
for copy in 'abc':
    for path in sys.argv[1:]:
        def ask(**headers):
            return urllib.request.urlopen(urllib.request.Request(f'http://{copy}:8000/{path}', headers=headers))
        answer = ask()
        print(path, hashlib.sha256(answer.read()).hexdigest(), answer.headers['etag'], answer.headers['cache-control'], end=' ')
        try:
            print(ask(**{'If-None-Match': kept.setdefault(path, answer.headers['etag'])}).status)
        except urllib.error.HTTPError as error:
            print(error.code)"""


def test_every_copy_serves_the_same_page(product, record_property):
    """One page may be put together by three copies. Each file is what lies in our folder, byte for byte."""
    files = {file.relative_to(HERE / "web").as_posix(): file.read_bytes() for file in sorted((HERE / "web").rglob("*")) if file.is_file()}
    said = product.compose("exec", "-T", "a", "python", "-c", INSIDE, *files).splitlines()      # the door is the only way in from outside
    different, tags = set(), {}
    for path, content, tag, cache, again in map(str.split, said):               # again: a page kept from a counts at b and c
        if (content, tag, cache, again) != (hashlib.sha256(files[path]).hexdigest(), tags.setdefault(path, tag), "no-cache", "304"):
            different.add(path)
    with httpx.Client(trust_env=False) as web:
        for path in [*files] * 6:                                               # and whichever copy the door chooses
            answer = web.get(f"{DOOR}/{path}")
            if (answer.content, answer.headers["etag"], answer.headers["cache-control"]) != (files[path], tags[path], "no-cache"):
                different.add(path)
        assert web.get(DOOR).content == files["index.html"]
    record_property("files", len(files))
    record_property("answers of the copies", len(said))
    record_property("different", len(different))
    assert "fonts/OFL.txt" in files and len(said) == 3 * len(files) and not different


def test_the_door_uses_all_three_copies(product, record_property):
    for _ in range(9):
        Person("Ben", [DOOR])
    seen = product.python("import glob; print(*[n for n in glob.glob('*.log') if '/api/session' in open(n).read()])")
    record_property("copies that were asked", ", ".join(sorted(name.removesuffix(".log") for name in seen.split())))
    assert set(seen.split()) == {"a.log", "b.log", "c.log"}


FAULTS = {
    "nothing": [],
    "a copy is stopped": [("stop", "b")],
    "a copy is killed": [("kill", "b")],
    "a copy hangs": [("pause", "b"), 4, ("unpause", "b")],
    "people starts again": [("restart", "people")],
    "a shard starts again": [("restart", "shard2")],
    "the workers are killed": [("kill", "worker1"), ("start", "worker1"), ("kill", "worker2", "worker1")],
    "kafka is stopped": [("stop", "kafka")],
    "the announcers and their readers are killed": [("kill", "announcer-a", "announcer-b", "builder", "notifier", "workflow"), ("start", "announcer-a")],
    "the views are killed": [("kill", "views")],
    "the views hang": [("pause", "views"), 4, ("unpause", "views")],
    "the mail server hangs": [("pause", "mail"), 4, ("unpause", "mail")],
    "a bucket moves": [("exec", "-T", "a", "python", "/app/move_items.py", "{bucket}", "{other}")] * 3,
    "the cache is stopped": [("stop", "cache")],
    "the cache hangs": [("pause", "cache"), 4, ("unpause", "cache")],
    "the cache starts again": [("restart", "cache")],
    "the replica is stopped": [("stop", "replica2")],
    "the replica hangs": [("pause", "replica2"), 4, ("unpause", "replica2")],
}


@pytest.mark.parametrize("fault", FAULTS)
def test_every_round_has_one_winner_whatever_happens(product, fault, record_property):
    drills = prepare([DOOR], 400)
    rounds = again = None

    def run():
        nonlocal rounds, again
        rounds, again = race([DOOR], drills)
    racing = threading.Thread(target=run)
    racing.start()
    while not saved_while_it_starts(drills[5]):                     # until the race is really under way
        time.sleep(0.01)
    for n, step in enumerate(FAULTS[fault]):
        bucket = int(drills[100 + 100 * n][3:]) % BUCKETS
        time.sleep(step) if isinstance(step, int) else product.compose(*(word.format(bucket=bucket, other=1 + bucket % 2) for word in step))
    left = 0 if saved_while_it_starts(drills[-1]) else 1
    racing.join()
    judge(rounds, again, record_property)
    assert winners(rounds) == {1: 400}
    assert left or fault == "nothing" or "hangs" in fault, "the fault came after the race"


def judge(rounds, again, record_property) -> None:
    """What the database says after a race, and not what the people were told."""
    twice_promised, lost = promised_twice(DATABASES), not_saved(DATABASES, rounds)
    record_property("one confirmed", winners(rounds)[1])
    record_property("promised twice", len(twice_promised))
    record_property("told but not saved", len(lost))
    record_property("asked again", again)
    assert twice_promised == set() and lost == []


def saved_while_it_starts(drill) -> bool:
    try:
        return bool(saved(SHARDS, f"SELECT * FROM reservations WHERE item_id = {drill[3:]}"))
    except twice.psycopg.OperationalError:
        return False


def test_without_people_the_product_says_so_and_comes_back(product, record_property):
    ben = Person("Ben", [DOOR])
    product.compose("stop", "people")
    try:
        with pytest.raises(twice.urllib.error.HTTPError) as error:
            twice.urllib.request.build_opener(twice.urllib.request.ProxyHandler({})).open(f"{DOOR}/api/items", timeout=30)
        said = json.load(error.value)["refused"]
        record_property("the answer", f"{error.value.status}: {said}")
        assert error.value.status == 503 and "cannot reach its data" in said
        with httpx.Client(trust_env=False, headers={"Cookie": ben.cookie}, timeout=30) as web:         # the shards could answer these,
            for path in ("/api/items", "/api/activity", "/api/past"):                                   # and do not know who asks
                assert web.get(DOOR + path).status_code == 503
        with httpx.Client(trust_env=False) as web:              # so that somebody who loads the page now can read that too
            page = [web.get(f"{DOOR}/{path}").status_code for path in ("", "app.js", "parts.js") * 5]
        record_property("files of the page that came meanwhile", f"{page.count(200)} of {len(page)}")
        assert page == [200] * 15
    finally:
        product.compose("start", "people")
    began = time.monotonic()
    assert ben.ask("GET", "/api/items")[0] == 200                   # still signed in, and no copy was started again
    record_property("seconds until it was back", f"{time.monotonic() - began:.1f}")


def test_the_data_outlives_every_container_but_not_the_volume(product, record_property):
    code = Person("Ana", [DOOR]).ask("POST", "/api/items", KAYAK)[1]["code"]

    def is_there(when: str) -> bool:
        status = Person("Ana", [DOOR]).ask("GET", f"/api/items/{code}")[0]
        record_property(when, {200: "there", 404: "gone"}.get(status, status))
        return status == 200

    product.compose("kill")                                         # everything, and no goodbye
    product.compose("rm", "-f")
    product.up()
    assert is_there("after a kill")
    product.compose("down")
    product.up()
    assert is_there("after down")
    product.compose("down", "-v")
    product.up()
    assert not is_there("after down -v")


def test_the_copies_can_be_replaced_one_by_one_while_people_race(product, record_property):
    """This is how a new version goes live: at every moment, two copies are there."""
    drills, results, codes = prepare([DOOR], 1000), [], []
    racing = threading.Thread(target=lambda: results.append(race([DOOR], drills)))
    racing.start()
    for copy in "abc":
        product.compose("stop", copy)
        name = product.compose("ps", "-a", "-q", copy).strip()
        codes.append(product.docker("inspect", name, "--format", "{{.State.ExitCode}}").strip())
        assert codes[-1] == "0"                                     # 137 is killed
        product.compose("rm", "-f", copy)
        product.compose("up", "-d", "--no-deps", "--wait", copy)
    assert racing.is_alive(), "the race was over too soon"
    racing.join()
    [(rounds, again)] = results
    judge(rounds, again, record_property)
    record_property("exit codes", ", ".join(codes))
    assert winners(rounds) == {1: 1000}


def views_address() -> str:
    """No port of this machine leads there. But on Linux, this machine reaches its containers."""
    where = subprocess.run(["docker", "inspect", "resourcehub-test-views-1", "--format", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"],
                           capture_output=True, text=True, check=True).stdout.strip()
    return f"postgresql://resourcehub:demo@{where}/resourcehub"


def rename(product) -> str:
    name = f"Kayak {time.monotonic()}"
    assert Person("Ben", [DOOR]).ask("PATCH", "/api/items/EQ-1002", {"name": name})[0] == 200
    return name


def names(person, times=12) -> list[str]:
    """The door goes round, so twelve answers come from all three copies, four times each."""
    return [person.ask("GET", "/api/items/EQ-1002")[1]["name"] for _ in range(times)]


def found(person, times=6) -> list[str]:
    """The same in a search, which comes from the views."""
    pages = [person.ask("GET", "/api/items?name=kayak")[1]["lines"] for _ in range(times)]
    return [page[0]["name"] if page else None for page in pages]


@pytest.mark.parametrize("fault", ["nothing", "stop", "pause"])
def test_all_copies_show_a_change_at_once(product, fault, record_property):
    """With the cache, and without it: then every answer comes from the database. A search of somebody else has it a moment later, his own at once."""
    ben, cal = Person("Ben", [DOOR]), Person("Cal", [DOOR])
    rename(product), names(cal), found(cal)
    if fault != "nothing":
        product.compose(fault, "cache")
    try:
        name, began = rename(product), time.monotonic()
        got, own, took = names(cal), found(ben), time.monotonic() - began
        record_property("new names", f"{(got + own).count(name)} of {len(got + own)}")
        record_property("milliseconds", f"{took * 1000:.0f}")
        assert got == [name] * 12 and own == [name] * 6
        until(lambda: found(cal) == [name] * 6, 5)
    finally:
        if fault == "pause":
            product.compose("unpause", "cache")


def test_a_change_that_the_cache_missed_shows_within_5_seconds(product, record_property):
    """The cache stands still during the commit. The new version waits in its connection, and it may read that first."""
    cal, longest = Person("Cal", [DOOR]), 0
    for _ in range(3):
        rename(product), names(cal), found(cal)
        product.compose("pause", "cache")
        name, began = rename(product), time.monotonic()
        product.compose("unpause", "cache")
        while names(cal, 3) + found(cal, 3) != [name] * 6:
            longest = time.monotonic() - began
            assert longest < 5
    record_property("seconds until it was new", f"{longest:.1f} at most")


def test_the_product_starts_without_the_cache_and_finds_it_later(product, record_property):
    product.compose("stop", "cache")
    product.compose("restart", "a", "b", "c")
    product.compose("up", "-d", "--no-deps", "--wait", "a", "b", "c")
    cal = Person("Cal", [DOOR])
    assert names(cal)
    product.compose("start", "cache")
    time.sleep(1.5)                                                 # a copy asks again after a second
    names(cal)
    kept = product.compose("exec", "-T", "cache", "redis-cli", "KEYS", "page:EQ-1002:*").split()
    record_property("pages kept afterwards", len(kept))
    assert kept


# --- the replica ----------------------------------------------------------------------------------------

def at_replica(product, *questions, shard=2) -> str:
    return product.compose("exec", "-T", f"replica{shard}", "psql", "-U", "resourcehub", "-Atq",
                           *(word for question in questions for word in ("-c", question))).strip()


def behind(product, seconds):
    for shard in (1, 2):
        at_replica(product, f"ALTER SYSTEM SET recovery_min_apply_delay = '{seconds}s'", "SELECT pg_reload_conf()", shard=shard)


def caught_up(product):
    [(place,)] = saved(SHARDS[1:], "SELECT pg_current_wal_flush_lsn()")
    for _ in range(200):
        if at_replica(product, f"SELECT pg_last_wal_replay_lsn() >= '{place}'") == "t":
            return
        time.sleep(0.1)
    raise AssertionError("the replica does not catch up")


def give_back(person, drill) -> None:
    """A member can have only three, and these tests need more. So whoever borrowed one cancels it when it has served."""
    [mine] = [r for r in person.ask("GET", f"/api/items/{drill}")[1]["reservations"] if r["mine"] and r["state"] == "Confirmed"]
    assert person.ask("POST", f"/api/items/{drill}/reservations/{mine['id']}/cancel")[0] == 200


def where_is(code) -> int:
    return next(n for n, url in enumerate(SHARDS, start=1) if saved([url], f"SELECT * FROM items WHERE display_code = '{code}'"))


def book(ben, record_property=None) -> str:
    """Ben borrows a new drill of shard 2, and at once looks into his activity, six times, so at all copies."""
    drill = next(drill for drill in prepare([DOOR], 2) if where_is(drill) == 2)
    assert ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[0] == 200
    seen = [ben.ask("GET", "/api/activity")[1]["lines"][0] for _ in range(6)]
    has_it = [(newest["item"], newest["what"]) == (drill, "borrowed now") for newest in seen]
    if record_property:
        record_property("answers with the booking", f"{sum(has_it)} of {len(has_it)}")
    assert all(has_it)
    give_back(ben, drill)
    return drill


@pytest.fixture
def any_age(product):
    """The replica may be as old as it likes, so that only the member's own number can help."""
    settings = product.folder / ".env"
    usual = settings.read_text()
    settings.write_text(usual + "REPLICA_MAY_LAG=1000000\n")
    product.up()
    yield product
    settings.write_text(usual)
    behind(product, 0), [at_replica(product, "SELECT pg_wal_replay_resume()", shard=n) for n in (1, 2)]
    product.up()


def test_with_the_replica_5_seconds_behind_a_new_booking_shows_at_once(any_age, record_property):
    ben = Person("Ben", [DOOR])
    caught_up(any_age)
    behind(any_age, 5)
    drill = book(ben, record_property)
    there = f"SELECT count(*) FROM reservations WHERE item_id = {drill[3:]}"
    began = time.monotonic()
    assert at_replica(any_age, there) == "0"
    while at_replica(any_age, there) == "0":
        time.sleep(0.05)
    waited = time.monotonic() - began
    record_property("seconds until the replica had it", f"{waited:.1f}")
    assert 3 < waited < 6


def test_with_the_replay_paused_too(any_age, record_property):
    ben = Person("Ben", [DOOR])
    at_replica(any_age, "SELECT pg_wal_replay_pause()")
    for _ in range(3):
        book(ben, record_property)


@pytest.mark.parametrize("fault, back", [("stop", "start"), ("pause", "unpause")])
def test_without_the_replica_everything_goes_on_and_it_catches_up(product, fault, back, record_property):
    cal, times, failed = Person("Cal", [DOOR]), [], 0
    cal.ask("GET", "/api/past")
    product.compose(fault, "replica1", "replica2")
    try:
        over = time.monotonic() + 12
        while time.monotonic() < over:
            began = time.monotonic()
            failed += cal.ask("GET", "/api/past")[0] != 200
            times.append(time.monotonic() - began)
        book(Person("Ben", [DOOR]))
    finally:
        product.compose(back, "replica1", "replica2")
    began = time.monotonic()
    caught_up(product)
    slow = [t for t in times if t > 0.4]
    record_property("answers", len(times))
    record_property("answers that failed", failed)
    record_property("answers that took over 0.4 seconds", len(slow))
    record_property("longest in seconds", f"{max(times):.2f}")
    record_property("seconds until it had caught up", f"{time.monotonic() - began:.1f}")
    assert failed == 0 and max(times) < 3 and len(slow) <= 12 and cal.again == 0


def test_a_shard_starts_again_and_its_replica_follows(product):
    product.compose("restart", "shard2")
    book(Person("Ben", [DOOR]))
    caught_up(product)


def test_a_replica_that_lost_its_volume_copies_everything_again(product):
    product.compose("rm", "-s", "-f", "replica2")
    product.docker("volume", "rm", "resourcehub-test_replica2-data")
    product.up()
    book(Person("Ben", [DOOR]))
    caught_up(product)


def test_the_main_one_stops_and_nobody_takes_over(product, record_property):
    """What a shard had confirmed is at its replica too. But the replica takes no booking, so the items of that shard wait."""
    [drill] = [drill for drill in prepare([DOOR], 2) if where_is(drill) == 2]
    book(Person("Ben", [DOOR]))
    caught_up(product)
    count = "SELECT count(*) FROM reservations"
    [(there,)] = saved(SHARDS[1:], count)
    ben = Person("Ben", [DOOR])
    product.compose("stop", "shard2")
    try:
        kept = at_replica(product, count)
        record_property("bookings in the shard", there)
        record_property("bookings at its replica", kept)
        assert kept == str(there)
        assert "read-only" in product.compose("exec", "-T", "replica2", "psql", "-U", "resourcehub", "-c", "DELETE FROM reservations", ok=False)
        with httpx.Client(trust_env=False, base_url=DOOR, headers={"Cookie": ben.cookie, "Idempotency-Key": "k"}, timeout=30) as web:
            assert web.get("/").status_code == 200
            answer = web.post(f"/api/items/{drill}/reservations", json=twice.BORROW_NOW)
            assert answer.status_code == 503 and "cannot reach its data" in answer.json()["refused"]
            record_property("the product says", f"{answer.status_code}: {answer.json()['refused']}")
    finally:
        product.up()
    assert ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[0] == 200


# --- the shards -------------------------------------------------------------------------------------------

def transactions() -> list[int]:
    """How many writing transactions each server has begun since it was made: people, shard 1, shard 2."""
    return [int(n) for n, in saved(DATABASES, "SELECT pg_snapshot_xmax(pg_current_snapshot())::text")]


def test_a_booking_is_one_transaction_in_people_and_one_in_one_shard(product, record_property):
    """The first claims a place, the second books, and none spans two servers. To give it back takes one of each again. The servers count for themselves. The workers, the announcer and its readers have transactions of their own, so they are not there."""
    drills, ben = prepare([DOOR], 10), Person("Ben", [DOOR])
    product.compose("stop", *WORKERS, *PROGRAMS)
    Person("Ana", [DOOR]).ask("GET", "/api/activity"), time.sleep(1)
    # The demo's pickup codes 4821, 4822... are a sequence in people, and one in 33 of them is a transaction. Have that one now.
    with psycopg.connect(PEOPLE) as db:
        db.execute("SELECT setval('demo_codes', nextval('demo_codes'))"), db.execute("SELECT nextval('demo_codes')")
    ours, others = 0, 0
    for drill in drills:
        before, shard = transactions(), where_is(drill)
        assert ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[0] == 200
        now = [after - then for after, then in zip(transactions(), before)]
        ours, others = ours + now[shard], others + sum(now[1:]) - now[shard]
        assert now == [1, int(shard == 1), int(shard == 2)], now
        give_back(ben, drill)
        now = [after - then for after, then in zip(transactions(), before)]
        assert now == [2, 2 * (shard == 1), 2 * (shard == 2)], now
    record_property("bookings", len(drills))
    record_property("transactions in the item's server", ours)
    record_property("in the other two", others)


@pytest.mark.parametrize("fault, back", [("stop", "start"), ("pause", "unpause")])
def test_one_shard_is_away_and_the_other_goes_on(product, fault, back, record_property):
    drills, ben, cal = prepare([DOOR], 40), Person("Ben", [DOOR]), Person("Cal", [DOOR])
    here, there = ([drill for drill in drills if where_is(drill) == n] for n in (1, 2))
    product.compose(fault, "shard2")
    times, took, booked, noted = [], [], 0, 0
    opener = twice.urllib.request.build_opener(twice.urllib.request.ProxyHandler({}))

    def status(path, person) -> tuple[int, str | None]:
        began = time.monotonic()
        try:
            answer = opener.open(twice.urllib.request.Request(DOOR + path, headers={"Cookie": person.cookie}), timeout=30)
        except twice.urllib.error.HTTPError as error:
            answer = error
        times.append(time.monotonic() - began)
        return answer.status, answer.headers["X-Partial"]
    try:
        eve = Person("Eve", [DOOR])                 # her three places may be taken, and nobody can say so before the shard is back
        lost = [threading.Thread(target=eve.ask, args=("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)) for drill in there[1:]]
        [thread.start() for thread in lost]         # many want what is away, and that must not hurt the others
        for drill in here:
            began = time.monotonic()
            booked += ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[0] == 200
            took.append((time.monotonic() - began) * 1000)
            give_back(ben, drill)
            lists = [status("/api/items", cal), status("/api/activity", ben)]
            noted += lists.count((200, "yes"))
            assert lists == [(200, "yes")] * 2
            assert status(f"/api/items/{there[0]}", cal)[0] in (503, 504)
    finally:
        product.compose(back, "shard2")
    [thread.join() for thread in lost]
    product.up()
    time.sleep(6)
    assert ben.ask("POST", f"/api/items/{there[0]}/reservations", twice.BORROW_NOW)[0] == 200
    give_back(ben, there[0])
    assert [status("/api/items", cal) for _ in range(6)] == [(200, None)] * 6
    record_property("booked", f"{booked} of {len(here)}")
    record_property("95% in ms", f"{faster_than(took, 0.95):.0f}")
    record_property("lists with the note", f"{noted} of {2 * len(here)}")
    record_property("answers that took over a second", sum(t > 1 for t in times))
    record_property("longest in seconds", f"{max(times):.1f}")
    assert booked == len(here)
    assert faster_than(took, 0.95) < 500                            # QR-04, for the items of the shard that is there


def test_a_copy_can_start_while_a_shard_is_away(product):
    drills = prepare([DOOR], 2)
    product.compose("stop", "shard1")
    product.compose("restart", "a", "b", "c")
    product.compose("up", "-d", "--no-deps", "--wait", "a", "b", "c")
    drill = next(drill for drill in drills if int(drill[3:]) % BUCKETS not in buckets_of_shard_1())
    ben = Person("Ben", [DOOR])
    assert ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[0] == 200
    give_back(ben, drill)


# --- the "done when" of Challenge 16 ------------------------------------------------------------------------

EVERY_HELPER = "mail", "cache", "replica1", "replica2", "views", "workflow"


@pytest.fixture
def slow_searches(product):
    """From now on each search by words takes 3 seconds for every item it looks at. No booking uses that function."""
    def tell(*commands):
        for shard in [*SHARDS, views_address()]:
            with psycopg.connect(shard, autocommit=True) as db:
                [db.execute(command) for command in commands]
        product.compose("restart", *"abc")                          # new connections, which know of the change
        product.up()

    yield lambda: tell("CREATE SCHEMA slow",
                       "CREATE FUNCTION slow.strpos(text, text) RETURNS integer VOLATILE LANGUAGE sql AS 'SELECT pg_catalog.strpos($1, $2) FROM pg_sleep(3)'",
                       "ALTER ROLE resourcehub SET search_path = slow, public, pg_catalog")
    tell("ALTER ROLE resourcehub RESET search_path", "DROP SCHEMA IF EXISTS slow CASCADE")


@pytest.mark.parametrize("silent, slow", [(["mail"], False), (["cache"], False), (["replica1", "replica2"], False), (["views"], False), (EVERY_HELPER, False),
                                          ([], True), (EVERY_HELPER, True)],
                         ids=["mail frozen", "cache frozen", "both replicas frozen", "views frozen", "all five frozen", "searches slow", "all five frozen and searches slow"])
def test_confirming_meets_qr_04_whatever_hangs(product, slow_searches, silent, slow, record_property):
    """Three people race for 60 drills, while 60 others search and the parts say nothing."""
    drills, took = prepare([DOOR], 60), []
    if slow:
        slow_searches()
    if silent:
        product.compose("pause", *silent)
    try:
        with searching([DOOR], 60) as told:
            rounds, again = race([DOOR], drills, took)
    finally:
        if silent:
            product.compose("unpause", *silent)
    for name, share in (("median in ms", 0.5), ("95% in ms", 0.95)):
        record_property(name, f"{faster_than(took, share):.0f}")
    record_property("longest in ms", f"{max(took):.0f}")
    record_property("won", f"{winners(rounds)[1]} of {len(rounds)} rounds have one winner")
    record_property("what the searches were told", ", ".join(f"{count:,} {what}" for what, count in told.items()))
    assert winners(rounds) == {1: 60} and again == 0
    assert faster_than(took, 0.95) < 500
    assert not slow or "answered" not in told
    assert promised_twice(DATABASES) == set() and not_saved(DATABASES, rounds) == []


def buckets_of_shard_1() -> set[int]:
    return set(range(BUCKETS)) - {bucket for bucket, in saved(SHARDS[1:], "SELECT bucket FROM buckets")}


def test_buckets_move_while_people_race_and_the_mover_is_killed(product, record_property):
    """Every bucket goes to the other shard. The mover is killed again and again, at a random moment, and run once more."""
    drills, dice, killed, unfinished = prepare([DOOR], 600), random.Random(13), 0, 0
    results = []
    racing = threading.Thread(target=lambda: results.append(race([DOOR], drills)))
    racing.start()
    move = ("python", "/app/move_items.py")
    n = 0
    while racing.is_alive():
        n += 1
        bucket = int(dice.choice(drills)[3:]) % BUCKETS
        to = 1 if bucket not in buckets_of_shard_1() else 2
        if n % 3:
            product.compose("exec", "-T", "a", "timeout", "-s", "KILL", f"{dice.uniform(0.3, 0.8):.2f}", *move, str(bucket), str(to), ok=False)
            killed += 1
            unfinished += len(saved(SHARDS, "SELECT * FROM buckets WHERE moving_to IS NOT NULL"))
        product.compose("exec", "-T", "a", *move, "--finish")
        for _ in range(3):
            if f"Bucket {bucket} is in shard {to}" in product.compose("exec", "-T", "a", *move, str(bucket), str(to), ok=False):
                break
    racing.join()
    [(rounds, again)] = results
    judge(rounds, again, record_property)
    record_property("moves", n)
    record_property("killed", killed)
    record_property("of these between giving and taking", unfinished)
    assert winners(rounds) == {1: 600}
    shards = open_database(PEOPLE, shard_urls=SHARDS)
    check_places(shards)
    shards.close()
    assert killed > 5


# --- the workers ------------------------------------------------------------------------------------------

WORKERS = "worker1", "worker2"
PROGRAMS = "announcer-a", "announcer-b", "builder", "notifier", "workflow"


@pytest.fixture
def friday(product):
    """A new product, where it is Friday, 10 AM, and Ben has booked the drill for Saturday, 2 to 5 PM. The next test gets a new one too."""
    product.compose("down", "-v")
    product.up()
    ana, ben = Person("Ana", [DOOR]), Person("Ben", [DOOR])
    ana.ask("POST", "/api/items/EQ-1001/windows", {"start": "2027-01-09T09:00", "end": "2027-01-09T18:00"})
    ben.ask("POST", "/api/items/EQ-1001/reservations", {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"})
    assert ana.ask("POST", "/api/items/EQ-1001/reservations/R-1/approve")[1]["state"] == "Confirmed"
    yield product, ana, ben
    product.compose("down", "-v")


def letters() -> list[tuple]:
    """Who got what, as the mail server has it, with the number that a letter keeps at every try."""
    with twice.urllib.request.build_opener(twice.urllib.request.ProxyHandler({})).open("http://127.0.0.1:8025/api/v1/messages?limit=5000", timeout=10) as answer:
        return sorted((one["To"][0]["Address"], one["Subject"], one["MessageID"]) for one in json.load(answer)["messages"])


def wait(person, hours):
    assert person.ask("POST", "/api/demo/wait", {"minutes": int(hours * 60)})[0] == 200


def due_now() -> int:
    [(now,)] = saved([PEOPLE], "SELECT now FROM demo_clock")
    return sum(n for n, in saved(SHARDS, f"SELECT count(*) FROM jobs WHERE due <= '{now}'"))


def until(what, seconds=60):
    over = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < over, "it did not happen"
        time.sleep(0.2)


def settled(product, seconds=60) -> None:
    """Until every event is announced and read by all three, and no job is due. Only then has everything come that follows from what people did."""
    def nothing_left() -> bool:
        if due_now() or any(n for n, in saved(SHARDS, "SELECT count(*) FROM activity WHERE event IS NOT NULL")):
            return False
        return re.findall(r"([\d,]+) events to do", product.compose("exec", "-T", "builder", "python", "/app/topic.py", ok=False)) == ["0"] * 3 and due_now() == 0
    until(nothing_left, seconds)


def told(person) -> list[str]:
    return [line["type"] for line in person.ask("GET", "/api/notifications")[1]["lines"]][::-1]


def test_a_reminder_comes_to_the_app_and_by_email_and_nobody_had_to_look(friday, record_property):
    product, ana, ben = friday
    settled(product)            # the notice of today first, or the reminder of tomorrow could be written before it
    wait(ana, 27)
    settled(product)
    record_property("letters", "; ".join(f"{to}: {subject}" for to, subject, _ in letters()))
    record_property("Ben's notices", ", ".join(told(ben)))
    assert [(to.split("@")[0], subject) for to, subject, _ in letters()] == [
        ("ana", "Reminder: pickup is near (EQ-1001)"), ("ana", "Reservation requested (EQ-1001)"),
        ("ben", "Reminder: pickup is near (EQ-1001)"), ("ben", "Reservation confirmed (EQ-1001)")]
    assert told(ben) == ["Reservation confirmed", "Reminder: pickup is near"]


def test_both_workers_stand_still_for_a_while_and_a_bucket_moves(friday):
    """The pickup deadline counts at once. The notice and the letters come later, each once, though the jobs are in the other shard now."""
    product, ana, ben = friday
    settled(product)
    before = letters()
    product.compose("stop", *WORKERS, *PROGRAMS)
    for worker in (*WORKERS, *PROGRAMS):                            # they finished what they had in hand, and went by themselves
        assert product.docker("inspect", product.compose("ps", "-a", "-q", worker).strip(), "--format", "{{.State.ExitCode}}").strip() == "0"
    wait(ana, 28.5)                                                 # Saturday, 2:30 PM
    assert ben.ask("GET", "/api/items/EQ-1001")[1]["reservations"] == []        # it has expired, though nobody has written that down
    assert due_now() == 1 and "Reservation expired" not in told(ben) and letters() == before
    product.compose("exec", "-T", "a", "python", "/app/move_items.py", "1", "1")
    product.up()
    settled(product)
    new = [letter for letter in letters() if letter not in before]
    assert [(to.split("@")[0], subject) for to, subject, _ in new] == [("ana", "Reservation expired (EQ-1001)"), ("ben", "Reservation expired (EQ-1001)")]
    assert told(ben).count("Reservation expired") == 1
    print("\n" + product.compose("exec", "-T", "a", "python", "/app/jobs.py"))


@pytest.mark.parametrize("fault, back", [("stop", "start"), ("pause", "unpause")])
def test_an_email_outage_does_not_stop_borrowing(friday, fault, back, record_property):
    """The mail server is away or hangs for 20 seconds. Confirming is as quick as before, reminders come to the app, and the letters later."""
    product, ana, ben = friday
    drills, took, states = prepare([DOOR], 60), [], []
    settled(product)
    before = {id for *_, id in letters()}                           # Mailpit forgets them when it is stopped
    product.compose(fault, "mail")
    began = time.monotonic()
    for drill in drills[:50]:
        start = time.monotonic()
        states.append(ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[1].get("state"))
        took.append(time.monotonic() - start)
        if drill != drills[0]:
            give_back(ben, drill)
    record_property("confirmed", states.count("Confirmed"))
    record_property("95% in ms", f"{sorted(took)[47] * 1000:.0f}")
    assert states == ["Confirmed"] * 50
    wait(ana, 0.5)                                                  # Ben did not collect the first drill
    until(lambda: "Reservation expired" in told(ben))
    time.sleep(max(0, 20 - (time.monotonic() - began)))
    assert "tries, again in" in (said := product.compose("exec", "-T", "a", "python", "/app/jobs.py"))
    product.compose(back, "mail")
    product.compose("exec", "-T", "a", "python", "/app/jobs.py", "--again")
    settled(product, 120)
    subjects = [subject.split(" (")[0] for _, subject, _ in letters()]
    missing = {f"{item}.N-{n}@resourcehub.example" for item, n in saved(SHARDS, "SELECT item, id FROM notifications")} - before - {id for *_, id in letters()}
    record_property("the tool said meanwhile", next(line.strip() for line in said.splitlines() if "tries, again in" in line))
    record_property("letters missing at the end", len(missing))
    assert missing == set()
    assert sorted(took)[47] < 0.5                                   # QR-04
    assert subjects.count("Reservation confirmed") >= 100 and subjects.count("Reservation expired") >= 2


def test_workers_are_killed_again_and_again_and_no_job_is_lost(friday, record_property):
    product, ana, ben = friday
    drills, dice, kills = prepare([DOOR], 60), random.Random(14), 0
    people = [Person(f"Member{n}", [DOOR]) for n in range(20)]      # three each, the most they can have
    booking = threading.Thread(target=lambda: [people[n // 3].ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW) for n, drill in enumerate(drills)])
    booking.start()
    while kills < 12:
        for worker in WORKERS:
            product.compose("kill", worker)
            product.compose("start", worker)
            kills += 1
            time.sleep(dice.random())
    booking.join()
    wait(ana, 0.5)                                                  # nobody collects anything
    product.compose("kill", *WORKERS)
    product.compose("start", *WORKERS)
    settled(product, 150)                                          # a job in hand waits for the end of its lease, one minute
    items = {n for n, in saved(SHARDS, "SELECT item_id FROM reservations WHERE state = 'Expired'")}
    assert {f"EQ-{n}" for n in items} >= set(drills)
    entries = saved(SHARDS, "SELECT item_id, record, what FROM activity WHERE who = 'product'")
    notices = saved(SHARDS, "SELECT item, record, type, member_id FROM notifications")
    assert len(set(entries)) == len(entries) and len(set(notices)) == len(notices)
    must = {f"{item}.N-{n}@resourcehub.example" for item, n in saved(SHARDS, "SELECT item, id FROM notifications")}
    got = [id for *_, id in letters()]
    record_property("kills", kills + 2)
    record_property("jobs left", due_now())
    record_property("letters", len(must))
    record_property("lost", len(must - set(got)))
    record_property("twice", len(got) - len(set(got)))
    assert set(got) == must


# --- the events --------------------------------------------------------------------------------------------

def rebuilt(product) -> str:
    """The views made again from the topic, and compared with the shards, item by item."""
    return product.compose("exec", "-T", "builder", "python", "/app/rebuild_views.py")


def each_once() -> None:
    entries, lines = (sorted(saved(where, f"SELECT item_id, {number}, at, who, what, record FROM {table}"))
                      for where, number, table in ((SHARDS, "id", "activity"), ([views_address()], "number", "history")))
    assert entries == lines and len(entries) > 0
    notices = saved(SHARDS, "SELECT item, record, type, member_id FROM notifications")
    assert len(set(notices)) == len(notices)


@pytest.mark.parametrize("fault, back", [("stop", "start"), ("pause", "unpause")])
def test_without_kafka_everything_can_be_booked_and_the_news_come_later(friday, fault, back, record_property):
    product, ana, ben = friday
    drills, took = prepare([DOOR], 50), []                          # and now it is Saturday, 2 PM
    confirmed = lambda: saved(SHARDS, "SELECT item FROM notifications WHERE type = 'Reservation confirmed' AND member_id = 'M-102'")
    settled(product)
    product.compose(fault, "kafka")
    try:
        began = time.monotonic()
        for drill in drills:
            start = time.monotonic()
            assert ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[1]["state"] == "Confirmed"
            took.append(time.monotonic() - start)
            if drill != drills[-1]:
                give_back(ben, drill)
        for _ in range(6):                                          # his own changes at once, at every copy
            newest = ben.ask("GET", "/api/activity")[1]["lines"][0]
            assert (newest["item"], newest["what"]) == (drills[-1], "borrowed now")
        assert ben.ask("GET", f"/api/items/{drills[-1]}")[1]["reservations"][0]["pickup_code"]
        assert confirmed() == [("EQ-1001",)]                        # what he booked before
        code = ben.ask("GET", "/api/items/EQ-1001")[1]["reservations"][0]["pickup_code"]
        assert ana.ask("POST", "/api/items/EQ-1001/reservations/R-1/handover", {"code": code, "condition": "Good"})[0] == 200
        cal, evening = Person("Cal", [DOOR]), {"kind": "Book for later", "start": "2027-01-09T17:00", "end": "2027-01-09T18:00"}
        asked = cal.ask("POST", f"/api/items/{drills[0]}/reservations", evening)[1]["id"]          # so no event of his gets through
        assert ana.ask("POST", f"/api/items/{drills[0]}/reservations/{asked}/approve")[1]["state"] == "Confirmed"
        wait(ana, 2.5)
        until(lambda: "Reminder: return is due soon" in told(ben))  # reminders are no events
        until(lambda: "Reminder: pickup is near" in told(cal))
        time.sleep(max(0, 20 - (time.monotonic() - began)))
        waits = sum(n for n, in saved(SHARDS, "SELECT count(*) FROM activity WHERE event IS NOT NULL"))
        assert waits >= 50
    finally:
        product.compose(back, "kafka")
    began = time.monotonic()
    until(lambda: len(confirmed()) == 51, 120)
    record_property("booked", len(took))
    record_property("95% of confirmations, milliseconds", f"{sorted(took)[47] * 1000:.0f}")
    record_property("events that waited", waits)
    record_property("seconds until the notice", f"{time.monotonic() - began:.1f}")
    settled(product, 120)
    print(f"\n{fault}: 95% of confirmations took under {sorted(took)[47] * 1000:.0f} ms. {waits} events waited, and had all come after {time.monotonic() - began:.1f} s")
    assert sorted(took)[47] < 0.5 and sorted(confirmed()) == sorted([("EQ-1001",)] + [(drill,) for drill in drills])
    each_once()
    print(rebuilt(product))
    each_once()


def test_the_announcer_its_readers_and_kafka_are_killed_again_and_again(friday, record_property):
    """While people race and buckets move. In the end each event has one line and each person one notice of it, and the topic can make the views again."""
    product, ana, ben = friday
    drills, dice, kills, results = prepare([DOOR], 300), random.Random(15), 0, []
    racing = threading.Thread(target=lambda: results.append(race([DOOR], drills)))
    racing.start()
    while racing.is_alive() or kills < 18:
        victim = (*PROGRAMS, "kafka")[kills % 6]
        product.compose("kill", victim)
        product.compose("start", victim)
        product.compose("exec", "-T", "a", "python", "/app/move_items.py", str(int(dice.choice(drills)[3:]) % BUCKETS), str(dice.choice([1, 2])))
        kills += 1
        time.sleep(dice.random())
    racing.join()
    [(rounds, _)] = results
    assert winners(rounds) == {1: 300} and promised_twice(DATABASES) == set() and not_saved(DATABASES, rounds) == []
    settled(product, 180)
    each_once()
    confirmed = saved(SHARDS, "SELECT item, member_id FROM notifications WHERE type = 'Reservation confirmed'")
    assert len(confirmed) >= 2 * 300                                # the owner and the winner of every round
    lines, original = ({tuple(row) for row in saved(where, f"SELECT item_id, {number}, at, who, what, record FROM {table}")}
                       for where, number, table in (([views_address()], "number", "history"), (SHARDS, "id", "activity")))
    record_property("kills", kills)
    record_property("lines", len(lines))
    record_property("different", len(lines ^ original))
    said = rebuilt(product)
    record_property("the tool says", said.strip().splitlines()[-1])
    assert "all the same. 0 events are not announced yet" in said
    each_once()
    print(f"\n{kills} kills\n{said}{product.compose('exec', '-T', 'builder', 'python', '/app/topic.py')}")


# --- the leader ("done when" of Challenge 19) -----------------------------------------------------------------------

def who_leads(product) -> tuple[str, int]:
    """Its name and its term, once there is one."""
    found = []
    until(lambda: found.extend(re.findall(r"(announcer-[ab]) leads in term (\d+)", product.compose("exec", "-T", "a", "python", "/app/leader.py", ok=False))) or found, 20)
    return found[0][0], int(found[0][1])


TERMS = """import sys; sys.path.insert(0, '/app'); from topic import open_topic
for m in [m for some in open_topic().from_the_start() for m in some]: print(m.partition(), dict(m.headers())['term'].decode())"""


@pytest.mark.parametrize("fault, back, most", [("pause", "unpause", 5), ("kill", "start", 5), ("stop", "start", 3)])
def test_a_leader_that_stops_is_replaced_and_can_undo_nothing_when_it_returns(friday, fault, back, most, record_property):
    """While Ben books and gives back without a pause. Three times, so that each of the two leads again. A polite one is replaced at once."""
    product, ana, ben = friday
    [drill], took, over = prepare([DOOR], 1), [], threading.Event()
    settled(product)

    def lives() -> None:
        while not over.is_set():
            assert (answer := ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW))[0] == 200
            give_back(ben, drill)
    living = threading.Thread(target=lives)
    living.start()
    try:
        for _ in range(3):
            old, term = who_leads(product)
            time.sleep(1.5)
            product.compose(fault, old)
            began, seen = time.monotonic(), last_sent(drill)
            until(lambda: last_sent(drill) > seen + 1, 30)                   # the first one could have been on its way
            took.append(time.monotonic() - began)
            new, later = who_leads(product)
            assert new != old and later == term + 1
            time.sleep(1)
            product.compose(back, old)                                  # it wakes up in the middle of whatever it did
            time.sleep(2)
            assert who_leads(product) == (new, later)                   # and does not get the lead back
    finally:                                                                # or he would go on after a failure
        over.set()
        living.join()
    settled(product)
    sent = [tuple(map(int, line.split())) for line in product.compose("exec", "-T", "builder", "python", "-c", TERMS).strip().splitlines()]
    for partition in range(4):
        terms = [term for where, term in sent if where == partition]
        assert terms == sorted(terms)                               # no leader after a later one
    assert len({term for _, term in sent}) >= 4
    each_once()
    assert "all the same" in rebuilt(product)
    record_property("seconds until the next event", ", ".join(f"{one:.1f}" for one in took))
    record_property("events", len(sent))
    record_property("leaders", len({term for _, term in sent}))
    assert max(took) < most


def last_sent(code) -> int:
    """The number of the last event of this item that is noted as sent."""
    return max(number for number, in saved(SHARDS, f"SELECT coalesce(max(id), 0) FROM activity WHERE item_id = {code[3:]} AND event IS NULL"))


# --- the places and the processes ("done when" of Challenge 18) -------------------------------------------------

def test_nobody_gets_a_fourth_and_no_place_is_lost_whatever_is_killed(friday, record_property):
    """Ten people grab five drills at once, again and again, lend one of them to the end and give the others back. Every part dies meanwhile, also the databases."""
    product, ana, ben = friday
    drills, dice, kills, got = prepare([DOOR], 50), random.Random(18), 0, []
    people = [Person(f"Member{n}", [DOOR]) for n in range(10)]

    def mine_now(who: str) -> int:
        while True:
            try:
                return sum(borrower == who for *_, borrower in saved(SHARDS, OPEN))
            except psycopg.OperationalError:                        # it is just starting again
                time.sleep(0.2)

    def lives(n: int) -> None:
        me, mine = people[n], drills[5 * n:5 * n + 5]
        who = me.ask("GET", "/api/me")[1]["id"]
        with ThreadPoolExecutor(5) as hands:
            for _ in range(8):
                answers = list(hands.map(lambda drill: me.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW), mine))
                here = [(f"/api/items/{drill}", answer) for drill, (status, answer, _) in zip(mine, answers) if status == 200]
                got.append(len(here))
                assert len(here) == mine_now(who) <= 3
                for m, (item, r) in enumerate(here):
                    if m:
                        assert me.ask("POST", f"{item}/reservations/{r['id']}/cancel")[0] == 200
                        continue
                    assert ana.ask("POST", f"{item}/reservations/{r['id']}/handover", {"code": r["pickup_code"], "condition": "Good"})[0] == 200
                    assert me.ask("POST", f"{item}/steps/claim")[0] == 200 and ana.ask("POST", f"{item}/steps/acknowledge")[0] == 200
                    assert ana.ask("POST", f"{item}/inspection", {"passed": True, "condition": "Good"})[0] == 200

    victims = [*"abc", *WORKERS, *PROGRAMS, "kafka", "people", "shard1", "shard2", "cache", "views"]
    with ThreadPoolExecutor(10) as threads:
        living = [threads.submit(lives, n) for n in range(10)]
        while not all(one.done() for one in living) or kills < len(victims):
            victim = victims[kills] if kills < len(victims) else dice.choice(victims)
            product.compose("kill", victim)
            product.compose("start", victim)
            kills += 1
            time.sleep(dice.random())
    [one.result() for one in living]
    product.up()
    try:
        settled(product, 90)
    except AssertionError:          # who starts just while people is dead ends, sometimes 40 s later. Then somebody has to start it, as here
        ended = product.compose("ps", "-a", "--status", "exited", "--services").split()
        assert ended and all("The database people does not answer" in product.compose("logs", one) for one in ended)
        record_property("ended, for people was away when they started", ", ".join(ended))
        product.up()
        settled(product, 180)
    tool = lambda *words: product.compose("exec", "-T", "workflow", "python", "/app/workflow.py", *words, ok=False)
    until(lambda: "no place is left over" in tool(), 90)                # whoever died with a place in hand: a worker asks for it within a minute
    said = tool()
    record_property("kills", kills)
    record_property("most for one person", max(got))
    record_property("places left over", int(re.search("places in use +([0-9]+)", said)[1]) - 1)
    record_property("processes finished", int(re.search("finished +([0-9,]+)", said)[1].replace(",", "")))
    record_property("got at once", ", ".join(f"{n} of five: {times} times" for n, times in sorted(Counter(got).items())))
    assert re.findall(r"(\S.*?) {2,}(\d+)", said)[0] == ("waits for the pickup", "1") and re.search("places in use +1 ", said)        # Ben's, from Friday
    assert re.findall("waits for|gives", said) == ["waits for"] and max(got) == 3


# --- the views ("done when" of Challenge 17) ------------------------------------------------------------------

@pytest.mark.parametrize("load", ["quiet", "people race and search"])
def test_every_view_shows_a_change_within_5_seconds(friday, load, record_property):
    """From the change that one person sends to the answer that another one gets: shard, announcer, Kafka, builder, views, cache, copy, door."""
    product, ana, ben = friday
    drills, others = prepare([DOOR], 10), prepare([DOOR], 2000 if load != "quiet" else 0)
    settled(product)
    over = threading.Event()

    def race_until_over() -> None:
        while others and not over.is_set():
            race([DOOR], [others.pop() for _ in range(20)])
    racing = threading.Thread(target=race_until_over)
    racing.start()
    with twice.searching([DOOR], 30 if others else 0):
        took = fresh.look(DOOR, drills)
    over.set()
    racing.join()
    left = len(others)                              # some are left, so people raced to the end
    print(f"\n{load}")
    for view, times in took.items():
        record_property(f"{view}, {load}", f"longest {max(times):.0f} ms, 95% {faster_than(times, 0.95):.0f} ms")
        print(f"  {view:<20} median {faster_than(times, 0.5):.0f} ms, 95% {faster_than(times, 0.95):.0f} ms, longest {max(times):.0f} ms")
    assert len(took) == 5 and max(max(times) for times in took.values()) < 5000 and (left > 0) == (load != "quiet")


def five_lists(drill) -> list[tuple]:
    """What each view must say about this drill, whoever answers."""
    ana, ben, cal = (Person(name, [DOOR]) for name in ("Ana", "Ben", "Cal"))
    ask = lambda who, path: who.ask("GET", path)[1]
    return [([line["code"] for line in ask(cal, f"/api/items?name={drill.lower()}")["lines"]],
             ask(cal, f"/api/items/{drill}/free?start=2027-01-09T15:00&end=2027-01-09T16:00")["free"],
             [row["what"] for row in ask(ana, f"/api/equipment?after={int(drill[3:]) + 1}")["lines"][0]["calendar"]],
             [(r["id"], r["state"], len(r["pickup_code"])) for one in ask(ben, "/api/borrowing") if one["code"] == drill for r in one["reservations"]],
             [one["id"] for one in ask(ana, "/api/requests") if one["item"] == drill]) for _ in range(6)]


@pytest.mark.parametrize("fault, back", [(["stop", "views"], ["start", "views"]), (["pause", "views"], ["unpause", "views"]),
                                         (["rm", "-s", "-f", "-v", "views"], ["up", "-d", "--wait", "views"])])
def test_without_the_views_every_list_is_right_and_afterwards_they_catch_up(friday, fault, back, record_property):
    """Stopped, silent, or thrown away with its volume. Then a new one is empty, and nobody reads it before it is made."""
    product, ana, ben = friday
    drills = prepare([DOOR], 2)
    right = []
    for drill in drills:
        ana.ask("PATCH", f"/api/items/{drill}", {"name": drill})
        ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)
        ana.ask("POST", f"/api/items/{drill}/windows", {"start": "2027-01-10T09:00", "end": "2027-01-10T18:00"})
        cal = Person("Cal", [DOOR])
        cal.ask("POST", f"/api/items/{drill}/reservations", {"kind": "Book for later", "start": "2027-01-10T10:00", "end": "2027-01-10T11:00"})
        right.append([([drill], False, ["open", "taken", "open"], [("R-1", "Confirmed", 4)], ["R-2"])] * 6)
        if drill == drills[0]:
            settled(product)
            assert five_lists(drill) == right[0]
            product.compose(*fault)
            if fault[0] == "rm":
                product.docker("volume", "rm", "resourcehub-test_views-data")
    compared, answers = 0, []

    def same() -> bool:
        nonlocal compared
        said = [five_lists(drill) for drill in drills]
        compared += sum(len(one) for some in said for one in some)
        answers.extend(one != wanted for some, right_ones in zip(said, right) for one, wanted in zip(some, right_ones))
        return said == right
    assert same()                                                       # one from before, and one that the views never heard of
    product.compose(*back)
    began = time.monotonic()
    for _ in range(8):
        assert same()                                                   # and at every moment while they come back
    if fault[0] == "rm":
        assert "all the same" in rebuilt(product)
    settled(product)
    views = views_address()
    assert saved([views], "SELECT * FROM counters") == [] and len(saved([views], "SELECT * FROM items")) >= 4
    record_property("seconds until they caught up", f"{time.monotonic() - began:.0f}")
    assert same()
    record_property("lists compared", compared)
    record_property("wrong", sum(answers))
    assert "all the same" in product.compose("exec", "-T", "builder", "python", "/app/rebuild_views.py", "--compare")
    each_once()


def test_the_events_outlive_their_containers(friday):
    product, ana, ben = friday
    settled(product)
    product.compose("down")
    product.up()
    assert "all the same" in rebuilt(product)
    assert '"what": "approved"' in product.compose("exec", "-T", "notifier", "python", "/app/topic.py", "EQ-1001")
    assert told(ben) == ["Reservation confirmed"]


def test_the_cache_is_only_for_the_copies_and_keeps_nothing(product, record_property):
    rename(product), names(Person("Cal", [DOOR]))
    product.compose("restart", "cache")
    entries = product.compose("exec", "-T", "cache", "redis-cli", "DBSIZE").strip().removeprefix("(integer) ")
    record_property("entries after a restart", entries)
    assert entries == "0"
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", 6379)) != 0


def test_too_many_requests_and_a_made_up_address_does_not_help(product, record_property):
    settings = product.folder / ".env"
    usual = settings.read_text()
    settings.write_text(usual.replace("REQUEST_LIMIT=1000000", ""))          # so the limit is 100
    try:
        product.up()
        ask = f"""import collections, urllib.request, urllib.error
answers = collections.Counter()
for n in range(130):
    try: urllib.request.urlopen(urllib.request.Request('http://door:8000/api/items', headers={{'X-Real-IP': f'10.0.0.{{n}}'}}))
    except urllib.error.HTTPError as no: answers[no.status] += 1
print(dict(answers))"""
        told = product.python(ask)
        record_property("answers without an account", told)
        assert told == "{401: 100, 429: 30}"
        with httpx.Client(trust_env=False) as web:                              # the files of the page do not count
            files = [web.get(f"{DOOR}/app.js").status_code for _ in range(130)]
        record_property("files that came", f"{files.count(200)} of {len(files)}")
        assert files == [200] * 130
        assert Person("Ben", [DOOR]).ask("GET", "/api/items")[0] == 200         # another address
    finally:
        settings.write_text(usual)
        product.up()


def test_a_person_does_not_notice_that_a_copy_is_gone(product, chrome, record_property):
    """Ben at the door, in Chrome. One copy is killed, and later all three are replaced. Nothing on his screens says so."""
    [drill] = prepare([DOOR], 1)
    context = chrome.new_context(base_url=DOOR, viewport=PHONE)
    try:
        page, problems, screens, failed = context.new_page(), [], 0, 0
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.goto("/")
        page.get_by_label("Email").first.fill("ben@example.com")
        page.get_by_label("Password").first.fill(DEMO_PASSWORD)
        press(page, "Sign in")
        expect(page.get_by_role("heading", name="Explore")).to_be_visible()

        def walk():
            nonlocal screens, failed
            for screen in ("explore", f"item/{drill}", f"reserve/{drill}", "borrowing", "equipment", "manage/EQ-1002", "new", "edit/EQ-1002",
                           "requests", f"pickup/{drill}", "notifications", "activity", f"activity/{drill}", "profile"):
                show(page, screen)
                screens += 1
                failed += page.get_by_role("heading", name="This page did not load.").count() + page.get_by_text("No answer").count()

        product.compose("kill", "b")
        walk()
        now_form(page, drill, "17:00")
        press(page, "Borrow now")
        says(page, "R-1 is Confirmed|No answer")
        record_property("Ben reads, with b killed", page.locator("#message").inner_text().replace("\n", " "))
        for copy in "abc":
            product.compose("restart", copy)
            product.up()
        page.reload()
        expect(page.get_by_role("heading", name="My borrowing")).to_be_visible()                # and not the sign-in form
        walk()
        count = sum(n for n, in saved(SHARDS, f"SELECT count(*) FROM reservations WHERE item_id = {drill[3:]}"))
        record_property("screens opened", screens)
        record_property("failed screens", failed)
        record_property("reservations", count)
        assert (failed, count, problems) == (0, 1, [])
    finally:
        context.close()


def test_the_door_answers_a_question_right_after_a_kill(product, record_property):
    """Nobody asked for a while, so the first question may go to the dead copy. While it waits there, the list of names changes, and
    nginx gives it up although two copies are alive. The door has to begin once more. Without that, about one kill in ten shows."""
    ben, dice, answers = Person("Ben", [DOOR]), random.Random(1), []
    with httpx.Client(trust_env=False, headers={"Cookie": ben.cookie}, timeout=30) as web:
        for copy in "abc" * 5:
            product.compose("kill", copy)
            time.sleep(1.5 * dice.random())
            answers += [web.get(DOOR + path).status_code for path in ("/", "/api/demo", "/api/me", "/api/items", "/api/items/EQ-1001", "/api/activity")]
            product.compose("up", "-d", "--no-deps", "--wait", copy)
            time.sleep(3.2)                                         # so long the door leaves out one that failed
    record_property("copies killed", 15)
    record_property("answers", len(answers))
    record_property("of these failed", len(answers) - answers.count(200))
    assert answers == [200] * 90


HALF_A_REQUEST = """import json, socket, sys, time, urllib.request
login = urllib.request.Request('http://a:8000/api/session', json.dumps({'email': 'ana@example.com', 'password': 'demo-password'}).encode(),
                               {'Content-Type': 'application/json'})
cookie = urllib.request.urlopen(login).headers['Set-Cookie'].split(';')[0]
body = sys.argv[1].encode()
with socket.create_connection(('a', 8000)) as wire:
    wire.sendall((f'POST /api/items HTTP/1.1\\r\\nHost: a:8000\\r\\nCookie: {cookie}\\r\\nIdempotency-Key: k\\r\\n'
                  f'Content-Type: application/json\\r\\nContent-Length: {len(body)}\\r\\n\\r\\n').encode() + body[:20])
    print('half', flush=True)
    sys.stdin.readline()
    wire.sendall(body[20:])
    wire.settimeout(5)
    print(wire.recv(10_000).split(b'\\r\\n')[0].decode())"""


def test_a_polite_stop_finishes_the_request_under_way(product, record_property):
    """The door would keep half a request to itself, so somebody inside the network sends it: container b, to a."""
    compose = ["docker", "compose", "-p", "resourcehub-test"]
    with subprocess.Popen([*compose, "exec", "-T", "b", "python", "-c", HALF_A_REQUEST, json.dumps(KAYAK | {"name": "Half a kayak"})],
                          cwd=product.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as sender:
        assert sender.stdout.readline() == "half\n"
        stop = subprocess.Popen([*compose, "stop", "a"], cwd=product.folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with pytest.raises(subprocess.TimeoutExpired):
            stop.wait(2)                                            # it waits for the other half
        answer = sender.communicate("go on\n")[0].strip()
    record_property("the answer", answer)
    assert answer.startswith("HTTP/1.1 200")
    stop.wait(5)
    name = product.compose("ps", "-a", "-q", "a").strip()
    code = product.docker("inspect", name, "--format", "{{.State.ExitCode}}").strip()
    record_property("exit code", code)
    assert code == "0"                                              # 137 is killed
    kayaks = saved(SHARDS, "SELECT display_code FROM items WHERE name = 'Half a kayak'")
    record_property("items saved", len(kayaks))
    assert len(kayaks) == 1


def test_a_stranger_at_the_door_cannot_lock_a_member_out(product, record_property):
    """Five wrong passwords, each with another made-up address: the door replaces it. Dee signs in from another place."""
    with httpx.Client(base_url=DOOR, trust_env=False) as stranger:
        dee = {"email": "dee@example.com", "password": "a long password"}
        assert stranger.post("/api/members", json=dee | {"name": "Dee", "general_area": "Ann Arbor, MI"}).status_code == 200
        got = [stranger.post("/api/session", json=dee | {"password": "wrong"}, headers={"X-Real-IP": f"10.0.0.{n}"}).status_code
               for n in range(6)]
    record_property("answers to the stranger", got)
    assert got == [401] * 5 + [429]
    told = product.python("""import json, urllib.request
ask = urllib.request.Request('http://door:8000/api/session', json.dumps({'email': 'dee@example.com', 'password': 'a long password'}).encode(), {'Content-Type': 'application/json'})
print(urllib.request.urlopen(ask).status)""")
    record_property("answer to Dee elsewhere", told)
    assert told == "200"


def test_the_operators_key_works_and_is_never_printed(product, record_property):
    """Not a demo, so it needs databases of its own beside ours."""
    for server in ("people", "shard1", "shard2"):
        product.compose("exec", "-T", server, "createdb", "-U", "resourcehub", "with_a_key")
    product.docker("rm", "-f", "-v", "resourcehub-test-key")
    people, *shards = [f"postgresql://resourcehub:demo@{server}/with_a_key" for server in ("people", "shard1", "shard2")]
    product.docker("run", "-d", "--name", "resourcehub-test-key", "--network", "resourcehub-test_default", "-e", f"OPERATOR_KEY={SECRET}",
                   "-e", f"PEOPLE_URL={people}", "-e", f"SHARD_URLS={' '.join(shards)}", "resourcehub")
    try:
        settle = "import time; time.sleep(3); import runpy; runpy.run_path('/app/settle.py', run_name='__main__')"
        assert "Refused" not in product.docker("exec", "resourcehub-test-key", "python", "-c", settle)
        printed = product.docker("logs", "resourcehub-test-key")
        record_property("the key is in the output", "yes" if SECRET in printed else "no")
        assert "is open on" in printed and SECRET not in printed
    finally:
        product.docker("rm", "-f", "-v", "resourcehub-test-key")
        for server in ("people", "shard1", "shard2"):
            product.compose("exec", "-T", server, "dropdb", "-U", "resourcehub", "--force", "with_a_key")


def test_the_program_is_not_root_and_cannot_change_itself(product, record_property):
    other = product.python("import os; print(os.getuid() != 0)")
    record_property("is root", {"True": "no", "False": "yes"}.get(other, other))
    assert other == "True"
    told = product.python("open('/app/main.py', 'a')", ok=False)
    record_property("the refusal", next((line for line in told.splitlines() if "Permission" in line), "none"))
    assert "Permission denied" in told


def test_nothing_of_this_machine_is_in_the_image(product, record_property):
    inside = product.python("import os; print(*[os.path.join(d, f) for d, _, fs in os.walk('/app') for f in fs])")
    for name in ("main.py", "people.sql", "shard.sql", "web/app.js", "web/parts.js", "web/calendar.js", "web/fonts/OFL.txt"):
        assert f"/app/{name}" in inside.split()
    foreign = [name for name in inside.split() if any(part in name for part in ("mine", ".env", "/tests/"))]
    record_property("files in the image", len(inside.split()))
    record_property("of these not ours", len(foreign))
    assert not foreign
    assert SECRET not in product.docker("image", "inspect", "resourcehub")
    assert SECRET not in product.docker("history", "--no-trunc", "resourcehub")
    assert SECRET in product.python("import os; print(os.environ['OPERATOR_KEY'])")     # from .env, when it starts
    assert SECRET not in product.compose("logs")


@pytest.mark.parametrize("zone", ["America/Detroit", "Asia/Calcutta", "US/Eastern"])
def test_the_time_zone_names_that_browsers_send_are_known(product, zone, record_property):
    status = Person("Ana", [DOOR]).ask("POST", "/api/items", KAYAK | {"time_zone": zone})[0]
    record_property("answer", status)
    assert status == 200


def test_a_request_can_be_explained_whichever_copy_did_it(product):
    _, _, id = Person("Ana", [DOOR]).ask("POST", "/api/items", KAYAK)
    told = product.compose("exec", "-T", "a", "sh", "-c", f"python /app/explain.py *.log {id}")
    assert "POST /api/items" in told and "It got what it asked for." in told


def test_without_docker_the_program_listens_on_this_machine_only(new_url, tmp_path):
    with programs(new_url(), 1, tmp_path) as [(address, _)]:
        port = int(address.rsplit(":")[-1])
        with socket.socket() as probe:                              # another address of this machine
            probe.settimeout(2)
            assert probe.connect_ex(("127.0.0.2", port)) != 0
    help = subprocess.run([sys.executable, HERE / "main.py", "--help"], capture_output=True, text=True).stdout
    assert "--host" in help
