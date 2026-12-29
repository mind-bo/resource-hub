import threading
from dataclasses import replace
from datetime import datetime

from models import Notification


class Notifications:
    """What each member has been told, and what they have read. Kept for good."""

    def __init__(self):
        self.by_member: dict[str, list[Notification]] = {}
        self.count = 0
        self.lock = threading.Lock()        # held for a moment, and nothing else is taken with it

    def add(self, member_id: str, type: str, item: str, record: str, text: str, sent_at: datetime) -> None:
        with self.lock:
            self.count += 1
            notice = Notification(f"N-{self.count}", member_id, type, item, record, text, sent_at)
            self.by_member.setdefault(member_id, []).append(notice)

    def of(self, member_id: str) -> list[Notification]:
        """Newest first."""
        with self.lock:
            return self.by_member.get(member_id, [])[::-1]

    def unread(self, member_id: str) -> int:
        return sum(not notice.read for notice in self.of(member_id))

    def mark_read(self, member_id: str, up_to: str) -> None:
        """Up to the newest one on the screen. One that arrived since then stays unread."""
        with self.lock:
            self.by_member[member_id] = [
                replace(n, read=True) if number(n.id) <= number(up_to) else n
                for n in self.by_member.get(member_id, [])]


def number(notice_id: str) -> int:
    return int(notice_id.removeprefix("N-"))
