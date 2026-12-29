"""One request, sent ten times. How many reservations does it make? Needs: python main.py --demo"""
import json
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar

ADDRESS = "http://127.0.0.1:8000"
SATURDAY = {"start": "2027-01-09T14:00", "end": "2027-01-09T17:00"}


def sign_in(name: str):
    """A browser without the pictures: it keeps its cookie. Returns a function that sends a request."""
    browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def post(path: str, body: dict, key: str | None = None) -> dict:
        request = urllib.request.Request(ADDRESS + path, json.dumps(body).encode(), {
            "Content-Type": "application/json", "Idempotency-Key": key or str(uuid.uuid4())})
        with browser.open(request, timeout=10) as answer:
            return json.load(answer)

    post("/api/session", {"email": f"{name}@example.com", "password": "demo-password"})
    return post


def show(what: str, answers: list[dict]) -> None:
    made = sorted({answer["id"] for answer in answers}, key=lambda r: int(r[2:]))
    print(f"{what:<29} {len(answers)} answers, {len(made)} reservation{'s' * (len(made) > 1)}: {', '.join(made)}")


def main() -> None:
    ana, ben = sign_in("ana"), sign_in("ben")
    ana("/api/items/EQ-1001/windows", SATURDAY)

    def ask(key: str | None = None) -> dict:
        return ben("/api/items/EQ-1001/reservations", {"kind": "Book for later", **SATURDAY}, key)

    first, second = str(uuid.uuid4()), str(uuid.uuid4())
    show("one key, one after another", [ask(first) for _ in range(10)])
    with ThreadPoolExecutor(10) as people:
        show("one key, at the same moment", list(people.map(ask, [second] * 10)))
    show("a new key every time", [ask() for _ in range(10)])


if __name__ == "__main__":
    main()
