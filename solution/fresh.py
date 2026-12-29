"""How long until a change shows in the views of others? Needs the demo:

python fresh.py [--rounds 20] [--searching 0] [--at ADDRESS]"""
import argparse
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from contextlib import suppress

from explain import faster_than
from twice import BORROW_NOW, Person, prepare, searching

EVENING = {"start": "2027-01-09T17:00", "end": "2027-01-09T18:00"}
LIMIT = 5                   # seconds, QR-05


def until(there: Callable[[], bool], since: float) -> float:
    """Ask again and again, whichever copy the door chooses. How many milliseconds since then, until it is there to stay: six answers
    in a row have it. Once is not enough, for a member who just changed something is told by the shards, and later by the views again."""
    in_a_row, first = 0, since
    while in_a_row < 6:
        if time.perf_counter() > since + 4 * LIMIT:
            raise SystemExit("It never came. Is the builder there? See python topic.py")
        if there():
            in_a_row += 1
            if in_a_row == 1:
                first = time.perf_counter()
        else:
            in_a_row = 0
            time.sleep(0.01)
    return (first - since) * 1000


def look(address: str, drills: list[str]) -> dict[str, list[float]]:
    """For each drill five changes. Each is made by one person, and another one waits until it is in a view. The time counts
    from before the change is sent, so it is a little more than from its commit."""
    ana, ben, cal = (Person(name, [address]) for name in ("Ana", "Ben", "Cal"))
    took = defaultdict(list)

    def change(view: str, who: Person, *request, seen: Callable[[], bool]) -> dict:
        assert not seen()                           # and now the cache has the old answer
        since = time.perf_counter()
        status, answer, _ = who.ask(*request)
        assert status == 200, answer
        took[view].append(until(seen, since))
        return answer

    ask = lambda who, path: who.ask("GET", path)[1]
    for drill in drills:
        at, word = f"/api/items/{drill}/reservations", uuid.uuid4().hex
        mine = f"/api/equipment?after={int(drill[3:]) + 1}"
        made = change("My equipment", ben, "POST", at, BORROW_NOW,
                      seen=lambda: any(row["what"] == "taken" for row in ask(ana, mine)["lines"][0]["calendar"]))
        change("My borrowing", ana, "POST", f"{at}/{made['id']}/cancel",
               seen=lambda: all(one["code"] != drill for one in ask(ben, "/api/borrowing")))
        # Ben and Ana are told by the shards what they just did. Cal is told by the view, and it may not know of the cancellation yet.
        assert LIMIT * 1000 > until(lambda: ask(cal, f"/api/items/{drill}/free?start={EVENING['start']}&end={EVENING['end']}")["free"],
                                    time.perf_counter())
        asked = change("Incoming requests", ben, "POST", at, {"kind": "Book for later"} | EVENING,
                       seen=lambda: any(one["item"] == drill for one in ask(ana, "/api/requests")))
        change("next free slot", ana, "POST", f"{at}/{asked['id']}/approve",
               seen=lambda: not ask(cal, f"/api/items/{drill}/free?start={EVENING['start']}&end={EVENING['end']}")["free"])
        change("search", ana, "PATCH", f"/api/items/{drill}", {"name": f"Drill {word}"},
               seen=lambda: [line["code"] for line in ask(cal, f"/api/items?name={word}")["lines"]] == [drill])
        ben.ask("POST", f"{at}/{asked['id']}/cancel")            # he can have only three
        if ana.hasty + ben.hasty + cal.hasty:       # then we measured our own waiting
            raise SystemExit("We were refused as too fast. Start the copies with REQUEST_LIMIT=1000000 to measure.")
    return took


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--rounds", type=int, default=20)
    options.add_argument("--searching", type=int, default=0, metavar="PEOPLE", help="so many others search all the time")
    options.add_argument("--at", metavar="ADDRESS", default="http://127.0.0.1:8000", help="the door")
    given = options.parse_args()
    drills = prepare([given.at], given.rounds)
    time.sleep(2)                                   # until the news of these drills are through
    with searching([given.at], given.searching):
        took = look(given.at, drills)
    print(f"{'milliseconds until others see it':<34}{'median':>8}{'95%':>8}{'longest':>9}   of {given.rounds}")
    for view, times in took.items():
        print(f"  {view:<32}{faster_than(times, 0.5):>8.0f}{faster_than(times, 0.95):>8.0f}{max(times):>9.0f}")
    longest = max(max(times) for times in took.values())
    print(f"QR-05, {LIMIT} seconds: {'met' if longest < LIMIT * 1000 else 'MISSED'}")


if __name__ == "__main__":
    with suppress(KeyboardInterrupt):
        main()
