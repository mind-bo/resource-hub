"""Done when: any failed request can be explained from its ID alone."""
import json
import random
import subprocess
import sys
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path

import httpx
import psycopg
import pytest

import explain
from helpers import change_all, in_shards, open_database, shard_url
from test_races import at_once
from web import SLOT, WINDOW, Person, demo_app, programs, running

HERE = Path(__file__).parent.parent
RESERVE = "/api/items/EQ-1001/reservations"
NOW = {"kind": "Borrow now", "end": "2027-01-09T17:00"}


def why(app, answer) -> str:
    """Only the ID and the log: exactly what the tool gets."""
    id = answer if isinstance(answer, str) else answer.headers["x-request-id"]
    time.sleep(0.02)                    # the last line is written just after the answer
    return explain.explain(list(explain.read(app.log.path)), id).replace("\n", " ")


def in_short(said: str) -> str:
    """Only the last part of an explanation, the answer to "why?"."""
    return said.rsplit("  ", 1)[-1]


# --- the product says no -------------------------------------------------------------------------

def test_a_refusal_of_each_kind(app_people, record_property):
    app, (ana, ben, cal) = app_people
    nobody = Person(str(ben.web.base_url))
    ben.post(RESERVE, SLOT)
    ana.post(f"{RESERVE}/R-1/approve")
    explained = []
    wrong = [nobody.web.post("/api/session", json={"email": "cal@example.com", "password": "not it"}) for _ in range(6)]
    for answer, status, kind, sentence in [
        (nobody.get("/api/items"), 401, "NotSignedIn", "Sign in first."),
        (wrong[0], 401, "NotSignedIn", "The email or the password is not right. The password was wrong."),
        (nobody.web.post("/api/session", json={"email": "x@y", "password": "z"}), 401, "NotSignedIn", "No account has that email."),
        (nobody.web.get("/api/disputes", headers={"Authorization": "Bearer guess"}), 401, "NotSignedIn", "not the operator's key"),
        (ben.post("/api/items/EQ-1001/steps/pause"), 403, "NotAllowed", "Only the owner of EQ-1001 can"),
        (ben.web.post(RESERVE, json=SLOT, headers={"Origin": "http://elsewhere"}), 403, "NotAllowed", "another site"),
        (ben.post("/api/items/EQ-9999/reservations", SLOT), 404, "NotFound", "There is no item EQ-9999."),
        (ben.post("/api/items/EQ-1001/steps/dance"), 404, "NotFound", "There is no step (what was typed)."),
        (cal.post(RESERVE, SLOT), 409, "NotFree", "The slot is taken for part of that time."),
        (ana.post(f"{RESERVE}/R-1/approve"), 409, "Refused", "R-1 is Confirmed, so it cannot be approved."),
        (ana.post(f"{RESERVE}/R-1/handover", {"code": "0000", "condition": "Good"}), 409, "Refused", "R-1 has not started"),
        (ben.web.get("/api/items?start=2027-01-09T14:00"), 422, "NotUnderstood", "Give a pickup time and a return time"),
        (wrong[5], 429, "TooManyTries", "Too many wrong sign-ins."),
    ]:
        said = why(app, answer)
        assert answer.status_code == status and f"refused ({kind})" in said and sentence in said, said
        explained.append(f"{status}: {in_short(said)}")
    ana.wait(28 * 60)
    tried = ana.post(f"{RESERVE}/R-1/handover", {"code": "0000", "condition": "Good"})
    assert "refused (WrongCode): That is not the pickup code." in why(app, tried) and "0000" not in why(app, tried)
    explained.append(f"{tried.status_code}: {in_short(why(app, tried))}")
    record_property("refusals", len(explained))
    record_property("explained", " / ".join(explained))


def test_a_bad_request_of_each_kind(app_people, record_property):
    app, (ana, ben, cal) = app_people
    key, explained = {"Idempotency-Key": "k"}, []
    for answer, status, sentence in [
        (ben.web.post(RESERVE, json=SLOT), 422, "Idempotency-Key: Field required."),
        (ben.web.post(RESERVE, content=b"{", headers=key | {"Content-Type": "application/json"}), 422, "JSON decode error"),
        (ben.post(RESERVE, SLOT | {"end": "tomorrow"}), 422, "end: Input should be a valid datetime"),
        (ben.post(RESERVE, {"kind": "Book for later"}), 422, "end: Field required."),
        (ben.post(RESERVE, SLOT | {"ben@example.com": 1}), 422, "(what was typed): Extra inputs are not permitted."),
        (ben.post(RESERVE, {"kind": "x" * 70_000}), 413, "larger than 64 KB"),
        (ben.web.get("/api/items?after=near,x"), 422, "That is not a place in this list."),
        (ben.get("/api/rooms"), 404, "There is no page at this address."),
        (ben.web.put("/api/items"), 405, "does not know that method"),
    ]:
        said = why(app, answer)
        assert answer.status_code == status and sentence in said, said
        explained.append(f"{status}: {in_short(said)}")
    record_property("requests", len(explained))
    record_property("explained", " / ".join(explained))


def test_every_no_that_random_requests_get_is_explained(app_people, record_property):
    """2,000 requests of every kind by everyone. Each one that fails says in the log what it said on the screen."""
    app, people = app_people
    operator = Person(str(people[0].web.base_url))
    operator.web.headers["Authorization"] = "Bearer op"
    dice, failed = random.Random(8), []
    paths = [path for path in {route.path for route in app.app.routes if route.path.startswith("/api")} if "wait" not in path]
    bodies = [None, SLOT, WINDOW, NOW, NOW | {"end": "2027-01-08T12:00"}, {"account": "It fell"}, {"came_back": True}, {"shown": [{"item": "EQ-1001", "id": "N-1"}]},
              {"code": "4821", "condition": "Good"}, {"passed": True, "condition": "Good"}, {"condition_notes": "Worn"}]
    fill = {"code": ["EQ-1001"] * 6 + ["EQ-1002", "EQ-1003", "a drill"], "reservation_id": ["R-1", "R-2", "R-3", "R-x"],
            "issue_id": ["I-1", "I-9"], "period_id": ["W-1", "B-1", "none"], "kind": ["damage", "missing", "dispute", "x"],
            "step": ["approve", "decline", "cancel", "withdraw", "claim", "acknowledge", "found", "repaired", "maintenance", "x"]}
    for n in range(2000):
        path = "/".join(dice.choice(fill[part[1:-1]]) if part[:1] == "{" else part for part in dice.choice(paths).split("/"))
        answer = dice.choice([*people, operator]).send(dice.choice(["GET", "POST", "POST", "POST", "PATCH", "DELETE"]), path,
                                                       dice.choice(bodies), key=f"k{dice.randrange(1500)}")
        if path == "/api/session" and answer.status_code == 204:
            people = [Person(str(operator.web.base_url), f"{name}@example.com") for name in ("ana", "ben", "cal")]
        if n % 50 == 0:
            people[0].wait(dice.choice([10, 60, 600]))
        assert answer.status_code < 500, answer.text
        if answer.status_code >= 400:
            failed.append((answer.headers["x-request-id"], answer.status_code, answer.json()))
    log = list(explain.read(app.log.path))
    by_id = {}
    for line in log:
        by_id.setdefault(line["id"], []).append(line)
    marks, explained = [line for line in log if line["event"] == "key"], 0
    for id, status, body in failed:
        said = " ".join(explain.in_short(by_id[id], [line for line in log if line["id"] in by_id] if status == 409 else marks))
        assert "It got what it asked for" not in said, said
        if "refused" in body:
            sentence = body["refused"].split(" The next free time")[0].split(" No later time")[0]
            if (typed := explain.re.search(r"a drill|R-x|none|(?<=no step )\w+|^\w+(?=: Extra)", sentence)):
                sentence = sentence.replace(typed[0], "(what was typed)")
            assert sentence in said, (body, said)
        explained += 1
    record_property("failed", len(failed))
    record_property("explained", explained)
    assert len(failed) > 1000 and len({status for _, status, _ in failed}) >= 6, len(failed)


# --- something breaks ------------------------------------------------------------------------------

def rows(app):
    count = "SELECT (SELECT count(*) FROM reservations) r, (SELECT count(*) FROM activity) a, (SELECT count(*) FROM notifications) n"
    return tuple(sum(numbers) for numbers in zip(*(row.values() for row in in_shards(app.state.catalog, count))))


def test_an_unexpected_error_in_the_middle_of_a_command(app_people, monkeypatch, record_property):
    app, (ana, ben, cal) = app_people
    before = rows(app)

    def broken(desk):
        raise KeyError(desk.item.pickup_address)            # the message holds something private
    monkeypatch.setattr(app.state.catalog, "remind", broken)
    answer = ben.post(RESERVE, SLOT, key="k")
    said = why(app, answer)
    record_property("rows before", str(before))
    record_property("rows after", str(rows(app)))
    record_property("the tool says", in_short(said))
    assert answer.status_code == 500 and rows(app) == before
    assert "decided: R-1 is Pending" in said and "rolled back, nothing is saved" in said
    assert "Something unexpected broke: KeyError at test_explain.py:" in said and "broken" in said
    assert "Nothing was saved, so it is safe to ask again." in said and "Example Street" not in said
    monkeypatch.undo()
    second, third = (ben.post(RESERVE, SLOT, key="k") for _ in range(2))
    assert second.status_code == 200 and f"That was request {second.headers['x-request-id']}. It got what" in why(app, third)


def test_an_error_after_the_commit(app_people, monkeypatch, record_property):
    app, (ana, ben, cal) = app_people
    before = rows(app)
    monkeypatch.setattr(app.state.catalog, "changed", lambda code: 1 / 0)
    answer = ben.post(RESERVE, SLOT)
    record_property("rows before", str(before))
    record_property("rows after", str(rows(app)))
    record_property("the tool says", in_short(said := why(app, answer)))
    assert answer.status_code == 500 and "The change had been saved before that." in said
    assert rows(app)[0] == before[0] + 1                        # and the database agrees


def test_a_database_that_cannot_save(app_people, record_property):
    """A disk that is full, as the database reports it."""
    app, (ana, ben, cal) = app_people
    before = rows(app)
    change_all(app.state.catalog.shards, "CREATE FUNCTION full_disk() RETURNS trigger AS $$ BEGIN RAISE disk_full; END $$ LANGUAGE plpgsql",
               "CREATE TRIGGER full_disk BEFORE INSERT ON activity EXECUTE FUNCTION full_disk()")
    answer = ben.post(RESERVE, SLOT, key="k")
    said = why(app, answer)
    record_property("rows before", str(before))
    record_property("rows after", str(rows(app)))
    record_property("the tool says", in_short(said))
    assert answer.status_code == 503 and "failed: Unreachable 53100" in said and rows(app) == before
    assert "The disk of the database is full, so the change could not be saved. Nothing was saved" in said
    assert ana.get("/api/items").status_code == 200                 # looking still works
    change_all(app.state.catalog.shards, "DROP TRIGGER full_disk ON activity")
    assert ben.post(RESERVE, SLOT, key="k").json()["id"] == "R-1"


def test_an_item_that_somebody_else_holds(new_url, tmp_path, record_property):
    url = new_url()
    app = demo_app(url, shards=open_database(url, patience=0.4), log=tmp_path / "a.log")
    with running(app) as address, psycopg.connect(shard_url(url, "EQ-1002")) as other:
        ben = Person(address, "ben@example.com")
        other.execute("SELECT * FROM items WHERE display_code = 'EQ-1002' FOR UPDATE")
        assert ben.get("/api/items/EQ-1002").status_code == 200                                 # looking waits for nobody
        assert ben.post("/api/items/EQ-1001/reservations", SLOT).status_code == 409             # another item: no wait
        answer = ben.post("/api/items/EQ-1002/steps/pause")
        other.rollback()
        said = why(app, answer)
        record_property("the tool says", in_short(said))
        assert answer.status_code == 503 and "55P03" in said and "to itself" not in said
        assert "Somebody else was changing this item and did not finish in time. Nothing was saved" in said
        assert ben.post("/api/items/EQ-1002/steps/pause").status_code == 200


def slowly(app, monkeypatch, seconds):
    """Every command holds its item for a while."""
    tell = app.state.catalog.remind
    started = threading.Event()

    def slow(desk):
        started.set()
        time.sleep(seconds)
        return tell(desk)
    monkeypatch.setattr(app.state.catalog, "remind", slow)
    return started


def test_a_slow_request_and_the_one_that_waits_for_the_same_item(app_people, monkeypatch, record_property):
    app, (ana, ben, cal) = app_people
    started, answers = slowly(app, monkeypatch, 0.6), {}
    first = threading.Thread(target=lambda: answers.update(first=ben.post("/api/items/EQ-1001/steps/pause")))
    first.start()
    started.wait()
    second = ana.post("/api/items/EQ-1001/steps/pause")
    first.join()
    said = why(app, second)
    record_property("the tool says", in_short(said))
    record_property("about the first it says", in_short(why(app, answers["first"])))
    assert 'ms went by before "has EQ-1001 to itself' in said and said.count(" ms went by before ") == 2
    assert 'ms went by before "asked the database to commit' in why(app, answers["first"])


def test_two_items_do_not_wait_for_each_other(app_people, monkeypatch, record_property):
    """The queue of Challenge 5 was one for the whole file. Now it is one for each item."""
    app, (ana, ben, cal) = app_people
    started, begin = slowly(app, monkeypatch, 0.6), time.perf_counter()
    answers = at_once(*[lambda code=code: ben.post(f"/api/items/{code}/steps/pause") for code in ("EQ-1001", "EQ-1002")])
    took = time.perf_counter() - begin
    record_property("each holds its item for", "0.6 s")
    record_property("both were answered after", f"{took:.1f} s")
    assert {a.status_code for a in answers} == {403, 200} and took < 1.1


def test_an_answer_repeated_from_a_request_key(app_people, record_property):
    app, (ana, ben, cal) = app_people
    first, again = (ben.post("/api/items/EQ-1001/steps/pause", key="k") for _ in range(2))
    said = why(app, again)
    record_property("the first was", first.headers["x-request-id"])
    record_property("the tool says", in_short(said))
    assert again.status_code == 403 and "this request key was answered before" in said
    assert f"That was request {first.headers['x-request-id']}." in said and "Only the owner of EQ-1001 can" in said
    other = ben.post("/api/items/EQ-1001/steps/resume", key="k")
    assert "That request key already belongs to a different request." in why(app, other)


def test_a_client_that_gave_up(app_people, monkeypatch, record_property):
    app, (ana, ben, cal) = app_people
    slowly(app, monkeypatch, 0.5)
    with pytest.raises(httpx.ReadTimeout):
        ben.web.post(RESERVE, json=SLOT, timeout=0.2, headers={"X-Request-ID": "beefbeefbeefbeef", "Idempotency-Key": "k"})
    time.sleep(0.6)
    said = why(app, "beefbeefbeefbeef")
    record_property("the tool says", in_short(said))
    assert "answered 200, but nobody was there any more" in said
    assert "The browser had closed the connection before the answer was ready. The change is saved all the same." in said
    monkeypatch.undo()
    assert ben.post(RESERVE, SLOT, key="k").json()["id"] == "R-1"


def test_a_client_that_waits_is_not_gone(app_people):
    app, (ana, ben, cal) = app_people
    for answer in [ben.get("/api/items"), ben.post(RESERVE, SLOT), ben.post(RESERVE, {}), ben.get("/app.js")]:
        assert "nobody was there" not in why(app, answer)


def test_a_program_that_was_killed(new_url, tmp_path, record_property):
    """The real program in a process of its own, killed while a request waits for an item."""
    url = new_url()
    with programs(url, 1, tmp_path) as [(address, program)], psycopg.connect(shard_url(url)) as other:
        ben = Person(address, "ben@example.com")
        other.execute("SELECT * FROM items FOR UPDATE")
        threading.Thread(target=lambda: pytest.raises(httpx.HTTPError, ben.web.post, RESERVE, json=SLOT, headers={
            "X-Request-ID": "dead" * 4, "Idempotency-Key": "k"}), daemon=True).start()
        time.sleep(0.5)
        program.kill()
        program.wait()
    said = subprocess.run([sys.executable, HERE / "explain.py", tmp_path / "copy1.log", "dead" * 4],
                          capture_output=True, text=True).stdout
    record_property("the tool says", said.split("\n\n")[-1])
    assert "It never ended. The program stopped, or is still busy, after this: got a connection to shard 2 and began a transaction." in said
    assert "Nothing is saved." in said


def test_one_request_at_two_copies(new_url, tmp_path):
    """The first copy gave no answer, and the door asked the second. One ID, and what each of them did."""
    url = new_url()
    apps = [demo_app(url, log=tmp_path / f"{name}.log") for name in "ab"]
    ids = {"X-Request-ID": "feed" * 4, "Idempotency-Key": "k"}
    for app in apps:
        with running(app) as address:
            assert Person(address, "ben@example.com").web.post(RESERVE, json=SLOT, headers=ids).status_code == 409
    said = subprocess.run([sys.executable, HERE / "explain.py", *sorted(tmp_path.glob("*.log")), "feed" * 4],
                          capture_output=True, text=True).stdout
    assert said.index("at a, ") < said.index("a new request key") < said.index("at b, ") < said.index("answered before")


def test_a_request_that_never_arrived(app_people):
    app, _ = app_people
    assert "No request 0123456789abcdef arrived since" in why(app, "0123456789abcdef")


# --- what must never be written -----------------------------------------------------------------------

def test_what_people_write_never_reaches_the_log(new_url, tmp_path, capfd, record_property):
    """Something recognizable in every field of every request, in the path, the query and the headers."""
    app = demo_app(new_url(), log=tmp_path / "x.log")
    app.state.catalog.new_code = lambda: "PICKUP-SECRET"
    secrets = ["PICKUP-SECRET", "Bearer", "demo-password", "example.com", "Example Street", "Sample Road", "Ann Arbor",
               "Ana", "Ben", "Cordless", "SECRET"]
    with running(app) as address:
        ana, ben, stranger = Person(address, "ana@example.com"), Person(address, "ben@example.com"), Person(address)
        answers = []

        def ask(person, method, path, body=None, **headers):
            answers.append(person.web.request(method, path, json=body, headers={
                "Idempotency-Key": f"SECRET {uuid.uuid4()}", "X-Request-ID": "SECRET"} | headers))
            return answers[-1]
        account = {"name": "SECRET Eve", "email": "SECRET@mail.test", "password": "SECRET password", "general_area": "SECRET town"}
        for _ in range(2):
            ask(stranger, "POST", "/api/members", account)
        ask(stranger, "POST", "/api/members", account | {"name": "operator", "email": "SECRET2@mail.test"})
        ask(stranger, "POST", "/api/session", {"email": "SECRET@mail.test", "password": "SECRET guess"})
        ask(stranger, "POST", "/api/session", {"email": "SECRET@mail.test", "password": "SECRET password"})
        ask(stranger, "PATCH", "/api/me", {"name": "SECRET", "general_area": "SECRET", "profile": "SECRET"})
        listing = dict(name="SECRET saw", category="Power tools", description="SECRET", accessories=["SECRET case"],
                       condition_notes="SECRET", general_area="SECRET", pickup_address="1 SECRET Road", time_zone="America/Detroit")
        ask(stranger, "POST", "/api/items", listing)
        ask(stranger, "POST", "/api/items", listing | {"time_zone": "SECRET", "SECRET": 1})
        ask(stranger, "PATCH", "/api/items/EQ-1003", {"pickup_address": "2 SECRET Road"})
        ask(ana, "POST", "/api/items/EQ-1001/windows", WINDOW)
        ask(ana, "POST", "/api/items/EQ-1001/steps/borrow-now-on")
        ask(ben, "POST", RESERVE, SLOT)
        ask(ben, "POST", RESERVE, SLOT | {"SECRET": 1})
        ask(ana, "POST", f"{RESERVE}/R-1/approve")
        ana.wait(28 * 60)
        for body in [{"code": "SECRET", "condition": "SECRET"}, {"code": "PICKUP-SECRET", "condition": "SECRET", "without": ["SECRET"]},
                     {"code": "PICKUP-SECRET", "condition": "SECRET"}]:
            ask(ana, "POST", f"{RESERVE}/R-1/handover", body)
        assert answers[-1].status_code == 200
        ask(ben, "POST", "/api/items/EQ-1001/reports/damage", {"account": "SECRET"})
        ask(ana, "POST", "/api/items/EQ-1001/issues/I-1/account", {"account": "SECRET"})
        for path in ["/api/items/SECRET", "/api/items/EQ-1001/SECRET", "/SECRET/x", "/api/items/EQ-1001/reservations/SECRET/approve",
                     "/api/items/EQ-1001/steps/SECRET", "/api/items/EQ-1001/reports/SECRET", "/api/items/EQ-1001/issues/SECRET/account"]:
            ask(ana, "GET", path)
            ask(ana, "POST", path, {"account": "SECRET"})
        ask(ana, "DELETE", "/api/items/EQ-1001/calendar/SECRET")
        ask(ben, "GET", "/api/items?name=SECRET&area=SECRET&SECRET=1&after=SECRET")
        ask(ben, "GET", "/api/items?name=SECRET", Cookie="session=SECRET")
        ask(ben, "GET", "/api/disputes", Authorization="Bearer SECRET")
        ask(ben, "GET", "/api/disputes", Authorization="Bearer op")

        def broken(desk):
            raise ValueError(f"SECRET {desk.item}")
        app.state.catalog.remind = broken
        assert ask(ana, "POST", "/api/items/EQ-1001/steps/pause").status_code == 500
        cookies = [value for person in (ana, ben, stranger) for value in person.web.cookies.values()]
    assert len(cookies) == 3 and len({a.status_code for a in answers}) >= 7
    text, printed = app.log.path.read_text(), capfd.readouterr()
    assert text.count("arrived") > 40
    record_property("lines in the log", text.count("\n"))
    record_property("secrets looked for", len(secrets + cookies))
    record_property("found", sum(secret in text + printed.out + printed.err for secret in secrets + cookies))
    for secret in secrets + cookies:
        assert secret not in text and secret not in printed.out + printed.err, secret


# --- counts and times ------------------------------------------------------------------------------------

def test_faster_than():
    assert explain.faster_than([10] * 95 + [1000] * 5, 0.95) == 10
    assert explain.faster_than([10] * 94 + [1000] * 6, 0.95) == 1000
    assert explain.faster_than([7], 0.95) == 7 and explain.faster_than([1, 2, 3, 4], 0.5) == 2


def test_the_summary_counts_every_request(app_people):
    app, (ana, ben, cal) = app_people
    for _ in range(5):
        ben.get("/api/items")
        ben.get("/api/items/EQ-1001")
        ben.post("/api/items/EQ-1002/reservations", SLOT)
    time.sleep(0.05)
    said = explain.summary(list(explain.read(app.log.path)))
    assert explain.re.search(r"GET /api/items +5 +0 +0 .* 300: met", said)
    assert explain.re.search(r"GET /api/items/… +5 +0 +0 ", said)
    assert explain.re.search(r"POST /api/items/…/reservations +5 +5 +0 .* 500: met", said)


def test_a_line_that_was_cut_off_is_left_out(tmp_path):
    (tmp_path / "x.log").write_text('{"id": "a", "ms": 0, "event": "answered"}\n{"id": "a", "ev')
    assert len(list(explain.read(tmp_path / "x.log"))) == 1
