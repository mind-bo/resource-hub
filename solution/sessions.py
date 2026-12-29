import secrets
import threading
from datetime import datetime, timedelta

from clock import Clock
from models import NotSignedIn

SESSION_LENGTH = timedelta(days=14)


class Sessions:
    """Which cookie belongs to whom."""

    def __init__(self, clock: Clock):
        self.by_token: dict[str, tuple[str, datetime]] = {}     # token -> member ID, end
        self.clock = clock
        self.lock = threading.Lock()

    def start(self, member_id: str) -> str:
        token = secrets.token_urlsafe(32)       # 256 random bits: nobody can guess one
        with self.lock:
            self.by_token[token] = member_id, self.clock.now() + SESSION_LENGTH
        return token

    def member(self, token: str | None) -> str:
        with self.lock:
            member_id, end = self.by_token.get(token, (None, None))
        if member_id is None or self.clock.now() >= end:
            raise NotSignedIn("Sign in first.")
        return member_id

    def end(self, token: str | None) -> None:
        with self.lock:
            self.by_token.pop(token, None)
