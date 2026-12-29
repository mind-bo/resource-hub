"""The programs themselves, as people start them: the three terminals printed on the page, typed in the order of their numbers."""
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent


def start(*command):
    return subprocess.Popen([sys.executable, *command], cwd=HERE.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, bufsize=0)


def read_to(program, end: bytes) -> str:
    """Everything up to the next prompt, or to the end of the program."""
    seen = b""
    while not seen.endswith(end) and (byte := program.stdout.read(1)):
        seen += byte
    return seen.decode()


def test_the_three_terminals_on_the_page(record_property):
    page = {name: (HERE / f"session-{name}.txt").read_text() for name in ("Ana", "Ben", "Cal")}
    typed = sorted((int(number), name, line) for name, text in page.items()
                   for line, number in re.findall(rf"^{name}>(.*?) *\[(\d+)\]$", text, re.M))
    desk = start("-u", "main.py", "--demo")
    people, printed = {}, {}
    try:
        assert "is open on 127.0.0.1:8000" in read_to(desk, b"forgotten.\n")
        for name in page:
            people[name] = start("client.py", name)
            printed[name] = read_to(people[name], b"> ")
        for number, name, line in typed:
            people[name].stdin.write(line.strip().encode() + b"\n")
            printed[name] += line.strip() + "\n" + read_to(people[name], b"> ")
    finally:
        for program in [*people.values(), desk]:
            program.kill()
            program.wait()
    same = {}
    for name, text in page.items():
        expected = re.sub(r" *\[\d+\]$", "", text, flags=re.M).splitlines()
        got = [line.rstrip() for line in printed[name].removesuffix(f"{name}> ").splitlines()]
        same[name] = expected == got
        if not same[name]: print(name, expected, got, sep="\n")
        record_property(f"{name}: lines printed as on the page", sum(a == b for a, b in zip(expected, got)))
        record_property(f"{name}: lines on the page", len(expected))
    assert len(typed) == 13 and all(same.values())
