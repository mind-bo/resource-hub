"""FR-01, FR-02: accounts, passwords, sessions, and requests from other sites."""
import sys
from datetime import timedelta

import httpx
import pytest

import main
from clock import TestClock
from helpers import FRIDAY_10AM
from members import Members
from models import NotSignedIn, Refused, TooManyTries
from sessions import Sessions
from test_races import at_once
from web import Person, running

DEE = {"name": "Dee", "email": "Dee@Example.com", "password": "a long password", "general_area": "Ypsilanti, MI"}


def test_sign_up_sign_in_and_out(address):
    dee = Person(address)
    assert dee.get("/api/me").status_code == 401
    made = dee.post("/api/members", DEE)
    assert made.status_code == 200
    assert made.json() == {"id": "M-104", "name": "Dee", "email": "dee@example.com",
                           "general_area": "Ypsilanti, MI", "profile": ""}
    assert dee.get("/api/me").status_code == 401                # an account is not yet a session
    assert dee.post("/api/session", {"email": "dee@example.com", "password": "a long password"}).status_code == 200
    assert dee.get("/api/me").json()["name"] == "Dee"
    old = dee.web.cookies["session"]
    assert dee.send("DELETE", "/api/session").status_code == 204
    dee.web.cookies.set("session", old)
    assert dee.get("/api/me").status_code == 401                # the server forgot it, not only the browser


def test_the_cookie(address, record_property):
    answer = Person(address).post("/api/session", {"email": "ana@example.com", "password": "demo-password"})
    name, *flags = answer.headers["set-cookie"].split("; ")
    record_property("what the browser is told", ", ".join(flags))
    assert name.startswith("session=") and len(name) == len("session=") + 43
    assert set(flags) == {"HttpOnly", "Max-Age=1209600", "Path=/", "SameSite=lax"}
    assert "M-101" not in name and "ana" not in name


@pytest.mark.parametrize("change", [{"password": "short"}, {"email": "dee"}, {"name": " "}, {"general_area": ""},
                                    {"role": "operator"}])
def test_a_bad_sign_up_is_not_understood(address, change):
    answer = Person(address).post("/api/members", DEE | change)
    assert answer.status_code == 422 and list(change)[0] in answer.json()["refused"]


def test_an_email_has_one_account_also_at_the_same_moment(address, eager):
    people = [Person(address) for _ in range(10)]
    answers = at_once(*[lambda p=p: p.post("/api/members", DEE) for p in people])
    assert sorted(a.status_code for a in answers) == [200] + [409] * 9


def test_the_profile(people):
    ana, ben, cal = people
    ben.send("PATCH", "/api/me", {"name": "Benjamin", "general_area": "Ann Arbor, MI", "profile": "I camp."})
    owner = cal.item("EQ-1002")["owner"]
    assert owner == {"id": "M-102", "name": "Benjamin", "general_area": "Ann Arbor, MI", "profile": "I camp."}
    assert "ben@example.com" not in cal.get("/api/items/EQ-1002").text


@pytest.fixture
def members(new_database):
    members = Members(new_database(), TestClock(FRIDAY_10AM))
    members.sign_up("Ana", "ana@x", "right password", "Here")
    return members


def test_passwords_are_not_readable(members):
    members.sign_up("Ben", "ben@x", "right password", "Here")
    ana, ben = members.get("M-101"), members.get("M-102")
    assert ana.password != ben.password                         # the salt makes equal passwords look different
    assert ana.password not in repr(ana)
    path = members.database.path
    for file in path.parent.glob(f"{path.name}*"):              # the file, and the -wal beside it
        assert b"right password" not in file.read_bytes()


def test_wrong_sign_ins_are_limited(members):
    for email in ("ana@x", "nobody@x"):
        for _ in range(5):
            with pytest.raises(NotSignedIn, match="The email or the password is not right."):
                members.sign_in(email, "wrong")
        with pytest.raises(TooManyTries):
            members.sign_in(email, "right password")            # not even the right one, for 15 minutes
    members.clock.advance(timedelta(minutes=15))
    assert members.sign_in("ANA@x", "right password").name == "Ana"


def test_a_stranger_cannot_lock_a_member_out(members):
    for visitor in ("the stranger", "another stranger"):
        for _ in range(5):
            with pytest.raises(NotSignedIn):
                members.sign_in("ana@x", "wrong", visitor)
        with pytest.raises(TooManyTries):
            members.sign_in("ana@x", "right password", visitor)
    assert members.sign_in("ana@x", "right password", "at home").name == "Ana"
    with pytest.raises(TooManyTries):                               # and that did not free the strangers
        members.sign_in("ana@x", "right password", "the stranger")


def test_wrong_passwords_count_for_the_visitor_who_typed_them(address, record_property):
    def at(place):                                                  # this machine has all of 127.x.x.x
        person = Person(address)
        person.web = httpx.Client(base_url=address, transport=httpx.HTTPTransport(local_address=place))
        return person
    stranger, home = at("127.0.0.2"), at("127.0.0.3")
    sign_in = lambda person, password: person.post("/api/session", {"email": "ana@example.com", "password": password}).status_code
    guesses, right = [sign_in(stranger, "wrong") for _ in range(6)], [sign_in(person, "demo-password") for person in (stranger, home)]
    record_property("wrong passwords", guesses)
    record_property("the right one, from the stranger and from Ana's place", right)
    assert guesses == [401] * 5 + [429] and right == [429, 200]
    stranger.web.close(), home.web.close()


def test_a_made_up_address_gives_no_new_tries(monkeypatch, tmp_path, record_property):
    """X-Forwarded-For says where a visitor comes from, and anybody can write it. The program, started as people start it, does not believe it."""
    got = []

    def run(app, **settings):
        with running(app, **settings) as address, httpx.Client(base_url=address) as stranger:
            got.extend(stranger.post("/api/session", json={"email": "ana@example.com", "password": "wrong"},
                                     headers={"X-Forwarded-For": f"10.0.0.{n}"}).status_code for n in range(8))
    monkeypatch.setattr(main.uvicorn, "run", run)
    monkeypatch.setattr(sys, "argv", ["main.py", "--demo"])
    monkeypatch.chdir(tmp_path)
    main.main()
    record_property("answers", got)
    assert got == [401] * 5 + [429] * 3


def test_a_right_sign_in_starts_the_count_again(members):
    for _ in range(3):
        for _ in range(4):
            with pytest.raises(NotSignedIn):
                members.sign_in("ana@x", "wrong")
        members.sign_in("ana@x", "right password")


def test_40_guesses_at_once_are_five_guesses(members, eager, record_property):
    results = at_once(*[lambda: members.sign_in("ana@x", "wrong")] * 40)
    record_property("guesses that were checked", sum(isinstance(r, NotSignedIn) for r in results))
    record_property("refused unchecked", sum(isinstance(r, TooManyTries) for r in results))
    assert sum(isinstance(r, TooManyTries) for r in results) == 35


def test_a_session_ends_after_14_days(members):
    sessions = Sessions(members.database, TestClock(FRIDAY_10AM))
    token = sessions.start("M-101")
    sessions.clock.advance(timedelta(days=14) - timedelta(minutes=1))
    assert sessions.member(token) == "M-101"
    sessions.clock.advance(timedelta(minutes=1))
    with pytest.raises(NotSignedIn):
        sessions.member(token)


NOBODYS_NAMES = ["operator", "Product", "The  operator", "ResourceHub"]         # saved, or shown in the history


@pytest.mark.parametrize("name", ["Operator", *NOBODYS_NAMES])
def test_nobody_is_called_operator(members, name):
    with pytest.raises(Refused):
        members.sign_up(name, "o@x", "right password", "Here")


@pytest.mark.parametrize("name", NOBODYS_NAMES)
def test_nobody_takes_the_name_operator_later(people, name, record_property):
    """The history would call this member "The operator"."""
    answer = people[0].send("PATCH", "/api/me", {"name": name, "general_area": "Here", "profile": ""})
    record_property("Ana reads", answer.json().get("refused", "saved"))
    assert (answer.status_code, answer.json().get("refused")) == (409, f"Nobody can be called {name}.")
    assert people[0].get("/api/me").json()["name"] == "Ana"


def test_who_acts_comes_from_the_session_and_never_from_the_body(people):
    ana, ben, cal = people
    slot = {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"}
    assert cal.post("/api/items/EQ-1001/reservations", slot | {"borrower": "M-102"}).status_code == 422
    assert cal.post("/api/items/EQ-1001/reservations", slot).json()["borrower"] == "Cal"


def test_another_site_cannot_send_requests_for_a_member(people, address, record_property):
    ana, ben, cal = people
    port = address.rsplit(":")[-1]
    for origin in ("https://evil.example", "http://127.0.0.1:9999", "null"):
        answer = ana.web.post("/api/items/EQ-1001/steps/pause",
                              headers={"origin": origin, "idempotency-key": "x"})
        record_property("from another site", f"{answer.status_code}, {answer.json().get('refused')}")
        assert (answer.status_code, answer.json()) == (403, {"refused": "This request comes from another site."})
    # What a plain form on another page can send: no key, no JSON.
    assert ana.web.post("/api/items/EQ-1001/steps/pause", data={"a": "b"}).status_code == 422
    assert ana.item()["paused"] is False
    ours = {"origin": f"http://127.0.0.1:{port}", "idempotency-key": "y"}
    assert ana.web.post("/api/items/EQ-1001/steps/pause", headers=ours).status_code == 200


def test_without_demo_there_is_nobody_and_no_demo_clock(new_database):
    from fastapi.testclient import TestClient
    from clock import SystemClock
    from main import build, random_code
    web = TestClient(build(new_database(), SystemClock(), random_code, "op"))
    assert web.get("/api/demo").status_code == 404
    assert web.post("/api/demo/wait", json={"minutes": 5}).status_code in (404, 405)
    assert web.post("/api/session", json={"email": "ana@example.com", "password": "demo-password"}).status_code == 401
