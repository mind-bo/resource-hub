"""Moves one file of Challenge 8 into an empty database: everything, or nothing.

python move.py resourcehub.db"""
import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from database import Database
from main import DATABASE_URL

# A row comes after the rows that it refers to.
TABLES = ["members", "sessions", "items", "availability", "reservations", "loans", "checks", "issues", "activity",
          "first_results", "reminders_sent", "listing_keys", "notifications", "demo_clock"]

GO_ON_COUNTING = """
UPDATE counters SET last = (SELECT max(id) FROM items) WHERE name = 'items' AND EXISTS (SELECT * FROM items);
UPDATE counters SET last = (SELECT max(substr(id, 3)::integer) FROM members) WHERE name = 'members' AND EXISTS (SELECT * FROM members);
INSERT INTO counters SELECT 'notifications of ' || member_id, max(id) FROM notifications GROUP BY member_id;
SELECT setval('demo_codes', max(pickup_code::integer)) FROM reservations HAVING max(pickup_code::integer) >= 4821;
"""


def move(file: Path, database: Database) -> dict[str, int]:
    """Copies every row in one transaction. Returns how many rows each table has."""
    if not file.exists():
        raise SystemExit(f"There is no file {file}.")
    with closing(sqlite3.connect(file)) as old, database.writing() as db:
        if old.execute("PRAGMA user_version").fetchone()[0] != 2:
            raise SystemExit(f"{file} is not a file of Challenge 7 to 9.")
        if db.execute("SELECT * FROM members LIMIT 1").fetchone():
            raise SystemExit("The database is not empty. Two sets of items and people cannot be put together.")
        counts = {}
        for table in TABLES:
            names = [name for _, name, *_ in old.execute(f"PRAGMA table_info({table})")]
            columns = ", ".join(f'"{name}"' for name in names)
            into = "demo_clock (now, id)" if table == "demo_clock" else f"{table} ({columns})"
            with db.cursor().copy(f"COPY {into} FROM STDIN") as copy:       # one long message instead of a million INSERTs
                for row in old.execute(f"SELECT {columns} FROM {table}"):
                    values = [json.loads(value) if name == "accessories" else value for name, value in zip(names, row)]
                    copy.write_row(values + [1] if table == "demo_clock" else values)
            counts[table] = db.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]
            there = old.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            if counts[table] != there:
                raise SystemExit(f"{table}: {there} rows in the file and {counts[table]} in the database. Nothing was moved.")
        db.execute(GO_ON_COUNTING)
    with database.connection() as db:
        db.execute("ANALYZE")                       # let the database count, so that it plans its searches well
    return counts


def main() -> None:
    match sys.argv[1:]:
        case [file]:
            database = Database(os.environ.get("DATABASE_URL", DATABASE_URL), longest=0)
            for table, count in move(Path(file), database).items():
                print(f"{table:<15}{count:>10,}")
            print("Every row arrived.")
            database.pool.close()
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
