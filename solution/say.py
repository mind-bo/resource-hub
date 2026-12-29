"""For people. Run it inside one of the machines:

python say.py "announcer-a leads"     add a line. With --key, ask again for one whose answer you did not get
python say.py --log                   the log of this machine
python say.py --who                   what each machine believes"""
import argparse
import os
import time
from uuid import uuid4

from machine import MACHINES, call

PATIENCE = 5.0              # seconds until we say "not known"


def say(text: str, key: str, at: str) -> int | None:
    """Ask here first, then the one who is said to lead, and if nobody answers, the next one. Always with the same key."""
    over = time.monotonic() + PATIENCE
    while time.monotonic() < over:
        answer = ask(at, "/lines", {"text": text, "key": key})
        if answer and answer["number"]:
            return answer["number"]
        at = answer["leader"] if answer and answer["leader"] else MACHINES[MACHINES.index(at) - 1]
        time.sleep(0.1)
    return None


def ask(name: str, path: str, content: dict | None = None) -> dict | None:
    try:
        return call(name, path, content)
    except OSError:
        return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("text", nargs="?")
    parser.add_argument("--key", default=uuid4().hex[:8])
    parser.add_argument("--log", action="store_true")
    parser.add_argument("--who", action="store_true")
    wanted = parser.parse_args()
    if wanted.text:
        number = say(wanted.text, wanted.key, os.environ["NAME"])
        print(f"Agreed. It is line {number}." if number else
              f"Not known. No majority answered in time, but the line may still be agreed later. Ask again with --key {wanted.key}")
    elif wanted.log:
        me = call(os.environ["NAME"], "/")
        for n, line in enumerate(me["lines"], 1):
            print(f"{n:3}  term {line['term']:<3} {'agreed    ' if n <= me['agreed'] else 'not agreed'}  {line['text'] or '(the leader begins)'}")
    elif wanted.who:
        for name in MACHINES:
            state = ask(name, "/")
            print(f"{name}: " + (f"{state['role']} in term {state['term']}, {len(state['lines'])} lines, {state['agreed']} of them agreed" if state else "no answer"))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
