"""Moves a bucket of items to another shard, while people go on booking.

python move_items.py              which shard has how many buckets and items, and is a move unfinished?
python move_items.py 1 2          bucket 1 to shard 2: all items whose number ends in 001
python move_items.py --finish     only finish a move that was stopped. Every move does that first"""
import sys
from collections.abc import Iterator
from contextlib import ExitStack, closing, contextmanager
from time import perf_counter

from psycopg.errors import LockNotAvailable

from database import Unreachable
from main import open_shards
from shards import ALONE, BUCKETS, OURS, Shards

MOVING = 12                 # the number of the lock for moving
# A row comes after the rows that it refers to.
TABLES = ["items", "availability", "reservations", "loans", "checks", "issues", "activity", "first_results", "reminders_sent", "notifications", "jobs", "processes"]


def part_of(table: str) -> str:
    """Of this table, the rows of one bucket."""
    return f"FROM {table} WHERE " + ("id" if table == "items" else "item_id") + f" IN (SELECT id FROM items WHERE id %% {BUCKETS} = %s)"


@contextmanager
def alone(shards: Shards) -> Iterator[None]:
    """One mover at a time. In each shard, the lock belongs to the connection that writes, so whoever loses it cannot write."""
    with ExitStack() as locks:
        for shard in shards.shards:
            locks.enter_context(shard.one_at_a_time(MOVING))
        yield


def move(shards: Shards, bucket: int, to: int) -> dict[str, int]:
    """Returns how many rows of each table moved. Whenever it is killed, the next call finishes or repeats it."""
    with alone(shards):
        finish(shards)
        shards.look_round()
        target = shards.shards[to - 1]
        if (source := shards.where[bucket]) is target:
            return {}
        with source.writing() as old:
            old.execute(OURS + ALONE, [bucket])                                     # 1. from here on, bookings in this bucket wait
            with target.writing() as new:                                           # 2. copy, to where nobody looks
                empty(new)
                copied = {table: copy(old, new, table, bucket) for table in TABLES}
            for table in reversed(TABLES):                                          # 3. give it away: this commit decides
                gone = old.execute(f"DELETE {part_of(table)}", [bucket]).rowcount
                if gone != copied[table]:
                    raise RuntimeError(f"{table}: {copied[table]} rows were copied and {gone} deleted. Nothing was moved.")
            old.execute("UPDATE buckets SET moving_to = %s WHERE bucket = %s", (to, bucket))
        finish(shards)
        return copied


def finish(shards: Shards) -> None:
    """Whoever is given a bucket takes it, and then the old shard forgets it. Doing this twice changes nothing."""
    for source in shards.shards:
        for given in source.ask("SELECT bucket, moving_to FROM buckets WHERE moving_to IS NOT NULL"):
            bucket = [given["bucket"]]
            with shards.shards[given["moving_to"] - 1].writing() as new:            # 4. take it: from here on, bookings go on
                if not new.execute("SELECT bucket FROM buckets WHERE bucket = %s", bucket).fetchone():
                    for table in TABLES:
                        new.execute(f"INSERT INTO {table} SELECT * FROM arriving.{table}")
                    new.execute("INSERT INTO buckets VALUES (%s)", bucket)
                empty(new)
            with source.writing() as old:                                           # 5. the note is not needed any more
                old.execute("DELETE FROM buckets WHERE bucket = %s", bucket)


def copy(old, new, table: str, bucket: int) -> int:
    into = new.cursor()
    with (old.cursor().copy(f"COPY (SELECT * {part_of(table)}) TO STDOUT (FORMAT binary)", [bucket]) as rows,
          into.copy(f"COPY arriving.{table} FROM STDIN (FORMAT binary)") as there):
        for some in rows:
            there.write(some)
    return into.rowcount


def empty(new) -> None:
    new.execute("TRUNCATE " + ", ".join(f"arriving.{table}" for table in TABLES))


def show(shards: Shards) -> None:
    for number, shard in enumerate(shards.shards, start=1):
        rows = shard.ask("SELECT bucket, moving_to FROM buckets ORDER BY bucket")
        ours = [str(row["bucket"]) for row in rows if row["moving_to"] is None]
        [items] = shard.ask("SELECT count(*) AS n FROM items")
        print(f"shard {number}: {len(ours)} buckets, {items['n']:,} items: {' '.join(ours[:10])}{' ...' * (len(ours) > 10)}")
        for row in rows:
            if row["moving_to"]:
                print(f"  bucket {row['bucket']} was given to shard {row['moving_to']}, which does not have it yet. Finish it: python move_items.py --finish")


def main() -> None:
    try:
        with closing(open_shards(answer_within=60)) as shards:
            run(shards, sys.argv[1:])
    except Unreachable as error:
        if isinstance(error.__cause__, LockNotAvailable):
            sys.exit("Somebody else is moving items, or a booking takes long. Try again.")
        sys.exit(f"{error} does not answer. Run it again when it does: whatever was begun is finished or done again then.")


def run(shards: Shards, words: list[str]) -> None:
    match words:
        case []:
            show(shards)
        case ["--finish"]:
            with alone(shards):
                finish(shards)
            show(shards)
        case [bucket, to] if bucket.isdigit() and to.isdigit() and int(bucket) < BUCKETS and 0 < int(to) <= len(shards.shards):
            began = perf_counter()
            moved = move(shards, int(bucket), int(to))
            print(f"Bucket {bucket} is in shard {to}. " + (f"{moved['items']:,} items with {sum(moved.values()) - moved['items']:,} other rows"
                  f" moved in {perf_counter() - began:.2f} s." if moved else "It was there already."))
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
