"""Kill the server in a burst of bookings, start it again, and compare what people were told with what is saved.

python crash.py [rounds] [NoTransactions|LateCommit]"""
import json
import random
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from datetime import datetime, timedelta
from http.client import HTTPException
from pathlib import Path

HERE = Path(__file__).parent
THREADS = 8
DRILL = {"name": "Drill", "category": "Power tools", "description": "A drill", "accessories": [], "condition_notes": "Good",
         "general_area": "Ann Arbor, MI", "pickup_address": "12 Example Street", "time_zone": "America/Detroit"}


class Server:
    """The real program, in a process of its own."""

    def __init__(self, file: Path, broken: str | None):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        program = [HERE / "broken.py", broken] if broken else [HERE / "main.py"]
        self.process = subprocess.Popen([sys.executable, *program, "--demo", "--file", file, "--port", str(self.port)],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while True:
            try:
                socket.create_connection(("127.0.0.1", self.port)).close()
                return
            except ConnectionRefusedError:
                assert self.process.poll() is None, "the server did not start"
                time.sleep(0.02)

    def post(self, cookie: str, path: str, body: dict | None, key: str) -> dict | None:
        """The answer, or None if there was none."""
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(body).encode() if body else None, {
            "Content-Type": "application/json", "Idempotency-Key": key, "Cookie": cookie}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                if path == "/api/session":
                    return {"cookie": answer.headers["Set-Cookie"].split(";")[0]}
                return json.load(answer)
        except urllib.error.HTTPError as no:
            return json.load(no) if no.code < 500 else None         # 500: something broke, so ask again
        except (OSError, HTTPException):                    # the connection broke, or half an answer came
            return None

    def kill(self) -> None:
        self.process.send_signal(signal.SIGKILL)            # no warning, no goodbye, no cleaning up
        self.process.wait()


def book(server: Server, ana: str, ben: str, code: str, asked: list) -> None:
    """Ben asks for one hour after another, and Ana says yes, until the server is gone."""
    start = datetime(2027, 1, 10)
    for n in range(10_000):
        slot = {"kind": "Book for later", "start": (start + timedelta(hours=2 * n)).isoformat(),
                "end": (start + timedelta(hours=2 * n + 1)).isoformat()}
        path = f"/api/items/{code}/reservations"
        for who, where, body in [(ben, path, slot), (ana, f"{path}/R-{n + 1}/approve", None)]:
            request = who, where, body, str(uuid.uuid4())
            answer = server.post(*request)
            asked.append((request, answer))
            if answer is None:
                return


def problems(file: Path, asked: list) -> Counter:
    """Both directions: what was said is saved, and what is saved is whole and breaks no rule."""
    db = sqlite3.connect(file)
    found = Counter()
    for (_, path, _, key), answer in asked:
        if answer and "id" in answer:
            state = "SELECT reservations.state FROM reservations JOIN items ON items.id = item_id WHERE display_code = ? AND reservations.id = ?"
            saved = db.execute(state, (path.split("/")[3], answer["id"])).fetchone()
            allowed = {"Pending": ("Pending", "Confirmed"), "Confirmed": ("Confirmed",)}[answer["state"]]
            found[f"told {answer['state']}, not saved"] += not saved or saved[0] not in allowed
            found["answer without its key"] += not db.execute("SELECT 1 FROM first_results WHERE key = ?", (key,)).fetchone()
    count = lambda query: db.execute(f"SELECT count(*) FROM {query}").fetchone()[0]
    for state, what, type_ in [("1", "requested", "Reservation requested"),
                               ("state = 'Confirmed'", "approved", "Reservation confirmed")]:
        rows = [count(f"reservations WHERE {state}"), count(f"activity WHERE what = '{what}'"),
                count(f"notifications WHERE type = '{type_}'")]
        found[f"half saved: {what}"] += max(rows) - min(rows)
    keys = count("first_results WHERE asked LIKE '%/reservations%'")
    found["half saved: request keys"] += abs(keys - count("activity WHERE what IN ('requested', 'approved')"))
    found["overlapping bookings"] += count(
        "reservations a JOIN reservations b ON a.item_id = b.item_id AND a.id < b.id AND a.\"start\" < b.blocked_until"
        " AND b.\"start\" < a.blocked_until WHERE a.state = 'Confirmed' AND b.state = 'Confirmed'")
    found["damaged file"] += db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
    found["broken reference"] += len(db.execute("PRAGMA foreign_key_check").fetchall())
    db.close()
    return +found


def main() -> None:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    broken = sys.argv[2] if len(sys.argv) > 2 else None
    told, unanswered, found, bad_rounds = Counter(), Counter(), Counter(), 0
    with tempfile.TemporaryDirectory() as folder:
        for number in range(rounds):
            file = Path(folder) / f"{number if broken else 0}.db"       # one file for all rounds, unless it breaks
            server = Server(file, broken)
            ana, ben = (server.post("", "/api/session", {"email": f"{who}@example.com", "password": "demo-password"},
                                    "-")["cookie"] for who in ("ana", "ben"))
            asked, threads = [], []
            for _ in range(THREADS):
                code = server.post(ana, "/api/items", DRILL, str(uuid.uuid4()))["code"]
                server.post(ana, f"/api/items/{code}/windows",
                            {"start": "2027-01-10T00:00", "end": "2028-01-10T00:00"}, str(uuid.uuid4()))
                threads.append(threading.Thread(target=book, args=(server, ana, ben, code, asked)))
            for thread in threads:
                thread.start()
            time.sleep(random.uniform(0.1, 1.0))
            server.kill()
            for thread in threads:
                thread.join()

            told.update(answer.get("state", "refused") for _, answer in asked if answer)
            now = problems(file, asked)
            db = sqlite3.connect(file)
            server = Server(file, broken)
            for request, answer in asked:
                if answer is None:                                      # ask again, with the same key
                    saved = db.execute("SELECT body FROM first_results WHERE key = ?", (request[3],)).fetchone()
                    unanswered["saved" if saved else "not saved"] += 1
                    again = server.post(*request)
                    now["asked again: no"] += "id" not in again or bool(saved and json.loads(saved[0]) != again)
            now["not one reservation per request"] += abs(
                sum(path.endswith("/reservations") for (_, path, _, _), _ in asked)
                - db.execute("SELECT count(*) FROM reservations WHERE item_id > (SELECT max(id) FROM items) - ?", (THREADS,)).fetchone()[0])
            db.close()
            now += problems(file, []) - now                             # still whole after asking again
            server.kill()
            found += now
            bad_rounds += bool(+now)
    print(f"{rounds} kills. Answers received: {told['Pending']} Pending, {told['Confirmed']} Confirmed.")
    print(f"Requests without an answer: {unanswered.total()}, of which {unanswered['saved']} were saved.")
    print(f"Rounds with a problem: {bad_rounds} of {rounds}.")
    for what, times in found.items():
        print(f"  {what}: {times}")
    sys.exit(bad_rounds > 0)


if __name__ == "__main__":
    main()
