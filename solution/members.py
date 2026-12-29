import hashlib
import secrets
import threading
from dataclasses import replace
from datetime import datetime, timedelta

from clock import Clock
from models import OPERATOR, PRODUCT, Member, NotSignedIn, Refused, TooManyTries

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
        raise Refused(f"Nobody can be called {name}.")


class Members:
    """Who has an account. Knows people and nothing about items."""

    def __init__(self, clock: Clock):
        self.by_id: dict[str, Member] = {}
        self.ids: dict[str, str] = {}                       # email -> member ID
        self.tries: dict[str, list[datetime]] = {}          # email -> sign-ins that did not succeed
        self.clock = clock
        self.lock = threading.Lock()        # held for a moment, and nothing else is taken with it

    def sign_up(self, name: str, email: str, password: str, general_area: str) -> Member:
        refuse_a_reserved(name)
        email = email.lower()
        stored = hash_password(password, secrets.token_bytes(16))       # slow, so before the lock
        with self.lock:
            if email in self.ids:
                raise Refused("There is already an account with that email. Sign in instead.")
            member = Member(f"M-{101 + len(self.by_id)}", name, email, general_area, stored)
            self.by_id[member.id] = member
            self.ids[email] = member.id
        return member

    def sign_in(self, email: str, password: str, visitor: str = "") -> Member:
        """visitor: the address they come from. Wrong tries count for it alone, so a stranger cannot lock the member out."""
        who, now = f"{email.lower()} from {visitor}", self.clock.now()
        with self.lock:
            tries = [t for t in self.tries.get(who, []) if now < t + PAUSE]
            if len(tries) >= MOST_WRONG_SIGN_INS:
                raise TooManyTries("Too many wrong sign-ins. Try again in 15 minutes.")
            self.tries[who] = [*tries, now]               # counted first, checked after
            member = self.by_id.get(self.ids.get(email.lower()))
        if not is_password(password, member.password if member else NOBODYS_PASSWORD) or not member:
            raise NotSignedIn("The email or the password is not right.")
        with self.lock:
            self.tries.pop(who, None)
        return member

    def edit(self, member_id: str, name: str, **changes) -> Member:
        refuse_a_reserved(name)
        with self.lock:
            self.by_id[member_id] = replace(self.by_id[member_id], name=name, **changes)
            return self.by_id[member_id]

    def get(self, member_id: str) -> Member:
        with self.lock:
            return self.by_id[member_id]

    def name(self, actor: str) -> str:
        """The name to show for whoever acted: a member, the operator or the product."""
        return actor if actor in (OPERATOR, PRODUCT) else self.get(actor).name
