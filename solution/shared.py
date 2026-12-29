"""The one way to Redis, which all copies share. It may be away at any moment, and then nobody waits for it."""
from collections.abc import Callable
from typing import Any

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from breaker import Breaker

REST = 1                # second without a question, after one that failed


class Shared:
    def __init__(self, url: str, patience: float = 0.1):
        self.redis = redis.Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=patience, socket_timeout=patience,
            retry=Retry(NoBackoff(), 0))        # the usual is 5 seconds for each try, and more than one try
        self.breaker = Breaker("cache", REST)

    def ask(self, question: Callable[[redis.Redis], Any]) -> Any:
        """The answer of Redis, or None if there is none. Never an error."""
        if not self.breaker.lets_through():
            return None
        try:
            answer = question(self.redis)
        except redis.RedisError as error:
            self.breaker.failed(error)
            return None
        self.breaker.worked()
        return answer
