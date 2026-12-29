"""How often may one person ask? Counted in Redis, so that three copies do not allow three times as much."""
import math

from models import TooOften
from shared import Shared

WINDOW = 10             # seconds


class Limit:
    def __init__(self, shared: Shared, most: int):
        self.shared = shared
        self.most = most                # requests of one person in one window

    def count(self, who: str) -> None:
        """One more request of this member or address. Refuses if there were too many. Without Redis there is no limit."""
        def add_one(redis):
            with redis.pipeline() as all_at_once:
                all_at_once.incr(f"asked:{who}")
                all_at_once.expire(f"asked:{who}", WINDOW, nx=True)     # nx: only the first request starts the window
                all_at_once.pttl(f"asked:{who}")
                return all_at_once.execute()

        counted = self.shared.ask(add_one)
        if counted and counted[0] > self.most:
            raise TooOften(wait=max(1, math.ceil(counted[2] / 1000)))
