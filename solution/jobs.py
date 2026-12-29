"""The queue: work that may happen a little later. A job is a row beside its item, saved in the same commit as the change that needs it.

python jobs.py                what is waiting, and what keeps failing?
python jobs.py --again        try everything that failed again, now"""
import random
import sys
from contextlib import closing
from datetime import datetime

from psycopg import Connection

from database import ShardDatabase, Unreachable
from shards import BUCKETS, Shards

LEASE = 60                  # seconds that a worker has for one job. Then others may take it, for the worker may be dead
LONGEST_PAUSE = 3600        # seconds between two tries
MOST_TRIES = 40             # with these pauses, about a day


# --- written by whoever changes an item, in that transaction ---------------------------------------------------------------

def look_at(db: Connection, item_id: int, due: datetime | None) -> None:
    """Open this desk at that moment. An item has one such job at most, so a new time replaces the old one."""
    if due is None:
        db.execute("DELETE FROM jobs WHERE item_id = %s AND kind = 'look'", [item_id])
    else:
        db.execute("INSERT INTO jobs (item_id, kind, number, due) VALUES (%s, 'look', 0, %s) ON CONFLICT (item_id, kind, number)"
                   " DO UPDATE SET due = excluded.due, tries = 0, try_after = now(), error = NULL", (item_id, due))


def email(db: Connection, item_id: int, number: int, due: datetime) -> None:
    """Send this notice by email too."""
    db.execute("INSERT INTO jobs (item_id, kind, number, due) VALUES (%s, 'email', %s, %s)", (item_id, number, due))


# --- used by the workers ------------------------------------------------------------------------------------------------------

TAKE = f"""
UPDATE jobs SET tries = tries + 1, try_after = now() + make_interval(secs => %(lease)s), error = NULL
WHERE (item_id, kind, number) = (
    SELECT j.item_id, j.kind, j.number
    FROM jobs j JOIN buckets b ON b.bucket = j.item_id %% {BUCKETS} AND b.moving_to IS NULL
    WHERE j.kind = %(kind)s AND j.due <= %(now)s AND j.try_after <= now() AND j.tries < {MOST_TRIES}
    ORDER BY j.due LIMIT 1
    FOR UPDATE OF j SKIP LOCKED FOR SHARE OF b SKIP LOCKED)
RETURNING item_id, kind, number, tries"""


def take(shard: ShardDatabase, now: datetime, lease: float = LEASE) -> dict | None:
    """One job that is due, for this worker alone until the lease ends. A look comes before every email, for it is quick."""
    with shard.writing() as db:
        for kind in ("look", "email"):
            if job := db.execute(TAKE, {"kind": kind, "now": now, "lease": lease}).fetchone():
                return job


THIS = "WHERE item_id = %(item_id)s AND kind = %(kind)s AND number = %(number)s"


def done(shards: Shards, job: dict) -> None:
    with shards.writing(job["item_id"]) as db:          # wherever the item is by now
        db.execute(f"DELETE FROM jobs {THIS}", job)


def put_off(shards: Shards, job: dict, error: BaseException) -> None:
    """Try again later: after 2 seconds, 4, 8 and so on, up to an hour. A little chance keeps a thousand jobs from coming back together."""
    pause = min(2 ** job["tries"], LONGEST_PAUSE) * random.uniform(0.5, 1)
    with shards.writing(job["item_id"]) as db:          # not if somebody else has taken it since
        db.execute(f"UPDATE jobs SET try_after = now() + make_interval(secs => %(pause)s), error = %(error)s {THIS} AND tries = %(tries)s",
                   job | {"pause": pause, "error": type(error).__name__})      # its message may hold an address


# --- for whoever runs the product -----------------------------------------------------------------------------------------------

def show(shards: Shards) -> None:
    for shard in shards.shards:
        try:
            [n] = shard.ask("SELECT count(*) FILTER (WHERE kind = 'look') AS looks, count(*) FILTER (WHERE kind = 'email') AS emails FROM jobs")
            bad = shard.ask(f"""SELECT *, ceil(extract(epoch FROM try_after - now()))::integer AS seconds FROM jobs
                WHERE error IS NOT NULL OR tries > 1 OR tries >= {MOST_TRIES} ORDER BY tries DESC, item_id, kind, number""")
        except Unreachable:
            print(f"{shard.name} does not answer")
            continue
        print(f"{shard.name}: {n['looks']:,} items to look at, now or later. {n['emails']:,} emails to send. {len(bad):,} jobs were tried before")
        for job in bad[:20]:
            what = f"email of N-{job['number']}" if job["kind"] == "email" else "look"
            when = "GIVEN UP" if job["tries"] >= MOST_TRIES else f"again in {max(0, job['seconds'])} s"
            print(f"  EQ-{job['item_id']}  {what:<14} {job['tries']:>2} tries, {when}: {job['error'] or 'a worker has it, or died with it'}")


def again(shards: Shards) -> None:
    """Not those that a worker has in hand: they have no error."""
    for shard in shards.shards:
        with shard.writing() as db:
            count = db.execute(f"UPDATE jobs SET tries = 0, try_after = now(), error = NULL WHERE error IS NOT NULL"
                               f" OR tries >= {MOST_TRIES} AND try_after <= now()").rowcount
        print(f"{shard.name}: {count:,} jobs will be tried now")


def main() -> None:
    from main import open_shards
    tools = {(): show, ("--again",): again}
    if (words := tuple(sys.argv[1:])) not in tools:
        sys.exit(__doc__)
    with closing(open_shards()) as shards:
        tools[words](shards)


if __name__ == "__main__":
    main()
