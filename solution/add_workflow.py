"""Once, for databases that Challenge 17 left. Stop the product first, and start it afterwards:

python add_workflow.py"""
from contextlib import closing

from database import Database, Unreachable
from main import open_shards
from shards import Shards
from workflow import mend, open_workflow

PEOPLE = """
CREATE TABLE IF NOT EXISTS places (item_id INTEGER NOT NULL, name TEXT NOT NULL, member_id TEXT NOT NULL REFERENCES members,
    asked TEXT NOT NULL, ask_at TIMESTAMPTZ NOT NULL, PRIMARY KEY (item_id, name));
CREATE INDEX IF NOT EXISTS places_by_member ON places (member_id);
CREATE INDEX IF NOT EXISTS places_by_time ON places (ask_at)"""
SHARD = """
ALTER TABLE reservations ADD COLUMN IF NOT EXISTS place TEXT;
ALTER TABLE arriving.reservations ADD COLUMN IF NOT EXISTS place TEXT;
CREATE TABLE IF NOT EXISTS processes (item_id INTEGER NOT NULL REFERENCES items, id TEXT NOT NULL, step TEXT NOT NULL, PRIMARY KEY (item_id, id));
CREATE TABLE IF NOT EXISTS arriving.processes (LIKE processes)"""


def change(database: Database, statements: str) -> None:
    with database.writing() as db:
        for statement in statements.split(";\n"):
            db.execute(statement)


def run(shards: Shards) -> None:
    """Everything that is open gets its process and its place, also a member's fourth. The past gets neither."""
    change(shards.people, PEOPLE)
    for shard in shards.shards:
        change(shard, SHARD)
    mend(open_workflow(shards))
    [counted] = shards.people.ask("SELECT count(*) AS places FROM places")
    print(f"{sum(row['n'] for row in shards.ask_each('SELECT count(*) AS n FROM processes')):,} processes, {counted['places']:,} places in use")


def main() -> None:
    try:
        with closing(open_shards(answer_within=600)) as shards:
            run(shards)
    except Unreachable as error:
        raise SystemExit(f"The database {error} does not answer. Start it, and run this again.") from None


if __name__ == "__main__":
    main()
