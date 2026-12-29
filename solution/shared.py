"""The one way to Redis, which all copies share. It may be away at any moment, and then nobody waits for it."""
from collections.abc import Callable
from time import monotonic
from typing import Any

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from log import note

LEAVE_ALONE = 1         # seconds without a question, after one that failed


class Shared:
    def __init__(self, url: str, patience: float = 0.1):
        self.redis = redis.Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=patience, socket_timeout=patience,
            retry=Retry(NoBackoff(), 0))        # the usual is 5 seconds for each try, and more than one try
        self.away = False
        self.ask_again_at = 0.0

    def ask(self, question: Callable[[redis.Redis], Any]) -> Any:
        """The answer of Redis, or None if there is none. Never an error."""
        if monotonic() < self.ask_again_at:
            return None
        try:
            answer = question(self.redis)
        except redis.RedisError as error:
            self.ask_again_at = monotonic() + LEAVE_ALONE
            if not self.away:                   # one line when it goes, and one when it is back
                self.away = True
                note("cache-away", error=type(error).__name__)
            return None
        if self.away:
            self.away = False
            note("cache-back")
        return answer
