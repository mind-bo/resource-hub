"""Run the tests of one challenge and save what happened: python testing/run.py 4 [group ...]"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

HERE = Path(__file__).parent
ROOT = HERE.parent
NEEDS = {"docker": lambda: shutil.which("docker") and not subprocess.run(["docker", "info"], capture_output=True).returncode,
         "chrome": lambda: Path("/usr/bin/google-chrome").exists()}
AT_ONCE = 4                     # groups side by side; more made a sign-in give up on 4 processors
LISTED = 12                     # up to this many cases of one test are written one by one


# --- running ---------------------------------------------------------------------------

def fingerprint(code: Path) -> str:
    """The same for the same files, so that results of other code are never mixed in."""
    files = sorted(p for p in code.rglob("*") if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)
    return hashlib.sha256(b"".join(b"%s\0%d\0%s" % (str(p.relative_to(code)).encode(), p.stat().st_size, p.read_bytes())
                                   for p in files)).hexdigest()[:12]


def read_plan(challenge: str) -> dict:
    """The plan file. A misspelled word in it must not pass unseen."""
    file = HERE / f"challenge-{challenge}.toml"
    if not file.exists():
        sys.exit(f"There is no {file}.")
    plan = tomllib.loads(file.read_text())
    unknown = plan.keys() - {"title", "groups", "checks"}
    unknown |= {key for group in plan.get("groups", {}).values() for key in group.keys() - {"files", "needs", "alone"}}
    unknown |= {need for group in plan.get("groups", {}).values() for need in group.get("needs", []) if need not in NEEDS}
    unknown |= {key for check in plan.get("checks", []) for key in check.keys() - {"name", "test", "done", "expected", "pictures"}}
    if unknown:
        sys.exit(f"{file.name} has words that this script does not know: {', '.join(sorted(unknown))}")
    return plan


def groups_of(plan: dict, code: Path) -> dict:
    """The groups of the plan, and "rest" with every test file that no group names."""
    groups = plan.get("groups", {}) | {"rest": plan.get("groups", {}).get("rest", {})}
    named = [name for group in groups.values() for name in group.get("files", [])]
    there = {p.name for p in (code / "tests").glob("test_*.py")}
    if not there:
        sys.exit(f"There are no tests in {code / 'tests'}.")
    if wrong := sorted(name for name, times in Counter(named).items() if times > 1 or name not in there):
        sys.exit(f"Named twice, or no such file: {', '.join(wrong)}")
    groups["rest"] = groups["rest"] | {"files": sorted(there - set(named))}
    return {name: group for name, group in groups.items() if group["files"]}


def run_group(name: str, group: dict, code: Path, results: Path, temp: Path) -> dict:
    """Run it, and run what failed once more. Each try is a file of its own."""
    files = [f"tests/{file}" for file in group["files"]]
    pytest = [sys.executable, "-m", "pytest", "-q", "-o", f"cache_dir={temp / name}", "-o", "junit_family=xunit1"]
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "SCREENS": str(results / "screens")}
    for old in (results / "raw").glob(f"{name}-try-*.xml"):
        old.unlink()
    done = {"began": now(), "files": group["files"],
            "computer": f"Python {platform.python_version()}, {platform.system()}, {os.cpu_count()} processors"}
    if missing := [need for need in group.get("needs", []) if not NEEDS[need]()]:
        listed = subprocess.run([*pytest, "--collect-only", *files], cwd=code, env=env, capture_output=True, text=True).stdout
        return done | {"missing": missing, "tests": len(re.findall("^tests/.*::", listed, re.M))}
    for number in (1, 2):
        again = ["--last-failed", "--last-failed-no-failures", "none"] if number == 2 else []
        raw = results / "raw" / f"{name}-try-{number}.xml"
        ended = subprocess.run([*pytest, *again, f"--junitxml={raw}", *files], cwd=code, env=env, capture_output=True, text=True)
        if raw.exists():
            raw.write_text(re.sub(r' hostname="[^"]*"', "", raw.read_text()))
        if ended.returncode not in (0, 1) or not raw.exists():      # 1 is a failed test; anything else left tests out
            return done | {"broken": f"exit code {ended.returncode}\n{(ended.stdout + ended.stderr)[-2000:]}"}
        if ended.returncode == 0:
            break
    return done


def now() -> str:
    return f"{datetime.now(UTC):%Y-%m-%d %H:%M} UTC"


# --- reading ---------------------------------------------------------------------------

def read(results: Path, name: str) -> dict[str, list[dict]]:
    """Every test of a group, with its tries in order."""
    tests = defaultdict(list)
    for number in (1, 2):
        raw, found = results / "raw" / f"{name}-try-{number}.xml", {}
        for case in ET.parse(raw).iter("testcase") if raw.exists() else []:
            file = case.get("classname").rpartition(".")[2]     # empty if the whole file failed or was skipped
            one = found.setdefault(f"{file}.py::{case.get('name')}" if file else case.get("name"), {"state": "passed", "seconds": 0, "why": "", "values": []})
            one["seconds"] += float(case.get("time") or 0)
            one["values"] += [(p.get("name"), p.get("value")) for p in case.iter("property")]
            for kind in ("skipped", "failure", "error"):
                if (problem := case.find(kind)) is not None:
                    one["state"] = "not run" if kind == "skipped" else "failed"
                    one["why"] = (problem.get("message") or "").strip().split("\n")[0][:300]
        for test, one in found.items():
            tests[test].append(one)
    return tests


def outcome(tries: list[dict]) -> str:
    last = tries[-1]["state"]
    return "passed at the second try" if last == "passed" and len(tries) > 1 else last


# --- writing ---------------------------------------------------------------------------

def report(plan: dict, state: dict, groups: dict, results: Path) -> list[str]:
    """Write both reports. Return what keeps this result from being complete."""
    tests, not_run = {}, []
    ran = [done for done in state["groups"].values() if done["code"] == state["code"] and "missing" not in done]
    for name, group in groups.items():
        done = state["groups"].get(name)
        if not done or done["code"] != state["code"] or done["files"] != group["files"]:
            not_run.append(f"group {name} ({', '.join(group['files'])}): not run on this code")
        elif "missing" in done:
            not_run.append(f"group {name}, tests in it: {done['tests']}, needs {' and '.join(done['missing'])}")
        else:
            found = read(results, name)
            tests |= found
            if "broken" in done or not found:
                not_run.append(f"group {name}: pytest stopped before the end\n\n```\n{done.get('broken', 'no result is there')}\n```")
    outcomes = Counter(outcome(tries) for tries in tests.values())
    open_points = [line.partition("\n")[0] for line in not_run]
    open_points += [f"tests {what}: {outcomes[what]:,}" for what in ("failed", "not run") if outcomes[what]]

    behavior = []
    for n, check in enumerate(plan.get("checks", []), start=1):
        behavior += ["", f"## {n}. {check['name']}", "", f"- **Done:** {check['done']}", f"- **Expected:** {check['expected']}"]
        cases = {test: tries for test, tries in tests.items() if test.partition("[")[0] == check["test"]}
        if not cases:
            behavior.append("- **Happened:** not run")
            open_points.append(f"check {n}: {check['test']} was not run, or does not exist")
        elif len(cases) <= LISTED:
            for test, tries in cases.items():
                case = test.partition("[")[2][:-1]
                behavior += [f"- **Happened{f', {plain(case)}' if case else ''}{', second try' if number else ''}:** {happened([one])}"
                             for number, one in enumerate(tries)]
        else:
            behavior.append(f"- **Happened, in {len(cases)} cases:** {happened([tries[-1] for tries in cases.values()])}")
        if not all(tries[-1]["values"] for tries in cases.values()):
            open_points.append(f"check {n}: a case of {check['test']} recorded nothing")
        failed = sum(outcome(tries) == "failed" for tries in cases.values())
        behavior.append(f"- **Test:** `{check['test']}`, {', '.join(sorted({outcome(t) for t in cases.values()})) or 'not run'}"
                        + (f" ({failed} of {len(cases)} failed)" if failed and len(cases) > 1 else ""))
        for picture in check.get("pictures", []):
            if cases and (results / "screens" / f"{picture}.png").exists():     # without the test it would be an old picture
                behavior.append(f"- ![{picture}](screens/{picture}.png)")
            else:
                behavior.append(f"- Picture {picture}: not taken")
                open_points.append(f"check {n}: picture {picture} was not taken")

    dates = sorted(done["began"] for done in ran)
    head = [f"Code {state['code']}. " + (f"First group begun {dates[0]}, last group {dates[-1]}." if dates else "No group ran."),
            *(f"{computer}." for computer in sorted({done["computer"] for done in ran}))]
    if open_points:
        head += ["", "**This result is not complete.** What is open:", "", *(f"- {plain(line)}" for line in open_points)]
    lines = [f"# {plan['title']}: test report", "", "Written by `run.py`. Do not edit.", "", *head, "",
             f"**{len(tests):,} tests: " + ", ".join(f"{count:,} {what}" for what, count in sorted(outcomes.items())) + ".**"
             if tests else "**No test ran.**"]
    if not_run:
        lines += ["", "## Not run", "", *(f"- {line}" for line in not_run)]
    odd = {test: tries for test, tries in tests.items() if outcome(tries) != "passed"}
    if odd:
        lines += ["", "## Failed, tried again or skipped", "", "| Test | Try | Result | Why |", "|---|---|---|---|"]
        lines += [f"| `{cell(test)}` | {n} | {one['state']} | {cell(plain(one['why']))} |"
                  for test, tries in odd.items() for n, one in enumerate(tries, start=1)]
    lines += ["", "## Every test", "", "Cases of one test are one line. Each case is in `raw/`.", "",
              "| Test | Cases | Result | Seconds |", "|---|---|---|---|"]
    functions = defaultdict(list)
    for test, tries in tests.items():
        functions[test.partition("[")[0]].append(tries)
    for name, cases in sorted(functions.items()):
        counted = Counter(outcome(tries) for tries in cases)
        lines.append(f"| `{name}` | {len(cases)} | " + ", ".join(what if len(counted) == 1 else f"{n} {what}" for what, n in counted.items())
                     + f" | {sum(one['seconds'] for tries in cases for one in tries):.2f} |")
    lines += ["", "## Runs on this code", "", *(f"- {line}" for code, line in state["runs"] if code == state["code"])]
    (results / "test-report.md").write_text("\n".join(lines) + "\n")
    (results / "behavior.md").write_text("\n".join([
        f"# {plan['title']}: what was done and what happened", "",
        "Written by `run.py`. Every value under \"Happened\" was recorded by the test while it ran.", "", *head, *behavior]) + "\n")
    return open_points


def happened(tries: list[dict]) -> str:
    """The recorded values. Over many cases whole numbers are added up and words are counted."""
    values = defaultdict(list)
    for one in tries:
        for name, value in one["values"]:
            values[name].append(value)
    said = []
    for name, all_of in values.items():
        if len(tries) == 1:                             # as it was recorded: a pickup code is no amount
            text = ", ".join(all_of)
        elif all(re.fullmatch(r"\d+", value) for value in all_of):
            text = f"{sum(map(int, all_of)):,}"
        else:
            text = ", ".join(f"{value} ({'once' if n == 1 else f'{n} times'})" for value, n in Counter(all_of).most_common())
        said.append(plain(f"{name}: {text}"))
    why = [plain(one["why"]) for one in tries if one["state"] != "passed"]
    return "; ".join(said + why[:3]) or "nothing was recorded"


def plain(text: str) -> str:
    """Text of the program, in one line and never read as HTML."""
    return " ".join(text.split()).replace("<", "&lt;")


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__)
    ask.add_argument("challenge")
    ask.add_argument("group", nargs="*", help="only these groups; the others keep their last result")
    ask.add_argument("--code", type=Path, help="the folder with the program, if it is not the saved one")
    ask.add_argument("--results", type=Path, help="where to write, if not in my-results. The saved results stay as they are")
    ask = ask.parse_args()
    folder = f"challenge-{ask.challenge}-lending-desk"
    code = ask.code or ROOT / "solution"
    results = (ask.results or ROOT / "my-results").resolve()
    plan = read_plan(ask.challenge)
    groups = groups_of(plan, code)
    if unknown := set(ask.group) - groups.keys():
        sys.exit(f"No such group: {', '.join(sorted(unknown))}. There are {', '.join(groups)}.")
    chosen = {name: group for name, group in groups.items() if name in ask.group or not ask.group}
    (results / "raw").mkdir(parents=True, exist_ok=True)
    if any("test_browser.py" in group["files"] for group in chosen.values()):
        shutil.rmtree(results / "screens", ignore_errors=True)
        (results / "screens").mkdir()
    for name in ("test-report.md", "behavior.md"):      # a run that is cut off must not leave the old reports
        (results / name).write_text("The tests are running, or they were stopped before the end. Run them again.\n")
    file, saving = results / "raw" / "run.json", Lock()
    state = json.loads(file.read_text()) if file.exists() else {"groups": {}, "runs": []}
    for old in (results / "raw").glob("*-try-?.xml"):
        if old.name[:-len("-try-1.xml")] not in groups:
            old.unlink()
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / folder                      # the tests never run in the saved folder
        shutil.copytree(code, copy, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", ".env"))
        for own in (*copy.glob("*.db*"), *copy.glob("*.log*")):      # what you made with the product. The tests have theirs in tests/
            own.unlink()
        state["code"] = fingerprint(copy)               # of the copy: the saved one may change while the tests run
        state["groups"] = {name: done for name, done in state["groups"].items() if name in groups and name not in chosen}
        began = f"{now()}, {', '.join(chosen)}: "
        state["runs"].append([state["code"], began + "stopped before the end"])
        file.write_text(json.dumps(state, indent=1))

        def run(name):
            done = run_group(name, chosen[name], copy, results, Path(temp)) | {"code": state["code"]}
            with saving:                                # after each group, so that a cut-off run keeps what it has
                state["groups"][name] = done
                file.write_text(json.dumps(state, indent=1))
            print(f"{name}: done", flush=True)
        with ThreadPoolExecutor(AT_ONCE) as side_by_side:
            list(side_by_side.map(run, [name for name in chosen if not chosen[name].get("alone")]))
        for name in chosen:
            if chosen[name].get("alone"):
                run(name)
    counted = Counter(outcome(tries) for name in chosen for tries in read(results, name).values())
    counted["groups not run or not finished"] = sum("missing" in state["groups"][name] or "broken" in state["groups"][name] for name in chosen)
    state["runs"][-1][1] = began + ", ".join(f"{n:,} {what}" for what, n in sorted((+counted).items()))
    file.write_text(json.dumps(state, indent=1))
    open_points = report(plan, state, groups, results)
    print(results / "test-report.md", *(["NOT COMPLETE:", *open_points] if open_points else ["Complete: every test passed."]), sep="\n")
    return 1 if open_points else 0


if __name__ == "__main__":
    sys.exit(main())
