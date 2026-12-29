"""Who does a job that only one may do? One row in people says it: a lock that ends by itself.

python leader.py              who leads now, and since when?"""
import os
from contextlib import closing, suppress
from time import monotonic

from database import Database, Unreachable
from main import PEOPLE_URL

LENGTH = 3                  # seconds. A leader that is silent for so long is replaced
RENEW = 1                   # second. So one renewal may be late, and nothing happens

TABLE = """
CREATE TABLE IF NOT EXISTS leases (
    name     TEXT PRIMARY KEY,          -- of the job
    holder   TEXT NOT NULL,             -- who has it, or had it last
    term     INTEGER NOT NULL,          -- grows by one with each new leader
    since    TIMESTAMPTZ NOT NULL,
    ends_at  TIMESTAMPTZ NOT NULL)"""   # all times by the clock of this database, never by ours
FREE = "INSERT INTO leases VALUES (%s, 'nobody', 0, now(), now()) ON CONFLICT DO NOTHING"

TAKE = """UPDATE leases SET holder = %(holder)s, term = term + 1, since = now(), ends_at = now() + make_interval(secs => %(length)s)
          WHERE name = %(name)s AND ends_at <= now() RETURNING term"""
RENEWED = "UPDATE leases SET ends_at = now() + make_interval(secs => %(length)s) WHERE name = %(name)s AND term = %(term)s RETURNING term"
GIVEN_BACK = "UPDATE leases SET ends_at = now() WHERE name = %(name)s AND term = %(term)s RETURNING term"


class Lease:
    def __init__(self, people: Database, name: str, holder: str):
        self.people, self.name, self.holder = people, name, holder
        self.term = 0                       # of our last time as the leader
        self.renew_at = 0.0
        with people.alone() as db:          # several may start at once
            db.execute(TABLE)
            db.execute(FREE, [name])

    def take(self) -> bool:
        """If it is over, it is ours, with a new term. Of many who ask at once, one gets it."""
        if row := self._ask(TAKE):
            self.term = row["term"]
        return bool(row)

    def renew(self) -> bool:
        """Is it still ours? Then it is for the whole length again."""
        self.renew_at = monotonic() + RENEW
        if self._ask(RENEWED):
            return True
        self.renew_at = 0.0                 # lost, so ask again the next time too, and hear no again
        return False

    def holds(self) -> bool:
        """For the leader at work, who asks this all the time. Without people it goes on: nobody else can take the lease there now."""
        if monotonic() >= self.renew_at:
            with suppress(Unreachable):
                return self.renew()
        return True

    def give_back(self) -> bool:
        """Over at once, so nobody has to wait. Somebody else has it already? Then this changes nothing."""
        return bool(self._ask(GIVEN_BACK))

    def _ask(self, question: str) -> dict | None:
        with self.people.connection() as db:            # one statement is one transaction
            return db.execute(question, {"name": self.name, "holder": self.holder, "term": self.term, "length": LENGTH}).fetchone()


def main() -> None:
    try:
        people = Database(os.environ.get("PEOPLE_URL", PEOPLE_URL))
        with closing(people.pool):
            for row in people.ask("SELECT *, extract(epoch FROM ends_at - now()) AS left FROM leases ORDER BY name"):
                print(f"{row['name']}: " + (f"{row['holder']} leads in term {row['term']}, since {row['since']:%b %d, %H:%M:%S} UTC. Its lease ends in {row['left']:.1f} s"
                                            if row["left"] > 0 else f"nobody leads. The last one was {row['holder']}, in term {row['term']}"))
    except Unreachable as error:
        raise SystemExit(f"The database {error} does not answer.") from None


if __name__ == "__main__":
    main()
