"""Gives every request its ID, and writes when it came, how it ended and how long it took."""
import asyncio

from fastapi import FastAPI
from starlette.types import Message, Receive, Scope, Send

from log import A_REQUEST_ID, Log, note, note_failure, tracing
from models import A_RECORD

FILTERS = {"name", "category", "area", "start", "end", "available_now", "after"}


class Tracing:
    """Stands around the whole app, so that no request can pass it by."""

    def __init__(self, app: FastAPI, log: Log | None, words: set[str]):
        self.app = app
        self.state = app.state
        self.log = log
        self.words = words              # every word that our own addresses are made of

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers, status, gone = dict(scope["headers"]), None, False
        given = headers.get(b"x-request-id", b"").decode("latin-1")

        async def answer(message: Message) -> None:
            nonlocal status, gone
            if message["type"] == "http.response.start":
                status, gone = message["status"], await has_left(receive)
                message["headers"] = [*message["headers"], (b"x-request-id", id.encode())]
            await send(message)

        with tracing(self.log, given if A_REQUEST_ID.fullmatch(given) else None) as id:
            note("arrived", method=scope["method"], path=self.clean(scope["path"]),
                 filters=sorted(FILTERS & {part.split("=")[0] for part in scope["query_string"].decode("latin-1").split("&")}))
            try:
                await self.app(scope, receive, answer)
            except Exception as error:
                note_failure(error)     # FastAPI has answered 500 already, and passes the error on to us
            note("answered", status=status, gone=gone)

    def clean(self, path: str) -> str:
        """The path, without anything that is neither a word of ours nor the ID of a record."""
        return "/".join(part if part in self.words or A_RECORD.fullmatch(part) else "?" for part in path.split("/"))


async def has_left(receive: Receive) -> bool:
    """Has the browser closed the connection? Ask without waiting."""
    try:
        async with asyncio.timeout(0):
            while (await receive())["type"] != "http.disconnect":
                pass
            return True
    except TimeoutError:
        return False
