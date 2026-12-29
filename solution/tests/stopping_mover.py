"""python stopping_mover.py POINT BUCKET SHARD: move_items.py, which kills itself at this point. Points are before every statement
and every COPY, and before and after every commit. Without a kill, it prints how many points it passed."""
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import database
import move_items

last, passed = int(sys.argv.pop(1)), 0


def point():
    global passed
    passed += 1
    if passed == last:
        os.kill(os.getpid(), signal.SIGSTOP if os.environ.get("FREEZE") else signal.SIGKILL)


def before(function):
    def run(*given, **options):
        point()
        return function(*given, **options)
    return run


main = move_items.move


def move(*given):
    database.Counting.execute = before(database.Counting.execute)
    move_items.copy = before(move_items.copy)
    database.note = before(database.note)
    try:
        return main(*given)
    finally:
        print("points", passed)


move_items.move = move
move_items.main()
