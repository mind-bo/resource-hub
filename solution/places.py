"""The three places of each member. Whoever wants to confirm a reservation claims one first, in people, for no shard can count over all items.

claim here (commit), confirm in the shard (commit), and if that was refused, give it back here (commit)."""
from collections.abc import Collection

from database import Database
from log import note
from models import MOST_BORROWINGS

CLAIMED = 30                # seconds. No request takes that long, so after that its copy may be dead, and a worker asks what became of it
AGAIN = 3600                # seconds. A place that is in use is asked for again now and then, whatever we think we know
WAIT = 1                    # second for another claim of the same member. It takes milliseconds, and the item's lock may take 3 more


class Places:
    """Knows people only, and never waits for a shard."""

    def __init__(self, people: Database):
        self.people = people

    def claim(self, member_id: str, item_id: int, name: str, asked: str) -> str | None:
        """The name of the place, or None if all are in use. The same request has the same name, so it claims only once."""
        with self.people.writing() as db:
            db.execute(f"SET LOCAL lock_timeout = '{WAIT}s'")
            db.execute("SELECT id FROM members WHERE id = %s FOR NO KEY UPDATE", [member_id])       # one claim at a time for each member
            [others] = db.execute("SELECT count(*) FROM places WHERE member_id = %s AND (item_id, name) <> (%s, %s)",
                                  (member_id, item_id, name)).fetchone().values()
            if free := others < MOST_BORROWINGS:
                db.execute("INSERT INTO places VALUES (%s, %s, %s, %s, now() + make_interval(secs => %s))"
                           " ON CONFLICT (item_id, name) DO UPDATE SET ask_at = excluded.ask_at", (item_id, name, member_id, asked, CLAIMED))
        note("place", claimed=free, others=others)
        return name if free else None

    def give_back(self, item_id: int, names: Collection[str]) -> None:
        """Twice is as good as once."""
        with self.people.writing() as db:
            count = db.execute("DELETE FROM places WHERE item_id = %s AND name = ANY(%s)", (item_id, list(names))).rowcount
        note("given-back", places=count)

    def used(self, member_id: str) -> int:
        return self.people.ask("SELECT count(*) AS count FROM places WHERE member_id = %s", [member_id])[0]["count"]

    # --- for the workflow ---

    def hold(self, item_id: int, owners: dict[str, str]) -> None:
        """Open borrowings have these places (name -> member). One that is missing comes back, even if it is the member's fourth: it is in use."""
        with self.people.writing() as db:
            for name, member_id in sorted(owners.items()):
                db.execute("INSERT INTO places VALUES (%s, %s, %s, '', now() + make_interval(secs => %s)) ON CONFLICT (item_id, name)"
                           " DO UPDATE SET ask_at = now() + make_interval(secs => %s)", (item_id, name, member_id, CLAIMED, AGAIN))

    def take_due(self) -> dict | None:
        """A place that somebody should ask for now. Another worker gets it in half a minute, if this one dies."""
        with self.people.writing() as db:
            return db.execute("UPDATE places SET ask_at = now() + make_interval(secs => %s) WHERE (item_id, name) = (SELECT item_id, name FROM places"
                              " WHERE ask_at <= now() ORDER BY ask_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *", [CLAIMED]).fetchone()
