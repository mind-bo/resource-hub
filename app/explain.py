"""What happened to a request? Reads only the logs, one from each copy.

python explain.py *.log 8c41d0b2f7a3e915      explains one request, from its ID
python explain.py *.log                       counts, times, the slowest requests and the last failures"""
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from log import A_REQUEST_ID

SLOW = 300                  # milliseconds, the target of QR-03
OLD_LEADER = "_FENCED", "INVALID_PRODUCER_EPOCH"
TARGETS = {"GET /api/items": 300, "POST /api/items/…/reservations": 500, "POST /api/items/…/reservations/…/approve": 500}
STATUS = {401: "Not signed in, or the wrong operator's key.", 404: "There is no page at this address.",
          405: "This address does not know that method.", 413: "The body was larger than 64 KB, so it was not read."}


def read(path: Path) -> Iterator[dict]:
    """All lines of one copy, the oldest first. A line that was cut off is left out."""
    for file in (Path(f"{path}.1"), path):
        if file.exists():
            with file.open(encoding="utf-8") as lines:
                for line in lines:
                    try:
                        yield json.loads(line) | {"copy": path.stem}
                    except ValueError:
                        pass


def step(line: dict) -> str:
    """One line of the log in words. It says what had just been done."""
    match line:
        case {"event": "arrived", "filters": filters, "method": method, "path": path}:
            return f"{method} {path}" + (f", with {', '.join(filters)}" if filters else "")
        case {"event": "member", "who": who}:
            return f"a thread took it: {who} is signed in"
        case {"event": "sign-in", "who": who, "right": right}:
            return f"checked the password for {who or 'an email without an account'}: {'right' if right else 'wrong'}"
        case {"event": "cache", "kept": kept}:
            return "found a kept answer in the cache" if kept else "no kept answer, so ask the database"
        case {"event": "opened", "part": part, "error": error, "rest": rest}:
            return f"{part} did not answer ({error}), so leave it alone for {rest} s"
        case {"event": "closed", "part": part}:
            return f"{part} answers again"
        case {"event": "read", "database": shard, "where": "replica", "age": age}:
            return f"read from the replica of {shard}, " + ("which had everything" if not age else f"{age} s behind at most")
        case {"event": "read", "database": shard, "why": why}:
            return f"read from {shard} itself, because its replica " + {
                "own change": "did not have this member's last change", "too old": "was too far behind",
                "away": "did not answer", "gave up": "gave up on the question"}[why]
        case {"event": "moved", "database": shard, "bucket": bucket}:
            return f"{shard} no longer has bucket {bucket}, so ask every shard which it has"
        case {"event": "missing", "buckets": buckets}:
            return f"no answer about {buckets} of 1,000 buckets, so the list says that it lacks some items"
        case {"event": "searched", "lines": lines}:
            return f"the database found {lines} lines"
        case {"event": "began", "database": database}:
            return f"got a connection to {database} and began a transaction"
        case {"event": "loaded", "item": item, "locked": locked}:
            return f"has {item} to itself, and made its desk" if locked else f"made the desk of {item} to look at"
        case {"event": "key", "repeated": repeated}:
            return "this request key was answered before" if repeated else "a new request key"
        case {"event": "decided", "record": record, "state": state}:
            return f"decided: {record} is {state}"
        case {"event": "refused", "kind": kind, "why": why}:
            return f"refused ({kind}): {why}"
        case {"event": "failed", "error": error, "database": database, "way": way}:
            return f"failed: {error}{f' {database}' if database else ''}, at {' > '.join(way)}"
        case {"event": "committing"}:
            return "asked the database to commit"
        case {"event": "unsure"}:
            return "the connection broke during the commit"
        case {"event": "saved", "rows": rows}:
            return f"committed, {rows} row{'s' * (rows != 1)}"
        case {"event": "undone"}:
            return "rolled back, nothing is saved"
        case {"event": "taken", "item": item, "kind": kind, "number": number, "tries": tries}:
            return "a worker took the job: " + (f"look at {item}" if kind == "look" else f"email N-{number} of {item}") + f", try {tries}"
        case {"event": "sent"}:
            return "the mail server has the letter"
        case {"event": "views", "ready": ready}:
            return "the views had it ready" if ready else "the views are away, or miss something that this member did or that time changed, so ask the shards"
        case {"event": "place", "claimed": claimed, "others": others}:
            return f"the borrower has {others} other places in use, " + ("so claimed one" if claimed else "so there is none left")
        case {"event": "given-back", "places": count}:
            return f"gave {count} place{'s' * (count != 1)} back" if count else "the place was given back before"
        case {"event": "not-given-back"}:
            return "could not give the place back, so the workflow does it later"
        case {"event": "advanced", "item": item, "steps": steps}:
            return f"the processes of {item}: " + ", ".join(step + (f" ({count})" if count > 1 else "") for step, count in steps.items())
        case {"event": "settled", "item": item, "in_use": in_use}:
            return f"asked {item} about a place: " + ("an open borrowing has it" if in_use else "nobody has it, and nobody can take it any more")
        case {"event": "announced", "database": database, "events": count}:
            return f"sent {count} event{'s' * (count != 1)} of {database} to Kafka, and noted that they are out"
        case {"event": "leads", "term": term}:
            return f"leads the announcers now, in term {term}"
        case {"event": "not-sent", "error": error}:
            return ("Kafka refused its events, for somebody newer has shut it out" if error in OLD_LEADER else f"could not send its events ({error})") + ". They are not marked as sent"
        case {"event": "gave-back"}:
            return "gave its lease back, so another one can lead at once"
        case {"event": "replaced"}:
            return "its lease was over, and somebody else has it now"
        case {"event": "built", "items": count, "new": new}:
            return f"asked the shards about {count} item{'s' * (count != 1)}, and wrote the lines of {new}"
        case {"event": "noted", "events": count, "new": new}:
            return f"the history has {count} more event{'s' * (count != 1)}, {new} of them new"
        case {"event": "told", "item": item, "number": number, "new": new}:
            return f"event {number} of {item}: " + ("its people are told" if new else "they knew that already")
        case {"event": "not-understood", "partition": partition, "offset": offset}:
            return f"nobody can read the event at partition {partition}, offset {offset}, so go on without it"
        case {"event": "skipped", "item": item, "number": number}:
            return f"event {number} of {item} could not be used, so go on without it"
        case {"event": "place-not-saved", "error": error}:
            return f"Kafka did not note how far we are ({error}), so these events will come again"
        case {"event": "answered", "status": status, "gone": gone}:
            return f"answered {status}" + (", but nobody was there any more" if gone else "")
    return line["event"]


def in_short(lines: list[dict], log: list[dict]) -> list[str]:
    """The answer to "why?", in sentences."""
    by = {line["event"]: line for line in lines}
    if [line["event"] for line in lines].count("arrived") > 1:
        return ["Several requests came with this ID, so their lines are mixed. Our own pages never do that."]
    if "settled" in by:
        return ["That place is in order."]
    if "taken" in by:
        return [f"The job failed: {by['failed']['error']}. It is tried again later, see python jobs.py." if "failed" in by else
                "The job is done." if "saved" in by else
                "It has no end here. The worker stopped, is still busy, or found that another one has the job."]
    if "leads" in by:
        return ["It was replaced. The new leader sends what it left." if "replaced" in by else
                "It let go of its lease." if "gave-back" in by else "It has no end here. It leads now, or it stopped in the middle."]
    if by.keys() & {"announced", "noted", "told", "not-understood", "skipped", "advanced"}:
        return ["Some events were left out, see above." if by.keys() & {"not-understood", "skipped"} else
                "It failed on the way and went on after a pause." if "failed" in by else "These events are done."]
    end, wrote = by.get("answered"), by.get("saved", {}).get("rows", 0)
    said = []
    if failed := by.get("failed"):
        match failed["database"]:
            case "53100":
                said.append("The disk of the database is full, so the change could not be saved.")
            case "55P03":
                said.append("Somebody else was changing this item and did not finish in time.")
            case "25P03":
                said.append("This copy stood still in the middle of a change, so the database gave it up.")
            case _ if failed["error"] == "Unreachable":
                said.append("The database did not answer.")
            case _:
                said.append(f"Something unexpected broke: {failed['error']} at {failed['way'][-1] if failed['way'] else 'an unknown place'}.")
        said.append("The change had been saved before that." if wrote else
                    "Nobody here knows whether the change is saved. The same request key will tell." if "unsure" in by else
                    "Nothing was saved, so it is safe to ask again.")
    elif refused := by.get("refused"):
        said.append(f"The product said no: {refused['why']}")
        if "sign-in" in by:
            said.append("The password was wrong." if by["sign-in"]["who"] else "No account has that email.")
    elif by.get("key", {}).get("repeated"):
        same = [line for line in log if line["event"] == "key" and line["mark"] == by["key"]["mark"]]
        first = [line for line in same if not line["repeated"]][-1:]        # earlier ones broke, and saved nothing
        said.append("The same request had come before, so it got the first answer again, and nothing was done twice.")
        said.append(f"That was request {first[0]['id']}." if first else "The log no longer has that one.")
        if first:
            said += in_short([line for line in log if (line["id"], line["copy"]) == (first[0]["id"], first[0]["copy"])], log)
    elif end and end["status"] >= 400:
        said.append(STATUS.get(end["status"], f"It was answered with {end['status']}."))
    if not end and "arrived" in by:
        said.append(f"It never ended. The program stopped, or is still busy, after this: {step(lines[-1])}.")
        said.append("The change is saved." if wrote else "Nothing is saved.")
    if end and end["gone"]:
        said.append("The browser had closed the connection before the answer was ready."
                    + (" The change is saved all the same." if wrote else ""))
    if (total := lines[-1]["ms"]) > SLOW:
        steps = sorted(((b["ms"] - a["ms"], step(b).split(", at ")[0]) for a, b in zip(lines, lines[1:])), reverse=True)
        said.append(f"It took {total:,.0f} ms. " + " ".join(
            f'{took:,.0f} ms went by before "{what}".' for took, what in steps if took > total / 5))
    return said or ["It got what it asked for."]


def explain(log: list[dict], id: str) -> str:
    lines = [line for line in log if line.get("id") == id]
    if not lines:
        since = f"since {log[0]['at']}" if log else "in this log"
        return f"No request {id} arrived {since}. It was lost on the way, or it is older than the log."
    text = []
    for copy in dict.fromkeys(line["copy"] for line in lines):          # the door may have asked a second one
        here = [line for line in lines if line["copy"] == copy]
        text += [f"Request {id} at {copy}, {datetime.fromisoformat(here[0]['at']).astimezone():%b %d, %Y, %H:%M:%S}"]
        text += [f"{line['ms']:>9,.1f} ms  {step(line)}" for line in here] + ["", *in_short(here, log), ""]
    return "\n".join(text[:-1])


def faster_than(times: list[float], share: float) -> float:
    """The smallest time that this share of all the times does not exceed."""
    return sorted(times)[max(0, -int(-len(times) * share // 1) - 1)]


def summary(log: list[dict]) -> str:
    asked, ended = {}, []
    for line in log:
        if line["event"] == "arrived":
            asked[line["id"], line["copy"]] = f"{line['method']} {re.sub(r'[A-Z]{1,2}-[0-9]+', '…', line['path'])}"
        elif line["event"] == "answered" and (line["id"], line["copy"]) in asked:
            ended.append((asked[line["id"], line["copy"]], line))
    kinds = defaultdict(list)
    for what, line in ended:
        kinds[what].append(line)
    text = [f"{'milliseconds':<46}{'count':>8}{'4xx':>7}{'5xx':>6}{'average':>9}{'median':>8}{'95%':>8}  target"]
    for what, lines in sorted(kinds.items(), key=lambda kind: -len(kind[1])):
        times = [line["ms"] for line in lines]
        target = TARGETS.get(what)
        text.append(f"{what:<46}{len(lines):>8,}{sum(400 <= line['status'] < 500 for line in lines):>7,}"
                    f"{sum(line['status'] >= 500 for line in lines):>6,}{sum(times) / len(times):>9,.1f}"
                    f"{faster_than(times, 0.5):>8,.1f}{faster_than(times, 0.95):>8,.1f}"
                    + (f"  {target}: {'met' if faster_than(times, 0.95) < target else 'MISSED'}" if target else ""))
    if looked := [line["kept"] for line in log if line["event"] == "cache"]:
        text += ["", f"Found in the cache: {sum(looked):,} of {len(looked):,}, so {len(looked) - sum(looked):,} times the database was asked"]
    if booked := Counter(line["database"] for line in log if line["event"] == "began"):
        text += ["", "Transactions: " + ", ".join(f"{count:,} in {database}" for database, count in sorted(booked.items()))]
    if read := [line for line in log if line["event"] == "read"]:
        where = Counter(line.get("why", "replica") for line in read)
        text += ["", f"Lists read from the replica: {where.pop('replica', 0):,} of {len(read):,}. From the main one: "
                 + (", ".join(f"{count:,} ({why})" for why, count in where.most_common()) or "none")]
    if ready := [line["ready"] for line in log if line["event"] == "views"]:
        text += ["", f"Lists that the views had ready: {sum(ready):,} of {len(ready):,}"]
    for title, some in [("The slowest", sorted(ended, key=lambda end: -end[1]["ms"])[:5]),
                        ("The last that broke", [end for end in ended if end[1]["status"] >= 500][-5:])]:
        text += ["", f"{title}:"] + [f"  {line['id']}  {line['status']} {line['ms']:>9,.1f} ms  {what}" for what, line in some]
    return "\n".join(text)


def main() -> None:
    *paths, id = sys.argv[1:] or sys.exit(__doc__)
    if not A_REQUEST_ID.fullmatch(id):
        paths, id = [*paths, id], None
    log = sorted((line for path in paths for line in read(Path(path))), key=lambda line: line.get("at", ""))
    print(explain(log, id) if id else summary(log))


if __name__ == "__main__":
    main()
