"""The demonstration as its owner uses it, from nothing. Needs Docker, Chrome, ports 8000 and 8025, and about 8 minutes."""
import json
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright

HERE = Path(__file__).parent
PAGE, MAIL = "http://127.0.0.1:8000", "http://127.0.0.1:8025/api/v1/messages?limit=500"
KEY, INBOX = "re_the_right_key", "owner-of-the-account@example.org"


class Demo:
    def __init__(self, folder):
        self.folder, self.files = folder, ["-f", "compose.yaml", "-f", "tests/compose.fake.yaml"]

    def compose(self, *words, ok=True):
        done = subprocess.run(["docker", "compose", *self.files, *words], cwd=self.folder, capture_output=True, text=True, timeout=400)
        assert done.returncode == 0 or not ok, done.stdout[-1500:] + done.stderr[-1500:]
        return done.stdout + done.stderr

    def start(self, **settings):
        used = self.folder / ".env"
        text = (used if used.exists() else self.folder / ".env.example").read_text()       # a new copy has only the example
        for name, value in settings.items():
            text = re.sub(f"^{name}=.*$", f"{name}={value}", text, flags=re.M)
        (self.folder / ".env").write_text(text)
        told = self.compose("up", "-d", "--build")                  # the line of "1 Start.bat", which then waits for the page too
        until(answers, 60)
        return told

    def reached_resend(self):
        return json.loads(self.compose("exec", "-T", "a", "python", "-c",
            "import ssl,urllib.request as w; print(w.urlopen('https://resend/', context=ssl._create_unverified_context()).read().decode())"))


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp("d") / "resourcehub demo"        # with a space in its name, as people do
    shutil.copytree(HERE.parent, folder, ignore=shutil.ignore_patterns(".env", ".git", ".venv"))      # never your own settings
    certs = folder / "tests/certs"
    certs.mkdir()
    run = lambda *words: subprocess.run(words, cwd=certs, check=True, capture_output=True)
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "2", "-subj", "/CN=test",
        "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign")
    run("openssl", "req", "-newkey", "rsa:2048", "-nodes", "-keyout", "key.pem", "-out", "req.pem", "-subj", "/CN=api.resend.com")
    (certs / "ext").write_text("subjectAltName=DNS:api.resend.com\n")
    run("openssl", "x509", "-req", "-in", "req.pem", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "cert.pem", "-days", "2", "-extfile", "ext")
    for file in certs.iterdir():
        file.chmod(0o644)
    demo = Demo(folder)
    demo.compose("down", "--volumes")
    demo.start(RESEND_API_KEY="", RESEND_TO=INBOX, JUMPS="off")
    yield demo
    demo.compose("down", "--volumes")


class Person:
    def __init__(self, short):
        self.web = httpx.Client(base_url=PAGE, trust_env=False, timeout=30)
        assert self.web.post("/api/session", json={"email": f"{short}@example.com", "password": "demo-password"}).status_code == 200

    def get(self, path):
        return self.web.get(path).json()

    def post(self, path, body=None):
        answer = self.web.post(path, json=body, headers={"Idempotency-Key": str(uuid.uuid4())})
        assert answer.status_code < 300, answer.text
        return answer.json()


def until(there, seconds=40):
    over = time.monotonic() + seconds
    while not (found := there()):
        assert time.monotonic() < over, "It never came"
        time.sleep(0.5)
    return found


def answers():
    try:
        return httpx.get(PAGE, trust_env=False).status_code == 200
    except httpx.TransportError:
        return False


def local():
    return [(m["To"][0]["Address"], m["Subject"]) for m in httpx.get(MAIL, trust_env=False).json()["messages"]]


def ask_leo_to_ask(day, code="EQ-1002"):
    """Leo asks for Nora's pressure washer. She is told by email."""
    start = datetime.now() + timedelta(days=day)
    return Person("leo").post(f"/api/items/{code}/reservations", {"kind": "Book for later", "start": f"{start:%Y-%m-%d}T12:00", "end": f"{start:%Y-%m-%d}T14:00"})["id"]


def test_every_situation_is_there(demo, record_property):
    everything, after = [], ""
    ruth = Person("ruth")
    while after is not None:
        page = ruth.get("/api/items" + (f"?after={after}" if after else ""))
        everything += page["lines"]
        after = page["next"]
    assert len(everything) == 41 and len({line["category"] for line in everything}) == 7
    states = {name: Person(name) for name in ("nora", "leo", "marcus", "helen", "mei", "daniel")}
    chips = {line["code"]: line["state"] for line in everything}
    assert [chips[f"EQ-{n}"] for n in (1003, 1004)] == ["Awaiting inspection", "Maintenance"]
    assert states["leo"].get("/api/items/EQ-1001")["loan"]["state"] == "Active"
    assert states["marcus"].get("/api/items/EQ-1013")["loan"]["overdue"] is True
    assert states["helen"].get("/api/items/EQ-1017")["loan"]["state"] == "Return claimed"
    dispute = states["mei"].get("/api/items/EQ-1031")
    assert dispute["loan"]["state"] == "Disputed" and dispute["issues"][0]["owner_account"] and dispute["issues"][0]["borrower_account"]
    assert states["daniel"].get("/api/items/EQ-1028")["state"] == "Missing"
    assert len(states["nora"].get("/api/requests")) == 1
    past = states["nora"].get("/api/past")["lines"]
    assert len(past) == 20 and states["nora"].get("/api/past")["next"] and max(n["unread"] for n in [who.get("/api/notifications") for who in states.values()]) < 15
    assert local() == []                                                # nobody gets letters about the past
    text = json.dumps([everything, past])
    assert not re.search("sample|fake|demo|example street", text, re.I)
    assert "places in use" in (told := demo.compose("exec", "-T", "a", "python", "/app/workflow.py")) and "WRONG" not in told
    assert "all the same" in demo.compose("exec", "-T", "builder", "python", "/app/rebuild_views.py", "--compare")


def test_the_time_is_real_and_no_buttons_show(demo):
    leo = Person("leo")
    now = datetime.fromisoformat(leo.get("/api/items/EQ-1001")["now"])
    assert abs(now.timestamp() - time.time()) < 5 and leo.web.get("/api/demo").status_code == 404
    assert leo.web.post("/api/demo/wait", json={"minutes": 60}).status_code in (404, 405)


def test_a_whole_borrowing_in_chrome(demo, record_property):
    """Now, in real time: Leo borrows the camera, Nora hands it over, he brings it back and she inspects it."""
    with sync_playwright() as p:
        chrome = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-proxy-server"])
        problems = []

        def sign_in(name, **options):
            page = chrome.new_context(base_url=PAGE, timezone_id="America/New_York", **options).new_page()
            page.on("pageerror", lambda error: problems.append(str(error)))
            page.goto("/")
            expect(page.locator("#demo")).to_be_hidden()
            page.get_by_label("Email").first.fill(f"{name}@example.com")
            page.get_by_label("Password").first.fill("demo-password")
            page.get_by_role("button", name="Sign in", exact=True).click()
            expect(page.get_by_role("heading", name="Explore")).to_be_visible()
            return page
        nora, leo = sign_in("nora"), sign_in("leo", viewport={"width": 390, "height": 844})
        press = lambda page, name: page.get_by_role("button", name=name, exact=True).click()
        leo.goto("/#/reserve/EQ-1006/now")
        form = leo.locator("form").filter(has=leo.get_by_role("button", name="Borrow now"))
        form.locator("[name=day]").fill(f"{datetime.now() + timedelta(days=2):%Y-%m-%d}")
        form.locator("[name=end]").fill("12:00")
        expect(form.get_by_text("Free for this whole time.")).to_be_visible()
        press(leo, "Borrow now")
        code = leo.locator(".bigcode").inner_text()
        nora.goto("/#/pickup/EQ-1006")
        nora.locator("[name=code]").fill(code)
        nora.locator("[name=condition]").fill("Complete.")
        nora.locator("form").filter(has=nora.locator("[name=code]")).get_by_role("button").click()
        expect(nora.locator("main")).to_contain_text("With Leo Marchetti until")
        leo.goto("/#/pickup/EQ-1006")
        leo.reload()
        press(leo, "It is back")
        expect(leo.get_by_role("heading", name="Waiting for the owner")).to_be_visible()
        nora.reload()
        press(nora, "Acknowledge the return")
        nora.locator("[name=condition]").fill("Clean and complete.")
        press(nora, "Pass: release it")
        expect(nora.locator("#message")).to_contain_text("Passed.")
        leo.reload()
        expect(leo.get_by_role("heading", name="Return acknowledged")).to_be_visible()
        chrome.close()
    assert problems == []
    until(lambda: ("nora@example.com", "Return claimed (EQ-1006)") in local())       # without a key everything stays here
    record_property("letters", local())


def test_with_a_key_only_the_two_go_to_the_real_inbox(demo, record_property):
    demo.start(RESEND_API_KEY=KEY)
    before = local()
    r = ask_leo_to_ask(9)
    [letter] = until(demo.reached_resend)
    record_property("the letter", letter)
    assert letter["to"] == [INBOX] and letter["subject"] == "[to nora@example.com] Reservation requested (EQ-1002)"
    assert "Leo Marchetti asks for Electric pressure washer" in letter["text"]
    Person("nora").post(f"/api/items/EQ-1002/reservations/{r}/approve")
    until(lambda: len(demo.reached_resend()) == 2)
    assert demo.reached_resend()[1]["subject"].startswith("[to leo@example.com] Reservation confirmed")
    start = datetime.now() + timedelta(days=9)
    Person("ruth").post("/api/items/EQ-1022/reservations", {"kind": "Book for later", "start": f"{start:%Y-%m-%d}T10:00", "end": f"{start:%Y-%m-%d}T12:00"})
    until(lambda: ("tomas@example.com", "Reservation requested (EQ-1022)") in local())
    assert [to for to, _ in local() if (to, _) not in before] == ["tomas@example.com"] and len(demo.reached_resend()) == 2
    assert "Resend took the letter." in demo.compose("exec", "-T", "worker1", "python", "/app/resend.py")


@pytest.mark.parametrize("trouble, settings, says", [
    ("a wrong key", {"RESEND_API_KEY": "re_a_wrong_key"}, "Resend said no (401): API key is invalid"),
    ("curly quotes around the key", {"RESEND_API_KEY": "\u201cre_the_right_key\u201d"}, "Copy it again from resend.com"),
    ("another address", {"RESEND_API_KEY": KEY, "RESEND_TO": "stranger@example.org"}, "Resend said no (403): You can only send testing"),
    ("no internet", {"RESEND_API_KEY": KEY, "RESEND_TO": INBOX}, "Resend did not answer")])
def test_what_resend_does_not_take_goes_to_the_local_inbox(demo, trouble, settings, says, record_property):
    demo.start(**settings)
    if trouble == "no internet":
        demo.compose("stop", "resend")
    told = demo.compose("exec", "-T", "worker1", "python", "/app/resend.py", ok=False)
    record_property("the check says", told)
    assert says in told and "Traceback" not in told
    count = local().count(("nora@example.com", "Reservation requested (EQ-1002)"))
    days = {"a wrong key": 11, "curly quotes around the key": 12, "another address": 13, "no internet": 15}
    ask_leo_to_ask(days[trouble])
    until(lambda: local().count(("nora@example.com", "Reservation requested (EQ-1002)")) == count + 1)
    demo.compose("start", "resend")


def test_the_key_is_written_nowhere(demo):
    logs = demo.compose("logs") + demo.compose("exec", "-T", "a", "sh", "-c", "cat /data/*.log*")
    assert "resend-did-not-take-it" in logs and "re_the_right_key" not in logs and "re_a_wrong_key" not in logs and INBOX not in logs
    assert "re_" not in demo.compose("exec", "-T", "a", "env") and "re_the" not in demo.compose("exec", "-T", "a", "sh", "-c", "ls -a /app; cat /app/.env 2>/dev/null || true")


def test_the_jump_buttons(demo):
    demo.start(JUMPS="on")
    leo = Person("leo")
    assert leo.get("/api/items/EQ-1015")["reservations"][0]["state"] == "Pending"
    with sync_playwright() as p:
        chrome = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-proxy-server"])
        page = chrome.new_page(base_url=PAGE)
        page.goto("/")
        expect(page.locator("#demo")).to_contain_text("Demo.")
        page.get_by_label("Email").first.fill("leo@example.com")
        page.get_by_label("Password").first.fill("demo-password")
        page.get_by_role("button", name="Sign in", exact=True).click()
        expect(page.get_by_role("heading", name="Explore")).to_be_visible()
        page.get_by_role("button", name="+1 day").click()
        tomorrow = datetime.now() + timedelta(days=1)
        expect(page.locator("#demo")).to_contain_text(f"{tomorrow:%b} {tomorrow.day}")
        chrome.close()
    until(lambda: leo.get("/api/items/EQ-1015")["reservations"] == [])           # nobody answered in a day
    demo.start(JUMPS="off")
    assert Person("leo").web.get("/api/demo").status_code == 404


def test_stop_and_start_keep_everything(demo):
    before = Person("nora").get("/api/past")["lines"]
    demo.compose("stop")
    demo.start()
    assert Person("nora").get("/api/past")["lines"] == before
    assert "The data is there already." in demo.compose("logs", "starting-data")


def test_return_to_starting_data(demo):
    demo.compose("down", "--volumes")
    demo.start()
    nora, leo = Person("nora"), Person("leo")
    now = datetime.fromisoformat(leo.get("/api/items/EQ-1001")["now"])
    assert abs(now.timestamp() - time.time()) < 5 and local() == []
    assert leo.get("/api/items/EQ-1015")["reservations"][0]["state"] == "Pending" and nora.get("/api/items/EQ-1006")["loan"] is None
    assert f"RESEND_API_KEY={KEY}" in (demo.folder / ".env").read_text()


def test_a_start_that_was_cut_off_says_what_to_do(demo):
    demo.compose("down", "--volumes")
    starting = subprocess.Popen(["docker", "compose", *demo.files, "up", "-d"], cwd=demo.folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until(lambda: "Making the starting data" in demo.compose("logs", "starting-data", ok=False), 60)
    time.sleep(5)
    demo.compose("kill", "starting-data")
    starting.wait(60)
    assert "Return to starting data" in demo.compose("up", "-d", ok=False) + demo.compose("logs", "--tail", "5", "starting-data")
    demo.compose("down", "--volumes")
    demo.start()
    assert Person("nora").get("/api/requests")
