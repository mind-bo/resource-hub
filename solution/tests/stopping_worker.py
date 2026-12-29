"""python stopping_worker.py POINT HOST:PORT: does all jobs that are due, and kills itself at this point. Points are before every statement, around
every commit, and before and after the letter goes to the mail server. Without a kill, it prints what its points were."""
import os
import signal
import smtplib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import database
import worker
from main import clock_of, make_catalog, open_shards
from shared import Shared

last, passed = int(sys.argv[1]), []


def point(name):
    passed.append(name)
    if len(passed) == last:
        os.kill(os.getpid(), signal.SIGKILL)


def before(name, function):
    def run(*given, **options):
        point(name)
        return function(*given, **options)
    return run


shards = open_shards()
catalog, members, _ = make_catalog(shards, clock_of(shards.people, True), lambda: "4821", Shared("redis://127.0.0.1:1"))
database.Counting.execute = before("statement", database.Counting.execute)
database.note = before("around a commit", database.note)
smtplib.SMTP.send_message = before("sending", smtplib.SMTP.send_message)
smtplib.SMTP.quit = before("sent", smtplib.SMTP.quit)
one = worker.Worker(catalog, members, sys.argv[2])
while one.work():
    pass
print(",".join(passed))
