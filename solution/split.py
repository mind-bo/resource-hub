"""Splits the one database of Challenge 10 to 12 over people and the shards, which must be new. The old one stays as it is.

python split.py postgresql://resourcehub:demo@127.0.0.1:5439/resourcehub"""
import sys
from contextlib import closing

import psycopg

from main import open_shards
from move_items import TABLES
from shards import BUCKETS, Shards

PEOPLE = ["members", "sessions", "listing_keys", "demo_clock"]
# Counted per item now, and no longer per member.
NOTICES = """(SELECT substr(item, 4)::integer AS item_id,
    row_number() OVER (PARTITION BY item ORDER BY sent_at, member_id, id)::integer AS id,
    member_id, type, item, record, text, sent_at, read FROM notifications) AS n"""


def split(url: str, shards: Shards) -> dict[str, list[int]]:
    """The shards first, and people last: until people has its members, nobody can use the product, and this can start again."""
    rows = {}
    with psycopg.connect(url) as old, shards.people.alone():
        old.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")       # one moment for all tables
        if shards.people.ask("SELECT id FROM members LIMIT 1"):
            raise SystemExit("These databases are not empty. Two sets of items and people cannot be put together.")
        for shard in shards.shards:
            with shard.writing() as new:
                new.execute("TRUNCATE items CASCADE")                       # what a first try left behind
                ours = [row["bucket"] for row in new.execute("SELECT bucket FROM buckets")]
                for table in TABLES:
                    source, id = (NOTICES if table == "notifications" else table), ("id" if table == "items" else "item_id")
                    question = f"COPY (SELECT * FROM {source} WHERE {id} %% {BUCKETS} = ANY(%s)) TO STDOUT (FORMAT binary)"
                    rows.setdefault(table, []).append(copy(old, new, question, [ours], table))
        for table, parts in rows.items():
            check(old, table, sum(parts))
        with shards.people.writing() as new:
            for table in PEOPLE:
                rows[table] = [copy(old, new, f"COPY {table} TO STDOUT (FORMAT binary)", None, table)]
                check(old, table, rows[table][0])
            for name, last in old.execute("SELECT name, last FROM counters WHERE name IN ('items', 'members')"):
                new.execute("UPDATE counters SET last = %s WHERE name = %s", (last, name))
            new.execute("SELECT setval('demo_codes', %s, %s)", old.execute("SELECT last_value, is_called FROM demo_codes").fetchone())
    for database in (shards.people, *shards.shards):
        with database.connection() as db:
            db.execute("ANALYZE")                       # let the database count, so that it plans its searches well
    return rows


def copy(old, new, question: str, values: list | None, table: str) -> int:
    into = new.cursor()
    with old.cursor().copy(question, values) as rows, into.copy(f"COPY {table} FROM STDIN (FORMAT binary)") as there:
        for some in rows:
            there.write(some)
    return into.rowcount


def check(old, table: str, arrived: int) -> None:
    there = old.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    if there != arrived:
        raise SystemExit(f"{table}: {there} rows in the old database and {arrived} in the new ones. The product stays empty.")


def main() -> None:
    match sys.argv[1:]:
        case [url]:
            with closing(open_shards(answer_within=600)) as shards:
                rows = split(url, shards)
            for table, parts in rows.items():
                print(f"{table:<15}{sum(parts):>10,}" + (f"   = {' + '.join(f'{part:,}' for part in parts)}" if len(parts) > 1 else ""))
            print("Every row arrived.")
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
