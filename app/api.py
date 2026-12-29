"""The way in: HTTP requests become calls on the right desk, and answers become JSON."""
import json
import os
import secrets
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, available_timezones

from fastapi import Cookie, Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from psycopg import DataError
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, NaiveDatetime, StringConstraints, model_validator

import views
from cache import Recent
from catalog import Catalog
from clock import DemoClock, to_utc
from database import Unreachable
from desk import LendingDesk, check_length, minute
from limit import Limit
from gather import AllLists, Found, Gathered
from lists import Filters, Page
from log import Log, mark, note, note_failure
from members import Members
from models import (MOST_BORROWINGS, OPERATOR, Answer, Category, NotAllowed, NotFound, NotFree, NotSignedIn, NotUnderstood, Refused,
                    Reservation, ReservationKind, ReservationState, TooBusy, TooManyTries, TooOften)
from notifications import Notifications
from read_views import first_fit, free_periods
from sessions import SESSION_LENGTH, Sessions
from storage import item_number
from text import show_next
from tracing import Tracing
from views import STRANGER, Views

WEB = Path(__file__).parent / "web"

STATUS = {NotSignedIn: 401, NotAllowed: 403, NotFound: 404, NotUnderstood: 422, TooManyTries: 429, TooOften: 429, TooBusy: 503}
SEARCHES_AT_ONCE = 5            # in one copy, of its 40 threads and 10 connections to each database. The rest is for everything else
STATE_OF_THINGS = 409           # every other refusal: the request is fine, and it does not fit right now


# --- what a request may contain ------------------------------------------------------

def known_zone(name: str) -> str:
    if name not in available_timezones():
        raise ValueError("write a time zone like America/Detroit")
    return name


Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[^@\s]+@[^@\s]+$", max_length=200)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=200)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")       # an unknown field is a mistake, so say so


class SignUp(Body):
    name: Line
    email: Email
    password: Password
    general_area: Line


class SignIn(Body):
    email: Line
    password: Annotated[str, StringConstraints(max_length=200)]


class ProfileEdit(Body):
    name: Line
    general_area: Line
    profile: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class Listing(Body):
    name: Line
    category: Category
    description: Text
    accessories: Annotated[list[Line], Field(max_length=50)]
    condition_notes: Text
    general_area: Line
    pickup_address: Line
    time_zone: Annotated[str, AfterValidator(known_zone)]


class ListingEdit(Body):                            # everything but the time zone; None means unchanged
    name: Line | None = None
    category: Category | None = None
    description: Text | None = None
    accessories: Annotated[list[Line], Field(max_length=50)] | None = None
    condition_notes: Text | None = None
    general_area: Line | None = None
    pickup_address: Line | None = None


class Period(Body):
    start: NaiveDatetime                            # 2027-01-09T14:00, on the clock where the item is
    end: NaiveDatetime


class Window(Period):
    weeks: int = 1


class NewReservation(Body):
    kind: ReservationKind
    end: NaiveDatetime
    start: NaiveDatetime | None = None              # borrow now starts now

    @model_validator(mode="after")
    def later_needs_a_start(self):
        if (self.kind is ReservationKind.BOOK_FOR_LATER) != (self.start is not None):
            raise ValueError("a request for later needs a start, and borrow now has none")
        return self


class Handover(Body):
    code: Line
    condition: Text
    without: list[Line] = []


class Inspection(Body):
    passed: bool
    condition: Text
    without: list[Line] = []


class Account(Body):
    account: Text


class Settlement(Body):
    came_back: bool


class Shown(Body):
    item: Line
    id: Annotated[str, StringConstraints(pattern=r"^N-[0-9]{1,9}$")]        # N-3 is counted per item, like R-3


class Read(Body):
    shown: Annotated[list[Shown], Field(max_length=1000)]


class Wait(Body):
    minutes: Annotated[int, Field(ge=1, le=60 * 24 * 60)]


# Steps that need nothing but the item.
ITEM_STEPS: dict[str, Callable[[LendingDesk, str], None]] = {
    "pause": lambda desk, who: desk.set_paused(who, True),
    "resume": lambda desk, who: desk.set_paused(who, False),
    "borrow-now-on": lambda desk, who: desk.set_borrow_now(who, True),
    "borrow-now-off": lambda desk, who: desk.set_borrow_now(who, False),
    "maintenance": LendingDesk.send_to_maintenance,
    "repaired": LendingDesk.mark_repaired,
    "found": LendingDesk.mark_found,
    "confirm-loss": LendingDesk.confirm_loss,
    "retire": LendingDesk.retire,
    "claim": LendingDesk.claim_return,
    "acknowledge": LendingDesk.acknowledge_return,
}
RESERVATION_STEPS = {"decline": LendingDesk.decline, "withdraw": LendingDesk.withdraw, "cancel": LendingDesk.cancel}
REPORTS = {"dispute": LendingDesk.dispute_return, "damage": LendingDesk.report_damage,
           "missing": LendingDesk.report_missing}


# --- answers ---------------------------------------------------------------------------

def send(answer: Answer) -> Response:
    return Response(answer.body, answer.status, media_type="application/json")


def refused(refusal: Refused, desk: LendingDesk | None = None) -> Answer:
    """The number is for programs, the sentence is for people."""
    status, body = STATUS.get(type(refusal), STATE_OF_THINGS), {"refused": str(refusal)}
    if isinstance(refusal, NotFree) and desk:
        zone = desk.item.time_zone
        body["refused"] += f" {show_next(refusal.next_free, zone)}"
        body["next_free"] = refusal.next_free and {
            "start": views.in_zone(refusal.next_free[0], zone), "end": views.in_zone(refusal.next_free[1], zone)}
    note("refused", kind=type(refusal).__name__, why=refusal.for_log)
    return Answer(status, json.dumps(body))


class Pages(StaticFiles):
    """The files of the page. A browser may keep them, but asks each time whether they are still the newest."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


# --- who is asking ---------------------------------------------------------------------------

def from_our_pages(request: Request) -> None:
    """A browser names the site that a request comes from. Refuse changes asked for by another one."""
    origin = request.headers.get("origin")
    if request.method != "GET" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise NotAllowed("This request comes from another site.")


@dataclass(frozen=True)
class Change:
    """A request to change something: who asks, and the key that names this one intention."""
    who: str
    key: str
    what: str           # POST /api/items/EQ-1001/reservations


RequestKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)]


After = Annotated[str | None, Query(max_length=100)]     # where a page begins: what the page before called next


PARTIAL = "X-Partial"       # this list lacks the items of a shard that does not answer. The page says so


def mind_the_gap(response: Response, found: Gathered | Found) -> None:
    if found.missing:
        response.headers[PARTIAL] = "yes"


def asked(change: Change, body: Body | None) -> str:
    return f"{change.what} {body.model_dump_json() if body else ''}"


def shown(page: Page, line: Callable[[Any], dict]) -> dict:
    return {"lines": [line(row) for row in page.lines], "next": page.next}


def make_app(catalog: Catalog, members: Members, sessions: Sessions, notifications: Notifications,
             lists: AllLists, recent: Recent, limit: Limit, operator_key: str, demo_accounts: list[str] = [],
             log: Log | None = None) -> Tracing:
    def counted(request: Request, session: Annotated[str | None, Cookie()] = None) -> str | None:
        """Who asks? Every request counts, for the member, or before sign-in for the address it comes from."""
        try:
            who = sessions.member(session)
        except NotSignedIn:
            who = None
        limit.count(who or visitor(request))
        return who

    places = threading.BoundedSemaphore(SEARCHES_AT_ONCE)

    def in_the_share() -> Iterator[None]:
        """Searches, Activity and Past can be slow, and no booking needs them. So they never have more than their share."""
        if not places.acquire(blocking=False):
            raise TooBusy("Many people are searching at this moment. Try again in a few seconds.")
        try:
            yield
        finally:
            places.release()

    share = [Depends(in_the_share)]
    app = FastAPI(title="ResourceHub", dependencies=[Depends(from_our_pages), Depends(counted)], max_body_size=64 * 1024)
    show = Views(members)

    def signed_in(who: Annotated[str | None, Depends(counted)]) -> str:
        if who is None:
            raise NotSignedIn("Sign in first.")
        note("member", who=who)
        return who

    def change(request: Request, who: Annotated[str, Depends(signed_in)], key: RequestKey) -> Change:
        return Change(who, key, f"{request.method} {request.url.path}")

    def operator(authorization: Annotated[str, Header()] = "") -> str:
        if not secrets.compare_digest(authorization.encode(), f"Bearer {operator_key}".encode()):
            raise NotSignedIn("That is not the operator's key.")
        note("member", who=OPERATOR)
        return OPERATOR

    def operator_change(request: Request, who: Annotated[str, Depends(operator)], key: RequestKey) -> Change:
        return Change(who, key, f"{request.method} {request.url.path}")

    Who = Annotated[str, Depends(signed_in)]
    MemberChange = Annotated[Change, Depends(change)]
    OperatorChange = Annotated[Change, Depends(operator_change)]

    def decide(change: Change, code: str, body: Body | None, act: Callable[[LendingDesk], Any], place: str | None = None) -> Response:
        """One change to one item. The key, the decision and its answer share one transaction."""
        def answer() -> Answer:
            try:
                result = act(desk)
            except Refused as refusal:
                return refused(refusal, desk)               # no is an answer too, so it is kept as well
            now = result if isinstance(result, Reservation) else desk.item
            note("decided", record=getattr(now, "id", code), state=now.state)
            if isinstance(result, Reservation):
                return Answer(200, json.dumps(show.reservation(desk, result, change.who)))
            return Answer(200, json.dumps(show.details(desk, change.who)))

        with catalog.desk(code, change.who) as desk:
            note("key", mark=mark(change.who, change.key), repeated=(change.who, change.key) in desk.first_results)
            first = desk.once(change.who, change.key, asked(change, body), answer)
        if place and place not in desk.places:      # it was not needed after all
            catalog.give_back(item_number(code), [place])
        return send(first)                  # the with block has ended, so everything is saved

    def confirm(change: Change, code: str, body: Body | None, borrower: str | None, act: Callable[[LendingDesk, str | None], Any]) -> Response:
        """A change that may confirm a reservation. First a place for the borrower, in people. Then the decision, in the shard."""
        place = borrower and catalog.places.claim(borrower, item_number(code), f"{change.who} {change.key}", asked(change, body))
        return decide(change, code, body, lambda desk: act(desk, place), place)

    def each_desk(codes: list[str], look: Callable[[LendingDesk], Any]) -> list:
        """Look at these items in turn, and keep what look finds."""
        found = []
        for code in codes:
            with catalog.look(code) as desk:
                if (seen := look(desk)) is not None:
                    found.append(seen)
        return found

    @app.exception_handler(Refused)
    def say_no(request: Request, refusal: Refused) -> Response:
        answer = send(refused(refusal))
        if isinstance(refusal, TooOften):
            answer.headers["Retry-After"] = str(refusal.wait)       # seconds
        return answer

    @app.exception_handler(RequestValidationError)
    def not_understood(request: Request, error: RequestValidationError) -> Response:
        first = error.errors()[0]
        field, typed = str(first["loc"][-1]), first["type"] == "extra_forbidden"      # a name that we did not give it
        return send(refused(NotUnderstood(f"{'{}' if typed else field}: {first['msg']}.", field if typed else None)))

    @app.exception_handler(DataError)
    def not_storable(request: Request, error: DataError) -> Response:
        """Postgres refuses some text that JSON allows, such as the character with the number 0."""
        return send(refused(NotUnderstood("That holds a character or a number that cannot be saved.")))

    @app.exception_handler(Unreachable)
    def no_database(request: Request, error: Unreachable) -> Response:
        """Not a no: perhaps it was saved, just before the connection broke. The same key will tell."""
        note_failure(error)
        return send(Answer(503, json.dumps({"refused": "ResourceHub cannot reach its data. Try again: nothing is done twice."})))

    # --- accounts ---

    @app.post("/api/members")
    def sign_up(body: SignUp) -> dict:
        return views.account(members.sign_up(body.name, body.email, body.password, body.general_area))

    @app.post("/api/session")
    def sign_in(body: SignIn, request: Request, response: Response) -> dict:
        member = members.sign_in(body.email, body.password, visitor(request))
        response.set_cookie("session", sessions.start(member.id), max_age=int(SESSION_LENGTH.total_seconds()),
                            httponly=True, samesite="lax")
        return views.account(member)

    @app.delete("/api/session", status_code=204)
    def sign_out(response: Response, session: Annotated[str | None, Cookie()] = None) -> None:
        sessions.end(session)
        response.delete_cookie("session")

    @app.get("/api/me")
    def me(who: Who) -> dict:
        return views.account(members.get(who))

    @app.patch("/api/me")
    def edit_profile(who: Who, body: ProfileEdit) -> dict:
        member = members.edit(who, **body.model_dump())
        recent.item_changed(*catalog.codes(owner=who))      # the pages of their items show their name and profile
        return views.account(member)

    # --- looking ---

    @app.get("/api/items", dependencies=share)
    def search(who: Who, response: Response, name: str = "", category: Category | None = None, area: str = "",
               start: NaiveDatetime | None = None, end: NaiveDatetime | None = None,
               available_now: bool = False, after: After = None) -> dict:
        if not available_now and (start is None) != (end is None):
            raise NotUnderstood("Give a pickup time and a return time, or neither.")
        filters = Filters(name.casefold(), category, area.casefold(), start, end, available_now)
        near = members.get(who).general_area.casefold()

        found = lists.search(who, filters, near, after)
        mind_the_gap(response, found)
        return {"lines": [line | {"mine": owner == who} for owner, line in found.lines], "next": found.next}

    @app.get("/api/items/{code}")
    def item(who: Who, code: str) -> dict:
        def page(reader: str) -> dict:
            with catalog.look(code) as desk:
                return show.details(desk, reader)

        if catalog.is_part_of(code, who):
            return page(who)                # their own records come from the database, and are never kept
        return recent.page(code, lambda: page(STRANGER))

    @app.get("/api/items/{code}/free")
    def free(who: Who, code: str, end: NaiveDatetime, start: NaiveDatetime | None = None) -> dict:
        """Is this time free, and if not, what is the next one? Without a start it begins now."""
        if ready := lists.free(who, code):
            zone, open_to_requests, periods = ready
        else:
            with catalog.look(code) as desk:
                zone, open_to_requests, periods = desk.item.time_zone, desk.is_open_to_requests, list(free_periods(desk, desk.clock.now()))
        now = catalog.clock.now()
        begin, until = to_utc(start.replace(tzinfo=zone)) if start else now, to_utc(end.replace(tzinfo=zone))
        if until <= begin:
            raise NotUnderstood("The end must be after the start.")
        check_length(begin, until)
        if not open_to_requests:
            return {"free": False, "next_free": None}
        later = max(begin, now)
        return {"free": later == begin and any(first <= begin and until <= last for first, last in periods),
                "next_free": show.period(first_fit(periods, later, minute(until) - minute(begin)), zone)}

    @app.get("/api/items/{code}/activity", dependencies=share)
    def item_activity(who: Who, response: Response, code: str, after: After = None) -> dict:
        catalog.must_exist(code)
        catalog.apply_deadlines(who)            # a deadline is in the history once it is saved
        page, found = lists.activity(who, code, after)
        mind_the_gap(response, found)
        return shown(page, views.entry)

    @app.get("/api/borrowing")
    def borrowing(who: Who, response: Response) -> list[dict]:
        def look(desk: LendingDesk) -> dict | None:
            seen = show.borrowing(desk, who)
            return seen if desk.item.owner_id != who and (seen["reservations"] or seen["loan"]) else None
        found = lists.borrowing(who, lambda codes: each_desk(codes, look))
        mind_the_gap(response, found)
        return found.lines

    @app.get("/api/places")
    def used_places(who: Who) -> dict:
        return {"used": catalog.places.used(who), "most": MOST_BORROWINGS}

    @app.get("/api/equipment")
    def equipment(who: Who, response: Response, after: After = None) -> dict:
        found = lists.equipment(who, after, lambda codes: each_desk(codes, lambda desk: show.equipment(desk, who)))
        mind_the_gap(response, found)
        return {"lines": found.lines, "next": found.next}

    @app.get("/api/requests")
    def requests(who: Who, response: Response) -> list[dict]:
        def look(codes: list[str]) -> list[dict]:
            waiting = [r for records in each_desk(codes, lambda desk: show.records(desk, who)) for r in records["reservations"] if r["state"] == ReservationState.PENDING]
            return sorted(waiting, key=lambda r: r["approval_deadline"])
        found = lists.requests(who, look)
        mind_the_gap(response, found)
        return found.lines

    @app.get("/api/activity", dependencies=share)
    def activity(who: Who, response: Response, after: After = None) -> dict:
        catalog.apply_deadlines(who)
        page, found = lists.activity(who, after=after)
        mind_the_gap(response, found)
        return shown(page, views.entry)

    @app.get("/api/past", dependencies=share)
    def past(who: Who, response: Response, after: After = None) -> dict:
        catalog.apply_deadlines(who)
        page, found = lists.past(who, after)
        mind_the_gap(response, found)
        return shown(page, views.past)

    @app.get("/api/notifications")
    def notices(who: Who, response: Response, after: After = None) -> dict:
        page, found = lists.notices(who, after)
        mind_the_gap(response, found)
        return {"unread": lists.unread(who)} | shown(page, views.notice)

    @app.post("/api/notifications/read", status_code=204)
    def read_notices(who: Who, body: Read) -> None:
        notifications.mark_read(who, [(one.item, int(one.id[2:])) for one in body.shown])

    # --- changing: every one of these carries a request key ---

    @app.post("/api/items")
    def list_item(change: MemberChange, body: Listing) -> dict:
        details = body.model_dump() | {"time_zone": ZoneInfo(body.time_zone)}
        return {"code": catalog.list_item(change.who, change.key, **details)}

    @app.patch("/api/items/{code}")
    def edit(change: MemberChange, code: str, body: ListingEdit) -> Response:
        return decide(change, code, body, lambda desk: desk.edit(change.who, **body.model_dump(exclude_none=True)))

    @app.post("/api/items/{code}/windows")
    def add_window(change: MemberChange, code: str, body: Window) -> Response:
        return decide(change, code, body, lambda desk: desk.add_window(
            change.who, *read_period(desk, body.start, body.end), weeks=body.weeks))

    @app.post("/api/items/{code}/blocks")
    def add_block(change: MemberChange, code: str, body: Period) -> Response:
        return decide(change, code, body, lambda desk: desk.add_block(
            change.who, *read_period(desk, body.start, body.end)))

    @app.delete("/api/items/{code}/calendar/{period_id}")
    def remove_period(change: MemberChange, code: str, period_id: str) -> Response:
        return decide(change, code, None, lambda desk: desk.remove_period(change.who, period_id))

    @app.post("/api/items/{code}/reservations")
    def reserve(change: MemberChange, code: str, body: NewReservation) -> Response:
        if body.kind is ReservationKind.BOOK_FOR_LATER:             # holds nothing, so it needs no place
            return decide(change, code, body, lambda desk: desk.request_later(change.who, *read_period(desk, body.start, body.end)))
        catalog.must_exist(code)
        return confirm(change, code, body, change.who, lambda desk, place: desk.borrow_now(change.who, read_period(desk, None, body.end)[1], place))

    @app.post("/api/items/{code}/reservations/{reservation_id}/approve")
    def approve(change: MemberChange, code: str, reservation_id: str) -> Response:
        borrower = catalog.waiting(code, reservation_id, owner=change.who)
        return confirm(change, code, None, borrower, lambda desk, place: desk.approve(change.who, reservation_id, place))

    @app.post("/api/items/{code}/reservations/{reservation_id}/handover")
    def hand_over(change: MemberChange, code: str, reservation_id: str, body: Handover) -> Response:
        return decide(change, code, body, lambda desk: desk.hand_over(
            change.who, reservation_id, body.code, body.condition, body.without))

    @app.post("/api/items/{code}/reservations/{reservation_id}/{step}")
    def reservation_step(change: MemberChange, code: str, reservation_id: str, step: str) -> Response:
        act = find_step(RESERVATION_STEPS, step)
        return decide(change, code, None, lambda desk: act(desk, change.who, reservation_id))

    @app.post("/api/items/{code}/inspection")
    def inspect(change: MemberChange, code: str, body: Inspection) -> Response:
        return decide(change, code, body, lambda desk: desk.inspect(
            change.who, body.passed, body.condition, body.without))

    @app.post("/api/items/{code}/reports/{kind}")
    def report(change: MemberChange, code: str, kind: str, body: Account) -> Response:
        act = find_step(REPORTS, kind)
        return decide(change, code, body, lambda desk: act(desk, change.who, body.account))

    @app.post("/api/items/{code}/issues/{issue_id}/account")
    def add_account(change: MemberChange, code: str, issue_id: str, body: Account) -> Response:
        return decide(change, code, body, lambda desk: desk.add_account(change.who, issue_id, body.account))

    @app.post("/api/items/{code}/steps/{step}")
    def item_step(change: MemberChange, code: str, step: str) -> Response:
        act = find_step(ITEM_STEPS, step)
        return decide(change, code, None, lambda desk: act(desk, change.who))

    # --- the operator, who has no screen: see settle.py ---

    @app.get("/api/disputes")
    def disputes(who: Annotated[str, Depends(operator)], response: Response) -> list[dict]:
        codes, found = lists.disputes()
        mind_the_gap(response, found)
        return each_desk(codes, show.dispute)

    @app.post("/api/items/{code}/settlement")
    def settle(change: OperatorChange, code: str, body: Settlement) -> Response:
        return decide(change, code, body, lambda desk: desk.settle(change.who, body.came_back))

    # --- only with JUMPS=on ---

    if isinstance(catalog.clock, DemoClock) and catalog.clock.jumps:
        @app.get("/api/demo")
        def demo() -> dict:
            now = catalog.clock.now()
            return {"now": views.in_zone(now, ZoneInfo("America/Detroit")), "ahead": (now - datetime.now(UTC)).total_seconds(),
                    "accounts": demo_accounts}

        @app.post("/api/demo/wait")
        def wait(body: Wait) -> dict:
            catalog.clock.advance(timedelta(minutes=body.minutes))          # and the workers find what is due now
            return demo()

    app.mount("/", Pages(directory=WEB, html=True))       # last, because it takes every other path
    words = {part for route in app.routes for part in route.path.split("/") if not part.startswith("{")}
    return Tracing(app, log, words | {*ITEM_STEPS, *RESERVATION_STEPS, *REPORTS, *os.listdir(WEB)})


def read_period(desk: LendingDesk, start, end):
    """Times are typed on the clock of the item's zone, whatever zone the browser is in (BR-16)."""
    zone = desk.item.time_zone
    return tuple(t and to_utc(t.replace(tzinfo=zone)) for t in (start, end))


def visitor(request: Request) -> str:
    """The address that somebody comes from. The door writes that header."""
    return request.headers.get("x-real-ip") or request.client.host


def find_step(steps: dict, name: str):
    if name not in steps:
        raise NotFound("There is no step {}.", typed=name)
    return steps[name]
