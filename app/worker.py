"""Does the jobs of the queue, one after the other. Start as many as you like: python worker.py [--demo] [--name worker1] [--mail HOST:PORT]"""
import argparse
import os
import signal
import smtplib
import threading
from contextlib import closing, suppress
from email.message import EmailMessage
from zoneinfo import ZoneInfo

import jobs
from breaker import Breaker
from catalog import Catalog
from database import Unreachable
from log import Log, note, note_failure, tracing
from main import CACHE_URL, check_kind, clock_of, make_catalog, open_shards, random_code
from members import Members
from resend import Resend, from_environment
from shared import Shared
from text import show_time
from workflow import Workflow

IDLE = 1                    # second to wait when nothing is due
PATIENCE = 5                # seconds for each answer of the mail server. A letter needs seven or eight, so it ends before the lease
REST = 30                   # seconds without a letter, after one that the mail server did not take
THIS_LETTER = smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError       # it answers well, and says no to this one
SENDER = "ResourceHub <no-reply@resourcehub.example>"
LETTER = """SELECT n.member_id, n.type, n.item, n.text, n.sent_at, i.time_zone
    FROM jobs j JOIN notifications n ON n.item_id = j.item_id AND n.id = j.number JOIN items i ON i.id = j.item_id
    WHERE j.item_id = %(item_id)s AND j.kind = 'email' AND j.number = %(number)s AND j.tries = %(tries)s"""


class Worker:
    def __init__(self, catalog: Catalog, members: Members, mail: str, log: Log | None = None, lease: float = jobs.LEASE,
                 resend: Resend | None = None):
        self.catalog, self.members, self.log, self.lease = catalog, members, log, lease
        self.workflow = Workflow(catalog)
        host, _, port = mail.rpartition(":")
        self.mail = host, int(port)
        self.breaker = Breaker("mail", REST)
        self.resend = resend or Resend("", "")

    def run(self, stopped: threading.Event) -> None:
        while not stopped.is_set():
            if not self.work():
                stopped.wait(IDLE)

    def work(self) -> bool:
        """At most one job from each shard, and one place to ask for. Was there any? While the mail server rests, letters stay where they are, and keep their tries."""
        found = False
        for shard in self.catalog.shards.shards:
            try:
                kinds = ("look",) if self.breaker.resting else ("look", "email")
                job = jobs.take(shard, self.catalog.clock.now(), self.lease, kinds)
            except Unreachable:                     # its jobs wait there, and the other shard goes on
                continue
            if job:
                found = True
                self.do(job)
        return self.ask_for_a_place() or found

    def ask_for_a_place(self) -> bool:
        """One that was claimed half a minute ago and nobody spoke of since, or one that was not asked for in an hour."""
        with suppress(Unreachable):
            if claim := self.catalog.places.take_due():
                with tracing(self.log):
                    try:
                        self.workflow.settle(claim)
                    except Exception as error:      # it is due again in half a minute
                        note_failure(error)
                return True
        return False

    def do(self, job: dict) -> None:
        """Whatever goes wrong with one job, the next one gets its turn."""
        with tracing(self.log):                     # each job has an ID of its own, like a request
            note("taken", item=f"EQ-{job['item_id']}", kind=job["kind"], number=job["number"], tries=job["tries"])
            try:
                if job["kind"] == "look":
                    self.look(job)
                else:
                    self.email(job)
            except Exception as error:
                note_failure(error)
                with suppress(Unreachable):         # then the lease ends by itself
                    jobs.put_off(self.catalog.shards, job, error)

    def look(self, job: dict) -> None:
        self.workflow.advance(job["item_id"])       # opening the desk does everything that is due, and sets the time of the next look

    def email(self, job: dict) -> None:
        with self.catalog.shards.reading(job["item_id"]) as db:
            notice = db.execute(LETTER, job).fetchone()
        if notice is None:                          # we were away for so long that another worker has it, or has sent it
            return
        letter = self.letter(job, notice)
        if self.resend.takes(letter["To"]) and self.resend.deliver(letter):
            jobs.done(self.catalog.shards, job)
            return
        try:
            self.send(letter)
        except THIS_LETTER:
            self.breaker.worked()
            raise
        except OSError as error:                    # no connection, no answer, or a no to everything
            self.breaker.failed(error)
            raise
        self.breaker.worked()
        note("sent")
        jobs.done(self.catalog.shards, job)

    def letter(self, job: dict, notice: dict) -> EmailMessage:
        letter = EmailMessage()
        letter["From"] = SENDER
        letter["To"] = self.members.get(notice["member_id"]).email
        letter["Subject"] = f"{notice['type']} ({notice['item']})"
        letter["Date"] = notice["sent_at"]
        letter["Message-ID"] = f"<{notice['item']}.N-{job['number']}@resourcehub.example>"      # the same at every try
        letter.set_content(f"{notice['text']}\n\nWritten {show_time(notice['sent_at'], ZoneInfo(notice['time_zone']))}."
                           " An email can be late. Sign in to see how things stand now.\n")
        return letter

    def send(self, letter: EmailMessage) -> None:
        server = smtplib.SMTP(*self.mail, timeout=PATIENCE)
        try:
            server.send_message(letter)
            with suppress(smtplib.SMTPException):
                server.quit()                       # it has the letter, whatever it answers now
        finally:
            server.close()


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("--demo", action="store_true", help="use the clock of the demo")
    options.add_argument("--name", default="worker", help="the name of this worker, and of its log")
    options.add_argument("--mail", default="127.0.0.1:1025", help="the mail server")
    given = options.parse_args()
    stopped = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())         # finish the job in hand, and go
    try:
        shards = open_shards()
    except Unreachable as error:
        raise SystemExit(f"The database {error} does not answer.") from None
    with closing(shards):
        check_kind(shards.people, given.demo)       # with the wrong clock it would end what is not due
        catalog, members, _ = make_catalog(shards, clock_of(shards.people, given.demo), random_code,
                                           Shared(os.environ.get("CACHE_URL", CACHE_URL)))
        print(f"ResourceHub, {given.name}, is at work.", flush=True)
        with suppress(KeyboardInterrupt):
            Worker(catalog, members, given.mail, Log(f"{given.name}.log"), resend=from_environment()).run(stopped)


if __name__ == "__main__":
    main()
