"""Stops asking a part that does not answer, so that nobody waits for it. After a rest, one request tries it again."""
import random
import threading
from time import monotonic

from log import note


class Breaker:
    """Closed: everybody may ask. Open: nobody, until the rest is over. Half-open: one asks, and the others are told at once.
    Each process has its own, for it is about what this process can reach."""

    def __init__(self, name: str, rest: float):
        self.name = name
        self.rest = rest                    # seconds
        self.open = False
        self.again_at = 0.0
        self.lock = threading.Lock()

    @property
    def resting(self) -> bool:
        return self.open and monotonic() < self.again_at

    def lets_through(self) -> bool:
        """May this request ask? If it is the one that tries, the others have one more rest to wait for it."""
        with self.lock:
            if self.resting:
                return False
            self.again_at = monotonic() + self.rest
            return True

    def worked(self) -> None:
        if self.open:                       # nearly always not, and then nobody needs the lock
            with self.lock:
                was, self.open = self.open, False
            if was:
                note("closed", part=self.name)

    def failed(self, error: BaseException) -> None:
        """One is enough: our limits are far above what is normal, so an answer that is missing says a lot."""
        with self.lock:
            was, self.open, self.again_at = self.open, True, monotonic() + self.rest
        if not was:
            note("opened", part=self.name, error=type(error).__name__, rest=self.rest)


def pause(tries: int, first: float, longest: float) -> float:
    """Seconds until the next try: twice as long each time. A little chance keeps many who failed together from coming back together."""
    return min(first * 2 ** tries, longest) * random.uniform(0.5, 1)
