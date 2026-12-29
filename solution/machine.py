"""One machine: the rules of raft.py with a disk, a network and a timer around them. It takes its name from NAME."""
import json
import os
import random
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import asdict
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from queue import Full, Queue
from urllib import request as web

from raft import START, AskVote, Copied, Copy, Line, Message, Post, Raft, Vote

MACHINES = ["one", "two", "three"]
PORT = 7000
TICK = 0.1                          # seconds. The leader is heard ten times a second
PATIENCE = 10, 20                   # ticks without a leader, by chance, until a machine stands for election
ANSWER = 1.0                        # seconds that a client waits here for a majority
KINDS = {kind.__name__: kind for kind in (AskVote, Vote, Copy, Copied)}


class Disk:
    """Term, vote and lines in one SQLite file. When save returns, the disk has them."""

    def __init__(self, path: str):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.execute("PRAGMA synchronous = FULL")
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS me (only INTEGER PRIMARY KEY CHECK (only = 1), term INTEGER, vote TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS lines (number INTEGER PRIMARY KEY, term INTEGER, text TEXT, key TEXT)")
            self.db.execute("INSERT OR IGNORE INTO me VALUES (1, 0, '')")
        self.term, self.vote = self.db.execute("SELECT term, vote FROM me").fetchone()
        self.log = [START] + [Line(*row) for row in self.db.execute("SELECT term, text, key FROM lines ORDER BY number")]

    def save(self, raft: Raft) -> None:
        if (raft.term, raft.vote, raft.log) == (self.term, self.vote, self.log):
            return                                      # most messages change nothing
        same = 0
        while same < min(len(raft.log), len(self.log)) and raft.log[same] == self.log[same]:
            same += 1
        with self.db:                                   # all of it, or nothing
            self.db.execute("UPDATE me SET term = ?, vote = ?", (raft.term, raft.vote))
            self.db.execute("DELETE FROM lines WHERE number >= ?", (same,))
            self.db.executemany("INSERT INTO lines VALUES (?, ?, ?, ?)",
                                [(n, line.term, line.text, line.key) for n, line in enumerate(raft.log[same:], same)])
        self.term, self.vote, self.log = raft.term, raft.vote, list(raft.log)


class Machine:
    def __init__(self, name: str, disk: Disk):
        others = [other for other in MACHINES if other != name]
        self.disk = disk
        self.raft = Raft(name, others, lambda: random.randint(*PATIENCE), disk.term, disk.vote, list(disk.log))
        self.changed = threading.Condition()            # its lock: one thing after the other
        self.letters = {other: Queue(maxsize=20) for other in others}
        for other in others:
            threading.Thread(target=self.deliver, args=[other], daemon=True).start()

    def step(self, do: Callable[[Raft], Post]) -> None:
        """The order of these lines is the whole promise: decide, save, and only then speak."""
        with self.changed:
            was = self.raft.role
            post = do(self.raft)
            try:
                self.disk.save(self.raft)
            except sqlite3.Error as error:              # we know more than our disk. Go, before anybody hears of it
                print(f"cannot save: {error}", flush=True)
                os._exit(1)
            if self.raft.role is not was:
                print(f"{self.raft.name} is now a {self.raft.role} in term {self.raft.term}", flush=True)
            for to, message in post:
                try:
                    self.letters[to].put_nowait(message)
                except Full:
                    pass                                # lost. The rules can live with that
            self.changed.notify_all()

    def deliver(self, to: str) -> None:
        """One thread for each neighbour, so that a silent one holds up nobody else."""
        while True:
            message = self.letters[to].get()
            try:
                call(to, "/message", {"kind": type(message).__name__, **asdict(message)}, patience=0.5)
            except OSError:
                pass                                    # lost, too

    def tick(self) -> None:
        while True:
            time.sleep(TICK)
            self.step(Raft.tick)

    def add(self, text: str, key: str) -> dict:
        """The number of the line if it is agreed in time. None means: not known."""
        self.step(lambda raft: raft.add(text, key))
        with self.changed:
            if self.raft.leader == self.raft.name:
                self.changed.wait_for(lambda: self.raft.number_of(key), timeout=ANSWER)
            return {"number": self.raft.number_of(key), "leader": self.raft.leader}

    def state(self) -> dict:
        with self.changed:
            raft = self.raft
            return {"name": raft.name, "role": raft.role, "term": raft.term, "leader": raft.leader, "agreed": raft.agreed,
                    "lines": [asdict(line) for line in raft.log[1:]]}


def call(name: str, path: str, content: dict | None = None, patience: float = 2.0) -> dict:
    body = None if content is None else json.dumps(content).encode()
    host = "127.0.0.1" if name == os.environ["NAME"] else name          # a machine that is cut off can still talk to itself
    try:
        with web.urlopen(f"http://{host}:{PORT}{path}", body, timeout=patience) as answer:
            return json.load(answer)
    except HTTPException as error:                                      # it died in the middle of its answer
        raise OSError("no whole answer") from error


class Door(BaseHTTPRequestHandler):
    machine: Machine

    def do_GET(self) -> None:
        self.answer(self.machine.state())

    def do_POST(self) -> None:
        content = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/lines":
            return self.answer(self.machine.add(**content))
        if content["kind"] == "Copy":
            content["lines"] = [Line(**line) for line in content["lines"]]
        message = KINDS[content.pop("kind")](**content)
        self.machine.step(lambda raft: raft.receive(message))
        self.answer({})                                 # only "it has arrived". What we say to it is a message of its own

    def answer(self, content: dict) -> None:
        body = json.dumps(content).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        pass


def main() -> None:
    Door.machine = Machine(os.environ["NAME"], Disk("/data/log.db"))
    threading.Thread(target=Door.machine.tick, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), Door).serve_forever()


if __name__ == "__main__":
    main()
