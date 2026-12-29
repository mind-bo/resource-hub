from dataclasses import replace
from sqlite3 import Row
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
        """Newest first. The file has the times in UTC; here each is on the clock of its item again (BR-16)."""
        [last] = read_place(after, number) if after else [2**62]
        rows = self.database.connection.execute(
            "SELECT notifications.*, items.time_zone FROM notifications JOIN items ON items.display_code = notifications.item"
            " WHERE member_id = ? AND notifications.id < ? ORDER BY notifications.id DESC LIMIT ?",
            (member_id, last, PAGE + 1)).fetchall()
        page = cut(rows, lambda row: [row["id"]])
        return Page([self._notice(row) for row in page.lines], page.next)

    def unread(self, member_id: str) -> int:
        return self.database.connection.execute(
            "SELECT count(*) FROM notifications WHERE member_id = ? AND NOT read", (member_id,)).fetchone()[0]

    def _notice(self, row: Row) -> Notification:
        notice = from_row(Notification, row)
        return replace(notice, id=f"N-{row['id']}", sent_at=notice.sent_at.astimezone(ZoneInfo(row["time_zone"])))

    def mark_read(self, member_id: str, up_to: str) -> None:
        """Up to the newest one on the screen. One that arrived since then stays unread."""
        with self.database.writing() as db:
            db.execute("UPDATE notifications SET read = TRUE WHERE member_id = ? AND id <= ? AND NOT read",
                       (member_id, int(up_to.removeprefix("N-"))))
