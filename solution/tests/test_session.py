"""The program itself, as a person starts it: the sessions printed on the page, line by line."""
import re
import subprocess
import sys
from itertools import zip_longest
from pathlib import Path

import pytest

HERE = Path(__file__).parent


def play(typed: str, *options: str) -> str:
    done = subprocess.run([sys.executable, "main.py", *options], cwd=HERE.parent, input=typed, capture_output=True, text=True)
    assert (done.returncode, done.stderr) == (0, "")
    return done.stdout


@pytest.mark.parametrize("session", sorted(HERE.glob("session-*.txt")), ids=lambda path: path.stem)
def test_the_session_on_the_page(session, record_property):
    """A line with > is typed. Above a line of dashes stands what is typed first, without its answers."""
    text = session.read_text()
    typed = "".join(line + "\n" for line in re.findall(r"^\w*> (.*)$", text, re.M))
    expected = re.sub(r"(?m)^(\w*> ).*\n", r"\1", text.rpartition("---\n")[2]).splitlines()
    printed = play(typed, "--demo").splitlines()
    assert printed.pop().endswith("> ")         # the prompt that found nothing more to read
    start = next((n for n, line in enumerate(printed) if line.endswith(expected[0])), 0)
    pairs = list(zip_longest(expected, printed[start:]))
    differ = [(line, there) for n, (line, there) in enumerate(pairs) if not (there == line or n == 0 and there.endswith(line))]
    record_property("lines typed", typed.count("\n"))
    record_property("lines printed as on the page", len(pairs) - len(differ))
    record_property("lines that differ", len(differ))
    assert not differ


def test_it_starts_and_stops_on_the_real_clock():
    assert "EQ-1001 Cordless power drill is In service and ready." in play("quit\n")
