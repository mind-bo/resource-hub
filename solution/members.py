import hashlib
import secrets
import threading
from datetime import datetime, timedelta

from clock import Clock
from database import Database
from log import note
from models import OPERATOR, PRODUCT, Member, NotSignedIn, Refused, TooManyTries
from storage import from_row, insert, to_row

MOST_WRONG_SIGN_INS = 5
PAUSE = timedelta(minutes=15)


def hash_password(password: str, salt: bytes) -> str:
    """Slow on purpose: about 0.2 seconds and 16 MB of memory for one guess."""
    hashed = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)
    return f"{salt.hex()}:{hashed.hex()}"


def is_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split(":")[0])
    return secrets.compare_digest(hash_password(password, salt), stored)


NOBODYS_PASSWORD = hash_password(secrets.token_hex(), secrets.token_bytes(16))


# Who acts without being a member, as it is saved and as the history shows it. No member may look like one of them.
RESERVED = (OPERATOR, PRODUCT, "the operator", "resourcehub")


def refuse_a_reserved(name: str) -> None:
    if " ".join(name.split()).lower() in RESERVED:              # a browser shows two spaces as one
        raise Refused("Nobody can be called {}.", typed=name)


class Members:
    """Who has an account. Knows people and nothing about items."""

    def __init__(self, database: Database, clock: Clock):
        self.database = database
        self.clock = clock
        self.tries: dict[str, list[datetime]] = {}          # email -> wrong sign-ins; memory only
        self.lock = threading.Lock()        # for the tries, held for a moment

    def sign_up(self, name: str, email: str, password: str, general_area: str) -> Member:
        refuse_a_reserved(name)
        stored = hash_password(password, secrets.token_bytes(16))       # slow, so before the transaction
        with self.database.writing() as db:
            if self._with_email(email):
                raise Refused("There is already an account with that email. Sign in instead.")
            count = db.execute("SELECT count(*) FROM members").fetchone()[0]    # nobody is ever removed
            member = Member(f"M-{101 + count}", name, email.lower(), general_area, stored)
            insert(db, "members", to_row(member))
        return member

    def sign_in(self, email: str, password: str, visitor: str = "") -> Member:
        """visitor: the address they come from. Wrong tries count for it alone, so a stranger cannot lock the member out."""
        who, now = f"{email.lower()} from {visitor}", self.clock.now()
        with self.lock:
            tries = [t for t in self.tries.get(who, []) if now < t + PAUSE]
            if len(tries) >= MOST_WRONG_SIGN_INS:
                raise TooManyTries("Too many wrong sign-ins. Try again in 15 minutes.")
            self.tries[who] = [*tries, now]               # counted first, checked after
        member = self._with_email(email)
        right = is_password(password, member.password if member else NOBODYS_PASSWORD) and member is not None
        note("sign-in", who=member and member.id, right=right)
        if not right:
            raise NotSignedIn("The email or the password is not right.")
        with self.lock:
            self.tries.pop(who, None)
        return member

    def edit(self, member_id: str, name: str, general_area: str, profile: str) -> Member:
        refuse_a_reserved(name)
        with self.database.writing() as db:
            db.execute("UPDATE members SET name = ?, general_area = ?, profile = ? WHERE id = ?",
                       (name, general_area, profile, member_id))
        return self.get(member_id)

    def get(self, member_id: str) -> Member:
        row = self.database.connection.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
        return from_row(Member, row)

    def name(self, actor: str) -> str:
        """The name to show for whoever acted: a member, the operator or the product."""
        return actor if actor in (OPERATOR, PRODUCT) else self.get(actor).name

    def _with_email(self, email: str) -> Member | None:
        row = self.database.connection.execute("SELECT * FROM members WHERE email = ?", (email.lower(),)).fetchone()
        return row and from_row(Member, row)
