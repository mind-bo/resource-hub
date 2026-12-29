"""The log: what the program did for each request, one JSON object per line. Never what people wrote."""
import hashlib
import json
import os
import re
import secrets
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

HERE = str(Path(__file__).parent)
A_REQUEST_ID = re.compile("[0-9a-f]{16}")


class Log:
    """A file that only grows at its end. A disk that is full or broken costs lines, and never a request."""

    def __init__(self, path: str | Path, limit: int = 50_000_000, most_waiting: int = 1_000_000):
        self.path = Path(path)
        self.limit = limit                      # bytes; then the file becomes .1, and the old .1 is gone
        self.most_waiting = most_waiting
        self.waiting = b""                      # what the disk did not take yet
        self.lost = 0
        self.lock = threading.Lock()
        self._open()

    def _open(self) -> None:
        self.file = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        self.size = os.fstat(self.file).st_size

    def write(self, line: dict) -> None:
        with self.lock:
            if len(self.waiting) > self.most_waiting:
                self.lost += 1
            else:
                self.waiting += json.dumps(line).encode() + b"\n"
            try:
                written = os.write(self.file, self.waiting)     # the system has it now, even if we are killed
                self.waiting = self.waiting[written:]
                self.size += written
                if self.lost and not self.waiting:
                    self.waiting, self.lost = json.dumps({"event": "lost", "lines": self.lost}).encode() + b"\n", 0
                if self.size > self.limit and not self.waiting:
                    old = self.file
                    os.replace(self.path, f"{self.path}.1")
                    self._open()
                    os.close(old)
            except OSError:
                pass                            # no room: the lines wait, and the request goes on


@dataclass(frozen=True)
class Trace:
    """One request, or one round of the sweep: everything written while it runs carries its ID."""
    id: str
    start: float
    log: Log | None


current: ContextVar[Trace | None] = ContextVar("current", default=None)


@contextmanager
def tracing(log: Log | None, id: str | None = None) -> Iterator[str]:
    trace = Trace(id or secrets.token_hex(8), time.perf_counter(), log)
    before = current.set(trace)
    try:
        yield trace.id
    finally:
        current.reset(before)


def note(event: str, **facts) -> None:
    """Write one line about the request that this code runs for, if it runs for one."""
    trace = current.get()
    if trace and trace.log:
        trace.log.write({"at": datetime.now(UTC).isoformat(timespec="milliseconds"), "id": trace.id,
                         "ms": round((time.perf_counter() - trace.start) * 1000, 1), "event": event} | facts)


def mark(who: str, key: str) -> str:
    """The same for the same person and request key, so that two requests with one key can be put together."""
    return hashlib.sha256(f"{who} {key}".encode()).hexdigest()[:16]


def note_failure(error: BaseException) -> None:
    """An unexpected error: its kind and the way to it. Not its message, which may hold what somebody wrote."""
    way, step = [], error.__traceback__.tb_next     # the first step is always Tracing or the sweep
    while step:
        code = step.tb_frame.f_code
        if code.co_filename.startswith(HERE):
            way.append(f"{Path(code.co_filename).name}:{step.tb_lineno} {code.co_name}")
        step = step.tb_next
    note("failed", error=type(error).__name__, database=getattr(error.__cause__ or error, "sqlstate", None), way=way)
