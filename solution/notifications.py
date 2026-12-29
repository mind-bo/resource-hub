from dataclasses import replace
from zoneinfo import ZoneInfo

from database import Database
from lists import PAGE, Page, cut, number, read_place
from models import Notification
from storage import from_row


class Notifications:
    """What each member has been told, and what they have read. Kept for good."""

    def __init__(self, database: Database):
        self.database = database

    def of(self, member_id: str, after: str | None = None) -> Page:
        """Newest first. The database gives the times in UTC; here each is on the clock of its item again (BR-16)."""
        [last] = read_place(after, number) if after else [2**62]
        rows = self.database.ask(
            "SELECT notifications.*, items.time_zone FROM notifications JOIN items ON items.display_code = notifications.item"
            " WHERE member_id = %s AND notifications.id < %s ORDER BY notifications.id DESC LIMIT %s",
            [member_id, last, PAGE + 1])
        page = cut(rows, lambda row: [row["id"]])
        return Page([self._notice(row) for row in page.lines], page.next)

    def unread(self, member_id: str) -> int:
        return self.database.ask(
            "SELECT count(*) AS unread FROM notifications WHERE member_id = %s AND NOT read", [member_id])[0]["unread"]

    def _notice(self, row: dict) -> Notification:
        notice = from_row(Notification, row)
        return replace(notice, id=f"N-{row['id']}", sent_at=notice.sent_at.astimezone(ZoneInfo(row["time_zone"])))

    def mark_read(self, member_id: str, up_to: str) -> None:
        """Up to the newest one on the screen. One that arrived since then stays unread."""
        with self.database.writing() as db:
            db.execute("UPDATE notifications SET read = TRUE WHERE member_id = %s AND id <= %s AND NOT read",
                       (member_id, int(up_to.removeprefix("N-"))))
