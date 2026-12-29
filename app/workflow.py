"""One long process for each reservation, from the request until everything is over. It lives in the database, so any program can go on with it.

python workflow.py                how far are the processes, and does every open borrowing have its place, and no other?
python workflow.py --mend         bring every process and every place up to date, now"""
import json
import os
import sys
from collections import Counter
from collections.abc import Sequence
from contextlib import closing
from enum import StrEnum
from time import sleep

from catalog import Catalog
from database import Unreachable
from desk import LendingDesk
from events import Event
from log import note
from models import Answer, FirstResult, LoanState, Reservation, ReservationState
from places import CLAIMED
from shards import Shards

TOO_LATE = Answer(409, json.dumps({"refused": "ResourceHub stopped in the middle of this, and nothing was booked. Try again."}))


class Step(StrEnum):
    """What a process waits for."""
    APPROVAL = "waits for the approval"
    PICKUP = "waits for the pickup"
    RETURN = "waits for the return"
    LATE_RETURN = "waits for a late return"
    ANSWER = "waits for the owner to confirm the return"
    OPERATOR = "waits for the operator"
    GIVE_BACK = "gives the place back"
    FINISHED = "finished"


def step_of(desk: LendingDesk, r: Reservation) -> Step:
    """The records say it, not our memory. So a step that runs twice, or late, or after others, finds the right one."""
    if r.state is ReservationState.PENDING:
        return Step.APPROVAL
    if r.state is ReservationState.CONFIRMED:
        return Step.PICKUP
    if desk.is_open(r):
        loan = desk.open_loan
        return {LoanState.RETURN_CLAIMED: Step.ANSWER, LoanState.DISPUTED: Step.OPERATOR}.get(
            loan.state, Step.LATE_RETURN if loan.is_overdue(desk.clock.now()) else Step.RETURN)
    return Step.GIVE_BACK if r.place else Step.FINISHED         # one that was never confirmed had no place


class Workflow:
    """Two things wake a process: an event, for somebody did something, and the job look, for a time has come. Both do the same."""

    def __init__(self, catalog: Catalog):
        self.catalog, self.places = catalog, catalog.places

    def take(self, events: Sequence[Event]) -> None:
        """The work of the reader called workflow. Ten events of one item cost one step."""
        for item_id in sorted({event.item_id for event in events if event.about.borrower}):
            self.advance(item_id)

    def advance(self, item_id: int) -> None:
        """One step for every process of this item."""
        with self.catalog.desk(f"EQ-{item_id}") as desk:            # applies deadlines, gives reminders and sets the next look, as always
            for r in desk.reservations:
                if desk.is_open(r) and not r.place:                 # from before there were places
                    r.place = f"before {r.id}"
                if desk.steps.get(r.id) != Step.FINISHED:
                    desk.steps[r.id] = step_of(desk, r)
            in_use = {r.place: r.borrower_id for r in desk.reservations if desk.is_open(r)}
            ending = {r.id: r.place for r in desk.reservations if desk.steps[r.id] == Step.GIVE_BACK}
        note("advanced", item=f"EQ-{item_id}", steps=dict(Counter(desk.steps.values())))
        if in_use:
            self.places.hold(item_id, in_use)
        if ending:                                                  # the note says so already. If we stop here, whoever comes next goes on
            self.places.give_back(item_id, ending.values())
            with self.catalog.shards.writing(item_id) as db:
                db.execute("UPDATE processes SET step = %s WHERE item_id = %s AND id = ANY(%s)", (Step.FINISHED, item_id, list(ending)))

    def settle(self, claim: dict) -> None:
        """What became of this place? Only the shard knows, and only under the lock of the item is its answer final."""
        name, item_id = claim["name"], claim["item_id"]
        who, key = name.split(" ", 1)
        with self.catalog.desk(f"EQ-{item_id}") as desk:
            in_use = name in desk.places
            if not in_use and (who, key) not in desk.first_results:             # the booking never came. This answer is now its first one, so it cannot come any more
                desk.first_results[who, key] = FirstResult(claim["asked"], TOO_LATE)
        note("settled", item=f"EQ-{item_id}", in_use=in_use)
        if in_use:
            self.places.hold(item_id, {name: claim["member_id"]})
        else:
            self.places.give_back(item_id, [name])


# --- for whoever runs the product -----------------------------------------------------------------------------------------------

OPEN = """SELECT r.item_id, r.id, r.place, r.borrower_id FROM reservations r LEFT JOIN loans l ON l.item_id = r.item_id AND l.reservation_id = r.id
    WHERE r.state = 'Confirmed' OR r.state = 'Fulfilled' AND l.closed_at IS NULL"""
GOING_ON = """SELECT item_id FROM processes WHERE step <> 'finished' UNION SELECT item_id FROM reservations WHERE state IN ('Pending', 'Confirmed')
    UNION SELECT item_id FROM loans WHERE closed_at IS NULL ORDER BY item_id"""


def differences(shards: Shards) -> set[str]:
    """Open borrowings without a place, and places without an open borrowing. Two databases are never read at the same moment,
    so only what is still there a second later is wrong. A place that was claimed less than half a minute ago may be on its way."""
    def now() -> set[str]:
        places = {(row["item_id"], row["name"]): row for row in shards.people.ask(
            "SELECT *, ask_at BETWEEN now() AND now() + make_interval(secs => %s) AS claimed FROM places", [CLAIMED])}
        in_use = {(row["item_id"], row["place"]): row for row in shards.ask_each(OPEN)}
        return ({f"EQ-{item} {row['id']} is open, and {row['borrower_id']} has no place for it" for (item, name), row in in_use.items() if (item, name) not in places}
                | {f"{row['member_id']} has a place for EQ-{item}, and nothing is open there" for (item, name), row in places.items()
                   if (item, name) not in in_use and not row["claimed"]})
    first = now()
    sleep(1)
    return first & now()


def show(shards: Shards) -> bool:
    """True if every place is right."""
    steps = Counter()
    for row in shards.ask_each("SELECT step, count(*) AS count FROM processes GROUP BY step"):
        steps[row["step"]] += row["count"]
    print("\n".join(f"{step:<40}{steps[step]:>9,}" for step in Step if steps[step]) or "No processes yet")
    [used] = shards.people.ask("SELECT count(*) AS places, count(DISTINCT member_id) AS members FROM places")
    print(f"{'places in use':<40}{used['places']:>9,}   by {used['members']:,} member{'s' * (used['members'] != 1)}")
    wrong = sorted(differences(shards))
    print("\n".join(f"WRONG: {one}" for one in wrong) or "Every open borrowing has its place, and no place is left over")
    return not wrong


def mend(workflow: Workflow) -> None:
    """While people go on. It only does what the workflow does all the time, for everything at once."""
    for item_id in sorted({row["item_id"] for row in workflow.catalog.shards.ask_each(GOING_ON)}):
        workflow.advance(item_id)
    with workflow.catalog.shards.people.writing() as db:            # but not those that somebody claimed just now
        db.execute("UPDATE places SET ask_at = now() WHERE ask_at > now() + make_interval(secs => %s)", [CLAIMED])
    while claim := workflow.places.take_due():
        workflow.settle(claim)


def open_workflow(shards: Shards) -> Workflow:
    """For the tools. The clock is that of the data: a demo has one of its own."""
    from main import CACHE_URL, clock_of, make_catalog, random_code
    from shared import Shared
    [demo] = shards.people.ask("SELECT EXISTS (SELECT * FROM demo_clock) AS there")
    return Workflow(make_catalog(shards, clock_of(shards.people, demo["there"]), random_code, Shared(os.environ.get("CACHE_URL", CACHE_URL)))[0])


def main() -> None:
    from main import open_shards
    if (words := sys.argv[1:]) not in ([], ["--mend"]):
        sys.exit(__doc__)
    try:
        with closing(open_shards()) as shards:
            if words:
                mend(open_workflow(shards))
            sys.exit(not show(shards))
    except Unreachable as error:
        sys.exit(f"The database {error} does not answer.")


if __name__ == "__main__":
    main()
