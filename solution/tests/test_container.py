"""The whole product in seven containers, from a clean copy of the folder. Needs Docker, Chrome, and ports 8000 and 5432 free."""
import hashlib
import json
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect

import twice
from test_browser import PHONE, chrome, now_form, press, says, show
from twice import Person, not_saved, prepare, promised_twice, race, saved, winners
from web import DEMO_PASSWORD, programs

HERE = Path(twice.__file__).parent
DOOR = "http://127.0.0.1:8000"
DATABASE = "postgresql://resourcehub:demo@127.0.0.1:5432/resourcehub"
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
    assert saved(DATABASE, "SELECT name FROM members WHERE name IN ('Ana', 'Ben', 'Cal') ORDER BY id") == [("Ana",), ("Ben",), ("Cal",)]
    published = [one for one in product.compose("ps", "--format", "{{.Ports}}").replace(",", " ").split() if ":" in one]
    record_property("open ports", ", ".join(sorted(published)))
    assert sorted(published) == ["127.0.0.1:5432->5432/tcp", "127.0.0.1:8000->8000/tcp"]        # this machine only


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
    "the database starts again": [("restart", "db")],
    "the cache is stopped": [("stop", "cache")],
    "the cache hangs": [("pause", "cache"), 4, ("unpause", "cache")],
    "the cache starts again": [("restart", "cache")],
    "the replica is stopped": [("stop", "replica")],
    "the replica hangs": [("pause", "replica"), 4, ("unpause", "replica")],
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
    for step in FAULTS[fault]:
        time.sleep(step) if isinstance(step, int) else product.compose(*step)
    left = 0 if saved_while_it_starts(drills[-1]) else 1
    racing.join()
    judge(rounds, again, record_property)
    assert winners(rounds) == {1: 400}
    assert left or fault == "nothing" or "hangs" in fault, "the fault came after the race"


def judge(rounds, again, record_property) -> None:
    """What the database says after a race, and not what the people were told."""
    twice_promised, lost = promised_twice(DATABASE), not_saved(DATABASE, rounds)
    record_property("one confirmed", winners(rounds)[1])
    record_property("promised twice", len(twice_promised))
    record_property("told but not saved", len(lost))
    record_property("asked again", again)
    assert twice_promised == set() and lost == []


def saved_while_it_starts(drill) -> bool:
    try:
        return bool(saved(DATABASE, f"SELECT * FROM reservations WHERE item_id = {drill[3:]}"))
    except twice.psycopg.OperationalError:
        return False


def test_without_a_database_the_product_says_so_and_comes_back(product, record_property):
    ben = Person("Ben", [DOOR])
    product.compose("stop", "db")
    try:
        with pytest.raises(twice.urllib.error.HTTPError) as error:
            twice.urllib.request.build_opener(twice.urllib.request.ProxyHandler({})).open(f"{DOOR}/api/items", timeout=30)
        said = json.load(error.value)["refused"]
        record_property("the answer", f"{error.value.status}: {said}")
        assert error.value.status == 503 and "cannot reach its data" in said
        with httpx.Client(trust_env=False) as web:              # so that somebody who loads the page now can read that too
            page = [web.get(f"{DOOR}/{path}").status_code for path in ("", "app.js", "parts.js") * 5]
        record_property("files of the page that came meanwhile", f"{page.count(200)} of {len(page)}")
        assert page == [200] * 15
    finally:
        product.compose("start", "db")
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


def rename(product) -> str:
    name = f"Kayak {time.monotonic()}"
    assert Person("Ben", [DOOR]).ask("PATCH", "/api/items/EQ-1002", {"name": name})[0] == 200
    return name


def names(person, times=6) -> list[str]:
    """The door goes round, so six answers come from all three copies, twice each."""
    return [person.ask("GET", path)[1]["name"] if path[-1] == "2" else person.ask("GET", path)[1]["lines"][0]["name"]
            for path in ["/api/items/EQ-1002"] * times + ["/api/items?name=kayak"] * times]


@pytest.mark.parametrize("fault", ["nothing", "stop", "pause"])
def test_all_copies_show_a_change_at_once(product, fault, record_property):
    """With the cache, and without it: then every answer comes from the database."""
    cal = Person("Cal", [DOOR])
    rename(product), names(cal)
    if fault != "nothing":
        product.compose(fault, "cache")
    try:
        name, began = rename(product), time.monotonic()
        got, took = names(cal), time.monotonic() - began
        record_property("new names", f"{got.count(name)} of {len(got)}")
        record_property("milliseconds", f"{took * 1000:.0f}")
        assert got == [name] * 12
    finally:
        if fault == "pause":
            product.compose("unpause", "cache")


def test_a_change_that_the_cache_missed_shows_within_5_seconds(product, record_property):
    """The cache stands still during the commit. The new version waits in its connection, and it may read that first."""
    cal, longest = Person("Cal", [DOOR]), 0
    for _ in range(3):
        rename(product), names(cal)
        product.compose("pause", "cache")
        name, began = rename(product), time.monotonic()
        product.compose("unpause", "cache")
        while names(cal, 3) != [name] * 6:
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

def at_replica(product, *questions) -> str:
    return product.compose("exec", "-T", "replica", "psql", "-U", "resourcehub", "-Atq",
                           *(word for question in questions for word in ("-c", question))).strip()


def behind(product, seconds):
    at_replica(product, f"ALTER SYSTEM SET recovery_min_apply_delay = '{seconds}s'", "SELECT pg_reload_conf()")


def caught_up(product):
    [(place,)] = saved(DATABASE, "SELECT pg_current_wal_flush_lsn()")
    for _ in range(200):
        if at_replica(product, f"SELECT pg_last_wal_replay_lsn() >= '{place}'") == "t":
            return
        time.sleep(0.1)
    raise AssertionError("the replica does not catch up")


def book(ben, record_property=None) -> str:
    """Ben borrows a new drill, and at once looks into his activity, six times, so at all copies."""
    [drill] = prepare([DOOR], 1)
    assert ben.ask("POST", f"/api/items/{drill}/reservations", twice.BORROW_NOW)[0] == 200
    seen = [ben.ask("GET", "/api/activity")[1]["lines"][0] for _ in range(6)]
    has_it = [(newest["item"], newest["what"]) == (drill, "borrowed now") for newest in seen]
    if record_property:
        record_property("answers with the booking", f"{sum(has_it)} of {len(has_it)}")
    assert all(has_it)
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
    behind(product, 0), at_replica(product, "SELECT pg_wal_replay_resume()")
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
    product.compose(fault, "replica")
    try:
        over = time.monotonic() + 12
        while time.monotonic() < over:
            began = time.monotonic()
            failed += cal.ask("GET", "/api/past")[0] != 200
            times.append(time.monotonic() - began)
        book(Person("Ben", [DOOR]))
    finally:
        product.compose(back, "replica")
    began = time.monotonic()
    caught_up(product)
    slow = [t for t in times if t > 0.4]
    record_property("answers", len(times))
    record_property("answers that failed", failed)
    record_property("answers that took over 0.4 seconds", len(slow))
    record_property("longest in seconds", f"{max(times):.2f}")
    record_property("seconds until it had caught up", f"{time.monotonic() - began:.1f}")
    assert failed == 0 and max(times) < 2.6 and len(slow) <= 12 and cal.again == 0


def test_the_main_one_starts_again_and_the_replica_follows(product):
    product.compose("restart", "db")
    book(Person("Ben", [DOOR]))
    caught_up(product)


def test_the_main_one_stops_and_nobody_takes_over(product, record_property):
    """What it had confirmed is at the replica too. But the replica takes no booking, and without sessions nobody is let in."""
    book(Person("Ben", [DOOR]))
    caught_up(product)
    count = "SELECT count(*) FROM reservations"
    [(there,)] = saved(DATABASE, count)
    ben = Person("Ben", [DOOR])
    product.compose("stop", "db")
    try:
        kept = at_replica(product, count)
        record_property("bookings in the main one", there)
        record_property("bookings at the replica", kept)
        assert kept == str(there)
        assert "read-only" in product.compose("exec", "-T", "replica", "psql", "-U", "resourcehub", "-c", "DELETE FROM sessions", ok=False)
        opener = twice.urllib.request.build_opener(twice.urllib.request.ProxyHandler({}))
        assert opener.open(DOOR, timeout=30).status == 200
        for path in ("/api/items", "/api/activity", "/api/past"):       # the replica could answer these, and does not know who asks
            with pytest.raises(twice.urllib.error.HTTPError) as error:
                opener.open(twice.urllib.request.Request(DOOR + path, headers={"Cookie": ben.cookie}), timeout=30)
            said = json.load(error.value)["refused"]
            assert error.value.status == 503 and "cannot reach its data" in said
        record_property("the product says", f"{error.value.status}: {said}")
    finally:
        product.up()
    caught_up(product)


def test_a_replica_that_lost_its_volume_copies_everything_again(product):
    product.compose("rm", "-s", "-f", "replica")
    product.docker("volume", "rm", "resourcehub-test_replica-data")
    product.up()
    book(Person("Ben", [DOOR]))
    caught_up(product)


def test_the_cache_is_only_for_the_copies_and_keeps_nothing(product, record_property):
    names(Person("Cal", [DOOR]))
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
        [(count,)] = saved(DATABASE, f"SELECT count(*) FROM reservations WHERE item_id = {drill[3:]}")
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
    kayaks = saved(DATABASE, "SELECT count(*) FROM items WHERE name = 'Half a kayak'")
    record_property("items saved", kayaks[0][0])
    assert kayaks == [(1,)]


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
    """Not a demo, so it needs a database of its own beside ours."""
    product.compose("exec", "-T", "db", "createdb", "-U", "resourcehub", "with_a_key")
    product.docker("rm", "-f", "-v", "resourcehub-test-key")
    product.docker("run", "-d", "--name", "resourcehub-test-key", "--network", "resourcehub-test_default", "-e", f"OPERATOR_KEY={SECRET}",
                   "-e", "DATABASE_URL=postgresql://resourcehub:demo@db/with_a_key", "resourcehub")
    try:
        settle = "import time; time.sleep(3); import runpy; runpy.run_path('/app/settle.py', run_name='__main__')"
        assert "Refused" not in product.docker("exec", "resourcehub-test-key", "python", "-c", settle)
        printed = product.docker("logs", "resourcehub-test-key")
        record_property("the key is in the output", "yes" if SECRET in printed else "no")
        assert "is open on" in printed and SECRET not in printed
    finally:
        product.docker("rm", "-f", "-v", "resourcehub-test-key")
        product.compose("exec", "-T", "db", "dropdb", "-U", "resourcehub", "--force", "with_a_key")


def test_the_program_is_not_root_and_cannot_change_itself(product, record_property):
    other = product.python("import os; print(os.getuid() != 0)")
    record_property("is root", {"True": "no", "False": "yes"}.get(other, other))
    assert other == "True"
    told = product.python("open('/app/main.py', 'a')", ok=False)
    record_property("the refusal", next((line for line in told.splitlines() if "Permission" in line), "none"))
    assert "Permission denied" in told


def test_nothing_of_this_machine_is_in_the_image(product, record_property):
    inside = product.python("import os; print(*[os.path.join(d, f) for d, _, fs in os.walk('/app') for f in fs])")
    for name in ("main.py", "schema.sql", "web/app.js", "web/parts.js", "web/calendar.js", "web/fonts/OFL.txt"):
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
