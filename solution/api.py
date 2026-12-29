"""The way in: HTTP requests become calls on the right desk, and answers become JSON."""
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, available_timezones

from fastapi import Cookie, Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, NaiveDatetime, StringConstraints, model_validator

import views
from cache import Recent
from catalog import Catalog
from clock import DemoClock, to_utc
from desk import LendingDesk, check_length
from members import Members
from models import (OPERATOR, Answer, Category, NotAllowed, NotFound, NotFree, NotSignedIn, NotUnderstood, Refused,
                    Reservation, ReservationKind, ReservationState, TooManyTries)
from notifications import Notifications
from sessions import SESSION_LENGTH, Sessions
from text import show_next
from views import STRANGER, Views

WEB = Path(__file__).parent / "web"
HOUR = timedelta(hours=1)

STATUS = {NotSignedIn: 401, NotAllowed: 403, NotFound: 404, NotUnderstood: 422, TooManyTries: 429}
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


class ReadUpTo(Body):
    up_to: Annotated[str, StringConstraints(pattern=r"^N-\d{1,12}$")]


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
RESERVATION_STEPS = {"approve": LendingDesk.approve, "decline": LendingDesk.decline,
                     "withdraw": LendingDesk.withdraw, "cancel": LendingDesk.cancel}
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


def make_app(catalog: Catalog, members: Members, sessions: Sessions, notifications: Notifications,
             recent: Recent, operator_key: str, demo_accounts: list[str] = []) -> FastAPI:
    app = FastAPI(title="ResourceHub", dependencies=[Depends(from_our_pages)], max_body_size=64 * 1024)
    show = Views(members)

    def signed_in(session: Annotated[str | None, Cookie()] = None) -> str:
        return sessions.member(session)

    def change(request: Request, who: Annotated[str, Depends(signed_in)], key: RequestKey) -> Change:
        return Change(who, key, f"{request.method} {request.url.path}")

    def operator(authorization: Annotated[str, Header()] = "") -> str:
        if not secrets.compare_digest(authorization.encode(), f"Bearer {operator_key}".encode()):
            raise NotSignedIn("That is not the operator's key.")
        return OPERATOR

    def operator_change(request: Request, who: Annotated[str, Depends(operator)], key: RequestKey) -> Change:
        return Change(who, key, f"{request.method} {request.url.path}")

    Who = Annotated[str, Depends(signed_in)]
    MemberChange = Annotated[Change, Depends(change)]
    OperatorChange = Annotated[Change, Depends(operator_change)]

    def decide(change: Change, code: str, body: Body | None, act: Callable[[LendingDesk], Any]) -> Response:
        """One change to one item. The key, the decision and its answer share one transaction."""
        asked = f"{change.what} {body.model_dump_json() if body else ''}"

        def answer() -> Answer:
            try:
                result = act(desk)
            except Refused as refusal:
                return refused(refusal, desk)               # no is an answer too, so it is kept as well
            if isinstance(result, Reservation):
                return Answer(200, json.dumps(show.reservation(desk, result, change.who)))
            return Answer(200, json.dumps(show.details(desk, change.who)))

        with catalog.desk(code) as desk:
            first = desk.once(change.who, change.key, asked, answer)
        return send(first)                  # the with block has ended, so everything is saved

    def each_desk(look: Callable[[LendingDesk], Any]) -> list:
        """Look at every item in turn, and keep what look finds."""
        found = []
        for code in catalog.codes():
            with catalog.look(code) as desk:
                if (seen := look(desk)) is not None:
                    found.append(seen)
        return found

    @app.exception_handler(Refused)
    def say_no(request: Request, refusal: Refused) -> Response:
        return send(refused(refusal))

    @app.exception_handler(RequestValidationError)
    def not_understood(request: Request, error: RequestValidationError) -> Response:
        first = error.errors()[0]
        return send(Answer(422, json.dumps({"refused": f"{first['loc'][-1]}: {first['msg']}."})))

    # --- accounts ---

    @app.post("/api/members")
    def sign_up(body: SignUp) -> dict:
        return views.account(members.sign_up(body.name, body.email, body.password, body.general_area))

    @app.post("/api/session")
    def sign_in(body: SignIn, request: Request, response: Response) -> dict:
        member = members.sign_in(body.email, body.password, request.client.host)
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
        recent.pages.forget_all()           # the pages of their items show their name and profile
        return views.account(member)

    # --- looking ---

    @app.get("/api/items")
    def search(who: Who, name: str = "", category: Category | None = None, area: str = "",
               start: NaiveDatetime | None = None, end: NaiveDatetime | None = None,
               available_now: bool = False) -> list[dict]:
        if not available_now and (start is None) != (end is None):
            raise NotUnderstood("Give a pickup time and a return time, or neither.")
        def fits(desk: LendingDesk) -> bool:
            item, zone = desk.item, desk.item.time_zone
            if (item.state == "Retired" or name.casefold() not in item.name.casefold()
                    or category not in (None, item.category) or area.casefold() not in item.general_area.casefold()):
                return False
            if available_now:
                now = desk.clock.now()
                until = to_utc(end.replace(tzinfo=zone)) if end else now + HOUR
                return now < until and desk.is_ready and desk.is_open_to_requests and desk.is_available(now, until)
            if start:
                period = to_utc(start.replace(tzinfo=zone)), to_utc(end.replace(tzinfo=zone))
                return (desk.clock.now() < period[0] < period[1] and desk.is_open_to_requests
                        and desk.is_available(*period))
            return True

        def look(desk: LendingDesk) -> tuple[str, dict] | None:
            return (desk.item.owner_id, show.item(desk, STRANGER)) if fits(desk) else None

        filters = name.casefold(), category, area.casefold(), start, end, available_now     # not who
        found = recent.searches.get(filters, lambda: each_desk(look))
        lines = [line | {"mine": owner == who} for owner, line in found]        # new lines: the kept ones stay as they are
        near = members.get(who).general_area.casefold()
        return sorted(lines, key=lambda line: line["general_area"].casefold() != near)      # nearby first

    @app.get("/api/items/{code}")
    def item(who: Who, code: str) -> dict:
        def page(reader: str) -> dict:
            with catalog.look(code) as desk:
                return show.details(desk, reader)

        if catalog.is_part_of(code, who):
            return page(who)                # their own records come from the file, and are never kept
        return recent.pages.get(code, lambda: page(STRANGER))

    @app.get("/api/items/{code}/free")
    def free(who: Who, code: str, end: NaiveDatetime, start: NaiveDatetime | None = None) -> dict:
        """Is this time free, and if not, what is the next one? Without a start it begins now."""
        with catalog.look(code) as desk:
            now = desk.clock.now()
            begin, until = read_period(desk, start, end)
            begin = begin or now
            if until <= begin:
                raise NotUnderstood("The end must be after the start.")
            check_length(begin, until)
            if not desk.is_open_to_requests:
                return {"free": False, "next_free": None}
            later = max(begin, now)
            next_free = desk.next_free(later, later + (until - begin))
            return {"free": later == begin and desk.is_available(begin, until),
                    "next_free": show.period(next_free, desk.item.time_zone)}

    @app.get("/api/items/{code}/activity")
    def item_activity(who: Who, code: str) -> list[dict]:
        with catalog.look(code) as desk:
            return show.activity(desk, who)[::-1]

    @app.get("/api/borrowing")
    def borrowing(who: Who) -> list[dict]:
        def look(desk: LendingDesk) -> dict | None:
            seen = show.details(desk, who)
            return seen if desk.item.owner_id != who and (seen["reservations"] or seen["loan"]) else None
        return each_desk(look)

    @app.get("/api/equipment")
    def equipment(who: Who) -> list[dict]:
        return each_desk(lambda desk: show.details(desk, who) if desk.item.owner_id == who else None)

    @app.get("/api/requests")
    def requests(who: Who) -> list[dict]:
        found = each_desk(lambda desk: show.records(desk, who) if desk.item.owner_id == who else None)
        waiting = [r for records in found for r in records["reservations"] if r["state"] == ReservationState.PENDING]
        return sorted(waiting, key=lambda r: r["approval_deadline"])

    @app.get("/api/activity")
    def activity(who: Who) -> dict:
        found = each_desk(lambda desk: {"past": show.past(desk, who), "entries": show.activity(desk, who)})
        entries = [entry for one in found for entry in one["entries"]]
        return {"past": [x for one in found for x in one["past"]],
                "entries": sorted(entries[::-1], key=lambda e: datetime.fromisoformat(e["at"]), reverse=True)}

    @app.get("/api/notifications")
    def notices(who: Who) -> dict:
        found = [views.notice(n) for n in notifications.of(who)]
        return {"unread": sum(not n["read"] for n in found), "notifications": found}

    @app.post("/api/notifications/read", status_code=204)
    def read_notices(who: Who, body: ReadUpTo) -> None:
        notifications.mark_read(who, body.up_to)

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
        def act(desk: LendingDesk) -> Reservation:
            start, end = read_period(desk, body.start, body.end)
            if body.kind is ReservationKind.BORROW_NOW:
                return desk.borrow_now(change.who, end)
            return desk.request_later(change.who, start, end)
        return decide(change, code, body, act)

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
    def disputes(who: Annotated[str, Depends(operator)]) -> list[dict]:
        return each_desk(show.dispute)

    @app.post("/api/items/{code}/settlement")
    def settle(change: OperatorChange, code: str, body: Settlement) -> Response:
        return decide(change, code, body, lambda desk: desk.settle(change.who, body.came_back))

    # --- only with --demo ---

    if isinstance(catalog.clock, DemoClock):
        @app.get("/api/demo")
        def demo() -> dict:
            return {"now": views.in_zone(catalog.clock.now(), ZoneInfo("America/Detroit")),
                    "accounts": demo_accounts}

        @app.post("/api/demo/wait")
        def wait(body: Wait) -> dict:
            catalog.clock.advance(timedelta(minutes=body.minutes))
            catalog.apply_deadlines()
            return demo()

    app.mount("/", Pages(directory=WEB, html=True))       # last, because it takes every other path
    return app


def read_period(desk: LendingDesk, start, end):
    """Times are typed on the clock of the item's zone, whatever zone the browser is in (BR-16)."""
    zone = desk.item.time_zone
    return tuple(t and to_utc(t.replace(tzinfo=zone)) for t in (start, end))


def find_step(steps: dict, name: str):
    if name not in steps:
        raise NotFound(f"There is no step {name}.")
    return steps[name]
