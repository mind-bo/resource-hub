# Challenge 6 — Caching

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,874 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-05-sqlite`. Next: `challenge-07-pagination`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

The program is correct now, and slow. Before we speed anything up, we measure. The first thing you write in this challenge is `browse.py`: it fills a file with 1,000 items that were each lent ten times, starts `python main.py` on it, and lets invented people click around. First one person, who clicks again as soon as an answer arrives. This is Challenge 5:

```
1 people, 1000 items with 10 past loans, a change every 10 s. 111 answers in 30 s
Still waiting when we stopped: 1
milliseconds        count   median      95%
(a change)              2     14.9     18.1
a popular search       19    385.0    485.8
a rare search           4    376.9    383.3
all items              32    387.1   3665.7
an item page           56      2.2      3.1
```

The **median** is the middle value: half the answers were faster. **95%** means that 95 of 100 answers were at least as fast as this. The PRD wants 95% of searches under 300 ms (QR-03), with 100 times as many items as here.

Now 20 people, who read for about two seconds between clicks. In 60 seconds they got 26 answers, and all of them were item pages. **No search was ever answered**, and after a minute all 20 people were still waiting.

Why? A search opens the desk of every item, and that takes nearly all of the 0.38 seconds. Searches that overlap make each other worse. Python runs one thread at a time, and every small read from SQLite is a moment at which the threads change places. Without the web in between, one search took 0.37 seconds, two at once took 4, and four at once took 43. Your numbers will differ, the shape should not.

And it is mostly the same work again. Everybody opens the Explore page first, and everybody gets the same thousand lines.

## Product

No new command, no new screen, no new route. Explore, search and item pages answer faster when somebody has asked for the same thing a moment ago. The page does not say how old a result is. Whoever books from an old one reads the refusal, with the next free time.

### The strict rules

**An old answer may be shown, and it never decides (BR-14).** Reserving, approving and handing over load the item from the file, as before. Whoever books from an old result gets the refusal we have had since Challenge 3, with the next free time.

| What you look at | How old can it be? |
|---|---|
| Any change that was saved, by anyone | not old at all: whoever asks after the change was answered sees it |
| A stranger's item page, or a search, after a deadline has passed | less than 5 seconds |
| An item you own, or have ever asked for | never old |
| My borrowing, My equipment, Incoming requests, Notifications, Activity | never old |

The PRD allows more than that: "Search may be a few seconds out of date". Five seconds is a choice made here. It fits the target that Challenge 11 must meet later, a change shows in search in under 5 seconds (QR-05).

**One person's view is never given to another.** A pickup address, a pickup code, or the name of a borrower must not appear on the page of someone who is not part of it, however the pages are reused.

### What this delivers

BR-14 for search results, and the exception row "Search shows a slot that has just gone". It is also the first step toward QR-03, which the PRD gives to Challenges 6 to 8. This challenge does not reach it.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben, Ana and Cal use browsers that send HTTP requests to the ResourceHub process, as before. Ben borrows EQ-1001 now. His thread takes the turn to write, the desk is loaded from the file and saved in one commit, and after that the cache is told that EQ-1001 has changed. Ana opens the page of EQ-1001, which she owns, so her answer always comes from a desk loaded from the file, with her pickup address in it. Cal searches for what is available now. His thread asks a new part called Recent, which holds only what anyone may see: item pages by code and search results by filters, each with the moment it was made, for 5 seconds at most. If the answer is not kept there, the thread looks at the items and keeps the result. The database file, the sweep, the web folder and the clock are carried over.](./diagram.png)

#### Data

A **cache** is a second copy of something, kept where it can be reached faster than the original. Ours is a dictionary in the memory of the process. It is allowed to be old, to be incomplete, and to vanish. The file stays the only truth.

What is worth keeping? Something that is asked for often, slow to make, and the same for many people. The last point needs work, because two people never see quite the same thing:

| Part of the answer | Differs by person? | So |
|---|---|---|
| name, category, state, calendar, next free time | no | keep it |
| `mine` on a search line, and "nearby first" | yes | keep the owner's ID beside the line, and work out both for each person |
| pickup address, pickup code, the reservation behind "taken" | yes, and it is private | never keep it |

There are three ways to deal with the private part:

| Way | For | Against |
|---|---|---|
| One entry per person and page | simple | 100 visitors of one drill make 100 entries, each used about once; private data lies in memory for everyone |
| Keep everything, and remove the private part for each person | one entry | one forgotten field is a leak |
| **Keep only what a stranger may see**; whoever is part of the item reads the file (our choice) | nothing private is in the cache, so nothing private can leak | the owner and the borrowers of an item get no speed on that page |

The last one is also what the final architecture describes. There, every read may be a few seconds behind, except one: a member's own changes are read from the truth.

So the cache has two dictionaries, together called `Recent`:

```
pages      "EQ-1002"                                  -> 10:00:01, the page a stranger gets
searches   ("drill", None, "", None, None, False)     -> 10:00:03, [("M-101", {...}), ("M-104", {...})]
```

The left side is the **key**. It must hold everything that changes the answer, and nothing that does not. The key of a search has all six filters, with capitals removed, because `Drill` and `drill` find the same. It does not have the person.

#### Process

One read of the cache:

1. Cal's thread builds the key and looks into the dictionary.
2. If there is an answer less than five seconds old, that is a **hit**. The thread adds what is personal and sends it. No desk is opened.
3. If not, that is a **miss**. The thread waits for its turn to make an answer, and looks once more: perhaps someone made it while it waited.
4. If it is still missing, the thread notes the time and how many changes there have been, opens the desks as in Challenge 5, and keeps the result.

A kept answer goes out of date in two ways, and each needs its own cure.

**Something was saved.** Right after a commit that changed an item, the thread that committed removes the item's page and *all* search results. All of them, because the drill may just have entered or left any of them. Finding out which is harder than asking again. Only then does the answer to the change leave. So when Ben reads "Confirmed", no old copy is left, and his next click shows the new state.

**Time passed.** At 2:30 PM the drill becomes free, because Ben did not collect it. Nobody saved anything, so nobody removes anything. "Available now", the next free time and every deadline change like this. That is what the five seconds are for. This is called a **time to live**. It is a promise about the worst case.

Could we use only one of them? Only removing would leave the 2:30 PM case wrong until the next commit. Only running out would show Ana her own new item after five seconds, and she would list it twice.

**The slow reader.** Removing has a gap, and it is the main idea of this challenge:

![A time axis with three parts. In the first, the fault: Dee searches and her thread reads that the drill is free, but it is slow. Ben borrows the drill, commits, and every kept search is removed. Then Dee's thread finishes and puts what it read into the cache. Cal searches after that and is told that the drill is free, although the file says it is taken. In the second part, the cure: the cache counts changes. Dee's thread began at 7 and finds 8 when it is done, so it keeps nothing. Cal's search finds nothing kept, reads the file, and gets a list without the drill. In the third part: whichever list Cal has on his screen, his booking loads the drill from the file in one transaction and is refused with the next free time.](./concept.png)

Dee read before the commit and stored after the removal. This is Challenge 3's "check, then change" with a gap in between, only that the check is now a slow read. The cure is a number. `changes` goes up with every removal. A thread remembers it before reading, and keeps its answer only if it is still the same. Dee still gets her own answer. She asked before Ben's commit, so for her it was true.

**Many misses at the same moment.** Whenever the Explore page runs out, all 20 people may miss together. Without care they would start 20 searches, and the Problem section shows how that ends. So **one thread makes, and the others wait**. They then find the answer it kept. This crowd is called a **cache stampede**.

We let one search at a time run, even when two people ask for *different* things. That sounds wasteful. But one after the other took 0.7 seconds here, and both at once took 4.

**Everything else is as before.** The sweep still opens each item every 10 seconds. If that changes nothing, nothing is removed.

#### Infrastructure

Nothing new. The same machine, process and file.

```
                 ┌──────────────────────────────────────────────────────────┐
                 │                    Your Machine + OS                     │
   Ana           │  ┌─────────────┐          ┌───────────────────────────┐  │
    O  ◄───────► │  │ browser     │◄──┐      │ ResourceHub process       │  │
   /|\           │  └─────────────┘   │ HTTP │ (python main.py)          │  │
   Ben           │  ┌─────────────┐   ├─────►│                           │  │
    O  ◄───────► │  │ browser     │◄──┤:8000 │ look ──► Recent (memory)  │  │
   /|\           │  └─────────────┘   │      │  │ miss                   │  │
   Cal           │  ┌─────────────┐   │      │  ▼                        │  │
    O  ◄───────► │  │ browser     │◄──┘      │ Catalog ◄── every change  │  │
   /|\           │  └─────────────┘          └───────┬───────────▲───────┘  │
                 │                            writes │           │ rows     │
                 │                            ┌──────▼───────────┴───────┐  │
                 │                            │ disk: demo.db and its WAL│  │
                 │                            └──────────────────────────┘  │
                 └──────────────────────────────────────────────────────────┘
```

This challenge grows **data**, by a second copy that may be old. **Process** gets one new step after each commit, and no new thread. **Infrastructure** does not grow, and the file's schema does not change, so a file from Challenge 5 works as it is.

### Compile-Time — How to Implement It

The run-time asks these things of the code:

1. A dictionary that forgets what changed, what is old, and what is too much.
2. A call after every commit that changed an item.
3. Two routes that ask the cache first, and add the personal part afterwards.
4. A way to measure, before and after.

#### The model: `Entry`

```python
@dataclass(frozen=True)
class Entry:
    made_at: datetime           # when we began to read the file, so never later than what the answer shows
    answer: Any
```

Why the beginning, and not the end? A search that takes two seconds is already two seconds old when it is done.

#### The library: `Cache`

New file `cache.py`. This is the whole class, apart from `forget_all`, which clears the dictionary in the same way:

```python
class Cache:
    """A dictionary of answers that forgets: what has changed, what is old, and what is too much."""

    def __init__(self, clock: Clock, limit: int):
        self.clock = clock
        self.limit = limit
        self.entries: dict[Hashable, Entry] = {}        # oldest first
        self.changes = 0                    # how often something was forgotten because it had changed
        self.lock = threading.Lock()        # for the three above, held for a moment
        self.turn = threading.Lock()        # one thread makes an answer, the others wait for it

    def get(self, key: Hashable, make: Callable[[], Any]) -> Any:
        """The answer kept under this key. If there is none, make it and keep it."""
        if found := self._find(key):
            return found.answer
        with self.turn:
            if found := self._find(key):            # someone else made it while we waited
                return found.answer
            changes, made_at = self.changes, self.clock.now()
            answer = make()                         # reads the file, and takes its time
            self._keep(key, Entry(made_at, answer), changes)
            return answer

    def forget(self, key: Hashable) -> None:
        with self.lock:
            self.changes += 1
            self.entries.pop(key, None)

    def _find(self, key: Hashable) -> Entry | None:
        now = self.clock.now()
        with self.lock:
            entry = self.entries.get(key)
        return entry if entry and entry.made_at <= now < entry.made_at + KEEP_FOR else None

    def _keep(self, key: Hashable, entry: Entry, changes: int) -> None:
        with self.lock:
            if self.changes != changes:
                return                              # it was read before a change, so it may be old already
            self.entries.pop(key, None)             # so that a new entry goes to the end
            self.entries[key] = entry
            if len(self.entries) > self.limit:
                del self.entries[next(iter(self.entries))]          # the oldest
```

Things worth noticing:

1. **Two locks, for two lengths of time.** `turn` is held while an answer is made, up to seconds. `lock` is held for one look into the dictionary. A hit takes only `lock`, so it never waits for a search that is being made.
2. **The order of the two lines in `get` matters.** `changes` is read *before* `make()` begins. Read afterwards, it would always match.
3. **Waiting is safe.** Suppose Cal arrives after Ben's commit, while Dee's old search is still running. He waits for the turn. Dee keeps nothing, so he finds nothing, and makes his own. He never gets what was read before he asked.
4. **`changes` counts for the whole cache, not per key.** A change to the tent can stop the drill's page from being kept. That costs a repeated read of one item. A count per item would avoid it, and would be a second dictionary that must be kept small.
5. **The clock is the product's `Clock`.** `TestClock` can make an answer five seconds old in a test. In the demo the clock stands still, so there an answer goes away only through a change or through `wait`. If the clock is set back, an entry from "the future" is not used either.
6. **An error is not kept.** If `make` raises, nothing is stored. An item that does not exist yet may exist in a second.
7. **`make` is a function**, as in Challenge 4's `once`. The cache knows nothing of items or people.

**Why a limit?** Every different search is a new entry, and anyone can type new ones all day. When the limit is reached, the oldest entry goes. Many caches remove what was not *used* for the longest time instead (LRU, least recently used). With five seconds to live, the oldest entry is about to run out anyway, and a Python dictionary already remembers in which order entries came.

The limits are 50 searches and 1,000 pages (choices made here). A page takes about 3 KB of memory, and a list of 1,000 items about 1 MB. So the worst case is about 50 MB. The number of entries is a rough measure when one can be 300 times as big as another. Once lists come in pages, that problem is gone.

#### The library: `Recent`

```python
class Recent:
    """What anyone may see: item pages by item code, search results by filters. Nothing about one person."""

    def __init__(self, clock: Clock):
        self.pages = Cache(clock, limit=1000)
        self.searches = Cache(clock, limit=50)

    def item_changed(self, code: str) -> None:
        """An item can enter or leave any search result, so all of them go."""
        self.pages.forget(code)
        self.searches.forget_all()
```

Two caches, because they lose their entries differently, and because a page should not wait while a search is made.

#### What changes in `Catalog`

`Catalog` gets one more function to call, `changed`, next to `tell`. Everybody changes an item through `desk`, so this is the only place, besides `list_item`, that must remember it:

```python
            after = storage.rows_of(desk)
            storage.save(db, item_id, before, after)
        if after != before:                 # the commit is done, and nobody has been answered yet
            self.changed(display_code)
```

The `if` stands *outside* the `with` block. Inside, the commit would still be to come: another thread could read the old state after the removal, and keep it with a correct count. `after != before` is what keeps the sweep from emptying the cache every 10 seconds.

The desk itself does not change at all, and `look` and `desk` do not know that there is a cache.

#### What changes in `api.py`

An item page asks the file first whether this person is part of the item:

```python
    @app.get("/api/items/{code}")
    def item(who: Who, code: str) -> dict:
        def page(reader: str) -> dict:
            with catalog.look(code) as desk:
                return show.details(desk, reader)

        if catalog.is_part_of(code, who):
            return page(who)                # their own records come from the file, and are never kept
        return recent.pages.get(code, lambda: page(STRANGER))
```

`STRANGER` is the text `"nobody"`, which is no member's ID. So the page for everyone is drawn by the same `details` that has decided since Challenge 4 who sees what. We wrote no second list of private fields, which someone would have to keep up to date. `is_part_of` is one SELECT: does this member own the item, or is there any reservation of theirs on it? It took 0.003 ms.

The search keeps its function `fits`. Only the end is different:

```python
        def look(desk: LendingDesk) -> tuple[str, dict] | None:
            return (desk.item.owner_id, show.item(desk, STRANGER)) if fits(desk) else None

        filters = name.casefold(), category, area.casefold(), start, end, available_now     # not who
        found = recent.searches.get(filters, lambda: each_desk(look))
        lines = [line | {"mine": owner == who} for owner, line in found]        # new lines: the kept ones stay as they are
        near = members.get(who).general_area.casefold()
        return sorted(lines, key=lambda line: line["general_area"].casefold() != near)      # nearby first
```

Things worth noticing:

1. **A kept answer belongs to everybody, so nobody may change it.** `line | {...}` makes a new dictionary. Writing `line["mine"] = True` would tell the next person that Ana's drill is theirs.
2. **The other lists are not cached.** My borrowing or Incoming requests are asked for by one person, and must be right at once. They still open every item.
3. **A name is on the page too.** If Ana changes her profile, no item changes, so `edit_profile` calls `recent.pages.forget_all()`. Whenever something new appears on a page, ask who removes it when it changes. If you forget one, the five seconds limit the damage.

#### The tool: `browse.py`

It must run in the Challenge 5 folder as well, so it uses only what exists there: `python main.py --file ... --port 8001` as a separate process, and `http.client` with one open connection per person. Two parts deserve care.

**Filling the file.** Thousands of past loans through HTTP would take minutes. But a `LendingDesk` needs no server. For each item, make one with a `TestClock` in the past, let it lend and take back ten times, and save it once:

```python
            for _ in range(loans):
                r = desk.borrow_now(borrower, clock.now() + timedelta(hours=3))
                desk.hand_over(owner, r.id, r.pickup_code, "Good")
                clock.advance(timedelta(hours=2))
                desk.acknowledge_return(owner)
                desk.inspect(owner, passed=True, notes="Good")
                clock.advance(timedelta(hours=22))
            desk.told = len(desk.activity)              # nobody needs a notice about these
            storage.save(db, 1001 + n, {}, storage.rows_of(desk))
```

**Clicking like people.** The mix decides the result, so say what it is. Ours is 25% the Explore page without filters, 20% one of three popular searches, 5% a search that nobody else makes, and 50% item pages, some of them much more popular than others. The mix is invented. The last group of searches is there to keep us honest: a cache cannot help it.

### Build order

1. Copy `challenge-5-lending-desk` to `challenge-6-lending-desk` and run its tests. Write `browse.py`, and write down what it says about the old program.
2. Write `Cache`, and test it alone with a `TestClock`: hit, removal, five seconds, the limit, an error.
3. Write the slow reader as a test. Take the count out, see it fail, and put it back. Do the same with 40 threads and the second look inside `turn`.
4. Add `Recent`, and call `changed` in `Catalog.desk` and `Catalog.list_item`. Test that a sweep that changes nothing removes nothing.
5. Put the cache into the two routes. Now compare the program with a second one on the same file that has no cache.
6. Switch the removal off, and let people race for items from results that never change.
7. Run `browse.py` again.

## Run It

First the exception row, by hand:

```bash
cd solution
python main.py --demo
```

Let Ana open a window for the drill, today (Friday, January 8) from 10:00 AM to 6:00 PM. Open Explore as Cal in one browser, press "Available now", and leave the page open: there is the drill. As Ben, in another browser, borrow it with "Borrow now" until 12:00 PM: `R-1 is Confirmed.` Cal's screen is out of date now. No cache is needed for that, a screen that stays open is enough. Let Cal follow the drill to "Reserve", and fill in "Borrow now" until 12:00 PM as well. The page asks the file while he is still choosing, and says "That time is not free." If he presses "Borrow now" all the same, the server decides:

```
The slot is taken for part of that time. The next free time is Fri, Jan 8, 2027, 12:30 PM to 2:30 PM.
```

If Cal searches again, the drill is gone from the list at once. Now let each of the three open its page. This is what the server sends them for the same `GET /api/items/EQ-1001`:

| | Ana | Ben | Cal |
|---|---|---|---|
| Pickup address | yes | yes, with `R-1` | no |
| Code `4821` | no | yes | no |
| Calendar, 10:00 AM to 12:30 PM | taken, `R-1` | taken, `R-1` | taken |
| Comes from | the file | the file | the cache, from the second visit on |

Now the measurement:

```
$ python browse.py --people 1 --pause 0
1 people, 1000 items with 10 past loans, a change every 10 s. 687 answers in 30 s
Still waiting when we stopped: 0
milliseconds        count   median      95%
(a change)              2     15.1     18.4
a popular search      124      1.8    382.6
a rare search          31    376.8   1932.0
all items             190      4.9      8.2
an item page          342      1.8      2.4
```

And 20 people, `python browse.py --seconds 60`, before and after:

| 20 people, 60 s, a change every 10 s | Challenge 5: answers | median | 95% | Challenge 6: answers | median | 95% |
|---|---|---|---|---|---|---|
| all items | 0 | | | 136 | 9 ms | 2,504 ms |
| a popular search | 0 | | | 100 | 5 ms | 2,214 ms |
| a rare search | 0 | | | 22 | 593 ms | 2,686 ms |
| an item page | 26 | 194 ms | 318 ms | 280 | 8 ms | 17 ms |

(Python 3.13 on 4 cores, 1,000 items with 10 past loans each. The table compares one run of each program. In a second run of the new one, the medians were about the same, and the slowest 5% of "all items" began at 3.6 seconds.)

Read the 95% column before you are pleased. **Most searches are now fast, and the slowest still take over 2 seconds.** Those are the misses, and they are slow because a search still opens every item. They are slowest while the sweep is opening every item too. QR-03 looks at exactly this column, so it is not met.

Two more runs show where the limits are:

- **A long history.** With 20 items that were lent 500 times each, one person's item page went from 61 ms to 1.2 ms (medians).
- **A change every second.** With 20 people again, the median of "all items" is 2.6 seconds, because every change removes all searches, often before the next one is finished. A cache works when there is much more looking than changing. In a neighborhood that is so. It would not be with 100,000 items and their owners.

## Done When

The PRD's check is: **browsing is measurably faster, and an out-of-date result never leads to a wrong booking.** The first half is the table above. A test also counts: after one search, four more people who ask for the same open no desk at all.

For the second half, the test takes the worst cache there could be. `NeverForgets` ignores every change, and the clock stands still, so its answers stay for good:

| Test | Expects |
|---|---|
| 20 people book 50 items at once, over HTTP, from a result that always says "all free" | each item confirmed once, 950 refusals, each with the next free time |
| Six threads book random slots from results made before the first booking | no two Confirmed reservations of an item overlap, buffer included (BR-04) |
| The exception row "Search shows a slot that has just gone" | Cal's result still shows the drill; reserving it is refused |

And the cache itself:

| Area | Test |
|---|---|
| Compared with no cache | 1,000 random commands, waits and sweeps, with six random readers after each. A second program without a cache reads the same file, with its clock set to earlier moments. Every cached answer equals the file's answer at a moment less than 5 seconds ago and not before the last change. For people who are part of the item, it equals the answer now |
| Nothing private | after each of these steps, the text of everything kept contains no address, code, email, borrower, record ID or account; a stranger who opens the page after Ana and Ben reads nothing of theirs |
| Slow reader | a reader is stopped between reading and keeping, while a commit comes: the next reader gets the new state, and so does one who was already waiting |
| Many readers | an owner saves 300 numbered changes while 4 people read: nobody who asks after change *n* was answered reads a smaller number |
| Stampede | 40 threads miss at once: the answer is made once |
| Time | Ben's pickup deadline passes, and nothing is saved: he sees it at once, a stranger after 5 seconds |
| Own changes | a new item, a cancelled reservation and a new profile name show at once, with a clock that stands still |
| "Now" on a kept page | the page says 10:00:57, and it is 10:01:01 already: "Borrow now" asks from 10:02 on, and the free drill is called free |

**The tests must be able to fail.** With `PutsBack`, a cache that ignores the count, the slow reader's old copy comes back, and the test of 300 changes found 65 old answers in one run. If the page kept for everyone is drawn for the owner instead of a stranger, the test of private words finds the address and Ben's name.

**Every earlier test still passes**, and none had to be adapted.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). The table with times before and after is a measurement with `browse.py`, and it is not part of the saved run.

## What's Missing

- **The first visit and the rare search.** Both cost as much as before, and a search over 100,000 items would need more than half a minute. The database has to narrow the search, so that a miss is cheap. Challenge 7.
- **My borrowing, My equipment, Incoming requests and Activity** open every item for one person, and several at once slow each other down as searches did. Challenge 7.
- **The sweep** still opens every item every 10 seconds, and it makes the slowest searches slower. Challenge 7 lets the file say which items are due.
- **Seeing it.** How many reads were hits? Which request was the slow one? We can only guess from outside. Challenge 8.
- **A second program.** The cache hears only of commits made in its own process. A second program on the same file, or a change made with `sqlite3` by hand, is noticed after five seconds. Bookings stay right. Challenge 9 runs two copies, and Challenge 11 gives all copies one shared cache.
- **Someone who asks for thousands of different things** keeps the searches busy and pushes popular answers out. Limits on excessive requests come with Challenge 11.

The open points of earlier challenges stay open, such as a forgotten password.

## Notes

- **Measure first.** We would have guessed that one search is slow. We would not have guessed that four at once are a hundred times slower than one. The measurement decided the design: one search at a time matters as much as the cache.
- **A cache makes the usual case fast, not the worst one.** The median shows the hits, the 95% shows the misses. If the misses are too slow, more cache is the wrong answer.
- **Remove for what changes, let run out for what you cannot hear.** The time to live is also a net under every removal you forgot.
- **Remove, do not update.** The thread that commits could put the new page into the cache itself. Then two commits could put their pages there in the wrong order. A removed entry is never wrong.
- **What you never keep, you cannot leak.** The privacy of the cache follows from one line, `page(STRANGER)`, and not from the care of whoever changes it next.
- **Correct first was worth it.** The rule "only the transaction decides" is from Challenge 5. Because of it, a broken cache is a nuisance here. If `desk` had used the cache, every fault in this page would have been a double booking.

### Two other ways we did not take

| Way | What it would buy | Why not now |
|---|---|---|
| Keep each item once, and make every search from the kept items | a change removes one item and no search; rare searches become fast too | the whole catalog must fit into memory; Challenge 7 gets rare searches from an index instead |
| Leave searches in place after a commit, and let them only run out | the cache survives frequent changes | members would not see their own changes at once. One could remember who changed something and send only them to the file, which is what Challenge 12 needs |

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `Recent`, a dictionary in the process | Shared cache (Redis), one for all app copies | 11 |
| The commit's own thread removes the entries | the same in the shared cache, for all copies | 11 |
| `is_part_of`, then the file | Own recent changes, read from the item shards and not from a copy | 12, 13 |
| A miss opens every desk | a query that reads one page of results, then read replicas and read views | 7, 12, 17 |
| `browse.py`, a tool you start by hand | measurements the running program makes itself | 8 |
| `limit`, against too many entries | Limits on excessive requests | 11 |
