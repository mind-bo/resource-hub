"""Times as words, always on the clock of the item's time zone (BR-16)."""
from datetime import datetime
from zoneinfo import ZoneInfo


def show_time(moment: datetime, zone: ZoneInfo) -> str:
    t = moment.astimezone(zone)
    return f"{t:%a}, {t:%b} {t.day}, {t.year}, {t.hour % 12 or 12}:{t:%M} {t:%p}"


def show_end(start: datetime, end: datetime, zone: ZoneInfo) -> str:
    """The end of a period: only the time if it is on the day it started."""
    same_day = start.astimezone(zone).date() == end.astimezone(zone).date()
    return show_time(end, zone).rsplit(", ", 1)[1] if same_day else show_time(end, zone)


def show_span(start: datetime, end: datetime, zone: ZoneInfo) -> str:
    return f"{show_time(start, zone)} to {show_end(start, end, zone)}"


def show_next(period: tuple[datetime, datetime] | None, zone: ZoneInfo) -> str:
    if period is None:
        return "No later time of that length is free."
    return f"The next free time is {show_span(*period, zone)}."
