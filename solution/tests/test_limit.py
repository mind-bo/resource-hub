"""How much one person may ask, whichever copies they go to. And what happens without Redis: nothing."""
import re
import time

import httpx
import pytest

from limit import Limit
from models import TooOften
from shared import Shared
from test_api import RESERVE
from test_races import at_once
from web import SLOT, WINDOW, Person, cache_of, demo_app, programs, running


@pytest.fixture
def two_copies(new_url):
    """Two copies that allow 20 requests of one person in 10 seconds."""
    url = new_url()
    with running(demo_app(url, most_requests=20)) as a, running(demo_app(url, most_requests=20)) as b:
        yield a, b


def test_a_person_has_one_limit_at_all_copies(two_copies, record_property):
    bens = [Person(address) for address in two_copies]
    cookie = Person(two_copies[0], "ben@example.com").web.cookies["session"]
    for ben in bens:
        ben.web.cookies.set("session", cookie)
    answers = [bens[n % 2].get("/api/items") for n in range(24)]
    codes = [a.status_code for a in answers]
    record_property("answered 200", codes.count(200))
    record_property("answered 429", codes.count(429))
    record_property("the sentence", answers[-1].json().get("refused"))
    assert codes == [200] * 20 + [429] * 4
    wait = int(answers[-1].headers["Retry-After"])
    assert 1 <= wait <= 10
    assert re.fullmatch(r"That was too fast\. Try again in \d+ seconds?\.", answers[-1].json()["refused"])
    cal = Person(two_copies[1], "cal@example.com").get("/api/items").status_code
    record_property("Cal gets", cal)
    assert cal == 200                                                                       # nobody else is held up
    time.sleep(wait)
    assert bens[0].get("/api/items").status_code == 200                                     # as we were told


def test_before_sign_in_the_address_counts_and_a_wrong_cookie_does_not_help(two_copies):
    def ask(n, address="10.0.0.1"):
        return httpx.get(f"{two_copies[n % 2]}/api/items", trust_env=False, headers={"X-Real-IP": address, "Cookie": f"session={n}"}).status_code
    assert [ask(n) for n in range(22)] == [401] * 20 + [429] * 2
    assert ask(0, "10.0.0.2") == 401


def test_a_request_that_was_refused_like_this_is_still_open(two_copies, record_property):
    """The key is not used up: the same request with the same key is decided later, once."""
    ana, ben = Person(two_copies[0], "ana@example.com"), Person(two_copies[1], "ben@example.com")
    ana.post("/api/items/EQ-1001/windows", WINDOW)
    while (last := ben.get("/api/me")).status_code == 200:
        pass
    first = ben.post(RESERVE, SLOT, key="k").status_code
    record_property("the first answer", first)
    assert first == 429
    time.sleep(int(last.headers["Retry-After"]))
    later = [ben.post(RESERVE, SLOT, key="k").json()["id"] for _ in range(2)]
    record_property("the same key later, twice", ", ".join(later))
    record_property("reservations", len(ana.item()["reservations"]))
    assert later == ["R-1", "R-1"] and len(ana.item()["reservations"]) == 1


def test_100_at_the_same_moment_count_as_100(new_url, eager, record_property):
    copies = [Limit(Shared(cache_of(url), patience=5), most=30) for url in [new_url()] * 3]

    def ask(limit):
        try:
            return limit.count("M-102")
        except TooOften as refusal:
            return refusal.wait
    allowed = at_once(*[lambda n=n: ask(copies[n % 3]) for n in range(100)]).count(None)
    record_property("allowed", allowed)
    assert allowed == 30


def test_the_count_has_an_end_also_if_the_first_try_to_set_one_was_lost(new_url):
    limit = Limit(Shared(cache_of(new_url())), most=5)
    limit.shared.redis.incr("asked:M-102")                  # and the line broke before the expiry
    limit.count("M-102")
    assert 0 < limit.shared.redis.ttl("asked:M-102") <= 10


def test_without_redis_there_is_no_limit(new_url, record_property):
    with running(demo_app(new_url(), most_requests=5, cache_url="redis://127.0.0.1:1")) as address:
        ben = Person(address, "ben@example.com")
        codes = [ben.get("/api/items").status_code for _ in range(50)]
        record_property("answered 200", codes.count(200))
        assert codes == [200] * 50


def test_the_program_takes_its_limit_from_the_environment(new_url, tmp_path, monkeypatch):
    monkeypatch.setenv("REQUEST_LIMIT", "3")
    with programs(new_url(), 1, tmp_path) as [(address, _)]:
        assert [httpx.get(f"{address}/api/me", trust_env=False).status_code for _ in range(4)] == [401] * 3 + [429]
