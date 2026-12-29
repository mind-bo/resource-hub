"""Recent answers, one set for all copies. They may be a few seconds old, so they never decide."""
import json
import secrets
import threading
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from time import monotonic
from typing import Any

from clock import Clock
from log import note
from shared import Shared

KEEP_FOR = timedelta(seconds=4)     # QR-05 allows 5. The rest is for the way to the reader
KEEP_VERSION_FOR = 60               # seconds


class Recent:
    """What anyone may see: item pages by item code, search results by filters. Nothing about one person."""

    def __init__(self, shared: Shared, clock: Clock):
        self.shared = shared
        self.clock = clock
        self.turns = [threading.Lock() for _ in range(64)]      # who makes an answer? The others of this copy wait

    def page(self, code: str, make: Callable[[], Any]) -> Any:
        return self._get(code, f"page:{code}", make)

    def search(self, asked: list, make: Callable[[], Any]) -> Any:
        return self._get("searches", f"search:{json.dumps(asked, default=str)}", make)

    def item_changed(self, *codes: str) -> None:
        """After the commit in the shard: new versions, so nobody finds a page that was kept before."""
        self._renew(codes)

    def searches_changed(self) -> None:
        """After the commit in the views, for searches are made from them. Any search may have changed."""
        self._renew(["searches"])

    def _renew(self, names: Iterable[str]) -> None:
        new = secrets.token_hex(8)

        def renew(redis):
            with redis.pipeline() as all_at_once:
                for name in names:
                    all_at_once.set(f"version:{name}", new, ex=KEEP_VERSION_FOR)
                all_at_once.execute()
        self.shared.ask(renew)

    def _get(self, about: str, key: str, make: Callable[[], Any]) -> Any:
        """The answer kept for this version. If there is none, make it and keep it."""
        version = self._version(about)              # before anything is read from the database
        if version is None:                         # no Redis: work as if there had never been one
            note("cache", kept=False)
            return make()
        key = f"{key}:{version}"
        if found := self._find(key):
            note("cache", kept=True)
            return found[0]
        with self.turns[hash(key) % len(self.turns)]:
            found = self._find(key)                 # someone else may have made it while we waited
            note("cache", kept=bool(found))
            if found:
                return found[0]
            made_at, since = self.clock.now(), monotonic()
            answer = make()                         # reads the database, and takes its time
            left = KEEP_FOR.total_seconds() - (monotonic() - since)
            if left > 0:
                kept = json.dumps({"made_at": made_at.isoformat(), "answer": answer})
                self.shared.ask(lambda redis: redis.set(key, kept, px=int(left * 1000) or 1))
            return answer

    def _version(self, about: str) -> str | None:
        """What stands there now. If nothing does, a new random value, the same for everybody who asks."""
        new = secrets.token_hex(8)
        return self.shared.ask(lambda redis: redis.set(f"version:{about}", new, nx=True, get=True, ex=KEEP_VERSION_FOR) or new)

    def _find(self, key: str) -> list | None:
        """The answer in a list, because an answer may be empty too."""
        kept = self.shared.ask(lambda redis: redis.get(key))
        try:
            entry = json.loads(kept or "")
            made_at = datetime.fromisoformat(entry["made_at"])
            return [entry["answer"]] if made_at <= self.clock.now() < made_at + KEEP_FOR else None    # the demo's clock can jump
        except (ValueError, TypeError, KeyError):
            return None                             # nothing kept, or nothing that we wrote
