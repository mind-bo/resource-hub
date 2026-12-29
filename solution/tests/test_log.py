"""The log itself: whole lines, the right ID, never in the way."""
import json
import os
import threading
import time

import explain
from log import Log, note, tracing
from test_races import at_once
from web import SLOT, Person


def lines_of(app):
    time.sleep(0.05)                    # the last line of a request is written just after its answer
    return list(explain.read(app.log.path))


def test_an_answer_carries_the_id_that_the_browser_sent(people):
    ben = people[1]
    sent = ben.web.get("/api/items", headers={"X-Request-ID": "00112233445566ff"})
    assert sent.headers["x-request-id"] == "00112233445566ff"
    for odd in ("", "x", "00112233445566FF", "00112233445566ff0", "ana@example.com", "1' OR 1"):
        given = ben.web.get("/api/items", headers={"X-Request-ID": odd}).headers["x-request-id"]
        assert given != odd and explain.re.fullmatch("[0-9a-f]{16}", given)


def test_every_answer_has_an_id_and_its_lines(app_people):
    app, (ana, ben, cal) = app_people
    answers = [ben.get("/api/items"), ben.get("/app.js"), ben.get("/nothing"), ben.web.put("/api/items"),
               ben.web.post("/api/session", content=b"x" * 70_000), ben.post("/api/items/EQ-9999/reservations", SLOT)]
    assert [a.status_code for a in answers] == [200, 200, 404, 405, 413, 404]
    log = lines_of(app)
    for answer in answers:
        mine = [line for line in log if line["id"] == answer.headers["x-request-id"]]
        assert mine[0]["event"] == "arrived" and mine[-1]["event"] == "answered"
        assert mine[-1]["status"] == answer.status_code


def test_the_id_follows_its_request_through_the_thread_pool(app_people, eager, record_property):
    """120 requests at once in 40 threads: every line stands under the ID of its own request."""
    app, (ana, ben, cal) = app_people
    who = {"M-101": ana, "M-102": ben, "M-103": cal}

    def ask(member, n):
        id = f"{n:016x}"
        path, body = (("/api/items/EQ-1002", None) if n % 2 else ("/api/items/EQ-1001/reservations", SLOT))
        person = who[member]
        person.web.request("POST" if body else "GET", path, json=body,
                           headers={"X-Request-ID": id, "Idempotency-Key": f"k{n}"})
        return id, member, path

    asked = at_once(*[lambda n=n: ask(f"M-{101 + n % 3}", n) for n in range(120)])
    log = lines_of(app)
    sent = {id: member for id, member, path in asked}
    record_property("requests", len(asked))
    record_property("lines", sum(line["id"] in sent for line in log))
    record_property("under a wrong number", sum(line["event"] == "member" and line["who"] != sent.get(line["id"], line["who"]) for line in log))
    for id, member, path in asked:
        mine = [line for line in log if line["id"] == id]
        assert [line["event"] for line in mine].count("arrived") == 1 and mine[-1]["event"] == "answered"
        assert mine[0]["path"] == path and [line["who"] for line in mine if line["event"] == "member"] == [member]
        assert {line["item"] for line in mine if line["event"] == "loaded"} <= {path.split("/")[3]}
        times = [line["ms"] for line in mine]
        assert times == sorted(times)


def test_many_threads_write_whole_lines(tmp_path):
    log = Log(tmp_path / "x.log")

    def write():
        for n in range(500):
            with tracing(log):
                note("arrived", path="x" * n)
    at_once(*[write] * 8)
    assert len([json.loads(line) for line in log.path.read_text().splitlines()]) == 4000


def test_a_full_disk_costs_nobody_a_request(app_people, record_property):
    """/dev/full says "no space left" to every write."""
    app, (ana, ben, cal) = app_people
    room, full = app.log.file, os.open("/dev/full", os.O_WRONLY)
    app.log.file = full
    answer = ben.get("/api/items")
    assert answer.status_code == 200
    assert "No request" in explain.explain(lines_of(app), answer.headers["x-request-id"])
    app.log.file = room                             # somebody made room: the lines that waited are written first
    ben.get("/api/items")
    log = lines_of(app)
    record_property("answered", f"{answer.status_code}, while the disk was full")
    record_property("lines that came later", sum(line["id"] == answer.headers["x-request-id"] for line in log))
    assert "It got what it asked for." in explain.explain(log, answer.headers["x-request-id"])


def test_what_waits_has_a_limit(tmp_path):
    log = Log(tmp_path / "x.log", most_waiting=1000)
    room, log.file = log.file, os.open("/dev/full", os.O_WRONLY)
    with tracing(log):
        for _ in range(500):
            note("arrived")
        assert len(log.waiting) < 1200
        log.file = room
        note("arrived")
        note("arrived")
    written = [json.loads(line) for line in log.path.read_text().splitlines()]
    [lost] = [line["lines"] for line in written if line["event"] == "lost"]
    assert lost + len(written) - 1 == 502


def test_a_disk_that_takes_half_a_line(tmp_path, monkeypatch):
    log, write = Log(tmp_path / "x.log"), os.write
    monkeypatch.setattr(os, "write", lambda file, text: write(file, text[:7]))
    with tracing(log):
        note("arrived")
        monkeypatch.undo()
        note("answered")
    assert [json.loads(line)["event"] for line in log.path.read_text().splitlines()] == ["arrived", "answered"]


def test_the_log_never_takes_more_than_two_files(tmp_path):
    log = Log(tmp_path / "x.log", limit=10_000)
    for n in range(1000):
        with tracing(log, f"{n:016x}"):
            note("arrived")
    assert sorted(f.name for f in tmp_path.iterdir()) == ["x.log", "x.log.1"]
    assert all(f.stat().st_size < 10_200 for f in tmp_path.iterdir())
    kept = [int(line["id"], 16) for line in explain.read(log.path)]
    assert kept == list(range(kept[0], 1000)) and len(kept) > 80


def test_a_disk_that_does_not_let_the_log_be_renamed(tmp_path, monkeypatch):
    log = Log(tmp_path / "x.log", limit=1000)
    monkeypatch.setattr(os, "replace", lambda *_: (_ for _ in ()).throw(PermissionError()))
    for _ in range(100):
        with tracing(log):
            note("arrived")
    assert len(log.path.read_text().splitlines()) == 100


def test_nothing_is_written_without_a_request_or_without_a_log(tmp_path):
    note("arrived")
    with tracing(None) as id:
        note("arrived")
    assert len(id) == 16


def test_a_new_thread_knows_no_request(tmp_path):
    """Why a new thread would need an ID of its own: only the thread pool hands the context on."""
    log = Log(tmp_path / "x.log")
    with tracing(log):
        thread = threading.Thread(target=note, args=["arrived"])
        thread.start()
        thread.join()
    assert log.path.read_text() == ""


def test_the_log_is_for_its_owner_only(tmp_path):
    assert oct(Log(tmp_path / "x.log").path.stat().st_mode)[-3:] == "600"
