"""The real pages in a real browser, one browser context per person."""
import json
import os
import re
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest
from playwright.sync_api import expect, sync_playwright

import explain
from database import Unreachable
from events import Event
from helpers import in_shards, notifier_of, open_database, pass_on, urls_of, work_off, worker_of
from main import DEMO_PASSWORD
from models import TooBusy
from postbox import postbox
from read_views import ReadViews
from test_api import book
from test_replica import replicas_of
from twice import prepare, promised_twice
from web import APPS, SLOT, WINDOW, Person, demo_app, programs, running

PHONE, DESKTOP = {"width": 390, "height": 844}, {"width": 1280, "height": 900}
NASTY = '<img src=x onerror="document.title=\'hacked\'"> <b>drill</b>'


@pytest.fixture(scope="module")
def chrome():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                    args=["--no-sandbox", "--no-proxy-server"])
        yield browser
        browser.close()


@pytest.fixture
def open_browser(chrome, address):
    """A browser of one person's own: other cookies, and if asked another time zone and size.

    at is another server than the usual one. prepare gets the page before it opens anything.
    Whoever comes has the news of all that happened before. What happens later is told when the test calls pass_on."""
    contexts = []

    def open_one(name=None, at=address, prepare=lambda page: None, **settings):
        context = chrome.new_context(base_url=at, **settings)
        contexts.append(context)
        page = context.new_page()
        page.problems = []
        page.on("pageerror", lambda error: page.problems.append(str(error)))
        page.on("console", lambda message: "Content Security Policy" in message.text and page.problems.append(message.text))
        prepare(page)
        if app := APPS.get(at):
            pass_on(app.state.catalog)
        page.goto("/")
        if name:
            page.get_by_label("Email").first.fill(f"{name}@example.com")
            page.get_by_label("Password").first.fill(DEMO_PASSWORD)
            page.get_by_role("button", name="Sign in").click()
            expect(page.get_by_role("heading", name="Explore")).to_be_visible()
        return page
    yield open_one
    for context in contexts:
        context.close()


MENU = ["Explore", "My borrowing", "My equipment", "Incoming requests", "Notifications", "Activity", "Profile"]


def visit(page, name):
    menu = page.get_by_role("button", name="Menu")
    if name in MENU and menu.is_visible():                      # on a phone the navigation is folded
        menu.click()
    page.get_by_role("link", name=name).first.click()


def show(page, screen):
    """Opens a screen by its address, and waits until it is the one that is drawn. The old one stands there until then."""
    page.evaluate("document.querySelector('h1').className = 'old'")
    page.goto(f"/#/{screen}")
    page.locator("main:not([aria-busy]) h1:not(.old)").wait_for()


def press(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def agree(page, name):
    """Presses the red button of the question that is open."""
    page.get_by_role("alertdialog").get_by_role("button", name=name, exact=True).click()


def says(page, text):
    expect(page.locator("#message")).to_have_text(re.compile(text))


def shot(page, name, full_page=True):
    """A picture of the page for the saved results. Without run.py it does nothing."""
    if folder := os.environ.get("SCREENS"):
        page.mouse.move(0, 0)                                   # so that nothing looks as if the mouse were on it
        page.wait_for_timeout(250)
        page.screenshot(path=f"{folder}/{name}.png", full_page=full_page)


def fill(page, button, **fields):
    form = page.locator("form").filter(has=page.get_by_role("button", name=button, exact=True))
    for name, value in fields.items():
        place = form.locator(f"[name={name}]")
        place.set_checked(value) if isinstance(value, bool) else place.fill(value)
    form.get_by_role("button", name=button, exact=True).click()


def choose(page, day, start, end):
    """Presses a day such as "Saturday, January 9" in the calendar of Reserve, and fills the two times."""
    button = page.get_by_role("button", name=re.compile(f"^{day}, "))
    page.get_by_role("button", name="Next month").wait_for()
    while not button.count():
        press(page, "Next month")
    button.click()
    form = page.locator("form").filter(has=page.get_by_role("button", name="Send request"))
    form.locator("[name=start]").fill(start)
    form.locator("[name=end]").fill(end)


def test_an_owner_and_a_borrower_complete_a_loan_in_two_browsers(open_browser, app, record_property):
    ana = open_browser("ana", viewport=DESKTOP)
    ben = open_browser("ben", viewport=PHONE, timezone_id="Asia/Tokyo")     # a browser far from the item

    visit(ana, "My equipment")
    visit(ana, "Manage")
    fill(ana, "Add window", start="2027-01-09T09:00", end="2027-01-09T18:00")
    says(ana, "The window is open")

    visit(ben, "Cordless power drill")
    expect(ben.get_by_text("Saturday, January 9: free 9:00 AM to 6:00 PM.")).to_be_visible()
    visit(ben, "Reserve")
    choose(ben, "Saturday, January 9", "14:00", "17:00")
    press(ben, "Send request")
    says(ben, "R-1 is Pending")
    a_moment_later = lambda: pass_on(app.state.catalog)         # what the announcer and the notifier do
    a_moment_later()
    shot(ben, "loan-1-request-sent-phone")

    visit(ana, "Incoming requests")
    expect(ana.get_by_role("heading", name="Ben")).to_be_visible()
    shot(ana, "loan-2-request-waits-desktop")
    press(ana, "Approve")
    says(ana, "R-1 is Confirmed")
    a_moment_later()

    for _ in range(28):                                         # to 2 PM on Saturday
        ana.request.post("/api/demo/wait", data={"minutes": 60})
    ana.request.post("/api/demo/wait", data={"minutes": 10})
    work_off(worker_of(app.state.catalog))                      # nobody opened the drill in all that time

    visit(ben, "Notifications")
    expect(ben.get_by_text("Reminder: pickup is near")).to_be_visible()
    expect(ben.get_by_text("Reservation confirmed")).to_be_visible()
    visit(ben, "My borrowing")
    expect(ben.get_by_text("12 Example Street")).to_be_visible()
    assert "true" not in ben.locator("main").inner_text()
    code = ben.locator(".bigcode").inner_text()
    record_property("the code Ben reads", code)
    record_property("the time Ben reads in Tokyo", ben.locator("dl.facts dd").first.inner_text())
    assert code == "4821"
    expect(ben.locator("dl.facts dd").first).to_have_text("Sat, Jan 9, 2027, 2:00 PM. Collect it by 2:30 PM")
    visit(ben, "Pickup and return")
    expect(ben.get_by_text("Pickup is open.")).to_be_visible()
    shot(ben, "loan-3-code-phone")

    visit(ana, "Notifications")
    expect(ana.locator(".list > li").filter(has_text="Ben asks for")).to_contain_text("Fri, Jan 8, 2027, 10:00 AM")
    visit(ana, "My equipment")
    visit(ana, "Manage")
    visit(ana, "Pickup and return")
    expect(ana.get_by_role("heading", name="Hand over to Ben")).to_be_visible()
    shot(ana, "loan-4-hand-over-desktop")
    ana.get_by_label("charger").uncheck()
    fill(ana, "Hand over", code=code, condition="Good")         # Ben reads it to Ana in person
    says(ana, "Handed over. Ben has it now. EQ-1001 is On loan.")
    a_moment_later()
    expect(ana.get_by_role("heading", name="With Ben until Sat, Jan 9, 2027, 5:00 PM")).to_be_visible()
    expect(ana.locator(".head .chip")).to_have_text("Active")
    expect(ana.get_by_role("heading", name="Loan L-1")).to_be_visible()
    expect(ana.locator("aside")).to_contain_text("Accessoriestwo batteriesNot recordedcharger")

    ben.reload()
    expect(ben.get_by_role("heading", name="Due Sat, Jan 9, 2027, 5:00 PM")).to_be_visible()
    expect(ben.locator("aside")).to_contain_text("12 Example Street, Ann Arbor")          # where it has to go back to
    shot(ben, "loan-5-on-loan-phone")

    ana.request.post("/api/demo/wait", data={"minutes": 170})
    ben.reload()
    expect(ben.locator(".head .chip")).to_have_text("Overdue")
    press(ben, "It is back")
    says(ben, "EQ-1001 is On loan")
    a_moment_later()
    ana.reload()
    expect(ana.get_by_role("heading", name="Is it back?")).to_be_visible()
    shot(ana, "loan-6-is-it-back-desktop")
    press(ana, "Acknowledge the return")
    says(ana, "EQ-1001 is Awaiting inspection")
    a_moment_later()
    shot(ana, "loan-7-inspect-desktop")
    fill(ana, "Pass: release it", condition="Clean")
    says(ana, "Passed. EQ-1001 is In service and ready.")

    ben.reload()
    expect(ben.get_by_role("heading", name="Return acknowledged")).to_be_visible()
    shot(ben, "loan-8-returned-phone")
    visit(ben, "Activity")
    past = ben.locator(".list").first.locator("li")
    expect(past).to_contain_text("EQ-1001 · L-1")
    expect(past).to_contain_text("You borrowed it.")
    expect(past.locator(".chip")).to_have_text("Returned")
    record_property("the loan at the end", past.locator(".chip").inner_text())
    visit(ben, "Notifications")
    expect(ben.get_by_text("Loan returned")).to_be_visible()
    press(ben, "Mark these as read")
    expect(ben.locator("#to-notifications")).to_have_text("Notifications")
    record_property("script errors", len(ana.problems + ben.problems))
    assert ana.problems == ben.problems == []


SCREENS = ["explore", "item/EQ-1001", "reserve/EQ-1001", "borrowing", "equipment", "manage/EQ-1001", "new",
           "edit/EQ-1001", "requests", "pickup/EQ-1001", "notifications", "activity", "profile"]


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_every_screen_is_usable(open_browser, people, size, record_property):                           # QR-07
    """Nothing is wider than the screen, and everything to press is big enough for a finger."""
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations",
             {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"})
    ben.post("/api/items/EQ-1002/windows", {"start": "2027-01-08T08:00", "end": "2027-01-09T18:00"})
    ben.post("/api/items/EQ-1002/steps/borrow-now-on")
    for start, end in (("09T10:00", "09T12:00"), ("08T14:00", "08T16:00"), ("09T14:00", "09T16:00")):
        ana.post("/api/items/EQ-1002/reservations", {"kind": "Book for later", "start": f"2027-01-{start}", "end": f"2027-01-{end}"})
    ben.post("/api/items/EQ-1002/reservations/R-1/approve")     # so that Ana has something of each kind: one Confirmed,
    ana.post("/api/items/EQ-1002/reservations/R-2/withdraw")    # one that is over, and one Pending
    name = "phone" if size == PHONE else "desktop"
    stranger = open_browser(viewport=size)
    expect(stranger.get_by_role("heading", name="Sign in")).to_be_visible()
    shot(stranger, f"sign-in-{name}")
    page, count = open_browser("ana", viewport=size, timezone_id="America/Detroit"), dict.fromkeys(("screens", "wider than the window", "lower than 40 px"), 0)

    def measure(screen):
        count["screens"] += 1
        wide = page.evaluate("document.documentElement.scrollWidth > innerWidth")
        count["wider than the window"] += wide
        assert not wide, screen
        small = page.evaluate("""[...document.querySelectorAll('button, .btn, #nav a, summary, '
                + 'main input:not([type=checkbox]), main select, main textarea')]
            .filter(e => e.checkVisibility() && e.getBoundingClientRect().height < 40).length""")
        count["lower than 40 px"] += small
        assert small == 0, screen

    for screen in [*SCREENS, "reserve/EQ-1002/now"]:            # Ana cannot reserve her own drill, so also Ben's tent
        show(page, screen)
        assert "No answer" not in page.locator("main").inner_text()
        if screen in ("borrowing", "reserve/EQ-1002/now"):
            expect(page.get_by_text(re.compile("1 of 3 places used|2 of 3 places free"))).to_be_visible()
        measure(screen)
        if screen != "reserve/EQ-1001":                         # the picture of Reserve is the one that can be used
            shot(page, f"{screen.split('/')[0]}-{name}")
    code = list_in_state(ana, ben, "Missing")
    ana.post(f"/api/items/{code}/steps/found")
    show(page, f"pickup/{code}")
    page.get_by_text("Settled reports (1)").click()
    measure("a settled report")
    ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-16T09:00", "end": "2027-01-16T18:00", "weeks": 6})
    show(page, "manage/EQ-1001")
    page.get_by_text("Show 2 more").click()
    measure("a long list of windows")
    press(page, "Retire item")
    expect(page.get_by_role("alertdialog")).to_be_visible()
    measure("the question")
    page.keyboard.press("Escape")
    if size == PHONE:
        page.get_by_role("button", name="Menu").click()
        measure("the menu")
        page.goto("/#/explore")
        page.locator(".search summary").click()
        measure("the open search")
    for what, number in count.items():
        record_property(what, number)
    assert page.problems == []


def test_show_more_adds_the_next_page_below(open_browser, people):                        # FR-11
    """25 tents: 20 lines, and the rest after one press. A tent listed in between is there once."""
    ana, ben, cal = people
    tent = {"name": "Tent", "category": "Camping and outdoor gear", "description": "x", "accessories": [],
            "condition_notes": "x", "general_area": "Ann Arbor, MI", "pickup_address": "x", "time_zone": "America/Detroit"}
    for _ in range(25):
        assert ana.post("/api/items", tent).status_code == 200
    cal.get("/api/items")                               # a moment passes, and the views have them
    page = open_browser("cal")
    lines, codes = page.locator(".list > li"), lambda: page.locator(".list .code").all_inner_texts()
    expect(lines).to_have_count(20)
    first = codes()
    ana.post("/api/items", tent), cal.get("/api/items")
    page.get_by_role("button", name="Show more").click()
    expect(lines).to_have_count(28)                     # 2 at the start, 25, and the one listed just now
    assert codes()[:20] == first and codes() == [f"EQ-{1001 + n}" for n in range(28)]
    expect(page.get_by_role("button", name="Show more")).to_be_hidden()

    mine = open_browser("ana")
    visit(mine, "My equipment")
    expect(mine.get_by_role("heading", name="My equipment")).to_be_visible()
    equipment = mine.locator("main h2 a")
    expect(equipment).to_have_count(20)
    assert "Tent" in equipment.first.inner_text()       # the newest first
    mine.get_by_role("button", name="Show more").click()
    expect(equipment).to_have_count(27)
    visit(mine, "Activity")
    mine.get_by_role("button", name="Show more").click()
    expect(mine.locator("main li")).to_have_count(28)   # one window, and 27 times listed
    assert page.problems == mine.problems == []


THING = {"name": "Tent", "category": "Camping and outdoor gear", "description": "x", "accessories": [], "condition_notes": "x",
         "general_area": "Ann Arbor, MI", "pickup_address": "x", "time_zone": "America/Detroit"}


def list_items(person, number):
    """New tents, after the two items of the demo. Returns their codes."""
    return [person.post("/api/items", THING).json()["code"] for _ in range(number)]


ROWS = ".list > li"
FOCUSED_ROW = "[...document.querySelectorAll('.list > li')].indexOf(document.activeElement) + 1"        # 0 is no line
TOP_OF = "number => document.querySelectorAll('.list > li')[number - 1].getBoundingClientRect().top"
IN_VIEW = """element => { const { top, bottom } = element.getBoundingClientRect();
                          return document.contains(element) && top >= 0 && bottom < innerHeight + 1; }"""      # a scroll ends on a whole pixel


def codes_on(page):
    return page.locator(".list .code").all_inner_texts()


def test_two_quick_presses_bring_one_page(open_browser, people, record_property):
    """The place of the next page changes only when an answer has come. Two presses before that would ask for the same page."""
    ana, ben, cal = people
    list_items(ana, 45)
    page, asked = open_browser("cal", viewport=PHONE), []
    page.on("request", lambda request: "after=" in request.url and asked.append(request.url))
    more = page.get_by_role("button", name="Show more")
    more.evaluate("button => { button.click(); button.click(); }")
    expect(page.locator(ROWS).nth(39)).to_be_visible()
    page.wait_for_load_state("networkidle")
    codes = codes_on(page)
    record_property("lines", len(codes))
    record_property("different", len(set(codes)))
    assert len(codes) == len(set(codes)) == 40 and len(asked) == 1
    more.dblclick()                                             # and with a mouse, which needs a moment for the second press
    expect(more).to_be_hidden()
    assert codes_on(page) == [f"EQ-{1001 + n}" for n in range(47)]
    assert page.problems == []


def test_a_page_that_does_not_come_is_said_beside_the_button(open_browser, people, record_property):
    """Without an answer everything stays, and the keyboard goes on where the reader is."""
    ana, ben, cal = people
    list_items(ana, 45)
    page = open_browser("cal", viewport=PHONE)
    rows, more, wrong = page.locator(ROWS), page.get_by_role("button", name="Show more"), page.locator("main [role=alert] .msg")
    more.scroll_into_view_if_needed()                           # at the lower edge, so the message has no room below the list
    page.route("**/api/items?*", lambda route: route.abort())
    more.focus()
    page.keyboard.press("Enter")
    expect(wrong).to_have_text(re.compile('^More lines could not be loaded. Press "Show more" to try again. Request [0-9a-f]{16}$'))
    record_property("message in view", in_view := wrong.evaluate(IN_VIEW))
    assert in_view and more.evaluate(IN_VIEW)
    expect(rows).to_have_count(20)
    expect(more).to_be_focused()
    expect(page.locator("#message")).to_be_empty()              # nothing is said far above

    page.unroute("**/api/items?*")
    before = page.evaluate(TOP_OF, 20)
    page.keyboard.press("Enter")                                # the same button, and the same page
    expect(rows).to_have_count(40)
    record_property("moved in px", moved := page.evaluate(TOP_OF, 20) - before)
    assert moved == 0 and page.evaluate(FOCUSED_ROW) == 21
    expect(wrong).to_have_count(0)
    page.keyboard.press("Tab")
    expect(rows.nth(20).get_by_role("link").first).to_be_focused()                  # the Tab key goes on from there

    page.route("**/api/items?*", lambda route: route.fulfill(status=422, json={"refused": "That is not a place in this list."}))
    more.click()
    expect(wrong).to_have_text(re.compile("^More lines could not be loaded. That is not a place in this list. Request [0-9a-f]{16}$"))     # the server's own words
    page.unroute("**/api/items?*")
    more.click()
    expect(rows).to_have_count(47)
    expect(more).to_be_hidden()
    assert page.evaluate(FOCUSED_ROW) == 41                     # the button is gone, and the keyboard is not at the top
    assert codes_on(page) == [f"EQ-{1001 + n}" for n in range(47)]
    assert page.problems == []


def test_a_reader_who_went_on_is_not_called_back(open_browser, people):
    """The next lines take their time, and meanwhile somebody goes to the search. The focus must stay there."""
    ana, ben, cal = people
    list_items(ana, 25)
    page, held = open_browser("cal"), []
    page.route("**/api/items?*", held.append)
    press(page, "Show more")
    page.get_by_label("Name").focus()
    held[0].continue_()
    expect(page.locator(ROWS)).to_have_count(27)
    expect(page.get_by_label("Name")).to_be_focused()


def test_a_person_walks_to_the_end_while_items_change(open_browser, app, people, record_property):                    # FR-11
    """60 items, and Cal presses until the button is gone. Before the first two presses Ana lists one, retires one that was shown and one that was not, and moves one."""
    ana, ben, cal = people
    codes = ["EQ-1001", "EQ-1002", *list_items(ana, 58)]
    page = open_browser("cal", viewport=PHONE)
    rows, more = page.locator(ROWS), page.get_by_role("button", name="Show more")
    expect(rows).to_have_count(20)
    presses, became, changes = 0, {}, [(4, 30, 7), (11, 50, 55)]        # number 7 is moved after it was shown, number 55 before
    while more.is_visible():
        if changes:
            shown, ahead, moved = changes.pop(0)
            [new] = list_items(ana, 1)
            for n in (shown, ahead):
                assert ana.post(f"/api/items/{codes[n]}/steps/retire").status_code == 200
            assert ana.send("PATCH", f"/api/items/{codes[moved]}", {"general_area": "Chicago, IL"}).status_code == 200
            pass_on(app.state.catalog)                          # a moment passes, and the views have it
            became |= {new: "listed", codes[shown]: "retired after it was shown", codes[ahead]: "retired before it was shown",
                       codes[moved]: "moved after it was shown" if moved < 20 else "moved before it was shown"}
        count = rows.count()
        more.click()
        presses += 1
        expect(rows.nth(count)).to_be_visible()
    lines = codes_on(page)
    times = {code: lines.count(code) for code in [*codes, *became]}
    untouched = [code for code in codes if code not in became]
    record_property("presses", presses)
    record_property("lines on the screen", len(lines))
    record_property("items that nobody touched", len(untouched))
    record_property("of these missing", missing := sum(times[code] == 0 for code in untouched))
    record_property("of these twice", twice := sum(times[code] > 1 for code in untouched))
    record_property("what became of each changed item", "; ".join(f"{code}, {what}: {times[code]} times" for code, what in became.items()))
    assert (missing, twice, len(untouched), presses) == (0, 0, 54, 3)
    assert set(lines) <= times.keys()
    assert {what: times[code] for code, what in became.items()} == {
        "listed": 1, "retired after it was shown": 1, "retired before it was shown": 0,
        "moved after it was shown": 2, "moved before it was shown": 1}
    assert page.problems == []


def test_back_leads_to_the_same_place(open_browser, people, record_property):
    ana, ben, cal = people
    list_items(ana, 46)
    page, asked = open_browser("cal", viewport=PHONE), []
    show(page, "explore")
    page.locator(".search summary").click()
    fill(page, "Search", name="tent")
    rows, more, name = page.locator(ROWS), page.get_by_role("button", name="Show more"), page.locator("[name=name]")
    expect(page.locator(".search summary")).to_contain_text("tent")
    more.click()
    expect(rows).to_have_count(40)
    chosen = rows.nth(35).get_by_role("link").first
    chosen.scroll_into_view_if_needed()
    codes, y = codes_on(page), page.evaluate("scrollY")
    chosen.click()
    expect(page.get_by_role("heading", name="About this item")).to_be_visible()
    assert page.evaluate("scrollY") == 0
    page.evaluate("scrollTo(0, 300)")                           # where the reader was on the item says nothing about the list
    page.on("request", lambda request: "/api/" in request.url and asked.append(request.url))
    page.go_back()
    expect(rows).to_have_count(40)
    record_property("lines after Back", rows.count())
    record_property("moved in px", moved := page.evaluate("scrollY") - y)
    assert codes_on(page) == codes and y > 2000 and moved == 0 and asked == []
    expect(chosen).to_be_focused()
    expect(name).to_have_value("tent")
    expect(page.locator(".search summary")).to_contain_text("tent")
    page.evaluate("scrollTo(0, 1000)")                          # another place, then forward to the item and back again
    page.go_forward()
    expect(page.get_by_role("heading", name="About this item")).to_be_visible()
    page.go_back()
    expect(rows).to_have_count(40)
    assert page.evaluate("scrollY") == 1000
    more.click()                                                # and it goes on from there
    expect(rows).to_have_count(47)
    assert len(set(codes_on(page))) == 47

    visit(page, "Explore")                                      # the address is the same, and still it is a new list
    expect(rows).to_have_count(20)
    expect(name).to_have_value("")
    expect(page.get_by_role("heading", name="Explore")).to_be_focused()
    more.click()
    expect(rows).to_have_count(40)
    press(page, "+1 day")
    expect(rows).to_have_count(20)
    page.route("**/api/items?*", lambda route: route.abort())
    press(page, "+1 day")                                       # a new list that does not come must not bring the old one back
    expect(page.get_by_role("heading", name="This page did not load.")).to_be_visible()
    page.unroute("**/api/items?*")
    asked.clear()
    press(page, "Try again")
    expect(rows).to_have_count(20)
    assert any("/api/items?" in url for url in asked)

    show(page, "profile")
    press(page, "Sign out")
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.go_back()
    page.wait_for_timeout(300)
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    assert rows.count() == 0 and page.problems == []


def test_back_does_not_show_another_search(open_browser, people):
    """Two steps of the history belong to Explore. The older one must not get the list of the newer one."""
    ana, ben, cal = people
    page = open_browser("cal")
    names = page.locator("main h2 a")
    fill(page, "Search", name="tent")
    expect(names).to_have_text(["Four-person tent"])
    visit(page, "Four-person tent")
    expect(page.get_by_role("heading", name="About this item")).to_be_visible()
    visit(page, "Explore")
    fill(page, "Search", name="drill")
    expect(names).to_have_text(["Cordless power drill"])
    visit(page, "Cordless power drill")
    expect(page.get_by_role("heading", name="Cordless power drill")).to_be_visible()
    page.go_back()
    expect(names).to_have_text(["Cordless power drill"])        # the search that led there
    page.go_back()
    expect(page.get_by_role("heading", name="Four-person tent")).to_be_visible()
    page.go_back()
    expect(names).to_have_count(2)                              # a new list, because only one is kept
    expect(page.get_by_label("Name")).to_have_value("")
    assert page.problems == []


def test_every_long_list_goes_on(open_browser, people):
    """Notifications, both parts of Activity, and the history of an item. Each has a button of its own."""
    ana, ben, cal = people
    for _ in range(25):
        r = ben.post("/api/items/EQ-1001/reservations", SLOT).json()["id"]
        assert ben.post(f"/api/items/EQ-1001/reservations/{r}/withdraw").status_code == 200
    page = open_browser("ana", viewport=PHONE)
    more, count = page.get_by_role("button", name="Show more"), lambda place, number: expect(page.locator(place)).to_have_count(number)
    show(page, "notifications")
    for number in (20, 40, 50):
        count(ROWS, number)
        assert more.is_visible() == (number < 50)
        if number < 50:
            more.click()
    assert page.locator("#to-notifications").inner_text().split() == ["Notifications", "50", "unread"]
    show(page, "activity")
    past, log = ROWS.replace(".list", ".list:not(.log)"), ".log > li"
    count(past, 20), count(log, 20), expect(more).to_have_count(2)
    more.first.click()                                          # the first button brings past lending, and nothing else
    count(past, 25), count(log, 20), expect(more).to_have_count(1)
    more.click()
    count(log, 40), count(past, 25)
    show(page, "activity/EQ-1001")
    count(log, 20)
    more.click(), count(log, 40)
    more.click(), count(log, 52)                                # listed, one window, and 25 times two
    expect(more).to_be_hidden()
    assert page.problems == []


def test_what_ended_last_is_found_or_left_out(open_browser, people, record_property):
    """The history of the item says what ended last. The past list has the rest, but only its first page is read."""
    ana, ben, cal = people
    at, tent = "/api/items/EQ-1001", "/api/items/EQ-1002"
    assert ana.post(at + "/windows", {"start": "2027-01-29T08:00", "end": "2027-01-29T18:00"}).status_code == 200
    ben.post(at + "/reservations", SLOT | {"start": "2027-01-29T10:00", "end": "2027-01-29T11:00"})
    ben.post(at + "/reservations/R-1/withdraw")                 # it ended first, and it would have begun last
    ben.post(at + "/reservations", SLOT)
    ana.post(at + "/reservations/R-2/approve")
    ana.wait(29 * 60)
    page, asked = open_browser("ben", viewport=PHONE), []
    page.on("request", lambda request: "/api/past" in request.url and asked.append(request.url))
    show(page, "pickup/EQ-1001")
    for _ in range(2):
        expect(page.locator(".box.strong")).to_contain_text("Expired: pickup missed")
        expect(page.locator(".box.strong")).to_contain_text("It was not collected by Sat, Jan 9, 2027, 2:30 PM.")
        expect(page.locator("aside")).to_contain_text("Collect by2:30 PM")
        page.reload()
    record_property("with a missed pickup Ben reads", page.locator(".box.strong h2").inner_text())

    another = list_items(ana, 1)[0]
    assert ana.post(f"/api/items/{another}/windows", {"start": "2027-01-28T08:00", "end": "2027-01-28T18:00"}).status_code == 200
    for n in range(21):
        r = ben.post(f"/api/items/{another}/reservations", SLOT | {"start": "2027-01-28T10:00", "end": "2027-01-28T11:00"}).json()
        assert ben.post(f"/api/items/{another}/reservations/{r['id']}/withdraw").status_code == 200
    first = ben.get("/api/past").json()["lines"]
    assert [x["id"] for x in first if x["item"] == "EQ-1001"] == ["R-1"]            # the older one is there, the last one is not
    show(page, "explore")
    show(page, "pickup/EQ-1001")
    expect(page.get_by_text("You have no reservation or loan of this item.")).to_be_visible()
    expect(page.locator("main .msg")).to_contain_text("The last one, R-2, has ended. The history says how")
    assert "R-1" not in page.locator("main").inner_text() and page.locator(".box.strong").count() == 0
    record_property("with 21 later ones Ben reads", page.locator("main .msg").inner_text())

    lent = list_items(ana, 1)[0]                                # Cal borrows it, and his past list is short
    ana.post(f"/api/items/{lent}/windows", {"start": "2027-01-09T14:00", "end": "2027-01-10T18:00"})
    ana.post(f"/api/items/{lent}/steps/borrow-now-on")
    code = cal.post(f"/api/items/{lent}/reservations", {"kind": "Borrow now", "end": "2027-01-09T20:00"}).json()["pickup_code"]
    assert ana.post(f"/api/items/{lent}/reservations/R-1/handover", {"code": code, "condition": "Good"}).status_code == 200
    ana.wait(60)
    ana.post(f"/api/items/{lent}/steps/acknowledge")
    ana.post(f"/api/items/{lent}/inspection", {"passed": True, "condition": "Clean"})
    assert cal.get(f"/api/items/{lent}/activity").json()["lines"][0]["what"] == "freed the rest of its slot"
    page = open_browser("cal")
    page.on("request", lambda request: "/api/past" in request.url and asked.append(request.url))
    show(page, f"pickup/{lent}")
    expect(page.get_by_role("heading", name="Return acknowledged")).to_be_visible()
    expect(page.locator("aside")).to_contain_text("Picked upSat, Jan 9, 2027, 3:00 PMDue backSat, Jan 9, 2027, 8:00 PMClosedSat, Jan 9, 2027, 4:00 PM")
    record_property("after a passed inspection Cal reads", page.locator(".box.strong h2").inner_text())
    asked.clear()
    show(page, "pickup/EQ-1001")                                # Cal never asked for the drill
    expect(page.get_by_text("You have no reservation or loan of this item.")).to_be_visible()
    assert asked == [] and page.problems == []


def test_what_people_write_is_shown_as_text(open_browser, people, record_property):
    ana, ben, cal = people
    ana.send("PATCH", "/api/items/EQ-1001", {"name": NASTY, "description": NASTY})
    for page in (open_browser("ana"), open_browser("ben")):
        for screen in SCREENS:
            show(page, screen)
            assert page.locator("img").count() == 0 and page.title() == "ResourceHub", screen
        show(page, "item/EQ-1001")
        expect(page.get_by_role("heading", name=NASTY)).to_be_visible()
        record_property("the heading reads", page.locator("h1").inner_text())
        assert page.locator("main b, main img").count() == 0 and page.title() == "ResourceHub"
    page = open_browser("ana")
    page.goto("/#/manage/EQ-1001")
    press(page, "Retire item")
    expect(page.get_by_role("alertdialog")).to_contain_text(f"Retire {NASTY}?")
    assert page.locator("img").count() == 0 and page.title() == "ResourceHub"


def test_a_double_click_makes_one_request(open_browser, people, record_property):
    ana, ben, cal = people
    page = open_browser("ben")
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    page.evaluate("""() => { const form = [...document.forms].find(form => form.textContent.includes('Send request'));
                             for (let n = 0; n < 10; n++) form.requestSubmit(); }""")
    says(page, "R-1 is Pending")
    record_property("reservations", len(ana.item()["reservations"]))
    assert [r["id"] for r in ana.item()["reservations"]] == ["R-1"]


def test_a_lost_answer_is_asked_for_again_with_the_same_key(open_browser, people, record_property):
    """The server decides, and the answer never reaches the page. The page asks again by itself."""
    ana, ben, cal = people
    page = open_browser("ben")
    keys = []

    def lose_two_answers(route):
        keys.append(route.request.headers["idempotency-key"])
        if len(keys) <= 2:
            route.fetch()                       # it arrives and is decided ...
            route.abort()                       # ... and the answer is lost
        else:
            route.continue_()
    page.route("**/api/items/EQ-1001/reservations", lose_two_answers)
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    press(page, "Send request")
    says(page, "R-1 is Pending")
    record_property("tries", len(keys))
    record_property("different keys", len(set(keys)))
    record_property("reservations", len(ana.item()["reservations"]))
    assert len(keys) == 3 and len(set(keys)) == 1
    assert len(ana.item()["reservations"]) == 1


def test_too_fast_after_a_lost_answer_keeps_the_key_for_the_next_press(open_browser, people, record_property):
    """The request was saved, its answer got lost, and the second try came too soon. "Later" is not "no"."""
    ana, ben, cal = people
    page, keys = open_browser("ben"), []

    def lose_then_refuse(route):
        keys.append(route.request.headers["idempotency-key"])
        if len(keys) == 1:
            route.fetch()
            route.abort()
        elif len(keys) == 2:
            route.fulfill(status=429, headers={"Retry-After": "7"}, json={"refused": "That was too fast. Try again in 7 seconds."})
        else:
            route.continue_()
    page.route("**/api/items/EQ-1001/reservations", lose_then_refuse)
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    press(page, "Send request")
    says(page, "That was too fast. Try again in 7 seconds.")
    record_property("Ben reads", words(page))
    expect(page.locator("#message .msg")).to_have_class("msg warn")
    form = page.locator("form").filter(has=page.get_by_role("button", name="Send request"))
    assert [form.locator(f"[name={name}]").input_value() for name in ("start", "end")] == ["14:00", "17:00"]
    press(page, "Send request")                                 # without touching anything else
    says(page, "R-1 is Pending")
    record_property("tries", len(keys))
    record_property("different keys", len(set(keys)))
    record_property("reservations", len(ana.item()["reservations"]))
    assert len(keys) == 3 and len(set(keys)) == 1
    assert len(ana.item()["reservations"]) == 1


# --- the limit of requests: 100 of one person in 10 seconds, as the product has it -----------------------

UNREACHABLE = "ResourceHub cannot reach its data. Try again: nothing is done twice."
TOO_FAST_NOW = r"That was too fast\. Try again in \d+ seconds?\."
TOO_FAST = TOO_FAST_NOW + " Request [0-9a-f]{16}$"
CALLED = {"ana": "M-101", "ben": "M-102", "cal": "M-103"}


@pytest.fixture
def limited(new_url):
    """The program with its real limit, and the drill open on Saturday."""
    app = demo_app(new_url(), most_requests=100)
    with running(app) as address:
        ana = Person(address, "ana@example.com")
        assert ana.post("/api/items/EQ-1001/windows", WINDOW).status_code == 200
        yield app, address, ana


def leave(page, app, who, number):
    """This person asks until so many requests are left. In a window that is still new, so that there is time to look at the page."""
    key, redis = f"asked:{CALLED.get(who, who)}", app.state.recent.shared.redis
    while redis.exists(key) and (number == 100 or redis.pttl(key) < 8000):
        page.wait_for_timeout(50)
    while int(redis.get(key) or 0) < 100 - number:
        page.request.get("/api/me")
    return lambda: int(redis.get(key) or 0)


def no_count(page):
    """The count beside "Notifications" is asked for every 10 seconds. It must not come between two steps of a test."""
    page.route("**/api/notifications", lambda route: route.abort())


def wait_as_told(page, place="#message"):
    """As long as the sentence on the screen says."""
    seconds = int(re.search(r"Try again in (\d+)", page.locator(place).inner_text())[1])
    page.wait_for_timeout(seconds * 1000)
    return seconds


def screen_says_too_fast(page):
    expect(page.locator("main")).to_have_text(re.compile(f"^This page did not load\\.{TOO_FAST[:-1]}Try again$"))
    expect(page.locator("main .msg")).to_have_class("msg warn")


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_every_place_says_too_fast_in_yellow(open_browser, limited, size, record_property):
    """A press, a form, a screen, "Show more", a reload, and signing in. Nothing that was typed is lost."""
    app, address, ana = limited
    list_items(ana, 25)
    ben = Person(address, "ben@example.com")
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    page, keys = open_browser("ana", at=address, viewport=size, prepare=no_count), []
    page.on("request", lambda request: "idempotency-key" in request.headers and keys.append((request.url, request.headers["idempotency-key"])))
    message = page.locator("#message .msg")

    show(page, "requests")
    leave(page, app, "ana", 0)
    press(page, "Approve")
    says(page, f"^Not approved. {TOO_FAST}")
    expect(message).to_have_class("msg warn")
    expect(page.get_by_role("heading", name="Ben")).to_be_visible()                     # the screen stays
    record_property("a press", words(page))
    wait_as_told(page)
    press(page, "Approve")
    says(page, "R-1 is Confirmed")

    show(page, "manage/EQ-1001")
    leave(page, app, "ana", 0)
    fill(page, "Add window", start="2027-01-16T09:00", end="2027-01-16T18:00")
    says(page, f"^Not added. {TOO_FAST}")
    expect(message).to_have_class("msg warn")
    form = page.locator("form").filter(has=page.get_by_role("button", name="Add window"))
    assert [form.locator(f"[name={name}]").input_value() for name in ("start", "end")] == ["2027-01-16T09:00", "2027-01-16T18:00"]
    record_property("a form", words(page))
    wait_as_told(page)
    press(page, "Add window")
    says(page, "Added. The window is open.")
    assert [sum(url.endswith(end) for url, _ in keys) for end in ("approve", "windows")] == [2, 2]
    assert len({key for _, key in keys}) == 2                   # the second press of each sends the same key

    show(page, "explore")
    leave(page, app, "ana", 0)
    press(page, "Show more")
    beside = page.locator("main [role=alert]")
    expect(beside).to_have_text(re.compile(f"^More lines could not be loaded. {TOO_FAST}"))
    expect(beside.locator(".msg")).to_have_class("msg warn")
    expect(page.locator(ROWS)).to_have_count(20)
    record_property("Show more", beside.inner_text().replace("\n", " "))
    page.locator(".search summary").click() if size == PHONE else None
    fill(page, "Search", name="tent")
    says(page, f"^Not searched. Below is the list from before. {TOO_FAST_NOW}Try again Request [0-9a-f]{{16}}$")
    expect(page.locator(ROWS)).to_have_count(20)                # the list from before
    expect(page.locator("form [name=name]").first).to_have_value("tent")
    wait_as_told(page)
    press(page, "Show more")                                    # the page after the first 20, and none is there twice
    expect(page.locator(ROWS)).to_have_count(27)
    assert len(set(codes_on(page))) == 27

    leave(page, app, "ana", 0)
    show(page, "borrowing")
    screen_says_too_fast(page)
    record_property("a screen", page.locator("main").inner_text().replace("\n", " "))
    page.reload()
    screen_says_too_fast(page)
    assert page.get_by_label("Password").count() == 0
    wait_as_told(page, "main")
    press(page, "Try again")
    expect(page.get_by_role("heading", name="My borrowing")).to_be_visible()

    stranger = open_browser(at=address, viewport=size)
    leave(stranger, app, "127.0.0.1", 0)
    fill(stranger, "Sign in", email="ana@example.com", password="wrong password")
    says(stranger, f"^Not signed in. {TOO_FAST}")
    expect(stranger.locator("#message .msg")).to_have_class("msg warn")
    expect(stranger.get_by_label("Email").first).to_have_value("ana@example.com")
    record_property("signing in", words(stranger))
    wait_as_told(stranger)
    for _ in range(6):
        press(stranger, "Sign in")
        expect(stranger.get_by_role("button", name="Sign in")).to_be_enabled()
    says(stranger, "^Not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request")
    expect(stranger.locator("#message .msg")).to_have_class("msg bad")                  # this one is a no
    record_property("too many wrong tries", words(stranger))
    assert page.problems == stranger.problems == []


def test_a_change_that_was_saved_is_said_even_if_the_next_screen_is_too_fast(open_browser, limited, record_property):
    app, address, ana = limited
    page = open_browser("ana", at=address, viewport=PHONE, prepare=no_count)
    show(page, "manage/EQ-1001")
    leave(page, app, "ana", 1)
    page.get_by_label("Paused").check()
    says(page, "^Saved. Paused: on.$")
    expect(page.locator("#message .msg")).to_have_class("msg ok")
    screen_says_too_fast(page)
    record_property("the message", words(page))
    record_property("the screen", page.locator("main").inner_text().replace("\n", " "))
    wait_as_told(page, "main")
    press(page, "Try again")
    expect(page.get_by_label("Paused")).to_be_checked()
    record_property("after Try again", page.locator("h1").inner_text() + ", Paused is " + ("on" if ana.item()["paused"] else "off"))
    assert ana.item()["paused"] and page.problems == []


def test_a_reload_that_is_too_fast_does_not_sign_out(open_browser, limited, record_property):
    """And a press that comes too early costs nothing: the end of the wait does not move."""
    app, address, ana = limited
    page = open_browser("ben", at=address, viewport=PHONE, prepare=no_count)
    show(page, "borrowing")
    asked = leave(page, app, "ben", 0)
    page.reload()
    screen_says_too_fast(page)
    assert page.get_by_label("Password").count() == 0
    record_property("the screen", page.locator("main").inner_text().replace("\n", " "))
    left, before = app.state.recent.shared.redis.pttl("asked:M-102"), asked()
    press(page, "Try again")
    page.wait_for_timeout(300)
    screen_says_too_fast(page)
    assert asked() > before and app.state.recent.shared.redis.pttl("asked:M-102") <= left - 300
    wait_as_told(page, "main")
    press(page, "Try again")
    expect(page.get_by_role("heading", name="My borrowing")).to_be_visible()
    expect(page.locator("#nav")).to_be_attached()
    record_property("after Try again", page.locator("h1").inner_text())
    assert page.problems == []


def test_a_refused_check_of_a_time_is_no_red_message(open_browser, limited, record_property):
    """The page asks by itself if a time is free, and for the count. Nobody pressed anything, so nobody is told off."""
    app, address, ana = limited
    page, answers, keys = open_browser("ben", at=address, viewport=PHONE, prepare=lambda page: page.clock.install()), [], []
    page.on("response", lambda response: answers.append((response.url.split("/api/")[-1].split("?")[0], response.status)))
    page.on("request", lambda request: request.method == "POST" and keys.append(request.headers["idempotency-key"]))
    assert Person(address, "ben@example.com").post("/api/items/EQ-1002/windows", WINDOW).status_code == 200
    assert ana.post("/api/items/EQ-1002/reservations", SLOT).status_code == 200          # so that Ben has something unread
    pass_on(app.state.catalog)
    page.reload()
    count = page.locator("#menu .count")
    expect(count).to_have_text("1")
    show(page, "reserve/EQ-1001")
    page.get_by_role("button", name="Next month").wait_for()
    leave(page, app, "ben", 0)
    choose(page, "Saturday, January 9", "14:00", "17:00")
    expect(page.get_by_text(re.compile("^We could not check this time. You can send the request all the same."))).to_be_visible()
    record_property("beside the times", page.locator("form [role=status]").first.inner_text())
    page.clock.run_for(10_000)                                  # now the page asks for the count too
    page.wait_for_timeout(300)
    assert ("items/EQ-1001/free", 429) in answers and ("notifications", 429) in answers
    assert page.locator("#message").inner_text() == ""
    expect(count).to_have_text("1")
    send = page.get_by_role("button", name="Send request")
    expect(send).to_be_enabled()
    send.click()
    says(page, f"^Not sent. {TOO_FAST}")
    expect(page.locator("#message .msg")).to_have_class("msg warn")
    record_property("after a press that is too early", words(page))
    page.evaluate("scrollTo(0, 0)")
    wait_as_told(page)
    send.click()
    says(page, "R-1 is Pending")
    record_property("after the next press", words(page))
    record_property("different keys", len(set(keys)))
    record_property("reservations", len(ana.item()["reservations"]))
    assert len(keys) == 2 and len(set(keys)) == 1 and len(ana.item()["reservations"]) == 1
    assert page.problems == []


def test_an_account_that_was_made_is_said_as_made(open_browser, limited, record_property):
    """Two requests: the account, and then signing in. The second one is too fast."""
    app, address, _ = limited
    page = open_browser(at=address, viewport=PHONE)
    leave(page, app, "127.0.0.1", 1)
    fill(page, "Create account", name="Dee", email="dee@example.com", password="a long password", general_area="Ann Arbor, MI")
    says(page, f"^Your account is made, but you are not signed in. {TOO_FAST}")
    expect(page.locator("#message .msg")).to_have_class("msg warn")
    record_property("Dee reads", words(page))
    wait_as_told(page)
    fill(page, "Sign in", email="dee@example.com", password="a long password")
    expect(page.get_by_role("heading", name="Explore")).to_be_visible()
    assert page.problems == []


def test_an_account_is_said_as_made_also_after_five_wrong_sign_ins(open_browser, people, record_property):
    """Eli tried to sign in before he had an account. Now signing in has to wait, but the account is there."""
    page = open_browser(viewport=PHONE)
    for _ in range(5):
        fill(page, "Sign in", email="eli@example.com", password="a long password")
        says(page, "The email or the password is not right.")
        expect(page.get_by_role("button", name="Sign in")).to_be_enabled()
    fill(page, "Create account", name="Eli", email="eli@example.com", password="a long password", general_area="Ann Arbor, MI")
    says(page, "^Your account is made, but you are not signed in. Too many wrong sign-ins. Try again in 15 minutes.")
    expect(page.locator("#message .msg")).to_have_class("msg bad")
    record_property("Eli reads", words(page))
    assert page.problems == []


def test_an_account_is_said_as_made_also_without_an_answer_to_the_sign_in(open_browser, record_property):
    """A second press on "Create account" would only say that the email has an account. So the page names the way that works."""
    page = open_browser(viewport=PHONE)
    page.route("**/api/session", lambda route: route.abort())
    fill(page, "Create account", name="Eli", email="eli@example.com", password="a long password", general_area="Ann Arbor, MI")
    says(page, "^Your account is made, but you are not signed in. No answer came. Sign in with your email and your password.")
    expect(page.locator("#message .msg")).to_have_class("msg warn")
    record_property("Eli reads", words(page))
    page.unroute("**/api/session")
    fill(page, "Sign in", email="eli@example.com", password="a long password")
    expect(page.get_by_role("heading", name="Explore")).to_be_visible()
    assert page.problems == []


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_a_person_who_works_quickly_stays_inside_the_limit(open_browser, limited, size, record_property):
    """All that in one window of 10 seconds. If this fails, a screen asks for more than it should."""
    app, address, ana = limited
    list_items(ana, 25)
    page, answers = open_browser("ben", at=address, viewport=size), []
    page.on("response", lambda response: "/api/" in response.url and answers.append(response.status))
    page.on("requestfailed", lambda request: answers.append(f"{request.url} failed"))
    asked = leave(page, app, "ben", 100)                        # a new window
    began = time.monotonic()
    for screen in ["explore", *SCREENS[1:], "explore", *SCREENS[1:]]:
        show(page, screen)
        assert page.get_by_role("heading", name="This page did not load.").count() == 0, screen
    show(page, "explore")
    page.locator(".search summary").click() if size == PHONE else None
    fill(page, "Search", name="tent")
    expect(page.locator(ROWS).first).to_contain_text("tent")    # the list from before has 20 lines too, but begins with the drill
    expect(page.locator(ROWS)).to_have_count(20)
    press(page, "Show more")
    expect(page.locator(ROWS)).to_have_count(26)
    show(page, "reserve/EQ-1001")
    choose(page, "Saturday, January 9", "10:00", "11:00")
    expect(page.get_by_text("Free for this whole time.")).to_be_visible()
    page.get_by_label("Return time").first.focus()
    with page.expect_response("**/free?*"):
        for key in ["ArrowUp"] * 6 + ["ArrowDown"] * 6:
            page.keyboard.press(key)
    for _ in range(4):
        with page.expect_response("**/api/borrowing" if "borrowing" in page.url else "**/api/items/EQ-1001"):
            press(page, "+10 minutes")
    choose(page, "Saturday, January 9", "10:00", "12:00")
    press(page, "Send request")
    says(page, "R-1 is Pending")
    seconds, requests = time.monotonic() - began, asked()
    record_property("requests", requests)
    record_property("refused", answers.count(429))
    record_property("seconds", f"{seconds:.1f}")
    assert seconds < 10 and 60 < requests < 100 and set(answers) <= {200, 304}
    assert page.problems == []


def test_the_loser_can_take_the_next_free_time_with_one_press(open_browser, people, record_property):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", {"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"})
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    page = open_browser("cal", timezone_id="Asia/Tokyo", viewport=PHONE)
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "16:00", "17:00")
    expect(page.locator("main")).to_contain_text(
        "That time is not free. The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM.")
    press(page, "Send request")                                 # the page only informs, so it can be sent all the same
    says(page, "The slot is taken for part of that time. The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM. Request [0-9a-f]{16}$")
    page.get_by_role("button", name="Use Sat, Jan 9").click()
    expect(page.get_by_label("Pickup time")).to_have_value("17:30")
    expect(page.get_by_label("Return time").first).to_have_value("18:30")
    expect(page.get_by_text("Free for this whole time.")).to_be_visible()
    press(page, "Send request")
    says(page, "R-2 is Pending")
    record_property("R-2 begins at", ana.item()["reservations"][1]["start"])
    assert ana.item()["reservations"][1]["start"].startswith("2027-01-09T17:30")


def test_signing_up_listing_and_signing_out(open_browser):
    page = open_browser()
    expect(page.locator("#nav")).to_be_hidden()
    fill(page, "Create account", name="Dee", email="dee@example.com", password="a long password", general_area="Ypsilanti, MI")
    expect(page.get_by_role("heading", name="Explore")).to_be_visible()
    visit(page, "My equipment")
    expect(page.get_by_role("heading", name="No items listed")).to_be_visible()
    visit(page, "List an item")
    fill(page, "List item", name="Ladder", description="Three meters", accessories="Rubber feet, black\n\nStrap", condition_notes="Good",
         pickup_address="1 Elm Street", time_zone="America/Detroit")
    says(page, "EQ-1003 is saved")
    expect(page.get_by_role("heading", name="Manage: Ladder")).to_be_visible()
    assert page.request.get("/api/items/EQ-1003").json()["accessories"] == ["Rubber feet, black", "Strap"]
    visit(page, "Edit details")
    expect(page.get_by_label("Accessories")).to_have_value("Rubber feet, black\nStrap")
    fill(page, "Save changes", name="Long ladder")
    says(page, "EQ-1003 is saved")
    expect(page.get_by_role("heading", name="Manage: Long ladder")).to_be_visible()
    visit(page, "Profile")
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    page.goto("/#/equipment")
    expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
    assert page.problems == []


# --- the number of a request ------------------------------------------------------------------

def test_a_failure_shows_its_id_and_the_tool_explains_it(open_browser, app, record_property):
    def explained(page):
        id = re.search(r"Request ([0-9a-f]{16})", page.locator("body").inner_text())[1]
        page.wait_for_timeout(50)
        return explain.explain(list(explain.read(app.log.path)), id)

    ben = open_browser("ben", viewport=PHONE)
    ben.goto("/#/reserve/EQ-1001")
    choose(ben, "Saturday, January 9", "14:00", "17:00")
    press(ben, "Send request")
    says(ben, "EQ-1001 has no window that holds the whole period.* Request [0-9a-f]{16}$")
    record_property("Ben reads", ben.locator("#message").text_content())
    record_property("the tool says", said := explained(ben))
    assert "refused (NotFree): EQ-1001 has no window" in said
    ben.goto("/#/item/EQ-9999")
    expect(ben.get_by_text("There is no item EQ-9999. Request")).to_be_visible()
    assert "There is no item EQ-9999." in explained(ben)
    app.state.catalog.remind = lambda desk: 1 / 0
    ben.goto("/#/reserve/EQ-1001")
    choose(ben, "Saturday, January 9", "14:00", "17:00")
    press(ben, "Send request")
    expect(ben.locator("#message")).to_have_text(re.compile("No answer.* Request [0-9a-f]{16}$"), timeout=15_000)
    record_property("Ben reads after the fault", ben.locator("#message").text_content())
    record_property("the tool says of the fault", said := explained(ben))
    assert "Something unexpected broke: ZeroDivisionError" in said
    assert "Nothing was saved, so it is safe to ask again." in said
    visit(ben, "Notifications")
    expect(ben.locator("#message")).to_have_text("")


def test_a_request_that_the_network_lost_has_an_id_too(open_browser, app, record_property):
    ben = open_browser("ben")
    ben.route("**/api/borrowing", lambda route: route.abort())
    visit(ben, "My borrowing")
    expect(ben.get_by_text(re.compile("No answer. Try again. Request [0-9a-f]{16}$"))).to_be_visible()
    id = ben.locator("main small").inner_text().split()[-1]
    record_property("Ben reads", ben.locator("main .msg").text_content())
    record_property("the tool says", said := explain.explain(list(explain.read(app.log.path)), id))
    assert f"No request {id} arrived since" in said


def test_the_number_can_be_taken_from_the_screen(open_browser, app, people, monkeypatch, record_property):
    """One press selects the number and nothing else, and the real program explains what was selected."""
    ana, ben, cal = people
    list_items(ana, 45)
    page = open_browser("ben", viewport=PHONE)

    def take(place):
        place.locator("small code").click()
        selected = page.evaluate("getSelection().toString()")
        assert re.fullmatch("[0-9a-f]{16}", selected)
        page.wait_for_timeout(50)                               # the last line is written just after the answer
        printed = subprocess.run([sys.executable, Path(explain.__file__), app.log.path, selected], capture_output=True, text=True).stdout
        assert printed.startswith(f"Request {selected} at demo, ")
        return selected, printed

    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 16", "14:00", "17:00")
    press(page, "Send request")
    says(page, "Not sent. EQ-1001 has no window")
    selected, printed = take(page.locator("#message"))
    record_property("selected", selected)
    record_property("the program prints", printed)
    assert "The product said no: EQ-1001 has no window that holds the whole period." in printed

    show(page, "explore")
    monkeypatch.setattr(ReadViews, "search", lambda *_: 1 / 0)
    press(page, "Show more")
    wrong = page.locator("main [role=alert] .msg")
    expect(wrong).to_have_text(re.compile("^More lines could not be loaded.* Request [0-9a-f]{16}$"))
    selected, printed = take(wrong)
    record_property("the program prints of Show more", printed)
    assert "GET /api/items, with after" in printed and "Something unexpected broke: ZeroDivisionError" in printed


def test_a_failed_page_can_be_tried_again(open_browser, people, record_property):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    page = open_browser("ben", viewport=PHONE)
    page.route("**/api/borrowing", lambda route: route.abort())
    visit(page, "My borrowing")
    heading, number = page.get_by_role("heading", name="This page did not load."), page.locator("main .msg small code")
    expect(heading).to_be_focused()
    expect(page.locator("main .msg")).to_have_text(re.compile("^No answer. Try again. Request [0-9a-f]{16}$"))
    record_property("Ben reads", page.locator("main").inner_text())
    first = number.inner_text()
    press(page, "Try again")                                    # still cut off: another request, so another number
    expect(number).not_to_have_text(first)
    page.unroute("**/api/borrowing")
    press(page, "Try again")
    expect(page.get_by_role("heading", name="My borrowing")).to_be_focused()
    expect(page.get_by_role("link", name="Cordless power drill")).to_be_visible()
    record_property("Ben reads after Try again", page.locator("h1").inner_text())
    expect(heading).to_have_count(0)
    expect(page.locator("main .msg, main small.request")).to_have_count(0)
    assert page.problems == []


def test_a_number_ends_every_other_no_too(open_browser, people):
    """A search, the question whether a time is free, and a session that has ended."""
    page = open_browser("ben", viewport=PHONE)
    ends_with_number = re.compile(" Request [0-9a-f]{16}$")
    page.route("**/api/items?*", lambda route: route.abort())
    page.locator(".search summary").click()
    fill(page, "Search", name="tent")
    says(page, "^The search did not finish.* Request [0-9a-f]{16}$")
    page.route("**/free?*", lambda route: route.abort())
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    unsure = page.locator("form [role=status]").first
    expect(unsure).to_contain_text("We could not check this time.")
    expect(unsure).to_have_text(ends_with_number)
    page.unroute("**/free?*")
    page.get_by_label("Return time").first.fill("13:00")        # before the pickup: the server's own sentence
    expect(unsure).not_to_contain_text("We could not check")
    expect(unsure).to_have_text(ends_with_number)
    page.context.clear_cookies()
    visit(page, "My borrowing")
    says(page, "^You are signed out. Sign in first. Request [0-9a-f]{16}$")
    assert page.problems == []


def test_how_often_each_screen_asks(open_browser, app, people, record_property):
    """The speed targets hold only if a screen asks for little. The demo's own clock is not counted."""
    ana, ben, cal = people
    list_items(ana, 25)
    given_up = list_in_state(ana, ben, "Confirmed")
    ben.post(f"/api/items/{given_up}/reservations/R-1/cancel")
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    asked, counted, seen = [], [], []

    def note(request):
        path = request.url.split("/api/")[-1]
        if "/api/" in request.url and not path.startswith("demo"):
            (counted if path == "notifications" else asked).append(f"{request.method} {path.split('?')[0]}")     # without "?": the count

    def now(what, *expected):
        page.clock.run_for(1000)                                # what a screen would ask for a little later
        page.wait_for_timeout(100)
        seen.append(f"{what}: {len(asked)}" + (f" ({', '.join(asked)})" if asked else ""))
        assert sorted(asked) == sorted(expected), what
        asked.clear()

    page = open_browser("ben", prepare=lambda page: page.clock.install())
    page.on("request", note)
    page.reload()
    page.locator("main:not([aria-busy]) h1").wait_for()
    now("opening the page", "GET me", "GET items")
    show(page, "borrowing")
    now("My borrowing", "GET borrowing", "GET places")
    show(page, "explore")
    now("Explore", "GET items")
    fill(page, "Search", name="tent")
    expect(page.locator(".list > li")).to_have_count(20)
    now("a search", "GET items")
    press(page, "Available now")
    expect(page.get_by_role("heading", name="Nothing fits")).to_be_visible()
    now("Available now", "GET items")
    press(page, "Show all items")
    expect(page.locator(".list > li")).to_have_count(20)
    now("Show all items", "GET items")
    press(page, "Show more")
    expect(page.locator(".list > li")).to_have_count(26)
    now("Show more", "GET items")
    page.locator(".list a").first.click()
    expect(page.get_by_role("heading", name="About this item")).to_be_visible()
    asked.clear()
    page.go_back()
    expect(page.locator(".list > li")).to_have_count(26)
    now("back to the result")
    for screen, name, *expected in [
            ("item/EQ-1001", "Item details", "GET items/EQ-1001"), ("equipment", "My equipment", "GET equipment"),
            ("requests", "Incoming requests", "GET requests"), ("manage/EQ-1002", "Manage", "GET items/EQ-1002"),
            ("notifications", "Notifications", "GET notifications"), ("activity", "Activity", "GET past", "GET activity"),
            ("profile", "Profile"),
            ("pickup/EQ-1001", "Pickup and return, something open", "GET items/EQ-1001"),
            ("pickup/EQ-1002", "Pickup and return, nothing ever", "GET items/EQ-1002", "GET items/EQ-1002/activity"),
            (f"pickup/{given_up}", "Pickup and return, something ended", f"GET items/{given_up}", f"GET items/{given_up}/activity", "GET past"),
            ("reserve/EQ-1001", "Reserve", "GET items/EQ-1001", "GET places")]:
        show(page, screen)
        now(name, *expected)

    choose(page, "Saturday, January 9", "10:00", "11:00")
    now("Reserve, a day and both times", "GET items/EQ-1001/free")
    for time in ("11:30", "12:00", "12:30"):                    # as fast as a held key
        page.get_by_label("Return time").first.fill(time)
    now("Reserve, three quick changes", "GET items/EQ-1001/free")
    page.get_by_role("button", name="Send request").evaluate("button => { button.click(); button.click(); }")
    says(page, "Request sent.")
    now("Send request, pressed twice", "POST items/EQ-1001/reservations", "GET borrowing", "GET places")
    press(page, "+10 minutes")
    now("the demo bar", "GET borrowing", "GET places")
    tent = open_now(ana)
    now_form(page, tent, "17:00")
    asked.clear()
    page.route("**/reservations", lambda route: route.fulfill(status=409, json={"refused": "No."}))
    press(page, "Borrow now")
    says(page, "Not borrowed. No.")
    now("Borrow now, refused", f"POST items/{tent}/reservations", "GET places")
    for r in ("R-1", "R-2"):
        assert ana.post(f"/api/items/EQ-1001/reservations/{r}/decline").status_code == 200
    pass_on(app.state.catalog)
    show(page, "notifications")
    now("Notifications, with news", "GET notifications")
    unread = page.locator("[data-unread]")
    left = unread.count() - 1
    page.get_by_role("button", name="Mark as read: ").first.dblclick()
    expect(unread).to_have_count(left)
    now("one notice read, pressed twice", "POST notifications/read")
    press(page, "Mark these as read")
    expect(unread).to_have_count(0)
    now("Mark these as read", "POST notifications/read")

    page.clock.run_for(2000)                                    # the count after the demo bar
    page.wait_for_timeout(100)
    counted.clear()
    page.clock.run_for(30_000)
    page.wait_for_timeout(100)
    seen.append(f"the count, in 30 seconds: {len(counted)}")
    assert len(counted) == 3
    page.evaluate("Object.defineProperty(document, 'hidden', { value: true })")
    page.clock.run_for(30_000)
    page.wait_for_timeout(100)
    seen.append(f"the count, in 30 seconds of a hidden tab: {len(counted) - 3}")
    assert len(counted) == 3 and asked == []
    record_property("requests", "; ".join(seen))
    assert page.problems == []


# --- the three places --------------------------------------------------------------------------

FULL = "You already have 3 open borrowings, the most at one time."
USES_ONE = "Until this is settled, it uses one of your three places."
STOPPED = "ResourceHub stopped in the middle of this, and nothing was booked. Try again."


def open_now(ana) -> str:
    """A new item of Ana's that can be borrowed at once, until Saturday evening. Returns its code."""
    [code] = list_items(ana, 1)
    ana.post(f"/api/items/{code}/windows", {"start": "2027-01-08T08:00", "end": "2027-01-09T20:00"})
    assert ana.post(f"/api/items/{code}/steps/borrow-now-on").status_code == 200
    return code


def borrow_all(ana, ben) -> list[str]:
    """Ben uses his three places. Returns the codes."""
    codes = [open_now(ana) for _ in range(3)]
    for code in codes:
        assert ben.post(f"/api/items/{code}/reservations", {"kind": "Borrow now", "end": "2027-01-08T18:00"}).status_code == 200
    return codes


def test_the_fourth_borrowing_on_the_page(open_browser, people, record_property):
    """Both buttons are always on. A request needs no place, and only the server knows if one is free."""
    ana, ben, cal = people
    borrow_all(ana, ben)
    code, page = open_now(ana), open_browser("ben", viewport=PHONE)
    show(page, "borrowing")
    line = page.get_by_text(re.compile("places used"))
    expect(line).to_have_text("3 of 3 places used. A confirmed reservation or an open loan uses one. A request uses none.")
    record_property("My borrowing", line.inner_text())

    now_form(page, code, "12:00")
    later, now = (page.locator("form").filter(has=page.get_by_role("button", name=name)) for name in ("Send request", "Borrow now"))
    expect(now.locator(".msg.info")).to_have_text("All your places are in use. Return an item or cancel a reservation first. My borrowing")
    expect(later.locator(".msg.info")).to_have_text("You have 3 open borrowings. The owner can approve this only after one of them is closed.")
    expect(page.get_by_text("You have 0 of 3 places free. A request uses none until the owner approves it.")).to_be_visible()
    for form in (later, now):
        expect(form.get_by_role("button").first).to_be_enabled()
    press(page, "Borrow now")
    says(page, f"^Not borrowed. {FULL} Go to My borrowing Request [0-9a-f]{{16}}$")
    record_property("Borrow now", words(page))
    assert [now.locator(f"[name={name}]").input_value() for name in ("day", "end")] == ["2027-01-09", "12:00"]
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
    shot(page, "limit-borrow-now-phone")
    page.locator("#message").get_by_role("link", name="Go to My borrowing").click()
    expect(page.get_by_role("heading", name="My borrowing")).to_be_visible()

    show(page, f"reserve/{code}")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    expect(later.get_by_text("Free for this whole time.")).to_be_visible()
    shot(page, "limit-request-phone")
    press(page, "Send request")
    says(page, "Request sent. R-1 is Pending")
    record_property("the request", words(page))
    expect(line).to_contain_text("3 of 3 places used.")         # and it uses none
    page.get_by_role("button", name="Cancel reservation").first.click()
    agree(page, "Cancel reservation")
    says(page, "is Cancelled")
    expect(line).to_contain_text("2 of 3 places used.")
    record_property("after one is given back", line.inner_text().split(". ")[0])

    now_form(page, code, "12:00")
    expect(page.get_by_text("You have 1 of 3 places free.")).to_be_visible()
    expect(now.locator(".msg.info")).to_have_count(0)
    page.route("**/reservations", lambda route: route.fulfill(status=409, json={"refused": STOPPED}))
    press(page, "Borrow now")
    says(page, f"^Not borrowed. {STOPPED}$|^Not borrowed. {STOPPED} Request")
    expect(page.locator("#message a")).to_have_count(0)         # it had nothing to do with the places
    page.unroute("**/reservations")
    press(page, "Borrow now")
    says(page, "R-2 is Confirmed")
    expect(line).to_contain_text("3 of 3 places used.")
    assert page.problems == []


def test_a_place_goes_and_comes_while_reserve_is_open(open_browser, people):
    """What the page said when it was opened may be over. After a refusal it says what is true now."""
    ana, ben, cal = people
    first, *_ = borrow_all(ana, ben)
    ben.post(f"/api/items/{first}/reservations/R-1/cancel")
    code, page = open_now(ana), open_browser("ben", viewport=PHONE)
    now_form(page, code, "12:00")
    expect(page.get_by_text("You have 1 of 3 places free.")).to_be_visible()
    other = open_now(ana)
    ben.post(f"/api/items/{other}/reservations", {"kind": "Borrow now", "end": "2027-01-08T18:00"})      # at another device
    press(page, "Borrow now")
    says(page, f"Not borrowed. {FULL} Go to My borrowing")
    expect(page.get_by_text("You have 0 of 3 places free.")).to_be_visible()
    expect(page.locator("form .msg.info")).to_have_count(2)
    ben.post(f"/api/items/{other}/reservations/R-1/cancel")
    press(page, "Borrow now")                                   # the page says that all are in use, and does not stand in the way
    says(page, "R-1 is Confirmed")
    assert page.problems == []


def test_an_approval_at_the_limit_leaves_the_request(open_browser, people, record_property):
    """The number is Ben's own matter, so Ana hears of it only when she approves."""
    ana, ben, cal = people
    first, *_ = borrow_all(ana, ben)
    r = ben.post(f"/api/items/{open_now(ana)}/reservations", SLOT).json()
    page = open_browser("ana", viewport=PHONE)
    visit(page, "Incoming requests")
    row = page.locator(ROWS)
    expect(row).to_have_count(1)
    before = row.inner_text()
    assert not re.search("place|borrowing", page.locator("main").inner_text(), re.I)
    press(page, "Approve")
    says(page, "^Not approved. The request stays Pending. The borrower already has 3 open borrowings, the most at one time. Request [0-9a-f]{16}$")
    record_property("Ana reads", words(page))
    expect(page.locator("#message .msg")).to_have_class("msg bad")
    assert row.inner_text() == before and "Pending" in before and "Answer by" in before
    for name in ("Approve", "Decline"):
        expect(row.get_by_role("button", name=name, exact=True)).to_be_enabled()
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
    shot(page, "limit-approve-phone")
    ben.post(f"/api/items/{first}/reservations/R-1/cancel")
    press(page, "Approve")
    says(page, f"Approved. {r['id']} is Confirmed.")
    record_property("after one is given back", words(page))
    expect(page.get_by_role("heading", name="Nobody is waiting for an answer")).to_be_visible()
    assert page.problems == []


def test_places_free_before_and_after_a_loan(open_browser, people, record_property):
    """One loan goes to the operator, another one is lost. Only the borrower reads about places."""
    ana, ben, cal = people
    pages = page, owner = open_browser("ben", viewport=PHONE), open_browser("ana", viewport=PHONE)

    def reads(state, code, *sentences) -> None:
        for one in pages:
            show(one, "explore")
            show(one, f"pickup/{code}")
        said = page.locator("main .box.strong").first.inner_text()
        for sentence in sentences:
            assert sentence in said, state
        about = [sentence for sentence in (USES_ONE, "Your place is free.") if sentence in page.locator("main").inner_text()]
        assert len(about) == len(sentences), state
        record_property(state, " ".join(about) or "nothing about places")
        assert not re.search(r"\bplaces?\b", owner.locator("main").inner_text(), re.I), state

    def used(number) -> None:
        show(page, "explore")
        show(page, "borrowing")
        expect(page.get_by_text(f"{number} of 3 places used.")).to_be_visible()
    used(0)
    expect(page.get_by_role("heading", name="Nothing is open")).to_be_visible()
    line, box = page.locator("main > p").bounding_box(), page.locator("main > .empty").bounding_box()
    assert box["y"] - line["y"] - line["height"] >= 16, "The sentence about the places touches the box below it"
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    used(0)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    reads("Confirmed", "EQ-1001"), used(1)
    ana.wait(28 * 60)
    ana.post("/api/items/EQ-1001/reservations/R-1/handover", {"code": "4821", "condition": "Good"})
    reads("Active", "EQ-1001"), used(1)
    ben.post("/api/items/EQ-1001/steps/claim")
    reads("Return claimed", "EQ-1001"), used(1)
    ana.post("/api/items/EQ-1001/reports/dispute", {"account": "It is not here"})
    reads("Disputed", "EQ-1001", USES_ONE), used(1)
    operator = Person(ana.web.base_url)
    operator.web.headers["authorization"] = "Bearer op"
    assert operator.post("/api/items/EQ-1001/settlement", {"came_back": True}).status_code == 200
    reads("Returned", "EQ-1001", "The loan is closed. Your place is free."), used(0)

    code = open_now(ana)
    r = ben.post(f"/api/items/{code}/reservations", {"kind": "Borrow now", "end": "2027-01-09T18:00"}).json()
    ana.post(f"/api/items/{code}/reservations/{r['id']}/handover", {"code": r["pickup_code"], "condition": "Good"})
    ben.post(f"/api/items/{code}/reports/missing", {"account": "I lost it"})
    reads("Missing", code, USES_ONE), used(1)
    ana.post(f"/api/items/{code}/steps/confirm-loss")
    reads("Lost", code, "The loan is closed. Your place is free."), used(0)
    assert page.problems == owner.problems == []


@pytest.mark.parametrize("fault", ["refused", "no answer"])
def test_the_page_works_without_the_number_of_places(open_browser, app, people, monkeypatch, fault, record_property):
    """The number is an extra. Without it no line and no message stands there, and everything works."""
    ana, ben, cal = people
    first, *_ = borrow_all(ana, ben)
    code, page = open_now(ana), open_browser("ben", viewport=PHONE)
    if fault == "refused":
        def away(*_):
            raise Unreachable("people")
        monkeypatch.setattr(app.state.catalog.places, "used", away)
        assert ben.get("/api/places").status_code == 503
    else:
        page.route("**/api/places", lambda route: route.abort())

    def without() -> None:
        expect(page.locator("main .msg.info, main .msg.warn, main .msg.bad, #message .msg.warn")).to_have_count(0)
        assert not re.search(r"\bplaces?\b", page.locator("main").inner_text())
    show(page, "borrowing")
    expect(page.locator(ROWS)).to_have_count(3)
    without()
    show(page, f"reserve/{code}")
    without()
    choose(page, "Saturday, January 9", "14:00", "17:00")
    press(page, "Send request")
    says(page, "Request sent. R-1 is Pending")
    without()
    now_form(page, code, "12:00")
    without()
    press(page, "Borrow now")
    says(page, f"^Not borrowed. {FULL} Request [0-9a-f]{{16}}$")          # nobody can say if it is because of the places, so there is no link
    record_property("Borrow now", words(page))
    ben.post(f"/api/items/{first}/reservations/R-1/cancel")
    press(page, "Borrow now")
    says(page, "R-2 is Confirmed")
    without()
    assert page.problems == []


def test_more_than_three_from_before(open_browser, app, people):
    """Ben had four before there was a limit. Two have to be closed until one more can be confirmed."""
    ana, ben, cal = people
    borrow_all(ana, ben)
    with app.state.catalog.desk(open_now(ana)) as desk:
        desk.borrow_now("M-102", desk.clock.now() + timedelta(hours=8))
    work_off(worker_of(app.state.catalog))
    pass_on(app.state.catalog)
    page = open_browser("ben", viewport=PHONE)
    show(page, "borrowing")
    expect(page.get_by_text("4 of 3 places used.")).to_be_visible()
    show(page, f"reserve/{open_now(ana)}")
    expect(page.get_by_text("You have 0 of 3 places free.")).to_be_visible()
    expect(page.get_by_text("You have 4 open borrowings. The owner can approve this only after 2 of them are closed.")).to_be_visible()
    assert page.problems == []


# --- the calendar and Reserve ------------------------------------------------------------------

def row(what, start, end):
    return {"what": what, "start": f"2027-01-{start}:00-05:00", "end": f"2027-01-{end}:00-05:00"}


NINE_TO_SIX = row("open", "09T09:00", "09T18:00")


@pytest.mark.parametrize("rows, now, word, line", [
    ([row("open", "09T07:00", "09T21:00")], "08T10:00", "Free", "free 7:00 AM to 9:00 PM"),
    ([NINE_TO_SIX], "08T10:00", "Free", "free 9:00 AM to 6:00 PM"),
    ([NINE_TO_SIX, row("taken", "09T14:00", "09T17:30")], "08T10:00", "Partly free",
     "free 9:00 AM to 2:00 PM, taken 2:00 PM to 5:30 PM, free 5:30 PM to 6:00 PM"),
    ([NINE_TO_SIX, row("owner block", "09T12:00", "09T13:00")], "08T10:00", "Partly free",
     "free 9:00 AM to 12:00 PM, owner keeps it 12:00 PM to 1:00 PM, free 1:00 PM to 6:00 PM"),
    ([row("open", "09T14:00", "09T17:30"), row("taken", "09T14:00", "09T17:30")], "08T10:00", "Taken", "taken 2:00 PM to 5:30 PM"),
    ([row("owner block", "09T00:00", "10T00:00")], "08T10:00", "Owner keeps it", "owner keeps it all day"),
    ([row("open", "08T09:00", "11T18:00")], "08T10:00", "Free", "free all day"),
    ([row("open", "09T21:00", "09T23:30")], "08T10:00", "Partly free", "free 9:00 PM to 11:30 PM"),
    ([NINE_TO_SIX], "09T12:20", "Free", "free 12:20 PM to 6:00 PM"),
    ([row("open", "10T09:00", "10T18:00")], "08T10:00", "Not offered", "not offered"),
], ids=["whole window", "short window", "taken in the middle", "owner inside a window", "taken alone", "owner alone", "several days",
        "only after 9 PM", "today after its beginning", "nothing"])
def test_what_a_day_holds(open_browser, rows, now, word, line):
    found = open_browser().evaluate("""async ([rows, now]) => {
        const { dayParts, dayWord, dayLine } = await import("/calendar.js");
        const day = "2027-01-09", parts = dayParts(rows, day, now);
        return [dayWord(parts), dayLine(day, parts)]; }""", [rows, f"2027-01-{now}"])
    assert found == [word, f"Saturday, January 9: {line}."]


def test_the_bar_of_a_day(open_browser):
    """It runs from 7 AM to 9 PM and shows the same parts as the sentence. What lies outside is not drawn."""
    rows = [row("open", "09T05:00", "09T18:00"), row("taken", "09T14:00", "09T17:30"), row("owner block", "09T20:00", "09T23:00")]
    pieces = open_browser().evaluate("""async rows => {
        const { dayParts, bar } = await import("/calendar.js"), hour = text => parseFloat(text) * 14 / 100;
        return [...bar(dayParts(rows, "2027-01-09", "2027-01-08T10:00")).children].map(({ className, style }) =>
            [className, 7 + hour(style.left), hour(style.width)].map(value => value.toFixed?.(1) ?? value).join(" ")); }""", rows)
    assert pieces == ["open 7.0 7.0", "taken 14.0 3.5", "open 17.5 0.5", "owner 20.0 1.0"]


def test_the_calendar_of_another_month(open_browser, people, record_property):
    """The clocks change on March 14. The browser is in another zone, and neither may move a day."""
    ana, ben, cal = people
    ana.post("/api/items/EQ-1001/windows", {"start": "2027-03-13T09:00", "end": "2027-03-15T18:00"})
    page = open_browser("ben", timezone_id="Asia/Tokyo")
    page.goto("/#/item/EQ-1001")
    title, back = page.locator(".cal-head h2"), page.get_by_role("button", name="Previous month")
    expect(title).to_have_text("January 2027")
    expect(back).to_be_disabled()                               # nothing can be booked in the past
    press(page, "Next month")
    expect(title).to_have_text("February 2027")
    press(page, "Next month")
    expect(title).to_have_text("March 2027")
    expect(page.get_by_role("button", name="Next month")).to_be_disabled()
    expect(back).to_be_focused()                                # a button that is off cannot keep the focus
    for day, word, line in [("Friday, March 12", "Not offered", "not offered"),
                            ("Saturday, March 13", "Free", "free 9:00 AM to 12:00 AM"),
                            ("Sunday, March 14", "Free", "free all day"),
                            ("Monday, March 15", "Free", "free 12:00 AM to 6:00 PM")]:
        press(page, f"{day}, {word}")
        expect(page.locator(".daywords")).to_have_text(f"{day}: {line}.")
        record_property("the line under the calendar", page.locator(".daywords").inner_text())
        expect(page.locator(".day[aria-pressed=true]")).to_have_attribute("aria-label", f"{day}, {word}")
    press(page, "Previous month")
    press(page, "Previous month")
    expect(back).to_be_disabled()
    visit(page, "Reserve")                                      # it takes the chosen day along
    expect(page.get_by_role("heading", name="Monday, March 15")).to_be_visible()
    assert page.problems == []


def tab_to(page, name):
    """Goes on with the Tab key until the focus is on the thing with this name."""
    wanted = page.get_by_label(name, exact=True).or_(page.get_by_role("button", name=name, exact=True)).first
    for _ in range(80):
        page.keyboard.press("Tab")
        if wanted.evaluate("element => element === document.activeElement"):
            return
    raise AssertionError(f"Tab never reaches {name}")


@pytest.mark.parametrize("second_day", ["pressed", "typed"])
def test_a_booking_over_several_days_with_half_hours(open_browser, people, second_day):
    """With the keyboard only."""
    ana, ben, cal = people
    ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-16T09:00", "end": "2027-01-17T18:00"})
    page = open_browser("ben")
    page.goto("/#/reserve/EQ-1001")
    page.get_by_role("heading", name="Reserve: Cordless power drill").wait_for()
    tab_to(page, "Saturday, January 16, Free")
    page.keyboard.press("Enter")
    tab_to(page, "Borrow for several days")
    page.keyboard.press("Space")
    if second_day == "pressed":
        tab_to(page, "Sunday, January 17, Free")
        page.keyboard.press("Enter")
        expect(page.get_by_label("Return day").first).to_have_value("2027-01-17")
    else:
        tab_to(page, "Return day")
        page.keyboard.type("01172027")
    expect(page.get_by_role("heading", name="Saturday, January 16 to Sunday, January 17")).to_be_visible()
    expect(page.locator(".day[aria-pressed=true]")).to_have_count(2)
    tab_to(page, "Pickup time")
    page.keyboard.type("0530PM")
    tab_to(page, "Return time")
    page.keyboard.type("1130AM")
    expect(page.get_by_text("Free for this whole time.")).to_be_visible()
    tab_to(page, "Send request")
    page.keyboard.press("Enter")
    says(page, "R-1 is Pending")
    [saved] = ana.item()["reservations"]
    assert (saved["start"], saved["end"]) == ("2027-01-16T17:30:00-05:00", "2027-01-17T11:30:00-05:00")
    assert page.problems == []


def without_demo(page):
    """A real clock goes on while the page stands open."""
    page.clock.install()
    page.route("**/api/demo", lambda route: route.fulfill(status=404, json={"detail": "Not Found"}))


@pytest.mark.parametrize("minutes", [0, 3], ids=["at once", "after three minutes"])
def test_borrow_now_from_the_page(app, address, open_browser, minutes):
    """On a clock that shows seconds. A start that is a second old counts as over, so the page asks from the next minute on."""
    app.state.catalog.clock.advance(timedelta(seconds=30))
    ana = Person(address, "ana@example.com")
    ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-08T08:00", "end": "2027-01-09T18:00"})
    ana.post("/api/items/EQ-1001/steps/borrow-now-on")

    page = open_browser("ben", prepare=without_demo)
    page.goto("/#/reserve/EQ-1001/now")
    page.get_by_role("heading", name="Borrow now").wait_for()
    if minutes:
        ana.wait(minutes)
        page.clock.run_for(minutes * 60_000)
    form = page.locator("form").filter(has=page.get_by_role("button", name="Borrow now"))
    form.locator("[name=day]").fill("2027-01-09")
    form.locator("[name=end]").fill("12:00")
    expect(form.get_by_text("Free for this whole time.")).to_be_visible()
    press(page, "Borrow now")
    says(page, "R-1 is Confirmed")
    expect(page.locator(".bigcode")).to_have_text("4821")
    [saved] = ana.item()["reservations"]
    assert (saved["start"], saved["end"]) == (f"2027-01-08T10:0{minutes}:30-05:00", "2027-01-09T12:00:00-05:00")
    assert page.problems == []


def test_borrow_now_on_a_page_from_the_cache(app, address, open_browser, record_property):
    """The answer that Cal's page is drawn from was made 3 seconds ago, and a new minute has begun since."""
    clock = app.state.catalog.clock
    ana, ben = Person(address, "ana@example.com"), Person(address, "ben@example.com")
    ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-08T08:00", "end": "2027-01-09T18:00"})
    ana.post("/api/items/EQ-1001/steps/borrow-now-on")
    page = open_browser("cal", prepare=without_demo)
    asked = []
    page.on("request", lambda request: "/free" in request.url and asked.append(request.url))
    clock.advance(timedelta(seconds=58))
    ben.item()                                                  # kept now, and Cal gets the same
    clock.advance(timedelta(seconds=3))
    with page.expect_response("**/api/items/EQ-1001") as got:
        page.goto("/#/reserve/EQ-1001/now")
    assert got.value.json()["now"] == "2027-01-08T10:00:58-05:00"
    form = page.locator("form").filter(has=page.get_by_role("button", name="Borrow now"))
    form.locator("[name=day]").fill("2027-01-09")
    form.locator("[name=end]").fill("12:00")
    answer = form.get_by_text(re.compile("Free for this whole time|That time is not free"))
    answer.wait_for()
    record_property("the page asks from", ", ".join(url.split("T")[1][:7].replace("%3A", ":") for url in asked))
    record_property("the page says", answer.inner_text())
    expect(answer).to_have_text("Free for this whole time.")
    press(page, "Borrow now")
    says(page, "R-1 is Confirmed")
    assert ana.item()["reservations"][0]["start"] == "2027-01-08T10:01:01-05:00"
    assert page.problems == []


def now_form(page, drill, end):
    """Opens Borrow now and fills it, up to the press on the button."""
    show(page, f"reserve/{drill}/now")
    form = page.locator("form").filter(has=page.get_by_role("button", name="Borrow now"))
    form.locator("[name=day]").fill("2027-01-09")
    form.locator("[name=end]").fill(end)
    expect(form.get_by_text("Free for this whole time.")).to_be_visible()


def words(page):
    return page.locator("#message").inner_text().replace("\n", " ")


# The test of Challenge 9, turned round: there Ben and Cal both read "Confirmed", and Ana read another name at each copy.
def test_two_people_at_two_copies_and_one_gets_it(open_browser, new_url, tmp_path, record_property):
    """Three copies on one database. Ben and Cal borrow the same drill at two of them, and Ana opens it at all three."""
    with programs(url := new_url(), 3, tmp_path) as started:
        a, b, c = addresses = [address for address, _ in started]
        raced, second = prepare([a], 2)
        ben, cal = people = [open_browser(name, at=at, viewport=PHONE) for name, at in (("ben", a), ("cal", b))]
        anas = [open_browser("ana", at=at, viewport=PHONE) for at in addresses]     # a window for each: one cookie counts at all ports

        def ana_reads(drill, name):
            for copy, ana in zip("abc", anas):
                show(ana, f"pickup/{drill}")
                heading = ana.get_by_role("heading", name="Hand over to")
                expect(heading).to_have_text(f"Hand over to {name}")
                if drill == raced:
                    record_property(f"Ana reads at {copy}", heading.inner_text())

        for page in people:
            now_form(page, raced, "17:00")                      # both read that it is free
        go = ben.evaluate("Date.now() + 300")
        for page in people:                                     # and both press in the same moment
            page.evaluate("""go => { const button = [...document.querySelectorAll('button')].find(b => b.textContent === 'Borrow now');
                                     setTimeout(() => button.click(), go - Date.now()); }""", go)
        for name, page in zip(("Ben", "Cal"), people):
            says(page, "R-1 is Confirmed|The slot is taken")
            record_property(f"{name} reads", words(page))
        [(winner, _)] = [one for one in zip(("Ben", "Cal"), people) if "R-1 is Confirmed" in words(one[1])]
        loser = cal if winner == "Ben" else ben
        says(loser, "^Not borrowed. The slot is taken for part of that time.* Request [0-9a-f]{16}$")
        expect(loser.get_by_text("No later time of that length is free.")).to_be_visible()
        ana_reads(raced, winner)
        number = loser.locator("#message code").inner_text()
        said = subprocess.run([sys.executable, Path(explain.__file__), *sorted(tmp_path.glob("*.log")), number],
                              capture_output=True, text=True).stdout
        record_property("the tool says", said)
        assert f"Request {number} at copy{people.index(loser) + 1}, " in said
        assert "The product said no: The slot is taken for part of that time." in said

        # Once more, and Cal asks after Ben.
        for page in people:
            now_form(page, second, "15:00")
        press(ben, "Borrow now")
        says(ben, "^Confirmed. The item is held for you. R-1 is Confirmed.")
        press(cal, "Borrow now")                                # his page still says that it is free
        says(cal, "^Not borrowed. The slot is taken for part of that time.")
        expect(cal.get_by_role("button", name="Use Sat, Jan 9, 2027, 3:30 PM to 4:30 PM")).to_be_visible()
        ana_reads(second, "Ben")
        assert promised_twice(urls_of(url)) == set()
        assert [page.problems for page in (*people, *anas)] == [[]] * 5


def test_the_page_without_a_database(open_browser, new_url, server, record_property):
    """One copy, and its database refuses everybody for a while. Ben has two tabs open: he presses in one and reloads the other."""
    url = new_url()
    with running(demo_app(url, shards=open_database(url, patience=3))) as address:        # as long as the product waits
        ana = Person(address, "ana@example.com")
        ana.post("/api/items/EQ-1001/windows", WINDOW)
        page = open_browser("ben", at=address, viewport=PHONE)
        show(page, "reserve/EQ-1001")
        choose(page, "Saturday, January 9", "14:00", "17:00")
        other = page.context.new_page()
        other.goto("/#/borrowing")
        expect(other.get_by_role("heading", name="My borrowing")).to_be_visible()
        keys = []
        page.on("request", lambda request: request.method == "POST" and keys.append(request.headers["idempotency-key"]))

        name = url.rsplit("/", 1)[1]
        with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
            db.execute(f"ALTER DATABASE {name} ALLOW_CONNECTIONS false")
            db.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s", [name])
            try:
                press(page, "Send request")
                says(page, "^Still waiting for an answer.")
                record_property("Ben reads while waiting", words(page))
                expect(page.locator("#message")).to_have_text(re.compile("^No answer. Your request may have arrived. Press again: it will not be done twice."
                                                                         " Request [0-9a-f]{16}$"), timeout=40_000)
                record_property("after the press", words(page))
                other.reload()
                expect(other.get_by_role("heading", name="This page did not load.")).to_be_visible(timeout=20_000)
                expect(other.locator("main .msg")).to_have_text(re.compile(f"^{UNREACHABLE} Request [0-9a-f]{{16}}$"))
                expect(other.locator("main .msg")).to_have_class("msg warn")
                assert other.get_by_label("Password").count() == 0          # he is still signed in, and nobody says otherwise
                record_property("after a reload", other.locator("main").inner_text().replace("\n", " "))
                shot(other, "page-failed-phone")
            finally:
                db.execute(f"ALTER DATABASE {name} ALLOW_CONNECTIONS true")
        while APPS[address].state.catalog.shards.people.breaker.resting:         # for 5 seconds nobody asks. Whoever presses sooner is told the same again
            page.wait_for_timeout(50)
        press(other, "Try again")
        expect(other.get_by_role("heading", name="My borrowing")).to_be_visible(timeout=15_000)
        record_property("when it is back, after Try again", other.locator("h1").inner_text())
        press(page, "Send request")
        says(page, "R-1 is Pending")
        record_property("when it is back, after the same press", words(page))
        reservations = ana.item()["reservations"]
        record_property("tries", len(keys))
        record_property("different keys", len(set(keys)))
        record_property("reservations", len(reservations))
        assert [r["id"] for r in reservations] == ["R-1"] and len(keys) == 5 and len(set(keys)) == 1
        assert page.problems == []


def lines_of(page, title="Log") -> list[str]:
    """What Activity says under this heading, without the times."""
    show(page, "activity")
    return page.locator("section").filter(has=page.get_by_role("heading", name=title, exact=True)).locator("li p").all_inner_texts()


def test_ben_reads_his_own_change_while_the_replica_stands_still(open_browser, new_url, replica, record_property):
    """The events are held back, and the replica may be as old as it likes, so only the number of his changes protects Ben.
    Ana learns of it at once where she has to act, and with the event where she only reads."""
    url = new_url()
    app = demo_app(url, replica_urls=replicas_of(replica, url), may_lag=1000)
    with running(app) as address:
        api = Person(address, "ana@example.com")
        api.post("/api/items/EQ-1001/windows", WINDOW)
        assert Person(address, "ben@example.com").post("/api/items/EQ-1001/reservations", SLOT).status_code == 200
        api.post("/api/items/EQ-1001/reservations/R-1/approve")
        ana, ben = open_browser("ana", at=address), open_browser("ben", at=address, viewport=PHONE)
        api.wait(1)                                                             # so that what comes now stands on top
        replica.catch_up()
        replica.pause()
        show(ben, "borrowing")
        press(ben, "Cancel reservation")
        agree(ben, "Cancel reservation")
        says(ben, "R-1 is Cancelled. The owner is told.")
        expect(ben.get_by_role("heading", name="Nothing is open")).to_be_visible()
        newest = lines_of(ben)[0]
        record_property("Ben's newest line", newest)
        assert newest == "Ben cancelled EQ-1001 · R-1"
        ended = ben.locator("section").filter(has=ben.get_by_role("heading", name="Past lending and borrowing")).locator("li")
        expect(ended).to_have_count(1)                                          # and the reservation is among the past ones

        newest = lines_of(ana)[0]                                               # she did nothing since, so the history answers her
        record_property("Ana's newest line", newest)
        assert newest == "Ana approved EQ-1001 · R-1"
        show(ana, "notifications")
        expect(ana.locator("main li").first).to_contain_text("Reservation requested")
        expect(ana.locator("main")).not_to_contain_text("Reservation cancelled")
        show(ana, "manage/EQ-1001")
        expect(ana.locator("main")).not_to_contain_text("R-1")                  # her drill is free again, and she sees it
        assert api.item()["reservations"] == []

        assert pass_on(app.state.catalog) == 1                                  # the replica still stands: no news comes from there any more
        newest = lines_of(ana)[0]
        record_property("Ana's newest line later", newest)
        assert newest == "Ben cancelled EQ-1001 · R-1"
        show(ana, "notifications")
        expect(ana.locator("main li").first).to_contain_text("Reservation cancelled")
        replica.resume()
        assert ana.problems == ben.problems == []


def test_what_ended_last_is_never_an_older_one(open_browser, new_url, replica, record_property):
    """Pickup and return asks for the history and for the past list. The one is made from the events, the other may come from the replica."""
    url, at, none = new_url(), "/api/items/EQ-1001", "You have no reservation or loan of this item."
    app = demo_app(url, replica_urls=replicas_of(replica, url), may_lag=1000)
    with running(app) as address:
        ana, ben = Person(address, "ana@example.com"), Person(address, "ben@example.com")
        later = SLOT | {"start": "2027-01-12T10:00", "end": "2027-01-12T11:00"}
        ana.post(at + "/windows", WINDOW)
        ana.post(at + "/windows", {"start": "2027-01-12T08:00", "end": "2027-01-12T18:00"})
        ben.post(at + "/reservations", SLOT)
        ana.post(at + "/reservations/R-1/approve")
        ana.wait(29 * 60)
        assert ben.get("/api/past").json()["lines"][0]["reason"] == "pickup missed"        # long ago
        ben.post(at + "/reservations", later)
        page = open_browser("ben", at=address, viewport=PHONE)
        replica.catch_up()
        replica.pause()
        assert ana.post(at + "/reservations/R-2/decline").status_code == 200

        def nothing_past(last, open_it=page.reload):
            open_it()
            expect(page.locator("main .msg")).to_contain_text(f"{none} The last one, {last}, has ended. The history says how")
            assert "R-1" not in page.locator("main").inner_text()
            return page.locator("main .msg").inner_text()

        said = nothing_past("R-2", lambda: show(page, "pickup/EQ-1001"))               # both are old: the last line there is his request
        record_property("while both are behind Ben reads", said)
        pass_on(app.state.catalog)
        assert ben.get(at + "/activity").json()["lines"][0]["what"] == "declined"
        record_property("with a new history and an old past list", nothing_past("R-2"))

        replica.resume()
        replica.catch_up()
        page.reload()
        expect(page.locator(".box.strong h2")).to_have_text("Declined")
        expect(page.locator("aside")).to_contain_text("Reservation R-2")
        record_property("after both have caught up", page.locator(".box.strong h2").inner_text())

        assert ben.post(at + "/reservations", later).json()["id"] == "R-3"
        assert ana.post(at + "/reservations/R-3/approve").json()["state"] == "Confirmed"
        pass_on(app.state.catalog)
        ana.wait(68 * 60)                                                       # nobody came. A worker saves it, and the event is held back
        assert ana.item()["reservations"] == []
        replica.catch_up()
        assert ben.get("/api/past").json()["lines"][0]["id"] == "R-3" and ben.web.get(at + "/activity").json()["lines"][0]["what"] == "approved"
        record_property("with an old history and a new past list", nothing_past("R-3"))          # not "It was not collected by" and a wrong time
        pass_on(app.state.catalog)
        page.reload()
        expect(page.locator(".box.strong")).to_contain_text("It was not collected by Tue, Jan 12, 2027, 10:30 AM.")
        assert page.problems == []


# --- one of the two databases is away -------------------------------------------------------------

LACKS = "Some items cannot be reached right now, so a list may lack them."
NOTHING = re.compile("Nothing is open|Nobody is waiting|No notifications yet|Nothing has happened|No items listed|Nothing fits|You have no part")


@contextmanager
def away(app, shard=2):
    """Nobody answers at this shard any more, as the program sees it. Shard 2 has the drill, and shard 1 the tent."""
    shard = app.state.catalog.shards.shards[shard - 1]
    connection = shard.pool.connection

    def nobody(*_, **__):
        raise psycopg.OperationalError("nobody there")
    shard.pool.connection = nobody
    try:
        yield
    finally:
        shard.pool.connection, shard.breaker.open = connection, False


@contextmanager
def no_views(app):
    """As if they were being made again, so the shards answer."""
    app.state.lists.views.now_complete(False)
    app.state.recent.shared.redis.flushdb()
    try:
        yield
    finally:
        app.state.lists.views.now_complete()


def test_only_a_list_that_lacks_something_says_so(open_browser, app, people, record_property):
    """Ben has three requests and three unread notices of the drill, and the tent is his. Then the drill's database is away.
    The views still have the lines of the drill, but nobody knows if they have all. Later they are away too, and the lines are missing."""
    ana, ben, cal = people
    for _ in range(3):
        r = ben.post("/api/items/EQ-1001/reservations", SLOT).json()["id"]
        ana.post(f"/api/items/EQ-1001/reservations/{r}/decline")
    page = open_browser("ben", viewport=PHONE, prepare=lambda page: page.clock.install())
    for _ in range(3):                                          # after the first Explore, so that the cache has no answer to it
        ben.post("/api/items/EQ-1001/reservations", SLOT)
    pass_on(app.state.catalog)
    note, count, seen = page.locator("#partial"), page.locator("#menu"), {}
    show(page, "borrowing")
    expect(page.locator(ROWS)).to_have_count(3)
    expect(count).to_have_text("Menu 3 unread")
    expect(note).to_be_empty()

    lists = {"explore": "Four-person tent", "borrowing": None, "equipment": "Four-person tent", "requests": None, "notifications": None,
             "activity": "Ben listed EQ-1002"}         # what each still has, or nothing
    others = ["item/EQ-1002", "reserve/EQ-1002", "manage/EQ-1002", "edit/EQ-1002", "pickup/EQ-1002", "activity/EQ-1002", "new", "profile"]
    with away(app):
        there = dict.fromkeys(("explore", "borrowing"), "Cordless power drill") | {"equipment": "Four-person tent", "requests": None,
                                                                                    "notifications": None, "activity": "Ben requested EQ-1001"}
        for screen, line in there.items():
            show(page, screen)
            expect(note).to_have_text(LACKS)
            expect(page.locator("main")).to_contain_text(line or "Nothing to show right now")
        show(page, "borrowing")
        record_property("the views still have", f"{page.locator(ROWS).count()} requests")
        expect(page.locator(ROWS)).to_have_count(3)

    with away(app), no_views(app):
        for screen in [*lists, *others]:
            show(page, screen)
            seen[screen] = "yes" if note.inner_text() == LACKS else note.inner_text() or "no"
            said = page.locator("main").inner_text()
            assert not NOTHING.search(said) and "did not load" not in said, screen
            if screen in lists:
                expect(page.locator("main")).to_contain_text(lists[screen] or "Nothing to show right now")
            if screen == "borrowing":
                record_property("Ben reads on My borrowing", page.locator("main .empty").inner_text().replace("\n", " "))
        record_property("is the note there?", "; ".join(f"{screen}: {yes_or_no}" for screen, yes_or_no in seen.items()))
        assert seen == dict.fromkeys(lists, "yes") | dict.fromkeys(others, "no")

        for screen in ("item/EQ-1002", "pickup/EQ-1002", "profile"):            # the count is a list too, but not one on the screen
            show(page, screen)
            with page.expect_response("**/api/notifications") as answer:
                page.clock.run_for(10_000)
            assert answer.value.headers["x-partial"] == "yes" and answer.value.json()["unread"] == 0
            expect(note).to_be_empty()
            expect(count).to_have_text("Menu 3 unread")
        record_property("the count", "3 before, 3 while the database is away")

        show(page, "explore")                                                   # a search that finds nothing says it too
        page.locator(".search summary").click()
        fill(page, "Search", name="drill")
        expect(page.locator("main .empty")).to_contain_text("Nothing to show right now")
        expect(note).to_have_text(LACKS)
        ana_there = open_browser("ana", viewport=PHONE)                         # the drill is all that Ana has
        show(ana_there, "equipment")
        expect(ana_there.locator("main .empty")).to_contain_text("What you look for may be among them.")
        expect(ana_there.get_by_role("link", name="List an item")).to_be_visible()

    press(page, "Try again")                                                    # the same search, and now it is complete
    expect(page.locator(ROWS)).to_have_count(1)
    expect(page.locator(ROWS)).to_contain_text("Cordless power drill")
    expect(note).to_be_empty()
    with away(app), no_views(app):
        show(page, "borrowing")
        expect(note).to_have_text(LACKS)
    press(page, "Try again")
    expect(page.locator(ROWS)).to_have_count(3)
    expect(note).to_be_empty()
    expect(page.locator("h1")).to_be_focused()
    assert page.problems == ana_there.problems == []


def test_a_reservation_without_its_code_says_so(open_browser, app, people, record_property):
    """No view holds a code or an address. The database with the drill is away: Ben still finds his reservation and his loan, and reads what is missing."""
    ana, ben, cal = people
    [ladder] = list_items(ana, 1)                               # in the same database as the drill
    ana.post(f"/api/items/{ladder}/windows", WINDOW | {"start": "2027-01-08T09:00"}), ana.post(f"/api/items/{ladder}/steps/borrow-now-on")
    ben.post(f"/api/items/{ladder}/reservations", {"kind": "Borrow now", "end": "2027-01-08T18:00"})
    ana.post(f"/api/items/{ladder}/reservations/R-1/handover", {"code": "4821", "condition": "Good"})
    ben.post("/api/items/EQ-1001/reservations", SLOT), ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    page = open_browser("ben", viewport=PHONE)
    row = lambda name: page.locator(ROWS).filter(has=page.get_by_role("link", name=name, exact=True))
    drill, loan = row("Cordless power drill"), row("Tent")
    show(page, "borrowing")
    expect(drill.locator(".bigcode")).to_have_text("4822")
    expect(loan).to_contain_text("Bring it tox")
    expect(page.get_by_text("cannot be reached")).to_have_count(0)
    with away(app):
        page.reload()
        expect(drill.locator(".chip")).to_have_text("Confirmed")
        expect(drill).to_contain_text("Sat, Jan 9, 2027, 2:00 PM. Collect it by 2:30 PM")
        expect(drill.locator(".msg")).to_contain_text("The pickup code and the address cannot be reached right now.")
        expect(loan).to_contain_text("Fri, Jan 8, 2027, 6:00 PM (in 8 hours)")
        expect(loan.locator(".msg")).to_contain_text("The address to bring it to cannot be reached right now.")
        expect(page.locator(".bigcode")).to_have_count(0)
        expect(page.locator("#partial")).to_have_text(LACKS)
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        record_property("the row", drill.locator(".msg").inner_text().replace("\n", " "))
    drill.get_by_role("button", name="Try again").click()
    expect(drill.locator(".bigcode")).to_have_text("4822")
    expect(drill).to_contain_text("12 Example Street, Ann Arbor")
    expect(loan).to_contain_text("Bring it tox")
    expect(page.get_by_text("cannot be reached")).to_have_count(0)
    record_property("code shown later", "yes")
    assert page.problems == []


SEVEN = ["Fri8", "Sat9", "Sun10", "Mon11", "Tue12", "Wed13", "Thu14"]
QUIET = "Free days are not shown at this moment. Each item has its calendar."


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_explore_shows_seven_days(open_browser, app, people, size, record_property):
    """Free, taken, kept by the owner, paused and never opened, in two time zones, in pictures and in words. And what stands there without the views."""
    ana, ben, cal = people
    make = lambda name, **more: ana.post("/api/items", THING | {"name": name} | more).json()["code"]
    kept, paused, saw = make("Kept"), make("Paused " + "x" * 90), make("Saw", time_zone="America/Chicago")
    for code in (kept, paused, saw):
        ana.post(f"/api/items/{code}/windows", {"start": "2027-01-10T09:00", "end": "2027-01-10T18:00"})
    ana.post(f"/api/items/{kept}/blocks", {"start": "2027-01-08T00:00", "end": "2027-01-10T09:00"})
    ana.post(f"/api/items/{paused}/steps/pause")
    ben.post("/api/items/EQ-1001/reservations", SLOT), ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    page, paths = open_browser("cal", viewport=size), []
    row = lambda code: page.locator(ROWS).filter(has_text=code)
    days = lambda code: [text.replace("\n", "") for text in row(code).locator(".strip li").all_text_contents()]
    said = lambda code: row(code).locator("p.small b").inner_text()

    def fits():
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")

    expect(page.locator(".legend")).to_contain_text("Not offered")
    nothing = dict.fromkeys(SEVEN, "Not offered")
    of = lambda **found: [day + word for day, word in (nothing | found).items()]
    assert days("EQ-1001") == of(Sat9="Partly free") and days("EQ-1002") == days(paused) == of()
    assert days(kept) == of(Fri8="Owner keeps it", Sat9="Owner keeps it", Sun10="Partly free") and days(saw) == of(Sun10="Free")
    assert said("EQ-1001") == "Friday, January 8: not offered. Next free day: Sat, Jan 9."
    assert said("EQ-1002") == "Friday, January 8: not offered. No free day in these seven."
    assert said(paused) == "Paused by the owner. It takes no new requests."
    assert said(kept) == "Friday, January 8: owner keeps it all day. Next free day: Sun, Jan 10."
    heard = row("EQ-1001").locator("p.sr").inner_text()         # one sentence, and the bars are hidden from whoever listens
    record_property("a screen reader says", heard)
    assert heard == "Seven days: Friday not offered, Saturday partly free, Sunday not offered, Monday not offered, Tuesday not offered, " \
                    "Wednesday not offered, Thursday not offered."
    expect(page.locator("[aria-hidden=true] > .strip")).to_have_count(5)
    expect(page.locator(".strip .sel")).to_have_count(0)
    assert not re.search(r"R-1|Ben", page.locator("main").inner_html())
    fits()

    if size == PHONE:
        page.locator(".search summary").click()
    fill(page, "Search", start="2027-01-10T10:00", end="2027-01-10T12:00")      # the strip begins with that day, and it is marked
    expect(page.locator(ROWS)).to_have_count(2)
    assert days(saw)[0] == "Sun10Free" and len(days(saw)) == 7 and said(saw) == "Sunday, January 10: free 9:00 AM to 6:00 PM."
    expect(row(saw).locator(".strip .sel")).to_have_text("Sun10Free")
    fits()

    app.state.lists.views.now_complete(False)                   # as if they were being made again
    app.state.recent.shared.redis.flushdb()
    page.on("request", lambda request: "/api/" in request.url and paths.append(request.url.split("/api/")[1].partition("?")[0]))
    page.reload()
    expect(page.get_by_text(QUIET)).to_be_visible()
    expect(page.locator(ROWS)).to_have_count(5)
    expect(page.locator(".strip")).to_have_count(0)
    expect(page.locator(".legend")).to_have_count(0)
    expect(page.locator("#partial")).to_be_empty()              # no item is missing
    record_property("questions for the list without a strip", paths.count("items"))
    assert paths.count("items") == 1 and not [path for path in paths if path.startswith("items/")]
    fits()
    assert page.problems == []


def test_pages_while_a_part_goes_and_comes_back(open_browser, app, people, record_property):
    """Without the views, which would have every line."""
    ana, ben, cal = people
    list_items(ana, 50)
    page = open_browser(viewport=PHONE)
    rows, more, note = page.locator(ROWS), page.get_by_role("button", name="Show more"), page.locator("#partial")
    beside = page.locator("main [role=alert]")
    with away(app), no_views(app):                              # the first page lacks something, and the rest does not
        fill(page, "Sign in", email="cal@example.com", password=DEMO_PASSWORD)
        expect(rows).to_have_count(20)
        expect(note).to_have_text(LACKS)
    more.click()
    expect(rows).to_have_count(32)                              # EQ-1002 to EQ-1040 without the odd ones, then all from EQ-1041 on
    expect(more).to_be_hidden()
    expect(note).to_have_text(LACKS)                            # what is missing lies before the place where the second page began
    expect(beside).to_be_empty()
    assert len(set(codes_on(page))) == 32
    record_property("began while a part was away", "32 of 52 items, and the note stays")

    visit(page, "Explore")                                      # a new list
    expect(note).to_be_empty()
    expect(rows).to_have_count(20)
    with away(app), no_views(app):                              # the first page has everything, and the second does not
        more.click()
        expect(beside).to_have_text(LACKS)
        expect(note).to_have_text(LACKS)
        expect(rows.nth(20)).to_be_focused()                    # the reader goes on at the first new line
        number = rows.count()
        chosen = rows.filter(has_text="EQ-1022").get_by_role("link").first
        chosen.click()
        expect(page.get_by_role("heading", name="About this item")).to_be_visible()
        expect(note).to_be_empty()
        page.go_back()
        expect(rows).to_have_count(number)
        expect(note).to_have_text(LACKS)                        # it belongs to the list, so it comes back with it
        expect(beside).to_have_text(LACKS)
        expect(chosen).to_be_focused()
        page.locator(".search summary").click()
        fill(page, "Search", name="tent")
        expect(beside).to_be_empty()                            # another list
        expect(note).to_have_text(LACKS)
    page.locator(".search summary").click()
    press(page, "Search")
    expect(note).to_be_empty()                                  # a new search is a new list
    while more.is_visible():
        number = rows.count()
        more.click()
        expect(rows).not_to_have_count(number)
    record_property("a new list later", f"{rows.count()} of 51 tents, without the note")
    assert rows.count() == len(set(codes_on(page))) == 51 and page.problems == []


def test_one_notice_is_read_and_the_page_stays(open_browser, people, record_property):
    ana, ben, cal = people
    for code in [*list_items(ana, 2), "EQ-1001"]:               # each of the three items has an N-1
        ana.post(f"/api/items/{code}/windows", WINDOW)
        r = ben.post(f"/api/items/{code}/reservations", SLOT).json()["id"]
    ben.post("/api/items/EQ-1001/reservations/R-1/withdraw")
    for _ in range(21):
        ben.post("/api/items/EQ-1001/reservations", SLOT)
    page, sent = open_browser("ana", viewport=PHONE, prepare=lambda page: page.clock.install()), []
    page.on("request", lambda request: request.method == "POST" and sent.append(request.post_data_json))
    rows, unread, menu = page.locator(ROWS), page.locator("[data-unread]"), page.locator("#menu")
    at_server = lambda: ana.get("/api/notifications").json()["unread"]
    show(page, "notifications")
    expect(rows).to_have_count(20)
    expect(menu).to_have_text("Menu 25 unread")

    fifth = rows.nth(4)
    button = fifth.get_by_role("button", name=re.compile("^Mark as read: Reservation requested, EQ-1001$"))
    page.route("**/read", lambda route: route.abort())          # no answer: nothing is said to be read
    button.click()
    says(page, "^No answer.")
    expect(unread).to_have_count(20)
    expect(button).to_be_enabled()
    page.unroute("**/read")
    sent.clear()
    show(page, "profile"), show(page, "notifications")
    button.scroll_into_view_if_needed()
    text, place = fifth.locator("p").first.inner_text(), (page.evaluate("scrollY"), page.evaluate(TOP_OF, 5))
    button.click()
    expect(unread).to_have_count(19)
    expect(fifth).to_be_focused()
    assert (page.evaluate("scrollY"), page.evaluate(TOP_OF, 5)) == place and fifth.locator("p").first.inner_text() == text
    assert fifth.get_attribute("data-unread") is None and fifth.get_by_role("button").count() == 0
    expect(menu).to_have_text("Menu 24 unread")
    [[one]] = [body["shown"] for body in sent]
    record_property("sent after one press", f"{one['item']} {one['id']}")
    record_property("unread at the server then", at_server())
    assert at_server() == 24 and sum(n["read"] for n in ana.get("/api/notifications").json()["lines"]) == 1

    page.get_by_role("button", name="Show more").click()
    expect(rows).to_have_count(25)
    name = re.compile("^Mark as read: Reservation requested, EQ-1003$")         # its N-1, and not the N-1 of the other two
    page.get_by_role("button", name=name).click()
    expect(page.get_by_role("button", name=name)).to_have_count(0)
    assert sent.pop() == {"shown": [{"item": "EQ-1003", "id": "N-1"}]} and at_server() == 23
    expect(rows).to_have_count(25)
    expect(unread).to_have_count(23)

    ben.post("/api/items/EQ-1001/reservations/R-2/withdraw")                    # arrives while Ana is reading
    sent.clear()
    press(page, "Mark these as read")
    expect(unread).to_have_count(0)
    expect(rows).to_have_count(25)
    expect(menu).to_have_text("Menu")
    expect(page.get_by_role("button", name="Mark these as read")).to_be_hidden()
    expect(rows.first).to_be_focused()
    record_property("sent after Mark these as read", len(sent[0]["shown"]))
    record_property("unread on the page", unread.count())
    record_property("unread at the server", at_server())
    assert len(sent) == 1 and len(sent[0]["shown"]) == 23 and at_server() == 1
    page.clock.run_for(10_000)
    expect(menu).to_have_text("Menu 1 unread")                                  # the new one, and only it
    press(page, "Show them")
    expect(unread).to_have_count(1)
    expect(unread).to_contain_text("withdrew the request")
    assert page.problems == []


def test_an_item_that_cannot_be_reached_and_one_that_can(open_browser, app, people, record_property):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1002/windows", WINDOW)
    page, keys = open_browser("cal", viewport=PHONE), []
    page.on("request", lambda request: "EQ-1001/reservations" in request.url and keys.append(request.headers["idempotency-key"]))
    show(page, "reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    other = page.context.new_page()
    with away(app):
        other.goto("/#/item/EQ-1001")
        expect(other.get_by_role("heading", name="This page did not load.")).to_be_visible()
        expect(other.locator("main .msg")).to_have_text(re.compile(f"^{UNREACHABLE} Request [0-9a-f]{{16}}$"))
        expect(other.locator("main .msg")).to_have_class("msg warn")
        expect(other.locator("main .actions")).to_have_text("Try againExplore")         # the other items may well be there
        expect(other.locator("#partial")).to_be_empty()
        record_property("the page", other.locator("main").inner_text().replace("\n", " "))
        press(page, "Send request")
        says(page, "^Still waiting|^No answer. Your request may have arrived.")
        expect(page.locator("#message")).to_contain_text("Press again: it will not be done twice.", timeout=15_000)
        record_property("after the press", words(page))
        tent = page.context.new_page()                          # the other item can be borrowed all the while
        tent.goto("/#/reserve/EQ-1002")
        choose(tent, "Saturday, January 9", "14:00", "17:00")
        press(tent, "Send request")
        says(tent, "^Request sent. R-1 is Pending.")
        expect(tent.locator("#partial")).to_have_text(LACKS)    # his list has the tent, and may lack something
        record_property("the tent meanwhile", words(tent))
    press(other, "Try again")
    expect(other.get_by_role("heading", name="Cordless power drill")).to_be_visible()
    press(page, "Send request")
    says(page, "^Request sent. R-1 is Pending.")
    reservations = ana.item()["reservations"]
    record_property("tries", len(keys))
    record_property("reservations later", len(reservations))
    assert [r["id"] for r in reservations] == ["R-1"] and len(set(keys)) == 1 and len(keys) == 5 and page.problems == []


def test_a_held_key_asks_once(open_browser, people):
    page = open_browser("ben")
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "15:00")
    expect(page.get_by_text("Free for this whole time.")).to_be_visible()
    asked = []
    page.on("request", lambda request: "/free" in request.url and asked.append(request.url))
    page.get_by_label("Return time").first.focus()
    page.keyboard.press("Tab")                                  # to the minutes
    for _ in range(12):
        page.keyboard.press("ArrowUp")
    expect(page.get_by_text("Free for this whole time.")).to_be_hidden()        # said of a time that is no longer chosen
    expect(page.get_by_text("Free for this whole time.")).to_be_visible()
    page.wait_for_timeout(600)
    assert len(asked) == 1 and "end=2027-01-09T15%3A12" in asked[0]


def test_a_time_that_cannot_be_checked_can_still_be_sent(open_browser, people):
    page = open_browser("ben")
    page.route("**/free?*", lambda route: route.abort())
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    expect(page.get_by_text("We could not check this time. You can send the request all the same.")).to_be_visible()
    expect(page.locator("#message")).to_be_empty()
    press(page, "Send request")
    says(page, "R-1 is Pending")


# --- not now: many people search, or a question takes too long -------------------------------------------

BUSY = "Many people are searching at this moment. Try again in a few seconds."
NUMBER = "Request [0-9a-f]{16}"


@contextmanager
def busy(app, *lists):
    """These lists of the product are refused, as with a full share. Notes who asked for which."""
    asked = []
    with pytest.MonkeyPatch.context() as patch:
        for name in lists:
            def refuse(who, *_, name=name, **__):
                asked.append(name)
                raise TooBusy(BUSY)
            patch.setattr(app.state.lists, name, refuse)
        yield asked


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_a_search_that_is_refused_says_why(open_browser, app, people, size, record_property):
    ana, ben, cal = people
    for _ in range(3):
        ana.post("/api/items", THING | {"name": "Hammer drill"})
    page = open_browser("ben", viewport=size)
    rows, name, message = page.locator(ROWS), page.locator("form [name=name]").first, page.locator("#message .msg")
    change = page.locator(".search summary")
    change.click() if size == PHONE else None
    fill(page, "Search", name="drill")
    expect(rows).to_have_count(4)
    before = rows.all_inner_texts()
    change.click() if size == PHONE else None

    with busy(app, "search") as asked:
        fill(page, "Search", name="tent")
        says(page, f"^Not searched. Below is the list from before. {BUSY}Try again {NUMBER}$")
        expect(message).to_have_class("msg warn")
        expect(message).to_be_in_viewport()
        assert rows.all_inner_texts() == before                 # every line of it
        expect(name).to_have_value("tent")
        expect(name).to_be_visible()                            # on a phone the form is still open
        record_property("the message", words(page))
        record_property("lines on the screen", rows.count())
        asked.clear()
        page.wait_for_timeout(5000)
        record_property("questions sent without a press", len(asked))
        assert asked == []
        number = message.locator("code").inner_text()
        press(page, "Try again")                                # still busy, and still the same
        expect(message).not_to_contain_text(number)
        says(page, "^Not searched. Below is the list from before.")
        assert asked == ["search"] and rows.all_inner_texts() == before
    press(page, "Search")
    expect(rows).to_contain_text(["Four-person tent"])
    expect(rows).to_have_count(1)
    expect(page.locator("#message")).to_be_empty()
    expect(name).to_have_value("tent")
    expect(name).to_be_visible(visible=size == DESKTOP)         # folded after a search that worked
    assert page.problems == []


def test_the_first_list_is_refused_and_the_form_is_there(open_browser, app, people, record_property):
    ana, ben, cal = people
    page = open_browser("ben", viewport=PHONE)
    show(page, "profile")
    rows, wrong, form = page.locator(ROWS), page.locator("main [data-refused]"), page.locator(".search")
    app.state.recent.shared.redis.flushdb()                     # or the cache still has the list of a moment ago
    with busy(app, "search") as asked:
        show(page, "explore")
        expect(page.locator("h1")).to_have_text("Explore")
        expect(form.locator("summary")).to_have_text("Any timeAll itemsChange")
        expect(wrong).to_have_text(re.compile(f"^This list did not load. {BUSY} {NUMBER}Try again$"))
        expect(wrong.locator(".msg")).to_have_class("msg warn")
        assert not NOTHING.search(page.locator("main").inner_text())
        record_property("the message", wrong.locator(".msg").inner_text())
        record_property("lines on the screen", rows.count())
        asked.clear()
        page.wait_for_timeout(5000)
        record_property("questions sent without a press", len(asked))
        assert asked == []

        form.locator("summary").click()                         # to ask for less
        fill(page, "Search", name="tent")
        expect(form.locator("summary")).to_have_text("Any timetentChange")
        expect(wrong).to_contain_text(BUSY)
        expect(wrong.get_by_role("button", name="Try again")).to_be_focused()
        expect(page.get_by_label("Name", exact=True)).to_have_value("tent")
        expect(page.locator("#message")).to_be_empty()          # nothing is there from before, so nobody says so
        fill(page, "Search", name="tent", start="2027-01-09T10:00")         # a real no is one here too
        says(page, "^Not searched. Give a pickup time and a return time, or neither.")
        expect(page.locator("#message .msg")).to_have_class("msg bad")
        asked.clear()

        show(page, "item/EQ-1002")
        page.go_back()                                          # a list that never came is not kept, so it is asked for again
        expect(wrong).to_contain_text(BUSY)
        assert asked == ["search"]
    press(page, "Try again")
    expect(rows).to_have_count(2)
    expect(wrong).to_have_count(0)
    expect(page.locator("h1")).to_be_focused()
    show(page, "item/EQ-1002")
    page.go_back()                                              # and this one is
    expect(rows).to_have_count(2)
    assert page.problems == []


def test_one_half_of_activity_is_refused(open_browser, app, people, record_property):
    ana, ben, cal = people
    lend(ana, ben)
    for path, body in (("steps/claim", None), ("steps/acknowledge", None), ("inspection", {"passed": True, "condition": "Good"})):
        assert (ana if path != "steps/claim" else ben).post(f"/api/items/EQ-1001/{path}", body).status_code == 200
    page = open_browser("ben", viewport=PHONE)
    wrong = page.locator("main [data-refused]")
    section = lambda title: page.locator("section").filter(has=page.get_by_role("heading", name=title, exact=True))
    paths = []
    page.on("request", lambda request: paths.append(request.url.split("/api/")[-1].strip("?")))
    past, log = section("Past lending and borrowing"), section("Log")
    for name, half, other in (("past", past, log), ("activity", log, past)):
        show(page, "profile")
        with busy(app, name) as asked:
            show(page, "activity")
            expect(half.locator("[data-refused]")).to_have_text(re.compile(f"^This list did not load. {BUSY} {NUMBER}Try again$"))
            expect(half.locator(".msg")).to_have_class("msg warn")
            expect(wrong).to_have_count(1)
            expect(other.locator("li")).to_have_count(count := other.locator("li").count())
            assert count
            record_property("the message", half.locator(".msg").inner_text().replace("\n", " "))
            record_property("lines of the other half", count)
            asked.clear()
            number = half.locator(".msg code").inner_text()
            press(page, "Try again")
            expect(half.locator(".msg code")).not_to_have_text(number)
            expect(half.get_by_role("button", name="Try again")).to_be_focused()
            assert asked == [name]
        paths.clear()
        press(page, "Try again")
        expect(half.locator("li").first).to_be_visible()
        expect(half.get_by_role("heading")).to_have_count(1 + (name == "past"))
        expect(half.get_by_role("heading").first).to_be_focused()
        expect(wrong).to_have_count(0)
        assert [path for path in paths if path != "notifications"] == [name] and other.locator("li").count() == count      # one press, one question

    show(page, "profile")
    with busy(app, "past", "activity"):                         # nothing at all: that is a screen that did not load
        show(page, "activity")
        expect(page.locator("main")).to_have_text(re.compile(f"^This page did not load.{BUSY} {NUMBER}Try againExplore$"))
    newcomer = open_browser("cal", viewport=PHONE)
    with busy(app, "past"):
        show(newcomer, "activity")
        expect(newcomer.locator("main .empty")).to_contain_text("Nothing has happened yet")        # the log is there and has no line, so this is true
    assert page.problems == newcomer.problems == []


def test_pickup_and_return_does_not_need_the_history(open_browser, app, people, record_property):
    """A whole loan from the page, while every place for searches is taken."""
    ana, ben, cal = people
    ana.post("/api/items/EQ-1001/windows", WINDOW)
    said = []
    with busy(app, "search", "activity", "past") as asked:
        ana_there = open_browser("ana", viewport=DESKTOP)
        ben_there = open_browser("ben", viewport=PHONE)
        both = ana_there, ben_there

        def fine(page, screen):
            page.reload() if page.url.endswith(f"/#/{screen}") else show(page, screen)
            page.locator("main:not([aria-busy]) h1").wait_for()
            assert "did not load" not in page.locator("main").inner_text() and page.locator("main .msg.warn, main .msg.bad").count() == 0
        fine(ben_there, "pickup/EQ-1001")                       # nothing yet
        expect(ben_there.locator("main")).to_contain_text("You have no reservation or loan of this item.")
        fine(ben_there, "reserve/EQ-1001")
        choose(ben_there, "Saturday, January 9", "14:00", "17:00")
        expect(ben_there.get_by_text("Free for this whole time.")).to_be_visible()
        press(ben_there, "Send request")
        says(ben_there, "^Request sent.")
        pass_on(app.state.catalog)                              # a moment later it is in her list
        fine(ana_there, "requests")
        press(ana_there, "Approve")
        says(ana_there, "^Approved.")
        ana.wait(28 * 60 + 10)
        fine(ben_there, "borrowing")
        code = ben_there.locator(".bigcode").inner_text()
        fine(ana_there, "pickup/EQ-1001")
        fill(ana_there, "Hand over", code=code, condition="Good")
        says(ana_there, "^Handed over.")
        fine(ben_there, "pickup/EQ-1001")
        press(ben_there, "It is back")
        says(ben_there, "^Ana is asked to confirm it.")
        fine(ana_there, "pickup/EQ-1001")
        press(ana_there, "Acknowledge the return")
        says(ana_there, "Awaiting inspection")
        fill(ana_there, "Pass: release it", condition="Clean")
        says(ana_there, "^Passed. EQ-1001 is In service and ready.")
        for page in both:                                       # it is over, and what ended last is an extra
            fine(page, "pickup/EQ-1001")
        assert "activity" in asked
        said.append(ben_there.locator("main").inner_text())
    assert "Returned" not in said[0]
    ben_there.reload()
    expect(ben_there.get_by_role("heading", name="Return acknowledged")).to_be_visible()
    [loan] = ben.get("/api/past").json()["lines"]
    record_property("the loan", f"{loan['id']} is {loan['state']}")
    assert loan["state"] == "Returned" and ana_there.problems == ben_there.problems == []


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_every_other_place_says_not_now_in_yellow(open_browser, app, people, size, record_property):
    """"Show more", a screen, the question whether a time is free, and the first question of all. A press never gets such an answer."""
    ana, ben, cal = people
    list_items(ana, 25)
    ana.post("/api/items/EQ-1001/windows", WINDOW)
    page = open_browser("ben", viewport=size)
    rows, beside = page.locator(ROWS), page.locator("main [role=alert]")
    with busy(app, "search") as asked:
        press(page, "Show more")
        expect(beside).to_have_text(re.compile(f"^More lines could not be loaded. {BUSY} {NUMBER}$"))
        expect(beside.locator(".msg")).to_have_class("msg warn")
        expect(rows).to_have_count(20)
        record_property("Show more", beside.inner_text().replace("\n", " "))
    press(page, "Show more")
    expect(rows).to_have_count(27)
    expect(beside).to_be_empty()
    with busy(app, "activity"):
        show(page, "activity/EQ-1001")
        expect(page.locator("main")).to_have_text(re.compile(f"^This page did not load.{BUSY} {NUMBER}Try againExplore$"))
        record_property("a screen", page.locator("main").inner_text().replace("\n", " "))
    press(page, "Try again")
    expect(page.get_by_role("heading", name="History: Cordless power drill")).to_be_focused()

    show(page, "reserve/EQ-1001")
    refuse = lambda route: route.fulfill(status=503, json={"refused": UNREACHABLE})
    page.route("**/free?*", refuse)
    choose(page, "Saturday, January 9", "14:00", "17:00")
    expect(page.get_by_text("We could not check this time. You can send the request all the same.")).to_be_visible()
    page.route("**/reservations", lambda route: route.fulfill(status=503, json={"refused": UNREACHABLE}))
    press(page, "Send request")
    says(page, f"^No answer. Your request may have arrived. Press again: it will not be done twice. {NUMBER}$")
    page.unroute("**/reservations")
    press(page, "Send request")
    says(page, "R-1 is Pending")

    page.route("**/api/me", refuse)
    page.reload()
    expect(page.locator("main")).to_have_text(re.compile(f"^This page did not load.{UNREACHABLE} {NUMBER}Try again$"))
    record_property("a reload", page.locator("main").inner_text().replace("\n", " "))
    page.get_by_role("link", name="ResourceHub").click()        # another way to go on. Nobody knows yet who this is
    expect(page.locator("main")).to_contain_text("This page did not load.")
    page.wait_for_timeout(300)
    assert page.get_by_label("Password").count() == 0
    page.unroute("**/api/me")
    press(page, "Try again")
    expect(page.locator("h1")).to_have_text("Explore")
    assert page.problems == []


# --- lists, and what the owner manages ------------------------------------------------------------

def test_searching(open_browser, people):
    ana, ben, cal = people
    ana.post("/api/items/EQ-1001/windows", {"start": "2027-01-08T08:00", "end": "2027-01-08T18:00"})
    ana.post("/api/items/EQ-1001/steps/borrow-now-on")
    page = open_browser("cal")
    names = page.locator("main h2 a")
    expect(names).to_have_text(["Cordless power drill", "Four-person tent"])
    fill(page, "Search", start="2027-01-09T10:00")              # the server says what is missing, and the list stays
    says(page, "Not searched. Give a pickup time and a return time, or neither.")
    fill(page, "Search", end="2027-01-09T12:00")
    expect(names).to_have_text(["Cordless power drill"])
    expect(page.locator(".head")).to_contain_text("free Sat, Jan 9, 2027, 10:00 AM to 12:00 PM")
    expect(page.get_by_role("heading", name="Explore")).to_be_focused()
    expect(page.locator("#message")).to_be_empty()

    fill(page, "Search", name="tent", area="Ypsilanti")
    expect(page.locator(".empty")).to_contain_text(
        'No item named "tent" in Ypsilanti is free Sat, Jan 9, 2027, 10:00 AM to 12:00 PM.')
    press(page, "Search all areas")
    expect(page.locator(".empty")).to_contain_text('No item named "tent" is free')
    assert page.get_by_label("Area").input_value() == ""
    press(page, "Search at any time")
    expect(names).to_have_text(["Four-person tent"])

    fill(page, "Available now", name="", start="2027-01-09T10:00")
    expect(names).to_have_text(["Cordless power drill"])
    expect(page.locator(".head")).to_contain_text("ready now and free for the next hour")
    borrow = page.get_by_role("link", name="Borrow now")
    expect(borrow).to_have_count(1)
    press(page, "Show all items")
    expect(names).to_have_count(2)
    expect(borrow).to_have_count(0)                             # nobody asked here if they are free
    press(page, "Available now")
    visit(page, "Borrow now Cordless power drill")
    expect(page.locator("aside h2").first).to_have_text("Borrow now")
    assert page.problems == []


def test_a_search_without_an_answer_keeps_the_list(open_browser, people):
    page = open_browser("cal", viewport=PHONE)
    page.route("**/api/items?*", lambda route: route.abort())
    page.locator(".search summary").click()
    fill(page, "Search", name="tent")
    says(page, "The search did not finish.")
    expect(page.locator("main h2 a")).to_have_count(2)
    page.unroute("**/api/items?*")
    press(page, "Try again")
    expect(page.locator("main h2 a")).to_have_text(["Four-person tent"])
    expect(page.locator("#message")).to_be_empty()
    expect(page.get_by_label("Name")).to_be_hidden()            # folded, so that the result is on the screen
    page.set_viewport_size(DESKTOP)
    page.get_by_text("Change").click()                          # a wide window can still open it
    expect(page.get_by_label("Name")).to_have_value("tent")


def test_a_dialog_holds_the_keyboard(open_browser, people):
    ana, ben, cal = people
    page = open_browser("ana")
    page.goto("/#/manage/EQ-1001")
    retire, question = page.get_by_role("button", name="Retire item", exact=True), page.get_by_role("alertdialog")
    retire.focus()
    page.keyboard.press("Enter")
    expect(question.get_by_role("button", name="Keep item")).to_be_focused()        # the harmless one
    for _ in range(6):
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement === document.body || !!document.activeElement.closest('dialog')")
    page.keyboard.press("Escape")
    expect(question).to_have_count(0)
    expect(retire).to_be_focused()
    expect(page.locator("#message")).to_be_empty()
    assert ana.item()["state"] == "In service"
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")                                # on "Keep item"
    expect(question).to_have_count(0)
    assert ana.item()["state"] == "In service"

    page.keyboard.press("Enter")
    expect(question).to_be_visible()
    page.evaluate("location.hash = '/equipment'")               # the question does not outlive its screen
    expect(page.get_by_role("heading", name="My equipment")).to_be_visible()
    expect(question).to_have_count(0)

    page.goto("/#/manage/EQ-1001")
    press(page, "Retire item")
    agree(page, "Retire item")
    says(page, "EQ-1001 is Retired")
    expect(page.locator("#message")).to_be_focused()
    assert ana.item()["state"] == "Retired"
    assert page.problems == []


def test_enter_decides_nothing_in_the_inspection(open_browser, people):
    """A browser presses the first button of a form at Enter. That would pass an item that nobody looked at."""
    ana, ben, cal = people
    code = list_in_state(ana, ben, "Awaiting inspection")
    ana.send("PATCH", f"/api/items/{code}", {"accessories": ["strap"]})
    page = open_browser("ana")
    show(page, f"pickup/{code}")
    page.get_by_label("Condition").fill("Clean")
    page.get_by_label("Condition").press("Enter")
    page.get_by_label("strap").press("Enter")
    page.wait_for_timeout(300)
    assert ana.item(code)["state"] == "Awaiting inspection" and page.locator("#message").inner_text() == ""
    page.get_by_label("Condition").fill("")
    press(page, "Fail: send to maintenance")                    # the browser asks for the condition first
    assert ana.item(code)["state"] == "Awaiting inspection"
    fill(page, "Fail: send to maintenance", condition="Broken")
    says(page, f"Sent to maintenance. {code} is Maintenance.")
    assert [(c["moment"], c["passed"], c["notes"]) for c in ana.item(code)["checks"]][-1] == ("at return", False, "Broken")
    assert page.problems == []


@pytest.mark.parametrize("screen", ["manage", "pickup"])
def test_the_owner_cancels_a_confirmed_reservation(open_browser, people, screen, record_property):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    page = open_browser("ana")
    page.goto(f"/#/{screen}/EQ-1001")
    press(page, "Cancel reservation")
    expect(page.get_by_role("alertdialog")).to_contain_text("Cancel Ben's reservation?")
    agree(page, "Keep reservation")
    assert ana.item()["reservations"][0]["state"] == "Confirmed"
    press(page, "Cancel reservation")
    agree(page, "Cancel reservation")
    says(page, "R-1 is Cancelled. Ben is told.")
    record_property("R-1", ana.get("/api/past").json()["lines"][0]["reason"])
    assert ana.item()["reservations"] == []
    newest = ben.get("/api/notifications").json()["lines"][0]
    assert newest["type"] == "Reservation cancelled" and "Ana cancelled" in newest["text"]


def test_the_borrower_cancels_and_withdraws(open_browser, people):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    ben.post("/api/items/EQ-1001/reservations", SLOT | {"start": "2027-01-09T10:00", "end": "2027-01-09T12:00"})
    page = open_browser("ben", viewport=PHONE)
    visit(page, "My borrowing")
    expect(page.locator("main h2")).to_have_text(["Next up", "Waiting for an answer"])
    press(page, "Withdraw request")
    says(page, "R-2 is Cancelled. The owner is told.")
    press(page, "Cancel reservation")
    agree(page, "Cancel reservation")
    says(page, "R-1 is Cancelled. The owner is told.")
    expect(page.get_by_role("heading", name="Nothing is open")).to_be_visible()
    assert ben.item()["reservations"] == []


def test_windows_are_listed_and_removed(open_browser, people):
    ana, ben, cal = people
    page = open_browser("ana")
    page.goto("/#/manage/EQ-1001")
    fill(page, "Add window", start="2027-01-10T09:00", end="2027-01-10T18:00", repeat=True, until="2027-01-30")
    says(page, "3 windows are open, one each week.")            # January 10, 17 and 24: the 31st is after the last day
    fill(page, "Block period", start="2027-01-10T12:00", end="2027-01-10T13:00")
    says(page, "That time is yours.")
    rows = page.locator(".list > li")
    expect(rows).to_have_text([re.compile(text) for text in (
        "Open.*Jan 9, .*Remove W-1", "Open.*Jan 10, .*Remove W-2", "Owner keeps it.*Jan 10, 2027, 12:00 PM to 1:00 PM.*Remove B-1",
        "Open.*Jan 17, .*Remove W-3", "Open.*Jan 24, .*Remove W-4")])
    press(page, "Remove B-1")
    says(page, "B-1 is gone.")
    expect(rows).to_have_count(4)

    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    press(page, "Remove W-1")
    says(page, "R-1 is Confirmed and needs W-1, so it cannot be removed.")
    fill(page, "Block period", start="2027-01-09T12:00", end="2027-01-09T16:00")
    says(page, "Not blocked. R-1 is Confirmed for that time, so the owner cannot block it.")
    ben.post("/api/items/EQ-1001/reservations/R-1/cancel")
    press(page, "Remove W-1")
    says(page, "W-1 is gone.")
    assert [row["id"] for row in ana.item()["calendar"]] == ["W-2", "W-3", "W-4"]


def list_in_state(ana, ben, state):
    """A new item of Ana's that is in this state. Returns its code."""
    details = {"name": state, "category": "Sports", "description": "A thing", "accessories": [], "condition_notes": "Good",
               "general_area": "Ann Arbor, MI", "pickup_address": "1 Elm Street", "time_zone": "America/Detroit"}
    code = ana.post("/api/items", details).json()["code"]
    at = f"/api/items/{code}"
    steps = {"In service": [], "Paused": [(ana, "/steps/pause", None)], "Maintenance": [(ana, "/steps/maintenance", None)],
             "Missing": [(ana, "/reports/missing", {"account": "It is gone"})], "Retired": [(ana, "/steps/retire", None)]}
    if state in steps:
        steps = steps[state]
    elif state == "Pending":
        ana.post(at + "/windows", {"start": "2027-01-09T08:00", "end": "2027-01-09T20:00"})
        steps = [(ben, "/reservations", SLOT)]
    else:                                                       # it was lent out
        ana.post(at + "/windows", {"start": "2027-01-08T08:00", "end": "2027-01-08T20:00"})
        ana.post(at + "/steps/borrow-now-on")
        pickup_code = ben.post(at + "/reservations", {"kind": "Borrow now", "end": "2027-01-08T12:00"}).json()["pickup_code"]
        claim, missing = (ben, "/steps/claim", None), (ben, "/reports/missing", {"account": "I lost it"})
        steps = {"Confirmed": [], "On loan": [], "Return claimed": [claim], "Awaiting inspection": [(ana, "/steps/acknowledge", None)],
                 "Missing on loan": [missing], "Missing, and it is back": [missing, claim],
                 "Disputed": [claim, (ana, "/reports/dispute", {"account": "Not here"})]}[state]
        if state != "Confirmed":
            steps = [(ana, "/reservations/R-1/handover", {"code": pickup_code, "condition": "Good"}), *steps]
    for who, path, body in steps:
        assert who.post(at + path, body).status_code == 200
    return code


def finish(ana, ben, code) -> None:
    """Ends what Ben has open there. A member can have only three, and some tests need more."""
    at = f"/api/items/{code}"
    for r in ben.item(code)["reservations"]:
        if r["state"] == "Confirmed":
            assert ben.post(f"{at}/reservations/{r['id']}/cancel").status_code == 200
    if loan := ben.item(code)["loan"]:
        if loan["state"] == "Disputed":
            operator = Person(ana.web.base_url)
            operator.web.headers["authorization"] = "Bearer op"
            answer = operator.post(f"{at}/settlement", {"came_back": True})
        else:
            answer = ana.post(f"{at}/steps/{'found' if ana.item(code)['state'] == 'Missing' else 'acknowledge'}")
        assert answer.status_code == 200


OFFERED = {"In service": ["Send to maintenance", "Retire item"], "Paused": ["Send to maintenance", "Retire item"],
           "Maintenance": ["Mark as repaired", "Beyond repair: retire"], "On loan": [], "Return claimed": [],
           "Awaiting inspection": [], "Missing": [], "Missing on loan": [], "Retired": []}


@pytest.mark.parametrize("state", OFFERED)
def test_no_button_is_always_refused(open_browser, people, state):
    """Every step that Manage offers in this state is really taken. Each press gets an item of its own."""
    ana, ben, cal = people
    page = open_browser("ana")
    page.goto(f"/#/manage/{list_in_state(ana, ben, state)}")
    expect(page.get_by_role("heading", name=f"Manage: {state}")).to_be_visible()
    steps = page.locator("main > section button, aside button")
    assert steps.all_inner_texts() == OFFERED[state]
    toggles = page.locator("aside input[type=checkbox]").count()
    assert toggles == (0 if state == "Retired" else 2)
    for press_it in [*(lambda n=n: steps.nth(n).click() for n in range(len(OFFERED[state]))),
                     *(lambda n=n: page.locator("aside input[type=checkbox]").nth(n).click() for n in range(toggles))]:
        show(page, f"manage/{list_in_state(ana, ben, state)}")
        press_it()
        if (question := page.get_by_role("alertdialog")).count():
            question.get_by_role("button").last.click()
        expect(page.locator("#message .msg.ok")).to_be_visible()
    assert page.problems == []


REPORTS = ["Send damage report", "Report it missing"]
PICKUP = {                      # state: the heading and every button that the owner has, then the borrower
    "In service": ("Nothing is out", REPORTS, None, []),
    "Pending": ("Nothing is out", REPORTS, "Waiting for an answer", ["Withdraw request"]),
    "Confirmed": ("Hand over to Ben", ["Hand over", "Cancel reservation", *REPORTS], "Your pickup code", ["Cancel reservation"]),
    "On loan": ("With Ben until Fri, Jan 8, 2027, 12:00 PM", ["Acknowledge the return", *REPORTS],
                "Due Fri, Jan 8, 2027, 12:00 PM", ["It is back", *REPORTS]),
    "Missing on loan": ("Found, or lost for good?", ["Mark as found", "Confirm the loss", "Send", "Send damage report"],
                        "Marked Missing", ["I found it: it is back", "Send damage report"]),
    "Return claimed": ("Is it back?", ["Acknowledge the return", "Send", *REPORTS], "Waiting for the owner", ["Send damage report"]),
    "Missing, and it is back": ("Is it back?", ["Mark as found", "Send", "Send", "Send damage report"],
                                "Waiting for the owner", ["Send damage report"]),
    "Disputed": ("An operator will settle this", ["Send damage report"], "An operator will settle this", ["Send", "Send damage report"]),
    "Awaiting inspection": ("Inspect", ["Pass: release it", "Fail: send to maintenance", *REPORTS], "Return acknowledged", []),
    "Maintenance": ("In maintenance", REPORTS, None, []),
    "Missing": ("Found, or lost for good?", ["Mark as found", "Confirm the loss", "Send damage report"], None, []),
    "Retired": ("Retired", [], None, [])}


@pytest.mark.parametrize("state", PICKUP)
def test_pickup_and_return_offers_what_is_possible(open_browser, people, state):
    """In every state each side finds its next step, and every button there is really accepted."""
    ana, ben, cal = people
    owner_reads, owner_can, borrower_reads, borrower_can = PICKUP[state]
    for name, person, heading, can in (("ana", ana, owner_reads, owner_can), ("ben", ben, borrower_reads, borrower_can)):
        page = open_browser(name)
        for n in range(max(1, len(can))):                       # an item of its own for each press
            code = list_in_state(ana, ben, state)
            show(page, f"pickup/{code}")
            if heading:
                expect(page.locator(".box.strong h2")).to_have_text(heading)
            else:
                expect(page.get_by_text("You have no reservation or loan of this item.")).to_be_visible()
            page.evaluate("document.querySelectorAll('main details').forEach(details => details.open = true)")
            buttons = page.locator("main button")
            assert buttons.all_inner_texts() == can
            if not can:
                continue
            form = buttons.nth(n).locator("xpath=ancestor::form")
            if form.count():
                for place in form.locator("textarea").all():
                    place.fill("Seen on Friday")
                if can[n] == "Hand over":
                    form.locator("[name=code]").fill(ben.item(code)["reservations"][0]["pickup_code"])
            buttons.nth(n).click()
            if (question := page.get_by_role("alertdialog")).count():
                question.get_by_role("button").last.click()
            expect(page.locator("#message .msg.ok")).to_be_visible()
            finish(ana, ben, code)
        assert page.problems == []


NEXT = {"In service": "Manage", "Paused": "Manage", "Maintenance": "Manage", "On loan": "Pickup and return",
        "Return claimed": "Pickup and return", "Awaiting inspection": "Inspect", "Missing": "Pickup and return",
        "Missing on loan": "Pickup and return", "Retired": "History"}


def test_my_equipment_names_the_next_thing_to_do(open_browser, people):
    ana, ben, cal = people
    for state in NEXT:
        list_in_state(ana, ben, state)
    page = open_browser("ana", timezone_id="Asia/Tokyo")
    visit(page, "My equipment")
    for state, button in NEXT.items():
        row = page.locator(".list > li").filter(has=page.get_by_role("link", name=state, exact=True))
        expect(row.locator(".actions a")).to_have_text(f"{button} {state}")
    drill = page.locator(".list > li").filter(has=page.get_by_role("link", name="Cordless power drill", exact=True))
    expect(drill.locator(".strip li")).to_have_text(["Fri8Not offered", "Sat9Free", *(
        f"{day}Not offered" for day in ("Sun10", "Mon11", "Tue12", "Wed13", "Thu14"))])
    assert page.problems == []


def test_a_late_loan_and_the_reservation_behind_it(open_browser, people):
    """Ben is late, and Cal is next. Each reads what it means for them."""
    ana, ben, cal = people
    at = "/api/items/EQ-1001"
    for person, start, end in ((ben, "09:00", "11:00"), (cal, "12:00", "13:00")):
        person.post(at + "/reservations", SLOT | {"start": f"2027-01-09T{start}", "end": f"2027-01-09T{end}"})
    for number in (1, 2):
        ana.post(f"{at}/reservations/R-{number}/approve")
    ana.wait(23 * 60)
    ana.post(at + "/reservations/R-1/handover", {"code": "4821", "condition": "Good"})
    page = open_browser("ben")
    show(page, "borrowing")
    expect(page.locator(".list > li")).to_contain_text("Sat, Jan 9, 2027, 11:00 AM (in 2 hours)")
    ana.wait(135)
    page.reload()
    row = page.locator(".list > li")
    expect(row.locator(".chip")).to_have_text("Overdue")
    expect(row).to_contain_text("Return it now.")
    expect(row).to_contain_text("15 minutes")
    page = open_browser("cal")
    show(page, "borrowing")
    row = page.locator(".list > li")
    expect(row).to_contain_text("This pickup is at risk. R-2 is at risk: the item has not come back on time.")
    expect(row.get_by_role("link", name="Find another item")).to_be_visible()


def test_a_toggle_shows_what_the_server_says(open_browser, people):
    ana, ben, cal = people
    page = open_browser("ana")
    page.goto("/#/manage/EQ-1001")
    paused = page.get_by_label("Paused")
    paused.click()
    says(page, "Saved. Paused: on.")
    expect(paused).to_be_checked()
    assert ana.item()["paused"]
    page.route("**/steps/resume", lambda route: route.fulfill(status=409, json={"refused": "Not today."}))
    paused.click()
    says(page, "Not saved. Not today.")
    expect(paused).to_be_checked()                              # nothing was saved, so it is still on


def test_an_approval_that_came_too_late_reads_as_a_refusal(open_browser, people):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    page = open_browser("ana")
    visit(page, "Incoming requests")
    ana.post("/api/items/EQ-1001/blocks", {"start": "2027-01-09T14:00", "end": "2027-01-09T15:00"})
    press(page, "Approve")
    says(page, "Not approved. That time is no longer free. R-1 is Declined: slot taken.")
    expect(page.locator("#message .msg.bad")).to_be_visible()


def test_two_requests_that_are_close_to_each_other(open_browser, people):
    """29 minutes apart is too close: the inspection needs 30. The third one is exactly 30 minutes away."""
    ana, ben, cal = people
    for person, start, end in ((ben, "10:00", "12:00"), (cal, "12:29", "13:29"), (cal, "12:30", "13:30")):
        person.post("/api/items/EQ-1001/reservations", SLOT | {"start": f"2027-01-09T{start}", "end": f"2027-01-09T{end}"})
    page = open_browser("ana")
    visit(page, "Incoming requests")
    row = page.locator(".list > li").filter(has=page.get_by_role("heading", name="Ben"))
    expect(row).to_contain_text("Is close to the request of Cal. Approving one may decline the other.")
    row.get_by_role("button", name="Approve").click()
    says(page, "R-1 is Confirmed.*so declined: Cal.")
    expect(page.locator(".list > li")).to_have_count(1)
    expect(page.locator(".list > li")).to_contain_text("R-3")
    assert "Is close" not in page.locator(".list").inner_text()


def test_a_field_that_the_server_refuses_is_marked(open_browser, people):
    page = open_browser("ana")
    page.goto("/#/new")
    fill(page, "List item", name="   ", description="A thing", condition_notes="Good", pickup_address="1 Elm Street",
         time_zone="Detroit")
    says(page, "Not listed. name: ")
    name, zone = page.get_by_label("Name"), page.get_by_label("Time zone")
    expect(name).to_have_attribute("aria-invalid", "true")
    expect(page.locator(".fieldmsg")).to_have_count(1)
    fill(page, "List item", name="Ladder")
    says(page, "Not listed. time_zone: ")
    expect(name).to_have_attribute("aria-invalid", "false")
    expect(zone).to_have_attribute("aria-invalid", "true")
    expect(page.locator(".fieldmsg")).to_have_count(1)
    fill(page, "List item", time_zone="America/Detroit")
    says(page, "Listed. EQ-1003 is saved.")


@pytest.mark.parametrize("screen", ["manage", "edit"])
def test_only_the_owner_gets_the_owners_screens(open_browser, people, screen):
    page = open_browser("ben")
    page.goto(f"/#/{screen}/EQ-1001")
    expect(page.get_by_text("Only the owner can manage this item.")).to_be_visible()
    assert page.locator("main button, main form").count() == 0


# --- pickup and return, notifications ---------------------------------------------------------------

def lend(ana, ben):
    """Ben has the drill from Saturday 2 PM on."""
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    ana.wait(28 * 60)
    assert ana.post("/api/items/EQ-1001/reservations/R-1/handover", {"code": "4821", "condition": "Good"}).status_code == 200


def test_the_owner_reads_how_many_tries_are_left(open_browser, people, record_property):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    page = open_browser("ana")
    show(page, "pickup/EQ-1001")
    expect(page.get_by_text("Handover opens Sat, Jan 9, 2027, 2:00 PM.")).to_be_visible()
    fill(page, "Hand over", code="4821", condition="Good")      # only the time forbids it, so the button is there
    says(page, "Not handed over. R-1 has not started, so it cannot be handed over yet.")
    expect(page.locator(".fieldmsg")).to_have_count(0)          # and it was no wrong code
    ana.wait(28 * 60)
    for left in ("4 tries", "3 tries", "2 tries", "1 try"):
        fill(page, "Hand over", code="0000")
        says(page, "Not handed over. That is not the pickup code.")
        expect(page.locator(".fieldmsg")).to_have_text(f"That is not the pickup code. {left} left before a new code is made.")
        record_property("said under the field", page.locator(".fieldmsg").inner_text())
        expect(page.get_by_label("Pickup code")).to_have_value("0000")
    fill(page, "Hand over", code="0000")
    says(page, "Five wrong tries. A new code was made. Ask Ben to open this reservation again and show the new code.")
    record_property("said at the top after the fifth", page.locator("#message").inner_text().replace("\n", " "))
    expect(page.get_by_label("Pickup code")).to_have_value("")
    fill(page, "Hand over", code="4822")
    says(page, "Ben has it now")


def test_both_accounts_after_48_hours(open_browser, people, record_property):
    """Nobody disagreed: nobody answered. So the page must not say that the owner does."""
    ana, ben, cal = people
    lend(ana, ben)
    ben.post("/api/items/EQ-1001/steps/claim")
    ana.wait(48 * 60)
    for name, says_it, account, other in (("ana", "You did not answer within 48 hours.", "The garage was empty", "Ben said"),
                                          ("ben", "The owner did not answer within 48 hours.", "I left it in the garage", "Ana said")):
        page = open_browser(name, viewport=PHONE)
        show(page, "pickup/EQ-1001")
        expect(page.locator(".msg")).to_have_text(re.compile(says_it if name == "ana" else "The return is disputed."))
        both = page.locator(".box").filter(has=page.get_by_role("heading", name="Both accounts"))
        expect(both).to_contain_text(f"{other}{'Nothing yet.' if name == 'ana' else 'The garage was empty'}")
        fill(page, "Send", account=account)
        says(page, "Your account cannot be changed any more.")
        expect(both).to_contain_text(f"You said{account}")
        expect(both.locator("form")).to_have_count(0)
    record_property("Ben reads", both.locator("dl").inner_text().replace("\n", " "))
    operator = Person(ana.web.base_url)
    operator.web.headers["authorization"] = "Bearer op"
    assert operator.post("/api/items/EQ-1001/settlement", {"came_back": True}).status_code == 200
    page.reload()
    expect(page.get_by_role("heading", name="Return acknowledged")).to_be_visible()
    page.get_by_text("Settled reports").click()
    expect(page.locator("main details")).to_contain_text("it came back, by The operator")
    expect(page.locator("main details")).to_contain_text("Ana saidThe garage was empty")


def test_a_return_that_the_owner_disputes(open_browser, people):
    ana, ben, cal = people
    lend(ana, ben)
    ben.post("/api/items/EQ-1001/steps/claim")
    page = open_browser("ana")
    show(page, "pickup/EQ-1001")
    page.get_by_text("It is not back").click()
    fill(page, "Send", account="Nothing was in the garage")
    says(page, "An operator will settle the return.")
    expect(page.locator(".head .chip")).to_have_text(["Disputed", "Missing"])
    assert "did not answer" not in page.locator("main").inner_text()


def test_my_borrowing_says_that_an_item_is_missing(open_browser, people):
    """The state of the item stands in the row of the loan, whoever answers: the views, or the shards for a member whose own change is on its way."""
    ana, ben, cal = people
    lend(ana, ben)
    ana.post("/api/items/EQ-1001/reports/missing", {"account": "It is gone"})
    page = open_browser("ben")
    show(page, "borrowing")
    expect(page.locator(ROWS).locator(".chip")).to_have_text(["Active", "Missing"])
    ben.post("/api/items/EQ-1002/steps/borrow-now-on")          # his own, and no event is passed on
    page.reload()
    expect(page.locator(ROWS).locator(".chip")).to_have_text(["Active", "Missing"])


def test_missing_after_it_is_back_offers_no_loss(open_browser, people):
    """The desk confirms no loss while the borrower says that the item is back."""
    ana, ben, cal = people
    lend(ana, ben)
    page = open_browser("ana")
    ben.post("/api/items/EQ-1001/reports/missing", {"account": "I lost it"})
    show(page, "pickup/EQ-1001")
    expect(page.get_by_role("button", name="Confirm the loss")).to_be_visible()
    ben.post("/api/items/EQ-1001/steps/claim")
    page.reload()
    expect(page.get_by_role("heading", name="Is it back?")).to_be_visible()
    assert page.get_by_role("button", name="Confirm the loss").count() == 0
    press(page, "Mark as found")
    says(page, "EQ-1001 is Awaiting inspection.")
    expect(page.locator("li[aria-current=step]")).to_contain_text("Inspection")


@pytest.mark.parametrize("ending, heading, step", [
    ("nobody came", "Expired: pickup missed", "Pickup"), ("not ready", "Cancelled: item not ready", "Pickup"),
    ("the owner cancels", "Cancelled by owner", "Pickup"), ("the owner declines", "Declined", "Pickup"),
    ("lost", "This loan is closed as lost", "Return")],
    ids=["nobody came", "not ready", "the owner cancels", "the owner declines", "lost"])
def test_what_a_borrower_reads_at_the_end(open_browser, people, ending, heading, step, record_property):
    """Nothing is open any more, so the page looks up what ended last. Also after a reload."""
    ana, ben, cal = people
    at, page = "/api/items/EQ-1001", open_browser("ben", viewport=PHONE)
    if ending == "lost":
        lend(ana, ben)
        ana.post(at + "/reports/missing", {"account": "Gone"})
        ana.post(at + "/steps/confirm-loss")
    else:
        ben.post(at + "/reservations", SLOT)
        ana.post(at + f"/reservations/R-1/{'decline' if ending == 'the owner declines' else 'approve'}")
        if ending == "not ready":
            ana.post(at + "/steps/maintenance")
        if ending == "the owner cancels":
            ana.post(at + "/reservations/R-1/cancel")
        ana.wait(29 * 60)
    for _ in range(2):
        show(page, "explore")
        show(page, "pickup/EQ-1001")
        expect(page.locator(".box.strong h2")).to_have_text(heading)
        expect(page.locator(".steps .fail")).to_contain_text(step)
    record_property("Ben reads", page.locator(".box.strong").inner_text().replace("\n", " "))
    assert page.problems == []


def test_an_older_ending_is_not_shown_as_the_last(open_browser, people):
    """An early return frees the rest of its slot after the loan has ended. That is written down for the reservation."""
    ana, ben, cal = people
    lend(ana, ben)
    ana.post("/api/items/EQ-1001/steps/acknowledge")
    ana.post("/api/items/EQ-1001/inspection", {"passed": True, "condition": "Clean"})
    assert ana.get("/api/items/EQ-1001/activity").json()["lines"][0]["what"] == "freed the rest of its slot"
    page, asked = open_browser("ben"), []
    page.on("request", lambda request: "/api/past" in request.url and asked.append(request.url))
    show(page, "pickup/EQ-1001")
    expect(page.get_by_role("heading", name="Return acknowledged")).to_be_visible()
    expect(page.locator(".steps .done")).to_have_count(4)
    expect(page.locator("aside")).to_contain_text("Recorded at returnConditionClean")
    assert len(asked) == 1
    show(page, "borrowing")
    page = open_browser("cal")                                  # nothing to look up, so nothing opens every item
    page.on("request", lambda request: "/api/past" in request.url and asked.append(request.url))
    show(page, "pickup/EQ-1001")
    expect(page.get_by_text("You have no reservation or loan of this item.")).to_be_visible()
    assert len(asked) == 1


def test_an_open_list_says_that_more_has_arrived(open_browser, app, people):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    page = open_browser("ana", prepare=lambda page: page.clock.install())
    show(page, "notifications")
    rows, offer = page.locator(".list > li"), page.get_by_role("button", name="Show them")
    expect(rows).to_have_count(1)
    ben.post("/api/items/EQ-1001/reservations/R-1/withdraw")
    pass_on(app.state.catalog)
    page.clock.run_for(10_000)
    expect(offer).to_be_visible()
    expect(page.locator("#to-notifications")).to_have_text("Notifications 2 unread")
    expect(rows).to_have_count(1)                               # nothing moves under the reader
    offer.click()
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text("Ben withdrew the request")
    expect(offer).to_have_count(0)
    press(page, "Mark these as read")
    expect(page.get_by_text("Unread", exact=True)).to_have_count(0)
    expect(page.locator("#to-notifications")).to_have_text("Notifications")
    expect(page.get_by_role("button", name="Mark these as read")).to_be_hidden()
    with page.expect_response("**/api/notifications"):
        page.clock.run_for(10_000)
    expect(offer).to_have_count(0)
    assert page.problems == []


def test_news_that_comes_a_moment_later(open_browser, app, people, record_property):
    """Ben asks while the event is held back. The page of the drill knows it at once. Ana's list has it with the event, and so has she the notice, once.
    No screen speaks of a fault."""
    ana, ben, cal = people
    clock = lambda page: page.clock.install()
    page, other = open_browser("ana", viewport=PHONE, prepare=clock), open_browser("ana", viewport=DESKTOP, prepare=clock)
    show(page, "notifications")
    rows, offer, menu = page.locator(ROWS), page.get_by_role("button", name="Show them"), page.locator("#menu")
    expect(page.get_by_role("heading", name="No notifications yet")).to_be_visible()

    def the_page_asks_again():
        with page.expect_response("**/api/notifications") as answer:
            page.clock.run_for(10_000)
        assert answer.value.status == 200
        page.wait_for_timeout(100)

    assert ben.post("/api/items/EQ-1001/reservations", SLOT).status_code == 200
    the_page_asks_again()
    expect(offer).to_have_count(0)
    expect(menu).to_have_text("Menu")
    record_property("her notices before", rows.count())
    for screen in SCREENS:
        show(other, screen)
        assert other.locator("#message").inner_text() == other.locator("#partial").inner_text() == "", screen
        assert not re.search("did not load|No answer|went wrong", other.locator("main").inner_text()), screen
    show(other, "requests")
    expect(other.get_by_role("heading", name="Nobody is waiting for an answer")).to_be_visible()
    record_property("Ana's requests before", other.locator(ROWS).count())
    assert [r["id"] for r in ana.web.get("/api/items/EQ-1001").json()["reservations"]] == ["R-1"]

    happened = [Event.from_json(json.dumps(row["event"])) for row in in_shards(app.state.catalog, "SELECT event FROM activity WHERE event IS NOT NULL")]
    assert [event.what for event in happened] == ["requested"] and pass_on(app.state.catalog) == 1
    other.reload()
    expect(other.get_by_role("heading", name="Ben")).to_be_visible()
    record_property("Ana's requests after", other.locator(ROWS).count())
    the_page_asks_again()
    expect(offer).to_be_visible()
    expect(menu).to_have_text("Menu 1 unread")
    assert rows.count() == 0                                    # nothing moves under the reader
    offer.click()
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("Ben asks for Cordless power drill (EQ-1001)")
    expect(rows).to_contain_text("Fri, Jan 8, 2027, 10:00 AM")
    record_property("her notices after", rows.count())

    notifier_of(app.state.catalog).tell(happened)               # the same event comes once more
    the_page_asks_again()
    expect(offer).to_have_count(0)
    expect(menu).to_have_text("Menu 1 unread")
    page.reload()
    expect(rows).to_have_count(1)
    record_property("after the second time", rows.count())
    assert page.problems == other.problems == []


def test_a_reminder_arrives_while_the_list_is_open(open_browser, app, people, record_property):
    """The button only moves the clock. Here the worker finds the reminder after the page was drawn, and the page offers it by itself."""
    ana, ben, cal = people
    book(ana, ben)
    pass_on(app.state.catalog)                                  # the news of today come today
    ana.wait(26 * 60)                                           # Saturday, noon. Ben collects the drill at 2 PM
    page, stopped = open_browser("ben", viewport=PHONE), threading.Event()
    show(page, "notifications")
    rows, offer = page.locator(ROWS), page.get_by_role("button", name="Show them")
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text("Fri, Jan 8, 2027, 10:00 AM")
    sentence = page.locator(".head p").inner_text()
    record_property("Ben reads", sentence)
    assert sentence == "Times are on the clock of each item. Reminders and important updates also go to ben@example.com."
    with postbox() as box:
        working = threading.Thread(target=worker_of(app.state.catalog, box.address).run, args=[stopped])
        pressed = time.monotonic()
        press(page, "+1 hour")
        expect(page.locator("#demo")).to_contain_text("1:00 PM")        # drawn, without the reminder
        expect(rows).to_have_count(1)
        working.start()                                         # it asks once a second, so it can be this late
        try:
            expect(offer).to_be_visible(timeout=5000)
            record_property("seconds until the page said so", f"{time.monotonic() - pressed:.1f}")
            expect(rows).to_have_count(1)                       # nothing moves under the reader
            expect(page.locator("#menu")).to_have_text("Menu 2 unread")
            offer.click()
            expect(rows).to_have_count(2)
            expect(offer).to_have_count(0)
            while len(letters := [one for one in box.letters if one["To"] == "ben@example.com"]) < 2:
                time.sleep(0.05)
                assert time.monotonic() < pressed + 30
        finally:
            stopped.set()
            working.join()
    [letter] = [one for one in letters if one["Subject"].startswith("Reminder")]
    lines = rows.first.locator("h2, p").all_inner_texts()
    record_property("then Ben reads", " / ".join(lines))
    assert lines == ["Reminder: pickup is near", "Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.", "Sat, Jan 9, 2027, 1:00 PM"]
    assert letter["Subject"] == f"{lines[0]} (EQ-1001)"
    assert letter.get_content().replace("\r", "").startswith(f"{lines[1]}\n\nWritten {lines[2]}. ")        # the same words, and the same time
    assert page.problems == []


def test_an_item_that_cannot_be_borrowed_does_not_promise_it(open_browser, people):
    ana, ben, cal = people
    page = open_browser("ben")
    ana.send("DELETE", "/api/items/EQ-1001/calendar/W-1")
    page.goto("/#/reserve/EQ-1001")
    expect(page.get_by_text("The owner has not opened any time yet, so nobody can borrow it.")).to_be_visible()
    ana.post("/api/items/EQ-1001/steps/retire")
    page.goto("/#/item/EQ-1001")
    expect(page.get_by_text("It is retired, so nobody can borrow it any more.")).to_be_visible()
    assert not {"Borrow now", "Pickup address"} & set(page.locator("dt").all_inner_texts())


@pytest.mark.parametrize("screen", ["item", "reserve", "manage", "edit", "pickup"])
def test_an_address_without_a_code_opens_explore(open_browser, screen):
    page = open_browser("ana")
    page.goto("/#/profile")
    expect(page.locator("h1")).to_have_text("Profile")
    page.goto(f"/#/{screen}")
    expect(page.locator("h1")).to_have_text("Explore")
    assert "undefined" not in page.locator("main").inner_text()


def test_the_profile(open_browser, people):
    ana, ben, cal = people
    page = open_browser("ben")
    show(page, "profile")
    fill(page, "Save changes", name="Benjamin", profile="I camp.")
    says(page, "Changes saved.")
    assert ana.item("EQ-1002")["owner"]["profile"] == "I camp."


def test_a_booking_under_an_hour_is_refused(open_browser, people, record_property):
    ana, ben, cal = people
    page = open_browser("cal")
    show(page, "reserve/EQ-1001")
    choose(page, "Saturday, January 9", "10:00", "10:59")
    expect(page.locator("main")).to_contain_text("A booking lasts at least one hour.")
    press(page, "Send request")
    says(page, "A booking lasts at least one hour.")
    record_property("59 minutes", page.locator("#message").inner_text())
    assert ana.item()["reservations"] == []
    choose(page, "Saturday, January 9", "10:00", "11:00")
    expect(page.get_by_text("Free for this whole time.")).to_be_visible()
    press(page, "Send request")
    says(page, "R-1 is Pending")

    ana.wait(24 * 60)                                           # Saturday 10 AM. Nobody answered, and the hour begins now
    show(page, "reserve/EQ-1001/now")
    form = page.locator("form").filter(has=page.get_by_role("button", name="Borrow now"))
    form.locator("[name=day]").fill("2027-01-09")
    form.locator("[name=end]").fill("10:59")
    expect(form.get_by_text("A booking lasts at least one hour.")).to_be_visible()
    form.locator("[name=end]").fill("11:00")
    expect(form.get_by_text("Free for this whole time.")).to_be_visible()
    press(page, "Borrow now")
    says(page, "R-2 is Confirmed")
    record_property("an hour, for later and from now", ", ".join(f"{r['id']} {r['start'][11:16]} to {r['end'][11:16]}: {r['state']}" for r in ana.item()["reservations"]))


def test_damage_found_after_the_return_is_told_to_the_last_borrower(open_browser, people, record_property):
    ana, ben, cal = people
    lend(ana, ben)
    ana.post("/api/items/EQ-1001/steps/acknowledge")
    owner = open_browser("ana")
    show(owner, "pickup/EQ-1001")
    owner.get_by_text("Report damage", exact=True).click()
    expect(owner.locator("main")).to_contain_text("The last borrower can read it and answer.")
    fill(owner, "Send damage report", account="The chuck is bent")
    says(owner, "The last borrower is told.")
    borrower = open_browser("ben", viewport=PHONE)
    show(borrower, "notifications")
    borrower.get_by_role("link", name="Issue reported").click()
    both = borrower.locator(".box").filter(has=borrower.get_by_role("heading", name="Both accounts"))
    expect(both).to_contain_text("Ana saidThe chuck is bent")
    fill(borrower, "Send", account="It was bent before")
    says(borrower, "Your account cannot be changed any more.")
    expect(both.locator("form")).to_have_count(0)
    shot(borrower, "damage-after-return-phone")
    record_property("Ben reads", both.locator("dl").inner_text().replace("\n", " "))
    owner.reload()
    expect(owner.locator("main")).to_contain_text("It was bent before")


def test_a_new_pickup_address_is_told_to_whoever_will_collect(open_browser, people):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    owner = open_browser("ana")
    show(owner, "edit/EQ-1001")
    fill(owner, "Save changes", pickup_address="9 Other Road, Ann Arbor")
    says(owner, "saved")
    borrower = open_browser("ben", viewport=PHONE)
    show(borrower, "notifications")
    borrower.get_by_role("link", name="Pickup address changed").click()
    expect(borrower.locator("main")).to_contain_text("9 Other Road, Ann Arbor")
    stranger = open_browser("cal")
    show(stranger, "notifications")
    expect(stranger.locator("main")).not_to_contain_text("address")


def test_the_history_shows_every_name_as_it_is(open_browser, people):
    """JavaScript knows this word in every object, so a table of names must not be asked for it."""
    ana = people[0]
    assert ana.send("PATCH", "/api/me", {"name": "constructor", "general_area": "Here", "profile": ""}).status_code == 200
    page = open_browser("ana")
    show(page, "activity/EQ-1001")
    expect(page.locator(".log > li").first).to_contain_text("constructor added W-1")


def test_a_slow_page_says_that_it_loads(open_browser, people):
    page, held = open_browser("ben"), []
    page.route("**/api/borrowing", held.append)
    page.goto("/#/borrowing")
    expect(page.get_by_role("heading", name="Loading")).to_be_visible()
    expect(page.locator("main")).to_have_attribute("aria-busy", "true")
    expect(page.locator(".skel")).to_have_count(2)
    held[0].continue_()
    expect(page.get_by_role("heading", name="My borrowing")).to_be_focused()
    assert page.locator("main").get_attribute("aria-busy") is None and page.locator(".skel").count() == 0


@pytest.mark.parametrize("width", [320, 390])
def test_long_words_do_not_push_the_page(open_browser, people, width):
    ana, ben, cal = people
    long = "W" * 196
    ana.send("PATCH", "/api/items/EQ-1001", {"name": long, "condition_notes": long, "description": long, "accessories": [long]})
    lend(ana, ben)
    ben.post("/api/items/EQ-1001/reports/damage", {"account": long})
    for name in ("ana", "ben"):
        page = open_browser(name, viewport={"width": width, "height": 800})
        for screen in [*SCREENS, "activity/EQ-1001"]:
            show(page, screen)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, screen)


# Every text against its ground, the border of every field against what is around it, and the border of every bar.
# What is off is left out, except the days that are over: people read them.
CONTRAST = """() => {
    const numbers = color => color.match(/[\\d.]+/g).map(Number);
    const light = ([r, g, b]) => [r, g, b].map(c => (c /= 255) <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4)
        .reduce((sum, c, n) => sum + c * [.2126, .7152, .0722][n], 0);
    const ratio = (a, b) => { const [low, high] = [light(a), light(b)].sort((x, y) => x - y); return (high + .05) / (low + .05); };
    const ground = element => {                 // the first color behind it. A striped day counts as its darker stripe
        for (let one = element; one; one = one.parentElement) {
            const style = getComputedStyle(one), color = numbers(style.backgroundColor);
            if (style.backgroundImage !== "none") return numbers(style.backgroundImage.match(/rgb\\([^)]*\\)/)[0]);
            if (color.length === 3 || color[3] === 1) return color;
        }
        return [255, 255, 255];
    };
    const found = [], look = (what, ratio, wanted) => found.push([ratio / wanted, ratio, wanted, what]);
    for (const element of document.querySelectorAll("body *")) {
        if (!element.checkVisibility() || element.closest("svg, option, #skip:not(:focus)")) continue;
        if (element.closest(":disabled") && !element.closest(".day")) continue;
        const style = getComputedStyle(element), size = parseFloat(style.fontSize);
        const text = [...element.childNodes].filter(node => node.nodeType === 3).map(node => node.data.trim()).join("");
        const large = size >= 24 || size >= 18.66 && style.fontWeight >= 700;
        if (text || element.matches("input:not([type=checkbox]), select, textarea"))
            look(`${element.className || element.localName}: ${text.slice(0, 30)}`, ratio(numbers(style.color), ground(element)), large ? 3 : 4.5);
        if (element.matches("input:not([type=checkbox]), select, textarea, .bar"))
            look(`border of ${element.name || element.className}`, ratio(numbers(style.borderTopColor), ground(element.parentElement)), 3);
    }
    return found.sort((a, b) => a[0] - b[0]);
}"""


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_contrast(open_browser, people, size, record_property):
    """WCAG AA: 4.5 for text, 3 for large text and for the edges of what one has to see."""
    ana, ben, cal = people
    lend(ana, ben)
    ana.post("/api/items/EQ-1001/blocks", {"start": "2027-01-11T00:00", "end": "2027-01-13T00:00"})
    ana.wait(240)                                               # so that something is late, and days are over
    codes = [list_in_state(ana, ben, state) for state in ("Paused", "Maintenance", "Missing", "Retired")]
    ben.post("/api/items/EQ-1001/reports/damage", {"account": "The clip is broken"})
    lowest = []

    def measure(screen):
        page.wait_for_timeout(200)                              # colors change slowly
        found = page.evaluate(CONTRAST)
        assert len(found) > 5, screen
        lowest.append((*found[0], screen))
    page = open_browser(viewport=size)
    page.get_by_role("heading", name="Sign in").wait_for()
    measure("sign-in")
    for name in ("ana", "ben"):
        page = open_browser(name, viewport=size)
        for screen in [*SCREENS, "reserve/EQ-1001/2027-01-12", *(f"pickup/{code}" for code in codes)]:
            show(page, screen)
            measure(screen)
        show(page, "item/EQ-1001")
        page.get_by_role("button", name=re.compile("January 12, ")).click()
        measure("a chosen day")
    show(page, "profile")
    fill(page, "Save changes", name=" ")                        # a refusal, and a marked field
    says(page, "Not saved.")
    measure("a refusal")
    page = open_browser("ana", viewport=size)
    show(page, "manage/EQ-1002")
    show(page, f"manage/{codes[0]}")
    press(page, "Retire item")
    measure("the question")
    if size == PHONE:
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Menu").click()
        measure("the menu")
    worst = min(lowest)
    record_property("screens", len(lowest))
    record_property("lowest contrast of a text", f"{min(low[1] for low in lowest if low[2] == 4.5):.2f}")
    assert worst[0] >= 1, worst
    assert page.problems == []


# --- messages, the menu and the start ------------------------------------------------------------

def test_an_answer_is_in_view_on_a_phone(open_browser, people):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    ana.post("/api/items/EQ-1001/reservations/R-1/approve")
    page = open_browser("cal", viewport=PHONE)
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    page.get_by_role("button", name="Send request").scroll_into_view_if_needed()
    page.evaluate("scrollTo(0, document.body.scrollHeight)")
    assert page.locator("#message").evaluate("message => message.getBoundingClientRect().bottom") < 0
    press(page, "Send request")
    says(page, "Not sent. The slot is taken")
    assert page.locator("#message .msg").evaluate("""message => { const { top, bottom } = message.getBoundingClientRect();
                                                                  return top >= 0 && bottom <= innerHeight; }""")


def test_a_new_screen_begins_at_its_heading(open_browser, people):
    """And after a step on the same screen the keyboard goes on from the message."""
    page = open_browser()
    page.wait_for_load_state("networkidle")
    assert page.evaluate("document.activeElement === document.body")                # nobody asked for anything yet
    fill(page, "Sign in", email="ben@example.com", password="a wrong password")
    says(page, "Not signed in. The email or the password is not right.")
    expect(page.locator("#message")).to_be_focused()
    fill(page, "Sign in", password=DEMO_PASSWORD)
    expect(page.get_by_role("heading", name="Explore")).to_be_focused()
    visit(page, "Cordless power drill")
    expect(page.get_by_role("heading", name="Cordless power drill")).to_be_focused()
    visit(page, "Reserve")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    press(page, "Send request")
    says(page, "R-1 is Pending")
    expect(page.get_by_role("heading", name="My borrowing")).to_be_focused()
    page.reload()
    page.get_by_role("heading", name="My borrowing").wait_for()
    page.keyboard.press("Tab")                                  # the first thing that the Tab key reaches
    skip = page.get_by_role("button", name="Skip to content")
    expect(skip).to_be_focused()
    expect(skip).to_be_in_viewport()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="My borrowing")).to_be_focused()
    expect(skip).not_to_be_in_viewport()
    assert page.url.endswith("#/borrowing")                     # it leads nowhere else


def test_the_menu_is_folded_on_a_phone(open_browser):
    page = open_browser("ben", viewport=PHONE)
    menu, links = page.get_by_role("button", name="Menu"), page.locator("nav").get_by_role("link")
    expect(links).to_have_count(0)                              # closed: also not there for a screen reader
    menu.click()
    expect(links).to_have_text(MENU)
    expect(menu).to_have_attribute("aria-expanded", "true")
    page.get_by_role("link", name="Explore").click()            # the screen that is on already
    expect(links).to_have_count(0)
    visit(page, "Profile")
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    expect(links).to_have_count(0)
    expect(menu).to_have_attribute("aria-expanded", "false")
    menu.click()
    press(page, "Save changes")                                 # below the open menu, which would cover the answer
    says(page, "Changes saved.")
    expect(links).to_have_count(0)


def test_a_menu_opened_while_a_screen_loads_stays_open(open_browser):
    page = open_browser("ben", viewport=PHONE)
    menu, links = page.get_by_role("button", name="Menu"), page.locator("nav").get_by_role("link")
    waiting = []
    page.route("**/api/items?*", lambda route: waiting.append(route))
    menu.click()
    page.get_by_role("link", name="Explore").click()            # its answer is held back
    expect(links).to_have_count(0)
    while not waiting:
        page.wait_for_timeout(20)
    menu.click()
    links.last.focus()
    with page.expect_response("**/api/items?*"):
        waiting[0].continue_()
    page.wait_for_timeout(500)                                  # the screen is there now
    expect(page.locator("main h2").first).to_be_visible()
    expect(links).to_have_text(MENU)
    expect(links.last).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Profile")).to_be_visible()
    expect(links).to_have_count(0)


def test_a_reload_without_an_answer_does_not_sign_out(open_browser):
    page = open_browser("ben")
    visit(page, "My borrowing")
    page.route("**/api/me", lambda route: route.abort())
    page.reload()
    expect(page.get_by_role("heading", name="This page did not load.")).to_be_visible()
    assert page.get_by_label("Password").count() == 0
    page.unroute("**/api/me")
    press(page, "Try again")
    expect(page.get_by_role("heading", name="My borrowing")).to_be_visible()
    assert page.problems == []


def test_the_count_can_arrive_before_the_first_screen(open_browser, people):
    ana, ben, cal = people
    ben.post("/api/items/EQ-1001/reservations", SLOT)
    page, held = open_browser("ana"), []
    page.route("**/api/items?*", held.append)
    with page.expect_response("**/api/notifications"):
        page.reload()
    page.wait_for_timeout(200)
    held[0].continue_()
    expect(page.locator("#to-notifications")).to_have_text("Notifications 1 unread")
    assert page.problems == []


def test_a_long_wait_is_said(open_browser, people):
    page, held = open_browser("ben"), []
    page.route("**/api/items/EQ-1001/reservations", held.append)
    page.goto("/#/reserve/EQ-1001")
    choose(page, "Saturday, January 9", "14:00", "17:00")
    press(page, "Send request")
    says(page, "Still waiting for an answer.")
    held[0].continue_()
    says(page, "R-1 is Pending")
    expect(page.get_by_text("Still waiting")).to_have_count(0)


def test_the_policy_blocks_nothing_of_ours(open_browser, people):
    page = open_browser("ben")
    for screen in SCREENS:
        show(page, screen)
    assert page.evaluate("document.fonts.check('16px \"Source Sans 3\"')")            # the font came from us
    assert page.problems == []
    page.evaluate("document.body.setAttribute('style', 'color: red')")              # and a real block would be seen
    page.wait_for_timeout(200)
    assert len(page.problems) == 1
