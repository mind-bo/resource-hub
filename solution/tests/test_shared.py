"""Redis stops, hangs, or cannot be reached by one copy. Everything else goes on."""
import socket
import time

import pytest

from explain import explain, read
from log import Log, tracing
from shared import Shared
from test_api import RESERVE, lend
from test_races import at_once
from web import SLOT, WINDOW, Person, cache_of, demo_app, running

NOBODY = "redis://127.0.0.1:1"


@pytest.fixture
def deaf():
    """Something that takes every connection and never says a word, as a frozen Redis does."""
    with socket.create_server(("127.0.0.1", 0), backlog=200) as door:
        yield f"redis://127.0.0.1:{door.getsockname()[1]}"


def test_a_hanging_redis_costs_a_tenth_of_a_second_and_then_nothing_for_a_second(deaf):
    shared, times = Shared(deaf), []
    over = time.monotonic() + 3
    while time.monotonic() < over:
        began = time.monotonic()
        assert shared.ask(lambda redis: redis.get("a")) is None
        times.append(time.monotonic() - began)
    slow = [t for t in times if t > 0.05]        # not 0.01: a busy computer can hold up any line for so long
    assert len(slow) == 3 and max(slow) < 0.2


def test_while_redis_hangs_one_request_a_second_waits_for_it_and_no_other(deaf, record_property):
    """In Challenge 15, everybody who came at the end of the second waited together."""
    shared, times, over = Shared(deaf), [], time.monotonic() + 3.5
    shared.ask(lambda redis: redis.get("a"))

    def person():
        while time.monotonic() < over:
            began = time.monotonic()
            assert shared.ask(lambda redis: redis.get("a")) is None
            times.append(time.monotonic() - began)
            time.sleep(0.001)
    at_once(*[person] * 20)
    waited = sum(t > 0.09 for t in times)
    record_property("requests", len(times))
    record_property("waited", waited)
    assert waited == 3


def test_the_log_has_one_line_when_it_goes_and_one_when_it_is_back(new_url, tmp_path, monkeypatch):
    monkeypatch.setattr("shared.REST", 0)
    shared = Shared(cache_of(new_url()))
    good, bad = shared.redis, Shared(NOBODY).redis
    with tracing(Log(tmp_path / "x.log")) as id:
        for shared.redis in [good, bad, bad, bad, good, good]:
            shared.ask(lambda redis: redis.get("a"))
    log = list(read(tmp_path / "x.log"))
    assert [line["event"] for line in log] == ["opened", "closed"]
    assert "cache did not answer (ConnectionError), so leave it alone for 0 s" in explain(log, id)


@pytest.mark.parametrize("fault", ["stopped", "hanging"])
def test_a_whole_loan_without_redis(new_url, deaf, fault, record_property):
    with running(demo_app(new_url(), cache_url=NOBODY if fault == "stopped" else deaf)) as address:
        ana, ben, cal = [Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal")]
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        lend(ana, ben)
        assert [row["what"] for row in cal.item()["calendar"]].count("taken") == 1
        assert cal.post(RESERVE, SLOT).status_code == 409
        assert ben.post("/api/items/EQ-1001/steps/claim").status_code == 200
        assert ana.post("/api/items/EQ-1001/steps/acknowledge").status_code == 200
        assert ana.post("/api/items/EQ-1001/inspection", {"passed": True, "condition": "Good"}).status_code == 200
        assert cal.get("/api/items").status_code == 200
        loan = ben.get("/api/past").json()["lines"][0]
        record_property("the loan at the end", f"{loan['id']} is {loan['state']}")
        assert (loan["id"], loan["state"]) == ("L-1", "Returned")


def test_confirming_stays_quick_while_redis_hangs(new_url, deaf, record_property):
    """QR-06, and QR-04 while it lasts."""
    with running(demo_app(new_url(), cache_url=deaf)) as address:
        ana, ben = Person(address, "ana@example.com"), Person(address, "ben@example.com")
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        times = []
        for n in range(1, 61):
            assert ben.post(RESERVE, SLOT).status_code == 200
            began = time.monotonic()
            assert ana.post(f"{RESERVE}/R-{n}/approve").json()["state"] == "Confirmed"
            times.append(time.monotonic() - began)
            assert ben.post(f"{RESERVE}/R-{n}/cancel").status_code == 200
        record_property("approvals", len(times))
        record_property("slowest in ms", round(max(times) * 1000))
        assert max(times) < 0.5


def test_a_change_at_a_copy_that_cannot_reach_redis_shows_elsewhere_within_5_seconds(new_url, record_property):
    """The worst case, and the same as a copy killed between the commit and the new version: nobody tells Redis."""
    url = new_url()
    with running(demo_app(url, cache_url=NOBODY)) as cut_off, running(demo_app(url)) as b, running(demo_app(url)) as c:
        ana, readers = Person(cut_off, "ana@example.com"), [Person(b, "cal@example.com"), Person(c, "cal@example.com")]
        names = lambda: {reader.item()["name"] for reader in readers} | {
            reader.get("/api/items").json()["lines"][0]["name"] for reader in readers}
        names()
        began = time.monotonic()
        assert ana.send("PATCH", "/api/items/EQ-1001", {"name": "Hammer drill"}).status_code == 200
        assert ana.get("/api/items").json()["lines"][0]["name"] == "Hammer drill"
        while names() != {"Hammer drill"}:
            time.sleep(0.02)
        old = time.monotonic() - began
        record_property("seconds until it was new", f"{old:.1f}")
        assert 3 < old < 5


def test_redis_that_is_full_throws_out_and_goes_on(new_url):
    shared = Shared(cache_of(new_url()))
    limits = shared.redis.config_get("maxmemory*")
    shared.redis.config_set("maxmemory", shared.redis.info("memory")["used_memory"] + 5_000_000), shared.redis.config_set("maxmemory-policy", "allkeys-lru")
    try:
        from cache import Recent
        from clock import SystemClock
        recent = Recent(shared, SystemClock())
        for n in range(300):
            assert recent.page(f"EQ-{n}", lambda: "x" * 100_000) == "x" * 100_000
        assert shared.redis.info("stats")["evicted_keys"] > 0 and not shared.breaker.open
    finally:
        for name in ("maxmemory", "maxmemory-policy"):
            shared.redis.config_set(name, limits[name])


def test_40_threads_at_once(new_url, eager):
    shared = Shared(cache_of(new_url()), patience=5)
    assert sorted(at_once(*[lambda: shared.ask(lambda redis: redis.incr("n"))] * 40)) == list(range(1, 41))
