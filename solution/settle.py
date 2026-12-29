"""The operator's tool: OPERATOR_KEY=... python settle.py [EQ-1001 back|lost]"""
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

ADDRESS = "http://127.0.0.1:8000"


def ask(method: str, path: str, body: dict | None = None):
    request = urllib.request.Request(ADDRESS + path, method=method, headers={
        "Authorization": f"Bearer {os.environ.get('OPERATOR_KEY', '')}",
        "Idempotency-Key": str(uuid.uuid4()), "Content-Type": "application/json"},
        data=json.dumps(body).encode() if body else None)
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        why = json.load(error)["refused"] if error.code < 500 else "something broke"
        sys.exit(f"Refused: {why} (request {error.headers['X-Request-ID']})")


def main() -> None:
    match sys.argv[1:]:
        case []:
            for dispute in ask("GET", "/api/disputes"):
                loan = dispute["loan"]
                print(f"{loan['item']} {loan['item_name']}: {loan['id']} is {loan['state']}.")
                for issue in dispute["issues"]:
                    print(f"  {dispute['owner']} (owner): {issue['owner_account'] or 'nothing yet'}")
                    print(f"  {loan['borrower']} (borrower): {issue['borrower_account'] or 'nothing yet'}")
        case [code, "back" | "lost" as outcome]:
            item = ask("POST", f"/api/items/{code}/settlement", {"came_back": outcome == "back"})
            print(f"Settled. {code} is {item['state']}.")
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
