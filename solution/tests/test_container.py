"""The packaged product, from a clean copy of the folder. Needs Docker, and ports 8001 and 8002 free."""
import json
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

import twice
from twice import Browser, promised_twice, saved

HERE = Path(twice.__file__).parent
A, B = "http://127.0.0.1:8001", "http://127.0.0.1:8002"
SECRET = "a-key-that-must-not-travel"

pytestmark = pytest.mark.skipif(not shutil.which("docker"), reason="needs Docker")


class Machine:
    """A folder with our files and nothing on the PATH but docker: no Python, no packages."""

    def __init__(self, folder: Path):
        self.folder = folder / "resourcehub"
        shutil.copytree(HERE, self.folder, ignore=shutil.ignore_patterns("__pycache__", "twice", ".pytest_cache"))
        for name in ("mine.db", "mine.db-wal", "mine.log", "mine.log.1", ".env"):     # what a used folder has in it
            (self.folder / name).write_text(f"OPERATOR_KEY={SECRET}\n")
        only = folder / "bin"
        only.mkdir()
        (only / "docker").symlink_to(shutil.which("docker"))
        self.env = {"PATH": str(only), "HOME": str(Path.home())}

    def docker(self, *words: str, ok: bool = True) -> str:
        done = subprocess.run(["docker", *words], cwd=self.folder, env=self.env, capture_output=True, text=True)
        assert done.returncode == 0 or not ok, done.stderr
        return done.stdout + done.stderr

    def compose(self, *words: str, ok: bool = True) -> str:
        return self.docker("compose", "-p", "resourcehub-test", *words, ok=ok)

    def python(self, code: str, service: str = "a", ok: bool = True) -> str:
        return self.compose("exec", "-T", service, "python", "-c", code, ok=ok).strip()


@pytest.fixture(scope="module")
def machine(tmp_path_factory):
    machine = Machine(tmp_path_factory.mktemp("new"))
    machine.docker("image", "rm", "-f", "resourcehub")
    yield machine
    machine.compose("down", "-v")


@pytest.fixture
def running(machine):
    """Everything started with new volumes, by the one command (-d --wait: come back when both are healthy)."""
    machine.compose("down", "-v")
    machine.compose("up", "--build", "-d", "--wait")
    return machine


def list_kayak(browser: Browser, address: str, zone: str = "America/Detroit") -> tuple:
    return browser.ask("POST", f"{address}/api/items", twice.DRILL | {"name": "Kayak", "time_zone": zone})


def test_one_command_starts_everything_on_a_new_machine(running, record_property):
    for name, address in (("Ana reads at a", A), ("at b", B)):
        ana = Browser().sign_in(address, "ana")
        item = ana.ask("GET", f"{address}/api/items/EQ-1001")[1]["name"]
        record_property(name, item)
        assert item == "Cordless power drill"
    published = running.compose("ps", "--format", "{{.Ports}}").split()
    record_property("open ports", ", ".join(sorted(published)))
    assert sorted(published) == ["127.0.0.1:8001->8000/tcp", "127.0.0.1:8002->8000/tcp"]     # this machine only


def test_both_copies_serve_every_file_of_the_page(running, record_property):
    """What the browser gets from a container is what lies in our folder, byte for byte."""
    files = sorted(file for file in (HERE / "web").rglob("*") if file.is_file())
    different = []
    with httpx.Client(trust_env=False) as web:
        for file in files:
            path = file.relative_to(HERE / "web").as_posix()
            a, b = (web.get(f"{address}/{path}") for address in (A, B))
            kept = web.get(f"{B}/{path}", headers={"If-None-Match": a.headers["etag"]})      # a page kept from a counts at b
            fine = (a.status_code == b.status_code == 200 and a.content == b.content == file.read_bytes()
                    and a.headers["etag"] == b.headers["etag"] and kept.status_code == 304
                    and a.headers["cache-control"] == b.headers["cache-control"] == "no-cache")
            if not fine:
                different.append(path)
        for address in (A, B):
            assert web.get(address).content == (HERE / "web" / "index.html").read_bytes()
    record_property("files", len(files))
    record_property("different", len(different))
    assert HERE / "web" / "fonts" / "OFL.txt" in files and not different


# EXPECTED FAILURE OF THE PRODUCT, as in test_twice.py: a container has its own volume. Challenge 10 turns it round.
def test_two_containers_still_promise_the_same_slot_twice(running, tmp_path, record_property):
    said = running.compose("exec", "-T", "a", "python", "/app/twice.py", "--at", "http://a:8000", "http://b:8000")
    record_property("twice.py says", said.strip())
    assert "100 rounds. Confirmed: nobody 0, one 0, both 100" in said
    running.compose("stop")
    files = [tmp_path / "a.db", tmp_path / "b.db"]
    for file in files:
        running.compose("cp", f"{file.stem}:/data/demo.db", str(file))
        assert promised_twice([file]) == set()
    record_property("promised twice in both files", len(promised_twice(files)))
    assert len(promised_twice(files)) == 100


def test_the_data_outlives_the_container_but_not_the_volume(running, record_property):
    code = list_kayak(Browser().sign_in(A, "ana"), A)[1]["code"]

    def is_there(when: str) -> bool:
        status = Browser().sign_in(A, "ana").ask("GET", f"{A}/api/items/{code}")[0]
        record_property(when, {200: "there", 404: "gone"}.get(status, status))
        return status == 200

    running.compose("kill", "a")                            # no goodbye
    running.compose("rm", "-f", "a")
    running.compose("up", "-d", "--wait")
    assert is_there("after a kill")
    running.compose("down")
    running.compose("up", "-d", "--wait")
    assert is_there("after down")
    running.compose("down", "-v")
    running.compose("up", "-d", "--wait")
    assert not is_there("after down -v")


def test_a_polite_stop_finishes_the_request_under_way(running, tmp_path, record_property):
    ana = Browser().sign_in(A, "ana")
    cookie = next(iter(next(h for h in ana.web.handlers if hasattr(h, "cookiejar")).cookiejar))
    body = json.dumps(twice.DRILL | {"name": "Kayak", "time_zone": "America/Detroit"}).encode()
    with socket.create_connection(("127.0.0.1", 8001)) as wire:
        wire.sendall((f"POST /api/items HTTP/1.1\r\nHost: 127.0.0.1:8001\r\nCookie: session={cookie.value}\r\n"
                      f"Idempotency-Key: k\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode())
        wire.sendall(body[:20])                             # half a request, and now the stop
        stop = subprocess.Popen(["docker", "compose", "-p", "resourcehub-test", "stop", "a"], cwd=running.folder,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with pytest.raises(subprocess.TimeoutExpired):
            stop.wait(2)                                    # it waits for us
        wire.sendall(body[20:])
        wire.settimeout(5)
        answer = wire.recv(10_000)
        record_property("the answer", answer.partition(b"\r\n")[0].decode())
        assert answer.startswith(b"HTTP/1.1 200")
    stop.wait(5)
    name = running.compose("ps", "-a", "-q", "a").strip()
    code = running.docker("inspect", name, "--format", "{{.State.ExitCode}}").strip()
    record_property("exit code", code)
    assert code == "0"                                      # 137 is killed
    running.compose("cp", "a:/data/demo.db", str(tmp_path / "a.db"))
    kayaks = saved(tmp_path / "a.db", "SELECT count(*) FROM items WHERE name = 'Kayak'")
    record_property("items saved", kayaks[0][0])
    assert kayaks == [(1,)]


def test_the_program_is_not_root_and_cannot_change_itself(running, record_property):
    other = running.python("import os; print(os.getuid() != 0)")
    record_property("is root", {"True": "no", "False": "yes"}.get(other, other))
    assert other == "True"
    told = running.python("open('/app/main.py', 'a')", ok=False)
    record_property("the refusal", next((line for line in told.splitlines() if "Permission" in line), "none"))
    assert "Permission denied" in told


def test_nothing_of_this_machine_is_in_the_image(running, record_property):
    inside = running.python("import os; print(*[os.path.join(d, f) for d, _, fs in os.walk('/app') for f in fs])")
    for name in ("main.py", "web/app.js", "web/parts.js", "web/calendar.js", "web/fonts/OFL.txt"):
        assert f"/app/{name}" in inside.split()
    foreign = [name for name in inside.split() if any(part in name for part in ("mine", ".env", "/tests/", "/twice/"))]
    record_property("files in the image", len(inside.split()))
    record_property("of these not ours", len(foreign))
    assert not foreign
    assert SECRET not in running.docker("image", "inspect", "resourcehub")
    assert SECRET not in running.docker("history", "--no-trunc", "resourcehub")
    assert SECRET in running.python("import os; print(os.environ['OPERATOR_KEY'])")     # from .env, when it starts


def test_the_operators_key_works_and_is_never_printed(machine, record_property):
    machine.docker("rm", "-f", "-v", "resourcehub-test-key")
    machine.docker("run", "-d", "--name", "resourcehub-test-key", "-e", f"OPERATOR_KEY={SECRET}", "resourcehub")
    try:
        settle = "import time; time.sleep(2); import runpy; runpy.run_path('/app/settle.py', run_name='__main__')"
        assert "Refused" not in machine.docker("exec", "resourcehub-test-key", "python", "-c", settle)
        printed = machine.docker("logs", "resourcehub-test-key")
        record_property("the key is in the output", "yes" if SECRET in printed else "no")
        assert "ResourceHub is open" in printed and SECRET not in printed
    finally:
        machine.docker("rm", "-f", "-v", "resourcehub-test-key")


@pytest.mark.parametrize("zone", ["America/Detroit", "Asia/Calcutta", "US/Eastern"])
def test_the_time_zone_names_that_browsers_send_are_known(running, zone, record_property):
    status = list_kayak(Browser().sign_in(A, "ana"), A, zone)[0]
    record_property("answer", status)
    assert status == 200


def test_a_request_can_be_explained_inside_the_container(running):
    _, answer, id = list_kayak(Browser().sign_in(A, "ana"), A)
    told = running.compose("exec", "-T", "a", "python", "/app/explain.py", "demo.log", id)
    assert "POST /api/items" in told and "It got what it asked for." in told


def test_without_docker_the_program_listens_on_this_machine_only(tmp_path):
    with twice.programs([tmp_path / "x.db"], [8003]) as (address,):
        assert twice.answers(address)
        with socket.socket() as probe:                      # another address of this machine
            probe.settimeout(2)
            assert probe.connect_ex(("127.0.0.2", 8003)) != 0
    help = subprocess.run([sys.executable, HERE / "main.py", "--help"], capture_output=True, text=True).stdout
    assert "--host" in help
