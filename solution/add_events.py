"""Gives every line of the activity history its event, from the data itself. Two uses, and for both, stop the product first:

once, for databases that Challenge 14 left, and whenever the topic was lost. Then start the product.

python add_events.py"""
from contextlib import closing

import events
import storage
from clock import SystemClock
from database import Unreachable
from desk import TimeRules
from main import open_shards, open_views
from read_views import ReadViews
from shards import Shards

SHARD = """
ALTER TABLE activity ADD COLUMN IF NOT EXISTS event JSON;
ALTER TABLE arriving.activity ADD COLUMN IF NOT EXISTS event JSON;
CREATE INDEX IF NOT EXISTS activity_waiting ON activity (item_id, id) WHERE event IS NOT NULL;
DELETE FROM counters WHERE name LIKE 'changes of %';"""          # nobody knows any more who asked for what


def add_events(shard) -> int:
    """All or nothing, for each shard."""
    count = 0
    with shard.writing() as db:
        for statement in SHARD.split(";\n"):
            db.execute(statement)
        for row in db.execute("SELECT display_code FROM items ORDER BY id").fetchall():
            desk, item_id = storage.load(db, row["display_code"], SystemClock(), str, TimeRules())
            made = [(event.to_json(), item_id, event.number) for event in events.since(desk, 0, None)]
            db.cursor().executemany("UPDATE activity SET event = %s WHERE item_id = %s AND id = %s", made)
            count += len(made)
    return count


def run(shards: Shards, views: ReadViews) -> None:
    views.clear()                                   # made from the lost topic. The builder makes them again when it starts
    for shard in shards.shards:
        print(f"{shard.name}: {add_events(shard):,} events wait for the announcer")


def main() -> None:
    views = open_views(SystemClock(), patience=3, answer_within=600)
    with closing(open_shards(answer_within=600)) as shards, closing(views.database.pool):
        try:
            run(shards, views)
        except Unreachable as error:
            raise SystemExit(f"The database {error} does not answer. Start it, and run this again.") from None


if __name__ == "__main__":
    main()
