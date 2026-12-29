import hashlib
import secrets
from datetime import timedelta

from clock import Clock
from database import Database
from log import note
from models import OPERATOR, PRODUCT, Member, NotSignedIn, Refused, TooManyTries
from storage import from_row, insert, next_number, to_row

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

    def sign_up(self, name: str, email: str, password: str, general_area: str) -> Member:
        refuse_a_reserved(name)
        stored = hash_password(password, secrets.token_bytes(16))       # slow, so before the transaction
        with self.database.writing() as db:
            number = next_number(db, "members")         # one sign-up at a time from here on, so check the email after it
            if self._with_email(email):
                raise Refused("There is already an account with that email. Sign in instead.")
            member = Member(f"M-{number}", name, email.lower(), general_area, stored)
            insert(db, "members", to_row(member))
        return member

    def sign_in(self, email: str, password: str, visitor: str = "") -> Member:
        """visitor: the address they come from. Wrong tries count for it alone, so a stranger cannot lock the member out."""
        who, now = f"{email.lower()} from {visitor}", self.clock.now()
        with self.database.writing() as db:                 # counted first, checked after
            db.execute("INSERT INTO sign_in_tries VALUES (%s, '{}') ON CONFLICT DO NOTHING", (who,))
            row = db.execute("SELECT tries FROM sign_in_tries WHERE who = %s FOR UPDATE", (who,)).fetchone()
            tries = [t for t in row["tries"] if now < t + PAUSE]
            if len(tries) >= MOST_WRONG_SIGN_INS:
                raise TooManyTries("Too many wrong sign-ins. Try again in 15 minutes.")
            db.execute("UPDATE sign_in_tries SET tries = %s WHERE who = %s", ([*tries, now], who))
        member = self._with_email(email)
        right = is_password(password, member.password if member else NOBODYS_PASSWORD) and member is not None
        note("sign-in", who=member and member.id, right=right)
        if not right:
            raise NotSignedIn("The email or the password is not right.")
        with self.database.writing() as db:
            db.execute("DELETE FROM sign_in_tries WHERE who = %s", (who,))
        return member

    def edit(self, member_id: str, name: str, general_area: str, profile: str) -> Member:
        refuse_a_reserved(name)
        with self.database.writing() as db:
            db.execute("UPDATE members SET name = %s, general_area = %s, profile = %s WHERE id = %s",
                       (name, general_area, profile, member_id))
        return self.get(member_id)

    def get(self, member_id: str) -> Member:
        [row] = self.database.ask("SELECT * FROM members WHERE id = %s", [member_id])
        return from_row(Member, row)

    def name(self, actor: str) -> str:
        """The name to show for whoever acted: a member, the operator or the product."""
        return actor if actor in (OPERATOR, PRODUCT) else self.get(actor).name

    def names(self, actors: set[str]) -> dict[str, str]:
        """The same for everybody on a page of a list, with one question."""
        found = self.database.ask("SELECT id, name FROM members WHERE id = ANY(%s)", [list(actors)]) if actors else []
        return {actor: actor for actor in actors} | {row["id"]: row["name"] for row in found}

    def _with_email(self, email: str) -> Member | None:
        found = self.database.ask("SELECT * FROM members WHERE email = %s", [email.lower()])
        return from_row(Member, found[0]) if found else None
