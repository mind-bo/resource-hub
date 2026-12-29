"""The "done when" of Challenge 14: a job stopped halfway is retried with no change made twice, and an email outage doesn't stop borrowing."""
import os
import random
import re
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

import jobs
import move_items
import worker
from clock import DemoClock, SystemClock
from explain import explain, read
from helpers import (BORROWER, DRILL, FRIDAY_10AM, OTHER, OWNER, at, catalog_on, in_queue, in_shards, move_or_finish, notifier_of, open_database, pass_on, saved, shard_url, urls_of,
                     work_off, worker_of)
from log import Log
from members import Members
from models import LoanState, Refused, ReservationState
from notifier import BY_EMAIL, by_email
from postbox import postbox
from shards import BUCKETS
from test_api import LADDER
from test_shards import check_places, everything
from text import show_time
from web import Person, demo_app, every_page, running

HERE = Path(__file__).parent


@pytest.fixture
def box():
    with postbox() as box:
        yield box


def telling(catalog):
    catalog.remind = lambda desk: notifier_of(catalog).reminders(desk)
    return catalog


@pytest.fixture
def catalog(new_url):
    """Six drills with everything that the product has: notices too, and the clock of the demo, which other programs can read."""
    catalog = telling(catalog_on(open_database(new_url()), 6))
    catalog.clock = DemoClock(catalog.shards.people, FRIDAY_10AM)
    return catalog


@pytest.fixture
def long_pauses(monkeypatch):
    """Nothing is tried again by itself, also if this computer is slow."""
    monkeypatch.setattr(random, "uniform", lambda low, high: 1000)


def leases_end(catalog) -> None:
    """All pauses and leases are over now, so that no test has to wait for them."""
    for shard in catalog.shards.shards:
        with shard.connection() as db:
            db.execute("UPDATE jobs SET try_after = now()")


def notices(catalog, *columns) -> list[tuple]:
    return sorted(tuple(row[c] for c in columns or ("item", "id", "member_id", "type"))
                  for row in in_shards(catalog, "SELECT * FROM notifications"))


def emails(catalog) -> list[str]:
    """The letters that must be sent, by their Message-ID."""
    return sorted(f"<{row['item']}.N-{row['id']}@resourcehub.example>" for row in in_shards(catalog, "SELECT * FROM notifications")
                  if by_email(SimpleNamespace(**row)))


def booked(catalog, code="EQ-1001"):
    """Ben has the drill on Saturday from 2 to 5 PM, and Cal waits for an answer about Sunday."""
    with catalog.desk(code, BORROWER) as desk:
        desk.request_later(BORROWER, at(9, 14), at(9, 17))
    with catalog.desk(code, OWNER) as desk:
        desk.approve(OWNER, "R-1")
    with catalog.desk(code, OTHER) as desk:
        desk.request_later(OTHER, at(10, 14), at(10, 17))
    pass_on(catalog)


def ends(catalog, code="EQ-1001"):
    return [(r.id, r.state, r.end_reason) for r in saved(catalog, code).reservations]


# --- a job is written with its change --------------------------------------------------------------------------------------

def test_the_jobs_are_saved_with_the_change_or_not_at_all(catalog):
    booked(catalog)
    assert [(j["kind"], j["number"], j["due"]) for j in in_queue(catalog)] == [
        ("email", 1, FRIDAY_10AM), ("email", 2, FRIDAY_10AM), ("email", 3, FRIDAY_10AM),        # requested, confirmed, requested
        ("look", 0, at(9, 10))]                                                                 # Cal's request ends then
    before = everything(catalog.shards)
    with pytest.raises(ZeroDivisionError), catalog.desk("EQ-1001") as desk:
        desk.cancel(BORROWER, "R-1")
        1 / 0
    with pytest.raises(Refused), catalog.desk("EQ-1001") as desk:
        desk.approve(OTHER, "R-2")
    assert everything(catalog.shards) == before


def test_an_item_with_nothing_ahead_has_no_look(catalog):
    booked(catalog)
    with catalog.desk("EQ-1001") as desk:
        desk.withdraw(OTHER, "R-2")
        desk.cancel(BORROWER, "R-1")
    assert "look" not in {job["kind"] for job in in_queue(catalog)}


def test_a_loan_on_the_clock_without_any_visitor(catalog, box):
    """Architecture diagram 11: the workers find every moment by themselves, and each of them once."""
    booked(catalog)
    one, seen = worker_of(catalog, box.address), []
    work_off(one)
    for day, hour, minute in [(9, 10, 0), (9, 13, 0), (9, 14, 0), (9, 14, 30)]:
        catalog.clock.advance(at(day, hour, minute) - catalog.clock.now() - timedelta(seconds=1))
        assert work_off(one) == 0                                       # one second too early
        before = len(notices(catalog))
        catalog.clock.advance(timedelta(seconds=1))
        work_off(one)
        seen.append([type for *_, type in notices(catalog)[before:]])
    pickup = "Reminder: pickup is near"
    assert seen == [["Reservation expired"], [pickup, pickup], [], ["Reservation expired"] * 2]
    assert ends(catalog) == [("R-1", "Expired", "pickup missed"), ("R-2", "Expired", "approval timed out")]
    assert in_queue(catalog) == [] and sorted(box.ids()) == emails(catalog)


# --- the letters -----------------------------------------------------------------------------------------------------------

def test_what_goes_by_email_and_what_a_letter_says(catalog, box, record_property):
    with catalog.desk("EQ-1001") as desk:
        desk.set_borrow_now(OWNER, True)
        r = desk.borrow_now(BORROWER, at(8, 14))
        desk.hand_over(OWNER, r.id, r.pickup_code, "Good")
        desk.claim_return(BORROWER)
        desk.acknowledge_return(OWNER)
    with catalog.shards.people.writing() as db:                 # Ben has a new address by the time that we send
        db.execute("UPDATE members SET email = 'ben@new.example' WHERE id = %s", [BORROWER])
    work_off(worker_of(catalog, box.address))
    by_email = {letter["Subject"].split(" (")[0] for letter in box.letters}
    record_property("by email", ", ".join(sorted(by_email)))
    record_property("only in the app", ", ".join(sorted({type for *_, type in notices(catalog)} - by_email)))
    record_property("codes or addresses in letters", sum(what in letter.as_string() for letter in box.letters for what in ("4821", "12 Example")))
    assert sorted((letter["To"], letter["Subject"]) for letter in box.letters) == [
        ("ben@new.example", "Reservation confirmed (EQ-1001)"),
        ("p101@x", "Reservation confirmed (EQ-1001)"), ("p101@x", "Return claimed (EQ-1001)")]
    assert {type for *_, type in notices(catalog)} > {"Loan started", "Loan returned"}           # these are in the app only
    [letter] = [letter for letter in box.letters if letter["To"] == "ben@new.example"]
    assert letter.get_content().replace("\r", "") == ("Confirmed: P102 borrows Cordless power drill (EQ-1001), Fri, Jan 8, 2027, 10:00 AM to 2:00 PM.\n\n"
                                    "Written Fri, Jan 8, 2027, 10:00 AM. An email can be late. Sign in to see how things stand now.\n")
    for letter in box.letters:
        assert letter["Date"].datetime == FRIDAY_10AM
        assert "4821" not in letter.as_string() and "12 Example" not in letter.as_string()


def test_a_notice_and_its_letter_say_the_same(new_url, box, record_property):
    """One loan, late and never brought back, with every kind of letter that there is. Each letter is compared with what the app gives its reader.
    The same loan happens to a drill in Detroit and to a saw in Chicago, by the clock of each."""
    app = demo_app(new_url())
    clock, one = app.state.catalog.clock, worker_of(app.state.catalog, box.address)
    with running(app) as address:
        ana, ben, cal = people = [Person(address, f"{name}@example.com") for name in ("ana", "ben", "cal")]
        operator = Person(address)
        operator.web.headers["authorization"] = "Bearer op"
        saws = [LADDER | {"name": "Circular saw", "time_zone": "America/Chicago"}] * 2
        *_, saw = [ana.post("/api/items", item).json()["code"] for item in saws]        # one of each two is in the other shard

        def ask(who, code, start, end):
            answer = who.post(f"/api/items/{code}/reservations", {"kind": "Book for later", "start": f"2027-01-{start}", "end": f"2027-01-{end}"})
            assert answer.status_code == 200, answer.text

        def approve(code, r):
            assert ana.post(f"/api/items/{code}/reservations/{r}/approve").status_code == 200

        def first_day(code):
            ana.post(f"/api/items/{code}/windows", {"start": "2027-01-09T09:00", "end": "2027-01-10T18:00"})
            ask(ben, code, "09T14:00", "09T17:00")                      # R-1, the loan
            ask(cal, code, "09T15:00", "09T16:00")                      # R-2 will be declined
            ask(cal, code, "09T17:30", "09T18:30")                      # R-3 waits behind the loan
            ask(cal, code, "10T14:00", "10T17:00")                      # R-4 gets no answer
            approve(code, "R-1"), approve(code, "R-3")

        def hand_over(code):
            [pickup] = [r["pickup_code"] for item in ben.get("/api/borrowing").json() if item["code"] == code for r in item["reservations"]]
            assert ana.post(f"/api/items/{code}/reservations/R-1/handover", {"code": pickup, "condition": "Good"}).status_code == 200
        plan = {(8, 11, 0): first_day, (9, 14, 0): hand_over,
                (8, 12, 0): lambda code: ana.send("PATCH", f"/api/items/{code}", {"pickup_address": "9 Other Road"}),
                (9, 19, 0): lambda code: ben.post(f"/api/items/{code}/steps/claim"),
                (12, 9, 0): lambda code: operator.post(f"/api/items/{code}/settlement", {"came_back": False})}
        for _ in range(2 * 24 * 4):                                     # four days in half hours, and the workers after each
            clock.advance(timedelta(minutes=30))
            for code, zone in (("EQ-1001", "America/Detroit"), (saw, "America/Chicago")):
                here = clock.now().astimezone(ZoneInfo(zone))
                if act := plan.get((here.day, here.hour, here.minute)):
                    act(code)
            work_off(one)
        given = {(who.get("/api/me").json()["email"], line["item"], line["id"]): line for who in people for line in every_page(who, "/api/notifications")}
    different, seen = [], Counter()
    for letter in box.letters:
        item, number = re.fullmatch(r"<(EQ-\d+)\.(N-\d+)@resourcehub\.example>", letter["Message-ID"]).groups()
        notice = given[letter["To"], item, number]
        when = datetime.fromisoformat(notice["sent_at"])                # the page writes the clock of this text, and so must the letter
        right = {"subject": f"{notice['type']} ({item})", "text": f"{notice['text']}\n\nWritten {show_time(when, when.tzinfo)}."
                 " An email can be late. Sign in to see how things stand now.\n"}
        got = {"subject": letter["Subject"], "text": letter.get_content().replace("\r", "")}
        seen[notice["type"], item] += 1
        different += [(right, got)] if got != right or letter["Date"].datetime != when else []
        assert set(letter.keys()) == {"From", "To", "Subject", "Date", "Message-ID", "MIME-Version", "Content-Type", "Content-Transfer-Encoding"}
        assert LADDER["pickup_address"] not in str(letter) and DRILL["pickup_address"] not in str(letter) and "Other Road" not in str(letter)
        if letter["To"] == "ben@example.com" and got["subject"] == "Reminder: pickup is near (EQ-1001)":
            record_property("the letter", f"{got['subject']}: {got['text']}")
            record_property("the app", f"{notice['type']}: {notice['text']} {notice['sent_at']}")
    record_property("letters compared", len(box.letters))
    record_property("kinds of letter", len({type for type, _ in seen}))
    record_property("different", len(different))
    assert different == []
    reminders = {f"Reminder: {what}" for what in ("pickup is near", "return is due soon", "loan is overdue", "return not answered", "reservation at risk")}
    assert set(seen) == {(type, item) for type in BY_EMAIL | reminders for item in ("EQ-1001", saw)}
    by_app = sorted(key for key, notice in given.items() if by_email(SimpleNamespace(**notice)))
    assert sorted((letter["To"], *letter["Message-ID"][1:].split("@")[0].split(".")) for letter in box.letters) == by_app       # each once, to its reader


def test_every_job_can_be_explained(catalog, box, tmp_path, long_pauses):
    """From the log of the worker, which names no address."""
    booked(catalog)
    box.refused = {"p102@x"}
    held = jobs.take(catalog.shards.where[1], catalog.clock.now())
    one = worker_of(catalog, box.address, log=Log(path := tmp_path / "worker1.log"))
    work_off(one)
    leases_end(catalog)
    with catalog.shards.writing(1001) as db:
        db.execute("UPDATE jobs SET tries = 2 WHERE number = %s", [held["number"]])
    one.do(held)
    log = list(read(path))
    said = [explain(log, id).splitlines()[-1] for id in dict.fromkeys(line["id"] for line in log)]
    assert said == ["The job failed: SMTPRecipientsRefused. It is tried again later, see python jobs.py.", "The job is done.",
                    "It has no end here. The worker stopped, is still busy, or found that another one has the job."]
    assert "a worker took the job: email N-3 of EQ-1001, try 1" in explain(log, [line for line in log if line["event"] == "sent"][0]["id"])
    assert "p102" not in path.read_text() and "refused" not in path.read_text().replace("Refused", "")


# --- killed, and done again --------------------------------------------------------------------------------------------------

def program(catalog, box, point=0):
    url = catalog.shards.people.url
    return subprocess.run([sys.executable, HERE / "stopping_worker.py", str(point), box.address], capture_output=True, text=True,
                          env=os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:])})


def what_happened(catalog) -> dict:
    """Everything but the times at which jobs may be tried."""
    return {table: rows for table, rows in everything(catalog.shards).items() if table != "jobs"} | {
        "jobs": [(j["item_id"], j["kind"], j["number"], j["due"]) for j in in_queue(catalog)]}


def test_a_worker_killed_at_every_point(new_url, record_property):
    """It has to expire a request, remind two people and send three letters. Whenever it dies, another worker finishes, and the data is the same."""
    def start():
        catalog = telling(catalog_on(open_database(new_url())))
        catalog.clock = DemoClock(catalog.shards.people, FRIDAY_10AM)
        booked(catalog)
        for shard in catalog.shards.shards:                 # the letters of these bookings have been sent
            shard.ask("DELETE FROM jobs WHERE kind = 'email' RETURNING kind")
        catalog.clock.advance(at(9, 13) - FRIDAY_10AM)
        return catalog

    with postbox() as box:
        right = program(catalog := start(), box)
        assert right.returncode == 0, right.stderr
        work_off(worker_of(catalog, box.address))           # the expiry is an event, so its letter comes a moment later
        points, expected, letters = right.stdout.strip().split(","), what_happened(catalog), sorted(box.ids())
        assert letters == emails(catalog)[-3:] and len(set(letters)) == 3
    twice, differed, lost = Counter(), [], []

    def kill(point):
        with postbox() as box:
            catalog = start()
            assert program(catalog, box, point).returncode == -signal.SIGKILL
            in_hand = [job for job in in_queue(catalog) if job["tries"]]
            assert len(in_hand) <= 1
            other = worker_of(catalog, box.address)
            work_off(other)                                 # nobody takes what is still leased, and everything else goes on. But an event may do a look
            assert [job for job in in_queue(catalog) if job["tries"]] == in_hand or in_hand[0]["kind"] == "look"
            leases_end(catalog)
            work_off(other)
            differed.extend([point] * (what_happened(catalog) != expected))
            sent = Counter(box.ids())
            lost.extend((point, one) for one in letters if one not in sent)
            assert set(sent) <= set(letters), point
            assert sum(sent.values()) - len(letters) <= 1
            if sum(sent.values()) > len(letters):
                twice[points[point - 1]] += 1
                after = [name for name in points[:point] if name in ("sending", "sent")][-1]
                assert after == "sent"                      # only between sending a letter and noting it
            catalog.shards.close()

    with ThreadPoolExecutor(2) as threads:
        list(threads.map(kill, range(1, len(points) + 1)))
    record_property("points", len(points))
    record_property("data that differed", len(differed))
    record_property("letters lost", len(lost))
    record_property("letters that came twice", sum(twice.values()))
    assert differed == lost == []                           # the data is always the same, and each letter came at least once
    assert 0 < sum(twice.values()) < len(points) / 2


def test_a_lease_ends_by_itself(catalog, box):
    booked(catalog)
    shard = catalog.shards.where[1001 % BUCKETS]
    first = jobs.take(shard, catalog.clock.now(), lease=1)              # and this worker is never heard of again
    others = [jobs.take(shard, catalog.clock.now()) for _ in range(3)]
    assert [job and job["number"] for job in others] == [2, 3, None]
    over = time.monotonic() + 30
    while (again := jobs.take(shard, catalog.clock.now())) is None:
        assert time.monotonic() < over
        time.sleep(0.05)
    assert again == first | {"tries": 2}


def test_a_frozen_worker_wakes_up_and_does_no_harm(catalog, box, record_property):
    """It took a look and a letter, and slept until others had done both."""
    booked(catalog)
    catalog.clock.advance(at(9, 13) - FRIDAY_10AM)
    shard, frozen = catalog.shards.where[1001 % BUCKETS], worker_of(catalog, box.address)
    held = [jobs.take(shard, catalog.clock.now()) for _ in range(2)]
    assert [job["kind"] for job in held] == ["look", "email"]
    leases_end(catalog)
    work_off(worker_of(catalog, box.address))
    before, letters = what_happened(catalog), box.ids()
    for job in held:
        frozen.do(job)
        jobs.put_off(catalog.shards, job, OSError())
    record_property("letters it sent", len(box.ids()) - len(letters))
    record_property("data it changed", sum(rows != before[table] for table, rows in what_happened(catalog).items()))
    assert what_happened(catalog) == before and box.ids() == letters == list(dict.fromkeys(letters))
    assert not any(job["error"] for job in in_queue(catalog))


def test_many_workers_share_the_work_and_no_job_is_done_twice(catalog, box, record_property):
    with ThreadPoolExecutor(6) as threads:
        list(threads.map(lambda n: booked(catalog, f"EQ-{1001 + n}"), range(6)))
    catalog.clock.advance(at(9, 14) - FRIDAY_10AM)
    with ThreadPoolExecutor(8) as threads:
        done = list(threads.map(work_off, [worker_of(catalog, box.address) for _ in range(8)]))
    record_property("letters", len(box.letters))
    record_property("twice", len(box.ids()) - len(set(box.ids())))
    assert sorted(box.ids()) == emails(catalog) and len(box.letters) == 36
    assert all(len(set(ends(catalog, f"EQ-{1001 + n}"))) == 2 for n in range(6))
    assert sum(done) > 0 and {job["kind"] for job in in_queue(catalog)} == {"look"}


def test_everybody_at_once_and_workers_die_all_the_time(catalog, tmp_path, record_property):
    """Real programs with real leases, killed at random and started again, while people book, time passes and buckets move.
    Afterwards the data must show each thing once."""
    url, dice, done, problems, kills = catalog.shards.people.url, random.Random(14), threading.Event(), [], 0
    codes = catalog.codes()
    env = os.environ | {"PEOPLE_URL": url, "SHARD_URLS": " ".join(urls_of(url)[1:]), "CACHE_URL": "redis://127.0.0.1:1"}

    def book(who):
        mine, n = random.Random(who), 0
        while not done.is_set():
            try:
                with catalog.desk(mine.choice(codes), f"M-{200 + who}") as desk:
                    start = desk.clock.now() + timedelta(hours=mine.randrange(1, 60))
                    r = desk.request_later(f"M-{200 + who}", start, start + timedelta(hours=1))
                    if mine.random() < 0.6:
                        desk.approve(OWNER, r.id)
            except Refused:
                pass
            except Exception as problem:
                problems.append(problem)
            time.sleep(0.02)

    def move():
        mover, n = open_database(url), 0
        while not done.is_set():
            n += 1
            move_or_finish(mover, 1 + n % 6, 1 + (n // 6) % 2)
            time.sleep(0.05)

    with postbox() as box:
        def begin():
            code = f"import sys; sys.path.insert(0, {str(HERE.parent)!r}); import jobs, worker; jobs.LEASE = 1; worker.Worker.__init__.__defaults__ = (None, 1); worker.IDLE = 0.05; worker.main()"
            return subprocess.Popen([sys.executable, "-c", code, "--demo", "--mail", box.address], env=env, cwd=tmp_path,
                                    stdout=subprocess.PIPE, text=True)
        workers = [begin() for _ in range(2)]
        threads = [threading.Thread(target=book, args=[n]) for n in range(3)] + [threading.Thread(target=move)]
        [t.start() for t in threads]
        try:
            while kills < 25:
                n = kills % 2
                workers[n].stdout.readline()                        # it is at work
                time.sleep(dice.random() / 2)
                catalog.clock.advance(timedelta(hours=1))
                workers[n].kill()
                workers[n].wait()
                workers[n], kills = begin(), kills + 1
        finally:
            done.set()
            [t.join() for t in threads]
        [w.kill() for w in workers], [w.wait() for w in workers]
        leases_end(catalog)
        work_off(worker_of(catalog, box.address))
        assert problems == []
        check_places(catalog.shards)
        sent, must = Counter(box.ids()), emails(catalog)
        again = sum(sent.values()) - len(sent)
        record_property("workers killed", kills)
        record_property("expired", len(in_shards(catalog, "SELECT * FROM reservations WHERE state = 'Expired'")))
        record_property("letters", len(sent))
        record_property("lost", len(set(must) - set(sent)))
        record_property("twice", again)
        assert sorted(sent) == must
        assert again <= kills
    once = Counter((r["item_id"], r["record"], r["what"]) for r in in_shards(catalog, "SELECT * FROM activity WHERE who = 'product'"))
    told = Counter((n["item"], n["record"], n["type"], n["member_id"]) for n in in_shards(catalog, "SELECT * FROM notifications"))
    assert set(once.values()) == set(told.values()) == {1}
    now = catalog.clock.now()
    assert all(job["kind"] == "look" and job["due"] > now for job in in_queue(catalog))
    expired = sum(what.startswith("expired") for _, _, what in once)
    assert expired > 20


# --- without workers ----------------------------------------------------------------------------------------------------------

def test_a_deadline_counts_though_no_worker_is_there(catalog, record_property):
    """BR-08. The job is late, and the answer is not."""
    booked(catalog)
    catalog.clock.advance(at(9, 14, 30) - FRIDAY_10AM)
    assert ends(catalog) == [("R-1", "Expired", "pickup missed"), ("R-2", "Expired", "approval timed out")]
    with catalog.desk("EQ-1001", OWNER) as desk:
        with pytest.raises(Refused, match="Expired") as refusal:
            desk.hand_over(OWNER, "R-1", "4821", "Good")
        record_property("the refusal", str(refusal.value))
        with pytest.raises(Refused, match="Expired"):
            desk.approve(OWNER, "R-2")
        desk.approve(OWNER, desk.request_later(OTHER, at(9, 15), at(9, 17)).id)         # and the slot is free
    pass_on(catalog)
    before = everything(catalog.shards)
    del before["jobs"]
    assert before["notifications"] and work_off(worker_of(catalog)) > 0                 # the worker comes late, and finds it done
    assert {table: rows for table, rows in everything(catalog.shards).items() if table != "jobs"} == before


# --- a bucket that moves ------------------------------------------------------------------------------------------------------

def jobs_of_each(catalog) -> str:
    return ", ".join(f"{shard.name}: {shard.ask('SELECT count(*) AS n FROM jobs')[0]['n']}" for shard in catalog.shards.shards)


def test_jobs_move_with_their_bucket(catalog, box, record_property):
    booked(catalog), booked(catalog, "EQ-1003")
    shard = catalog.shards.where[1]
    held = jobs.take(shard, catalog.clock.now())
    waiting = in_queue(catalog)
    record_property("jobs before", jobs_of_each(catalog))
    move_items.move(open_database(catalog.shards.people.url), 1, 1)     # this copy has not heard of it
    record_property("jobs after", jobs_of_each(catalog))
    assert in_queue(catalog) == waiting                                 # with their tries and their leases
    one = worker_of(catalog, box.address)
    work_off(one)
    assert len(box.letters) == 5 and [j["number"] for j in in_queue(catalog) if j["kind"] == "email"] == [held["number"]]
    one.do(held)                                                        # it was taken in shard 2, and is done in shard 1
    assert sorted(box.ids()) == emails(catalog)
    catalog.clock.advance(at(9, 14, 30) - FRIDAY_10AM)
    work_off(one)
    assert ends(catalog) == ends(catalog, "EQ-1003") and ends(catalog)[0][1] == "Expired"
    check_places(catalog.shards)


def test_a_bucket_moves_while_the_letter_is_on_its_way(catalog, box, record_property):
    booked(catalog)
    one, mover = worker_of(catalog, box.address), open_database(catalog.shards.people.url)
    send, places = one.send, iter([1, 2, 1])

    def slowly(letter):
        send(letter)
        move_items.move(mover, 1, next(places))
    one.send = slowly
    record_property("jobs before", jobs_of_each(catalog))
    work_off(one)
    record_property("jobs after", jobs_of_each(catalog))
    record_property("letters", f"{len(box.ids())}, twice: {len(box.ids()) - len(set(box.ids()))}")
    assert sorted(box.ids()) == emails(catalog) and [job["kind"] for job in in_queue(catalog)] == ["look"]
    check_places(catalog.shards)


def test_a_worker_does_not_wait_for_a_bucket_that_is_moving(catalog, box):
    booked(catalog), booked(catalog, "EQ-1003")
    with open_database(catalog.shards.people.url).shards[1].writing() as mover:
        mover.execute("SELECT * FROM buckets WHERE bucket = 1 FOR UPDATE")
        assert work_off(worker_of(catalog, box.address)) > 0
        assert {letter["Message-ID"][1:8] for letter in box.letters} == {"EQ-1003"}
    work_off(worker_of(catalog, box.address))
    assert sorted(box.ids()) == emails(catalog)


# --- a mail server that is away ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("mood, error", [("stopped", "ConnectionRefusedError"), ("busy", "SMTP"), ("hangs", "SMTPServerDisconnected")])
def test_an_email_outage_does_not_stop_borrowing(catalog, box, mood, error, monkeypatch, long_pauses, record_property):
    """PRD, exceptions: lets borrowing carry on and sends messages later."""
    monkeypatch.setattr(worker, "PATIENCE", 0.2)
    box.mood, address = mood, "127.0.0.1:1" if mood == "stopped" else box.address
    one = worker_of(catalog, address)
    booked(catalog)
    work_off(one)
    catalog.clock.advance(at(9, 13) - FRIDAY_10AM)
    work_off(one)                                                       # reminders and deadlines go on, in the app
    assert ends(catalog)[1] == ("R-2", "Expired", "approval timed out")
    assert Counter(type for *_, type in notices(catalog))["Reminder: pickup is near"] == 2
    with catalog.desk("EQ-1001", OWNER) as desk:
        desk.clock.advance(timedelta(hours=1))
        desk.hand_over(OWNER, "R-1", "4821", "Good")
    waiting = [job for job in in_queue(catalog) if job["kind"] == "email"]
    record_property("meanwhile", f"loan {saved(catalog).loans[0].state}, notices in the app {len(notices(catalog))}, letters sent {len(box.letters)}")
    record_property("letters that wait", len(waiting))
    assert box.letters == [] and saved(catalog).loans[0].state is LoanState.ACTIVE
    [tried] = [job for job in waiting if job["tries"]]                  # one was enough to know. The others keep all their tries
    record_property("letters that tried", f"1, {tried['tries']} time")
    assert len(waiting) == 6 and tried["error"].startswith(error) and tried["tries"] == 1
    box.mood = "well"
    leases_end(catalog)
    work_off(worker_of(catalog, box.address))
    record_property("letters in the end", len(box.letters))
    assert sorted(box.ids()) == emails(catalog)                         # later, and each once


def test_while_the_mail_server_rests_letters_wait_and_looks_do_not(catalog, box, monkeypatch, tmp_path, record_property):
    monkeypatch.setattr(worker, "PATIENCE", 0.2)
    for code in ("EQ-1001", "EQ-1002", "EQ-1003"):
        booked(catalog, code)
    box.mood, one = "hangs", worker_of(catalog, box.address, log=Log(tmp_path / "w.log"))
    work_off(one)
    record_property("letters that tried", f"{box.calls} of {len(emails(catalog))}")
    assert box.calls == 1                                               # nine letters, in two shards
    one.breaker.again_at = 0
    work_off(one)
    assert box.calls == 2 and one.breaker.resting                       # after a rest, one letter tries
    catalog.clock.advance(at(9, 13) - FRIDAY_10AM)
    began = time.monotonic()
    work_off(one)
    assert ends(catalog)[1] == ("R-2", "Expired", "approval timed out") and time.monotonic() - began < 2 and box.calls == 2
    box.mood, one.breaker.again_at = "well", 0
    leases_end(catalog)
    work_off(one)
    came = Counter(box.ids())
    record_property("letters that came", len(came))
    record_property("twice", sum(n > 1 for n in came.values()))
    assert sorted(box.ids()) == emails(catalog) and not one.breaker.open
    said = [(line["event"], line["part"]) for line in read(tmp_path / "w.log") if line["event"] in ("opened", "closed")]
    assert said == [("opened", "mail"), ("closed", "mail")]


def test_a_letter_without_an_answer_is_sent_again(catalog, box, monkeypatch):
    """The other way to a second letter: the server has it, and we never hear so."""
    monkeypatch.setattr(worker, "PATIENCE", 0.2)
    with catalog.desk("EQ-1001") as desk:
        desk.request_later(BORROWER, at(9, 14), at(9, 17))
    box.mood = "deaf"
    work_off(worker_of(catalog, box.address))
    box.mood = "well"
    leases_end(catalog)
    work_off(worker_of(catalog, box.address))
    assert box.ids() == ["<EQ-1001.N-1@resourcehub.example>"] * 2


# --- a job that fails again and again ---------------------------------------------------------------------------------------------

def test_pauses_grow_and_are_not_all_the_same(catalog):
    booked(catalog)
    [email, *_] = in_queue(catalog)
    for tries, longest in [(1, 2), (2, 4), (5, 32), (11, 2048), (12, 3600), (39, 3600)]:
        found = []
        for _ in range(20):
            with catalog.shards.writing(1001) as db:
                db.execute("UPDATE jobs SET tries = %s", [tries])
            jobs.put_off(catalog.shards, email | {"tries": tries}, OSError())
            [row] = catalog.shards.ask_each("SELECT extract(epoch FROM try_after - now())::float AS s FROM jobs WHERE number = 1")
            found.append(row["s"])
        assert longest / 2 - 1 < min(found) and max(found) <= longest and max(found) - min(found) > longest / 20


def test_one_bad_job_does_not_block_the_others_and_is_given_up_in_the_end(catalog, box, capsys, long_pauses, record_property):
    """Nobody lives at Ben's address. After 40 tries his letter lies still, where a person can see it, and try it again."""
    booked(catalog)
    box.refused = {"p102@x"}
    one = worker_of(catalog, box.address)
    for tries in range(1, jobs.MOST_TRIES + 1):
        leases_end(catalog)
        work_off(one)
        assert {letter["To"] for letter in box.letters} == {"p101@x"} and len(box.letters) == 2 and not one.breaker.open
        [bad] = [job for job in in_queue(catalog) if job["kind"] == "email"]
        assert (bad["tries"], bad["error"]) == (tries, "SMTPRecipientsRefused")
        if tries == 3:
            jobs.show(catalog.shards)
            assert re.search(r"EQ-1001  email of N-2 +3 tries, again in \d+ s: SMTPRecipientsRefused", capsys.readouterr().out)
    leases_end(catalog)
    calls = box.calls
    assert work_off(one) == 0 and box.calls == calls
    jobs.show(catalog.shards)
    said = capsys.readouterr().out
    record_property("the tool says", said.strip().splitlines()[-1])
    record_property("other letters sent", len(box.letters))
    assert "shard 2: 1 items to look at, now or later. 1 emails to send. 1 jobs were tried before" in said
    assert "EQ-1001  email of N-2   40 tries, GIVEN UP: SMTPRecipientsRefused" in said and "p102" not in said
    box.refused = set()
    jobs.again(catalog.shards)
    work_off(one)
    record_property("sent after --again", len(box.letters) - 2)
    assert sorted(box.ids()) == emails(catalog)


def test_a_job_that_kills_every_worker_is_given_up_too(catalog):
    """The try is counted when it begins. Nobody is left to count it afterwards."""
    booked(catalog)
    shard, taken = catalog.shards.where[1], 0
    while jobs.take(shard, catalog.clock.now(), lease=0):
        taken += 1
    assert taken == 3 * jobs.MOST_TRIES


def test_a_change_of_the_item_gives_its_look_new_tries(catalog):
    booked(catalog)
    with catalog.shards.writing(1001) as db:
        db.execute("UPDATE jobs SET tries = 40, error = 'x' WHERE kind = 'look'")
    with catalog.desk("EQ-1001") as desk:
        desk.withdraw(OTHER, "R-2")
    [look] = [job for job in in_queue(catalog) if job["kind"] == "look"]
    assert (look["tries"], look["error"], look["due"]) == (0, None, at(9, 13))


def test_again_leaves_alone_what_a_worker_has_in_hand(catalog, capsys):
    booked(catalog)
    held = jobs.take(catalog.shards.where[1], catalog.clock.now())
    jobs.again(catalog.shards)
    assert [job["tries"] for job in in_queue(catalog) if job["number"] == held["number"]] == [1]


@pytest.mark.parametrize("program", ["worker.py", "main.py", "reader.py builder", "reader.py notifier", "reader.py workflow"])
def test_a_program_with_the_wrong_clock_does_not_start(new_url, tmp_path, program, record_property):
    """Without --demo it would take the time of the wall for the time of the demo. With it, it would turn real data into a demo."""
    def start(shards, *options):
        name, *which = program.split()
        done = subprocess.run([sys.executable, HERE.parent / name, *which, *options], cwd=tmp_path, capture_output=True, text=True, timeout=30,
                              env=os.environ | {"PEOPLE_URL": shards.people.url, "SHARD_URLS": " ".join(urls_of(shards.people.url)[1:])})
        return done.returncode, done.stderr
    demo, real = open_database(url := new_url()), open_database(new_url())
    demo_app(url)
    record_property("at a demo, without --demo", start(demo)[1].strip())
    assert start(demo) == (1, "This database holds a demo. Give the product one of its own.\n")
    Members(real.people, SystemClock()).sign_up("Dan", "dan@example.com", "a long password", "")
    assert start(real, "--demo") == (1, "This database holds real data. Give the demo one of its own.\n")
    assert real.people.ask("SELECT * FROM demo_clock") == []
