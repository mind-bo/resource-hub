import hashlib
import secrets
from datetime import datetime, timedelta

from clock import Clock
from database import Database
from models import NotSignedIn
from storage import insert, to_column

SESSION_LENGTH = timedelta(days=14)


def hash_token(token: str) -> str:
    """Fast is fine here: nobody can guess 256 random bits, as they can guess a password."""
    return hashlib.sha256(token.encode()).hexdigest()


class Sessions:
    """Which cookie belongs to whom."""

    def __init__(self, database: Database, clock: Clock):
        self.database = database
        self.clock = clock

    def start(self, member_id: str) -> str:
        token = secrets.token_urlsafe(32)       # 256 random bits: nobody can guess one
        with self.database.writing() as db:
            insert(db, "sessions", {"token_hash": hash_token(token), "member_id": member_id,
                                    "ends_at": to_column(self.clock.now() + SESSION_LENGTH)})
        return token

    def member(self, token: str | None) -> str:
        row = self.database.connection.execute("SELECT member_id, ends_at FROM sessions WHERE token_hash = ?",
                                               (hash_token(token or ""),)).fetchone()
        if row is None or self.clock.now() >= datetime.fromisoformat(row["ends_at"]):
            raise NotSignedIn("Sign in first.")
        return row["member_id"]

    def end(self, token: str | None) -> None:
        with self.database.writing() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token or ""),))
