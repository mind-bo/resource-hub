"""Three real containers. Needs Docker, and that nothing named one, two or three runs."""
import random
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest

HERE = Path(__file__).parent.parent
ALL = ["one", "two", "three"]


def docker(*words: str, check: bool = True) -> str:
    done = subprocess.run(["docker", *words], cwd=HERE, capture_output=True, text=True, timeout=120)
    if check and done.returncode:
        raise AssertionError(f"docker {' '.join(words)}: {done.stderr}")
    return done.stdout


def tool(at: str, *words: str, check: bool = True) -> str:
    return docker("compose", "exec", "-T", at, "python", "say.py", *words, check=check)


def until(what, seconds: float = 20):
    over = time.monotonic() + seconds
    while not (value := what()):
        assert time.monotonic() < over, "it did not happen in time"
        time.sleep(0.2)
    return value


def leader(at: str) -> str | None:
    """The leader of the newest term, as far as this machine can see."""
    found = re.findall(r"(\w+): leader in term (\d+)", tool(at, "--who"))
    return max(found, key=lambda one: int(one[1]))[0] if found else None


def log(at: str) -> list[str]:
    """Only what is agreed, without the lines with which leaders begin."""
    return re.findall(r" agreed      (?!\(the)(.+)", tool(at, "--log").replace("not agreed", "not yet"))


def others(name: str) -> list[str]:
    return [other for other in ALL if other != name]


def in_one_line(text: str) -> str:
    """What a tool said, for the record. Without the key, which is another one in each run."""
    return " / ".join(" ".join(line.split()) for line in re.sub(r"--key \w+", "--key ...", text).splitlines())


@pytest.fixture
def group():
    docker("compose", "down", "-v")
    docker("compose", "up", "--build", "-d")
    until(lambda: leader("one"))
    yield
    docker("compose", "down", "-v")


@pytest.mark.parametrize("stop, go_on", [("kill", "start"), ("pause", "unpause")])
def test_a_leader_that_stops_is_replaced(group, stop, go_on, record_property):
    assert "Agreed" in tool("one", "announcer-a leads")
    old = leader("one")
    record_property("led before", old)
    docker("compose", stop, old)
    helper = others(old)[0]
    new = until(lambda: leader(helper))
    record_property("leads after", new)
    assert new != old and "Agreed" in tool(helper, "announcer-b leads")
    docker("compose", go_on, old)
    until(lambda: log(old) == ["announcer-a leads", "announcer-b leads"])
    record_property("the old one's log", ", ".join(log(old)))
    seen = [leader(helper), leader(old)]
    record_property("leader at the end, asked at another one and at the old one", " and ".join(map(str, seen)))
    assert seen[0] == seen[1]


def test_a_minority_cannot_decide(group, record_property):
    old = leader("one")
    docker("network", "disconnect", "agree_default", old)
    helper = others(old)[0]
    until(lambda: leader(helper))
    said = tool(old, "announcer-a leads")
    its_log, who = tool(old, "--log"), tool(old, "--who")
    record_property("asked for a line, the cut-off machine says", in_one_line(said))
    record_property("its log", in_one_line(its_log))
    record_property("who leads, asked there", in_one_line(who))
    assert "Not known" in said and "not agreed  announcer-a leads" in its_log
    assert f"{old}: leader" in who                      # it still believes it, and can do nothing with it
    other_side = tool(helper, "announcer-b leads")
    record_property("asked for a line, the other side says", in_one_line(other_side))
    record_property("who leads, asked on the other side", in_one_line(tool(helper, "--who")))
    assert "Agreed" in other_side
    docker("network", "connect", "agree_default", old)
    until(lambda: log(old) == ["announcer-b leads"])
    its_log = tool(old, "--log")
    record_property("its log afterwards", in_one_line(its_log))
    assert "announcer-a" not in its_log                 # never agreed, and now replaced
    key = said.split("--key ")[1].strip()
    assert "Agreed" in tool(old, "announcer-a leads", "--key", key)     # asked again, it is a new line
    assert "Agreed" in tool(helper, "announcer-a leads", "--key", key)  # and only one
    its_log = log(old)
    record_property("agreed there, after its line was asked twice more with the same key", ", ".join(its_log))
    assert its_log == ["announcer-b leads", "announcer-a leads"]


def test_two_stopped_then_all(group, record_property):
    assert "Agreed" in tool("one", "announcer-a leads")
    old = leader("one")
    docker("compose", "kill", *others(old))
    said, its_log = tool(old, "announcer-b leads"), log(old)
    record_property("the one alone says", in_one_line(said))
    record_property("agreed there", ", ".join(its_log))
    assert "Not known" in said
    assert its_log == ["announcer-a leads"]
    docker("compose", "kill", old)
    docker("compose", "up", "-d")
    until(lambda: leader("one"))
    assert "Agreed" in tool("two", "announcer-c leads")
    for name in ALL:
        until(lambda: log(name)[-1:] == ["announcer-c leads"])
    # What was not known is known now, and all three say the same.
    logs = [log(name) for name in ALL]
    record_property("the three logs", " / ".join(f"{name}: {', '.join(lines)}" for name, lines in zip(ALL, logs)))
    assert logs[0] == logs[1] == logs[2] and logs[0][0] == "announcer-a leads"


def test_a_minute_of_bad_luck(group, record_property):
    """Somebody adds lines all the time, while machines are killed, frozen and cut off, one after the other."""
    chance, told, stopped = random.Random(20), [], threading.Event()

    def add(at: str) -> None:
        n = 0
        while not stopped.is_set():
            n += 1
            if "Agreed" in tool(at, f"{at}-{n}", check=False):      # the machine we ask in may be the one that is down
                told.append(f"{at}-{n}")

    people = [threading.Thread(target=add, args=[name]) for name in ALL]
    for person in people:
        person.start()
    over = time.monotonic() + 60
    while time.monotonic() < over:
        name = chance.choice(ALL)
        kind = chance.choice(["kill", "pause", "cut"])
        if kind == "cut":
            docker("network", "disconnect", "agree_default", name)
        else:
            docker("compose", kind, name)
        time.sleep(chance.uniform(0.5, 6))
        if kind == "cut":
            docker("network", "connect", "agree_default", name)
        else:
            docker("compose", "start" if kind == "kill" else "unpause", name)
        time.sleep(chance.uniform(0, 3))
    stopped.set()
    for person in people:
        person.join()
    record_property("called agreed", len(told))
    tool("one", "last")
    for name in ALL:
        until(lambda: log(name)[-1:] == ["last"])
    logs = [log(name) for name in ALL]
    record_property("in the log", len(logs[0]))
    record_property("missing", len(set(told) - set(logs[0])))
    record_property("twice", len(logs[0]) - len(set(logs[0])))
    record_property("logs that differ", sum(lines != logs[0] for lines in logs))
    record_property("at the end", in_one_line(tool("one", "--who")))
    assert logs[0] == logs[1] == logs[2]
    assert len(set(logs[0])) == len(logs[0]) and set(told) <= set(logs[0]) and len(told) > 20
