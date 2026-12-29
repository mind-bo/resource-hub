"""What the lists should say, found the slow way of Challenge 6: open the desk of every item and look."""
from datetime import timedelta

from clock import to_utc
from models import Refused, ReservationState
from views import STRANGER, Views, in_zone

HOUR = timedelta(hours=1)


class Truth:
    def __init__(self, catalog, members):
        self.catalog, self.members, self.show = catalog, members, Views(members)

    def desks(self) -> list:
        found = []
        for code in self.catalog.codes():
            with self.catalog.look(code) as desk:
                found.append(desk)
        return found

    def search(self, filters, near) -> list[dict]:
        lines = [self.show.item(desk, STRANGER) for desk in self.desks() if self.fits(desk, filters)]
        return sorted(lines, key=lambda line: line["general_area"].casefold() != near)

    def fits(self, desk, f) -> bool:
        item, zone, now = desk.item, desk.item.time_zone, desk.clock.now()
        if (item.state == "Retired" or f.name not in item.name.casefold() or f.category not in (None, item.category)
                or f.area not in item.general_area.casefold()):
            return False
        try:
            start, end = (t and to_utc(t.replace(tzinfo=zone)) for t in (f.start, f.end))
        except Refused:
            return False                                    # the clocks there skip that time
        if f.available_now:
            until = end or now + HOUR
            return now < until and desk.is_ready and desk.is_open_to_requests and desk.is_available(now, until)
        return start is None or now < start < end and desk.is_open_to_requests and desk.is_available(start, end)

    def borrowing(self, who) -> list[dict]:
        seen = [self.show.borrowing(d, who) for d in self.desks() if d.item.owner_id != who]
        return [one for one in seen if one["reservations"] or one["loan"]]

    def equipment(self, who) -> list[dict]:
        return [self.show.equipment(d, who) for d in self.desks() if d.item.owner_id == who][::-1]

    def requests(self, who) -> list[dict]:
        waiting = [r for d in self.desks() if d.item.owner_id == who for r in self.show.records(d, who)["reservations"]
                   if r["state"] == ReservationState.PENDING]
        return sorted(waiting, key=lambda r: r["approval_deadline"])

    def disputes(self) -> list[dict]:
        return [one for d in self.desks() if (one := self.show.dispute(d))]

    def activity(self, who, code=None) -> list[dict]:
        found = [((e.at, d.item.display_code, n), {
                    "at": in_zone(e.at, d.item.time_zone), "who": self.members.name(e.who), "what": e.what,
                    "item": d.item.display_code, "record": e.record})
                 for d in self.desks() if code in (None, d.item.display_code)
                 for n, e in enumerate(d.activity) if d.sees(who, e.record)]
        return [line for _, line in sorted(found, key=lambda pair: pair[0], reverse=True)]

    def past(self, who) -> list[dict]:
        found = []
        for d in self.desks():
            loans = {loan.reservation_id: loan for loan in d.loans}
            for r in d.reservations:
                loan = loans.get(r.id)
                if d.sees(who, r.id) and (r.end_reason or loan and not loan.is_open()):
                    zone, x = d.item.time_zone, loan or r
                    found.append(((r.start, d.item.display_code, r.id), {
                        "id": x.id, "state": x.state, "reason": r.end_reason, "item": d.item.display_code,
                        "item_name": d.item.name, "borrower": self.members.name(r.borrower_id), "mine": r.borrower_id == who,
                        "start": in_zone(r.start, zone), "end": in_zone(r.end, zone),
                        "closed_at": in_zone(loan and loan.closed_at, zone)}))
        return [line for _, line in sorted(found, key=lambda pair: pair[0], reverse=True)]
