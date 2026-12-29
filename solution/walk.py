"""Is page 1,000 as fast as page 1, and does a walk through a long list repeat or miss anything? Needs a file made
by fill.py, and changes a few hundred items in it."""
import argparse
import random
import subprocess
import sys
import threading
import time
from pathlib import Path
from statistics import median
from urllib.parse import urlencode

from browse import PORT, Browser, sign_in
from clock import SystemClock
from database import Database
from lists import PAGE, SEARCH, Filters, Lists

NEAR = "ann arbor, mi"
BY_NUMBER = (SEARCH.replace("AND area_folded {same_area} :near {time}", "")         # the same lines, by page number
             .replace("ORDER BY id LIMIT :count", "ORDER BY area_folded <> :near, id LIMIT :count OFFSET :skip"))


def by_number(database: Database, page: int) -> list[str]:
    return [row["display_code"] for row in database.connection.execute(BY_NUMBER, {
        "name": "", "category": None, "area": "", "near": NEAR, "claimed_by": "", "asked": "[]", "last": 0,
        "count": PAGE, "skip": PAGE * (page - 1)})]


def all_codes(lists: Lists, filters: Filters) -> tuple[list[str], list[str | None]]:
    """Every line of a search, and the place at which each page begins."""
    codes, places = [], [None]
    while True:
        page = lists.search(filters, NEAR, places[-1])
        codes += [row["display_code"] for row in page.lines]
        if page.next is None:
            return codes, places
        places.append(page.next)


def took(act) -> float:
    times = []
    for _ in range(15):
        start = time.perf_counter()
        act()
        times.append((time.perf_counter() - start) * 1000)
    return median(times)


def change(sessions: list[str], mine: list[str], touched: set[str], stop: threading.Event) -> None:
    """New items near the reader and far away, and old ones that move, are borrowed, or retire. 20 changes a second."""
    listing = {"category": "Camping and outdoor gear", "description": "New", "accessories": [], "condition_notes": "New",
               "pickup_address": "1 New Street", "time_zone": "America/Detroit", "name": "New tent"}
    owner, borrower = Browser(sessions[0]), Browser(sessions[3])        # M-101 and M-104
    dice, until = random.Random(1), time.strftime("%Y-%m-%dT23:59", time.localtime(time.time() + 86400))
    while not stop.wait(0.05):
        what, code = dice.choice(["near", "far", "move", "borrow", "retire"]), dice.choice(mine)
        touched.add(code)
        match what:
            case "near" | "far":
                area = "Ann Arbor, MI" if what == "near" else "Chicago, IL"
                touched.add(owner.send("POST", "/api/items", listing | {"general_area": area})[1]["code"])
            case "move":
                owner.send("PATCH", f"/api/items/{code}", {"general_area": dice.choice(["Ann Arbor, MI", "Chicago, IL"])})
            case "borrow":
                borrower.send("POST", f"/api/items/{code}/reservations", {"kind": "Borrow now", "end": until})
            case "retire":
                owner.send("POST", f"/api/items/{code}/steps/retire")


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("file", type=Path)
    file = options.parse_args().file
    database = Database(file)
    lists = Lists(database, SystemClock())
    codes, places = all_codes(lists, Filters())
    print(f"{len(codes):,} items on {len(places):,} pages of {PAGE}. Milliseconds in the database, the median of 15:")
    print(f"{'page':>6}{'by number':>12}{'by place':>12}")
    for page in (1, 10, 100, 1000, len(places)):
        print(f"{page:>6}{took(lambda: by_number(database, page)):>12.2f}"
              f"{took(lambda: lists.search(Filters(), NEAR, places[page - 1])):>12.2f}")

    sessions = sign_in(file, 7)
    mine = [code for code, in database.connection.execute("SELECT display_code FROM items WHERE owner_id = 'M-101'")]

    def while_changing(walk, filters: Filters) -> None:
        """Walk through the list while others change it, and compare with what was in it before and after."""
        touched, stop, before = set(), threading.Event(), set(all_codes(lists, filters)[0])
        changes = threading.Thread(target=change, args=(sessions, mine, touched, stop))
        changes.start()
        seen, times = walk()
        stop.set()
        changes.join()
        now = all_codes(lists, filters)[0]
        first, last = (next(now.index(code) for code in walked if code in now) for walked in (seen, seen[::-1]))
        now = now[first:last + 1]                       # between the first line and the last line of this walk
        still = (before & set(now)) - touched           # in the list all the time, and unchanged
        lines = [code for code in seen if code in still]
        print(f"  {len(times):,} pages in {sum(times) / 1000:.0f} s, {len(touched)} items changed or added. Median of the"
              f" first 100: {median(times[:100]):.1f} ms, of the last 100: {median(times[-100:]):.1f} ms")
        print(f"  Of {len(still):,} items that nobody changed, {len(lines) - len(set(lines)):,} repeated"
              f" and {len(still - set(lines)):,} missing")

    def places_over_http(query: dict) -> tuple[list[str], list[float]]:
        reader, seen, times, after = Browser(sessions[6]), [], [], None
        while True:
            start = time.perf_counter()
            _, page = reader.send("GET", "/api/items?" + urlencode(query | ({"after": after} if after else {})))
            times.append((time.perf_counter() - start) * 1000)
            seen += [line["code"] for line in page["lines"]]
            if (after := page["next"]) is None:
                return seen, times

    def numbers() -> tuple[list[str], list[float]]:
        seen, times = [], []
        for page in range(701, 1001):       # the items near the reader end on page 827
            start = time.perf_counter()
            seen += by_number(database, page)
            times.append((time.perf_counter() - start) * 1000)
        return seen, times

    program = subprocess.Popen([sys.executable, "main.py", "--file", file, "--port", str(PORT)],
                               stdout=subprocess.PIPE, text=True)
    try:
        while "is open" not in program.stdout.readline():
            pass
        time.sleep(1.5)
        print("Explore, by place, over HTTP:")
        while_changing(lambda: places_over_http({}), Filters())
        print("Available now, by place, over HTTP:")
        while_changing(lambda: places_over_http({"available_now": "true"}), Filters(available_now=True))
        print("Explore, pages 701 to 1,000 by number, in the database:")
        while_changing(numbers, Filters())
    finally:
        program.kill()
        program.wait()


if __name__ == "__main__":
    main()
