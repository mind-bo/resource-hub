# Challenge 20 — Consensus (Raft walkthrough)

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 40 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-19-leader-election`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

In Challenge 19, two announcers wanted to be the leader, and one row in the database `people` decided. That works as long as `people` is there. If its machine is gone, nobody can be chosen.

"Then keep the row on two machines!" We try it. Machine `one` has the row, `two` has a copy. One evening `two` hears nothing from `one` any more. What happened?

- `one` is dead. Then `two` must decide now, or nobody does.
- Only the cable between them is broken, and `one` goes on deciding. Then `two` must not decide, or we have two rows with different names in them.

From where `two` stands, both look the same: no answer. You know this from the last page: you cannot tell "dead" from "cut off". With two machines, this has no solution. Either both may decide alone, and then they can contradict each other. Or neither may, and then one broken machine stops both.

With **three** machines it can be solved. This page shows how, with a small program that you can take apart. The question has a name, **consensus**: several machines agree on something, and stay agreed, although some of them stop, sleep, or cannot be reached. The way we do it is called **Raft**. It was published in 2014 by Diego Ongaro and John Ousterhout, with the aim of being understandable. All rules here follow figure 2 of their paper, "In Search of an Understandable Consensus Algorithm".

## Product

This is a program of its own, and not a part of the product. The product of Challenge 19 stays as it is, and members see no difference. Three machines, `one`, `two` and `three`, keep one common **log**, a list of short lines to which you can only add at the end. We write into it what `people` had to know before: who leads the announcers.

| Command | What it does |
|---|---|
| `docker compose exec one python say.py "announcer-a leads"` | asks for a new line, beginning at machine `one` |
| the same with `--key 6b3ba643` | asks again for a line whose answer you did not get |
| `... python say.py --log` | the log as this machine knows it |
| `... python say.py --who` | what each machine believes about itself |
| `python simulate.py` | thousands of invented evenings on which everything breaks |

### The strict rules

1. **A line that was called "agreed" stays**, in its place, with its text. It does not matter which one of the three machines stops afterwards.
2. **No two machines ever call different lines agreed** at the same place.
3. **One machine alone decides nothing**, whatever it believes about itself.
4. **Two of three are enough** to go on. The third may be off, asleep or cut off, and catches up when it is back.
5. **The same wish is one line**, however often you ask with the same key.
6. When there is no majority in time, the answer is `Not known. No majority answered in time, but the line may still be agreed later.` It is not "no".

### What this delivers

No FR, BR or exception of the PRD: "These two challenges explore how machines agree. They add no new requirements, and members see no difference." It is the second half of milestone **M6, Coordination**, "Both demonstrations work, as an optional extension".

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Three containers, each with the rules in raft.py, a timer, and a disk of its own. Container one, in red, is cut off by docker network disconnect. It still believes that it leads in term 1 and has a line 3, announcer-b leads, which reaches nobody. You asked it for this line, and it said: Not known, no majority answered in time. Below the cut, container two leads in term 2, and container three follows. You ask two for the line announcer-c leads. Two saves it, sends three a Copy with term 2, the line before, the new line, and that lines up to 3 are agreed. Three saves it and answers Copied, yes, up to line 4. Two of three have it, so it is agreed, and you hear: Agreed, it is line 4. A box says: in each machine first decide, then save term, vote and lines, only then speak. And: any two majorities share a machine, so the next leader has every agreed line, and a machine alone can neither lead a new term nor add an agreed line.](./diagram.png)

Each container stands for a machine. Everything runs on your own computer, and separate machines were not tested.

#### Data

Each machine keeps three things on its disk: the newest **term** it has heard of, its **vote** in this term, and its **log**. Each line of the log carries the term of the leader who wrote it first. The word "term" means what it meant in Challenge 19: the first leadership is term 1, the next one is term 2, and it never goes down. A machine also knows some things that it may forget, because it learns them again: whether it leads, and up to which line the log is agreed.

#### Process

We build it up from one idea.

**A majority.** Of three machines, two are a **majority**, more than half. The whole trick is this: *two majorities of the same group always share a machine.* `one` and `two`, `two` and `three`, `one` and `three`: take any two of these pairs, and somebody is in both. So whatever a majority has decided, at least one machine in the next majority knows it. There cannot be two majorities at the same time that know nothing of each other. Three machines survive the loss of one, and five the loss of two. Four are no better than three, because they need three for a majority.

**One leader for each term.** If all three took lines, they would have to agree on the order each time. So one of them leads, all new lines go through it, and the others copy. It is chosen by a vote:

1. The leader says "I am still here" ten times a second. The others are **followers**.
2. A follower that has heard nothing for 1 to 2 seconds becomes a **candidate**. It adds one to its term, votes for itself, and asks the others for their vote.
3. Each machine has *one* vote for each term. It gives it to the first who asks, and writes that down. (One condition comes below.)
4. With two votes of three, the candidate leads. Two leaders in one term would need two majorities, and the shared machine would have voted twice.
5. Whoever meets a higher term than its own takes over that term and becomes a follower. This is how an old leader finds out that it is one.

*What if two stand at the same moment, and each votes for itself?* Then nobody gets two votes, and they try again. The time to wait is chosen by chance each time, so soon one of them is first.

**When is a line agreed?** The leader writes the line into its own log, and sends it to the others. As soon as it knows that a majority has the line on its disk, the line is **agreed**. (The paper says *committed*.) Only now does the leader answer you. With its next message, the followers hear how far the log is agreed.

![Four panels, each with the logs of one, two and three as rows of squares. Panel 1, all three talk to each other: one leads in term 1, and all have the line "begins" and the line "a leads", both of term 1, green for agreed. Panel 2, the network is cut: one is alone, still leads in term 1 and has a third line, "b leads", red and dashed, because nobody else has it. Two leads in term 2, and two and three both have the lines "begins" and "c leads" of term 2, agreed. Panel 3, the network is whole again: two sends its lines 3 and 4, which come after line 2. One stops leading. Its line 2 fits, its line 3 does not. Panel 4: one has cut off its line 3 and taken those of two, and all three logs are the same. Below: why can the next leader not be somebody without line 4? It needs the vote of two or three, both have line 4 of term 2, and refuse a log that is behind.](./concept.png)

**How logs become the same.** With new lines, the leader also names the line before them: "after line 2, which is of term 1, comes this". The follower looks whether it has that line, from the same term.

- Yes: then everything before it is the same, too, because this check was made for each earlier line when it came. What the follower has *after* it, and what is of another term, is cut off and replaced.
- No: then it says so. The leader goes back by one line and tries again, until they meet.

A follower can lose lines in this way, such as "b leads" in the picture. But nobody was ever told that this line is agreed.

**Who may not lead.** A leader never cuts its own log, it only makes the others like itself. So a machine that has missed something agreed must never become the leader. Therefore a machine refuses its vote to a candidate **whose log is behind its own**: the last line is of an older term, or of the same term and the log is shorter. An agreed line is on two of three machines, a new leader needs two of three votes, and the shared machine says no to anyone who does not have it.

**One trap is left.** The authors needed a figure of its own for it, figure 8. Here it is with three machines instead of their five, and we look only at line 1:

```
              one        two        three
term 2        x (2)      -          -          one leads, writes x, and stops before anybody has it
term 3        x (2)      -          y (3)      three leads, with the vote of two. It writes y, and stops too
term 4        x (2)      x (2)      y (3)      one is back, leads with the vote of two, and copies x to two
```

Now `x` is on two of three machines. Is it agreed? If `one` says yes and stops, `three` can come back and stand for term 5. Its log ends in term 3, that of `two` in term 2. So `two` votes for it, and `three` replaces `x` by `y`. An "agreed" line is gone!

So **a leader counts only lines of its own term**. If it has a line of term 4 on a majority, `three` cannot win any more, and all lines before it are agreed with it. And because nobody may ask for a line for hours, each leader begins with an empty line of its own. You will see it in the log as `(the leader begins)`.

**Save before you speak.** A machine that votes, dies, and has forgotten its vote will vote again. So term, vote and lines must be on the disk *before* the answer goes out. You know this from Challenge 5, "save first, then speak". There it kept a promise to Ben, here it keeps one to the other machines.

#### Infrastructure

```
   ┌─────────────────────────────────── network agree_default ─────────────────────────────────┐
   │   ┌────────────────────┐        ┌────────────────────┐        ┌────────────────────┐      │
   │   │ container one      │        │ container two      │        │ container three    │      │
   │   │  machine.py :7000  │◄──────►│  machine.py :7000  │◄──────►│  machine.py :7000  │      │
   │   │  raft.py  say.py   │        │  raft.py  say.py   │        │  raft.py  say.py   │      │
   │   └─────────┬──────────┘        └─────────┬──────────┘        └─────────┬──────────┘      │
   │             │     ▲                       │                             │     ▲           │
   │             │     └───────────────────────┼─────────────────────────────┼─────┘           │
   └─────────────┼─────────────────────────────┼─────────────────────────────┼─────────────────┘
                 ▼                             ▼                             ▼
            one-data                      two-data                      three-data
```

**Data**, **process** and **infrastructure** all begin from zero here: three processes of the same program in three containers, each with its own volume. Three is the smallest number with a majority that survives a loss. No port is published, because you talk to a machine from inside. The product's 20 containers did not grow.

### Compile-Time — How to Implement It

The run-time asks for rules that are right on every bad evening, and you can only try bad evenings if you can invent them. So we cut as in Challenge 0, where the desk did not know the time: the rules know nothing of network, disk and clock. `raft.py` is pure, about 185 lines. `machine.py` puts it into the world, and `say.py` is for people, together about 215 more. `simulate.py` puts the same rules into an invented world. Only the standard library is used.

#### The model: `Line` and the messages

```python
@dataclass(frozen=True)
class Line:
    term: int                   # of the leader who wrote it first. It never changes
    text: str = ""              # empty: the first line of each leader
    key: str = ""               # the request key, made by whoever asked


START = Line(0)                 # line 0 is the same on every machine, so each line has one before it
```

There are four messages, each with the `term` and the name of its `sender`. If you read the paper, these are the words:

| Here | In the paper | What it says |
|---|---|---|
| `AskVote(last, last_term)`, `Vote(yes)` | RequestVote, and its answer | "My log ends with this line. Do you vote for me?" |
| `Copy(before, before_term, lines, agreed)`, `Copied(yes, number)` | AppendEntries, and its answer | "After this line come these. So far it is agreed." Without lines, it is the "I am still here" |
| `agreed`, `next`, `match` | commitIndex, nextIndex, matchIndex | up to here it is agreed; the next line for this follower; up to here its log is surely the same as mine |

#### `raft.py`: the rules of one machine

There are three things that can happen to a machine: a tick of its timer, a line from outside, and a message. Each method returns what the machine wants to send, and to whom.

```python
    def receive(self, m: Message) -> Post:
        if m.term > self.term:                          # there is a newer term than mine, so I am out of date
            self.term, self.vote = m.term, ""
            self.role, self.leader = Role.FOLLOWER, ""
        match m:
            case AskVote():
                return self._vote(m)
            case Copy():
                return self._copy(m)
            case Vote() if m.term == self.term and self.role is Role.CANDIDATE:
                return self._count(m)
            case Copied() if m.term == self.term and self.role is Role.LEADER:
                return self._note(m)
        return []                                       # an answer from an earlier term says nothing about this one
```

The vote is one comparison. Python compares two tuples like words in a dictionary, first by the term, and only if they are equal by the length:

```python
    def _vote(self, m: AskVote) -> Post:
        yes = m.term == self.term and self.vote in ("", m.sender) and self._is_not_behind(m)
        if yes:
            self.vote, self.wait = m.sender, self.patience()
        return [(m.sender, Vote(self.term, self.name, yes))]

    def _is_not_behind(self, m: AskVote) -> bool:
        """Its log ends in a newer term than mine, or in the same term and is at least as long."""
        return (m.last_term, m.last) >= (self.log[-1].term, len(self.log) - 1)
```

This is how a follower takes lines:

```python
    def _copy(self, m: Copy) -> Post:
        if m.term < self.term:                          # from an old leader. My term in the answer tells it so
            return [(m.sender, Copied(self.term, self.name, False, m.before))]
        self.role, self.leader, self.wait = Role.FOLLOWER, m.sender, self.patience()
        if not self._fits(m):
            return [(m.sender, Copied(self.term, self.name, False, m.before))]
        for n, line in enumerate(m.lines, m.before + 1):
            if n < len(self.log) and self.log[n].term != line.term:
                del self.log[n:]                        # from a leader who never got a majority for it
            if n == len(self.log):
                self.log.append(line)
        same = m.before + len(m.lines)
        self.agreed = max(self.agreed, min(m.agreed, same))
        return [(m.sender, Copied(self.term, self.name, True, same))]
```

And this is how the leader finds out what is agreed:

```python
    def _agree(self) -> None:
        """The last line that a majority has. It must be of my own term. The lines before it are agreed with it."""
        for n in range(len(self.log) - 1, self.agreed, -1):
            if self._is_mine(n) and 1 + sum(same >= n for same in self.match.values()) >= self.majority:
                self.agreed = n
                return
```

Things worth noticing:

1. **Only cut what does not fit.** Messages can overtake each other. If a late `Copy` with line 2 arrives when the follower already has line 3, it must not remove line 3. So the log is cut only at a line of another term.
2. **After the start, `wait` is set in three places** only: when this machine stands for election, when it gives its vote, and when it hears the leader of its term. It is counted in ticks, so there is no clock in here.
3. **Every message may be lost or come twice.** The leader repeats what is missing with each tick, and a repeated message changes nothing. Then the network may be as bad as it likes.
4. **The request key is in the line.** `add` looks whether the leader's log has the key already. As every agreed line is in the leader's log, it does not matter which machine you asked the first time.

#### `machine.py`: disk, network, timer

```python
    def step(self, do: Callable[[Raft], Post]) -> None:
        """The order of these lines is the whole promise: decide, save, and only then speak."""
        with self.changed:
            was = self.raft.role
            post = do(self.raft)
            try:
                self.disk.save(self.raft)
            except sqlite3.Error as error:              # we know more than our disk. Go, before anybody hears of it
                print(f"cannot save: {error}", flush=True)
                os._exit(1)
            ...
            for to, message in post:
                try:
                    self.letters[to].put_nowait(message)
                except Full:
                    pass                                # lost. The rules can live with that
            self.changed.notify_all()
```

1. **The disk is one SQLite file** with `synchronous = FULL` as in Challenge 5. `save` writes term, vote and changed lines in one transaction, and nothing if nothing has changed.
2. **One thread for each neighbour** takes the letters from a queue and posts them with HTTP. A neighbour that is frozen holds up its own queue only. When the queue is full, letters are thrown away.
3. **A message is a letter, and the answer is another one.** The HTTP answer only says "it has arrived". In the paper, question and answer belong together. As the network may lose or repeat both, separate letters need no other rules, and the simulator becomes simpler. In exchange, `Copied` has to say up to which line.
4. **Whoever asks for a line waits** at the leader, up to a second, until it is agreed. `say.py` goes on asking for 5 seconds, at the machine that is said to lead, always with the same key.

`compose.yaml` belongs to the project `agree`, and has three services that differ in their name only. Each has its volume at `/data`, and two unusual lines. With `container_name: one`, a machine keeps its name on the network, also after you have cut it off and joined it again. And with `stop_signal: SIGKILL` there is no gentle way to stop it, because it has to survive a sudden death anyway.

#### `simulate.py`: an invented world

The real containers show that it works on a good day and on a few bad ones. But the trap of figure 8 needs several accidents in the right order, and by hand you would hardly ever meet it. So we invent the network, the disks and the time:

```python
    def go_on(self, until: float) -> None:
        while self.events and self.events[0][0] <= until:
            self.now, _, do, what = heapq.heappop(self.events)
            do(*what)
        self.now = until
```

This is the whole clock: a list of what will happen, sorted by time. "Wait 100 ms" means that the next event is 100 ms later, so 4 invented seconds take about 10 ms. All chance comes from one number. A letter arrives late, twice or not at all. Machines die, preferably when they have just decided something, and come back with what their disk had. They freeze, and the network is split. Run 17 is always the same evening, so a mistake can be looked at again. And a mistake is a small subclass of `Raft` that gets one method wrong, so `--mistake` can put it in and leave `raft.py` alone.

After *every* step, the simulator looks at all machines at once, as nobody inside could:

- In each term there is at most one leader.
- Two logs that have the same term at one line are the same up to there.
- What was agreed once is in the same place in the log of each later leader, and no machine calls another line agreed there.
- What a client was told is agreed is there, exactly once.
- At the end everything is repaired. Then all logs become the same, and a new line is accepted.

### Build order

This time you copy nothing. Challenge 19 stays where it is.

1. Make an empty folder `challenge-20-lending-desk`. Write `raft.py` with `Line`, the four messages, `tick` and the vote. Test it by hand: give a machine a message, and look at what it returns.
2. Write `simulate.py` with a clock, a network that is only slow, and one check, "one leader for each term". Three machines elect somebody.
3. Add `add`, `_copy` and `_agree`, and the other checks. Then let the network lose, repeat and split, and let machines freeze and die.
4. Take out one rule at a time, and see that a run finds it. Is there a rule that you can take out and nothing happens? Then your simulator is too kind.
5. Only now write `machine.py` with the disk, the threads and `http.server`. Test that it saves before it speaks.
6. Write `say.py`, the `Dockerfile` and `compose.yaml`, and play the evening below.

## Run It

First the invented evenings, which need only Python:

```
$ python simulate.py
3 machines: 1,000 runs, and every promise held
5 machines: 1,000 runs, and every promise held
```

That took 23 seconds. But "found nothing" is only worth something if it *can* find something. So here is a machine that sends its vote first, and saves it afterwards:

```
$ python simulate.py --mistake votes-late --size 3
3 machines: run 41 broke a promise: two leaders in term 3: two and one
$ python simulate.py --mistake votes-late --run 2005
    36 ms  one crashes
   111 ms  three is now a candidate in term 1, with 0 lines
   121 ms  two votes for three in term 1
   121 ms  two crashes
   125 ms  three is now a leader in term 1, with 1 lines
   150 ms  the network is split: three on one side
   150 ms  three is asked for wish-1
   438 ms  two is now a candidate in term 1, with 0 lines
   447 ms  one votes for two in term 1
   459 ms  two is now a leader in term 1, with 1 lines
BROKEN: two leaders in term 1: three and two
```

The second command tells run 2005 line by line, because it finds the same mistake with a shorter story. At 121 ms, `two` sent its vote and died before it had saved it. When it came back, it knew nothing of term 1, and stood for election in it itself.

Now the real ones. `docker compose up` shows the messages of all three. We start them in the background:

```
$ docker compose up --build -d
$ docker compose exec one python say.py --who
one: leader in term 1, 1 lines, 1 of them agreed
two: follower in term 1, 1 lines, 1 of them agreed
three: follower in term 1, 1 lines, 1 of them agreed
$ docker compose exec two python say.py "announcer-a leads"
Agreed. It is line 2.
```

Give them two or three seconds to elect somebody. We asked `two`, which passed us on to `one`. If another one leads in your group, change the names below.

**Cut the leader off.** Wait 3 seconds, and ask both sides:

```
$ docker network disconnect agree_default one
$ docker compose exec one python say.py "announcer-b leads"
Not known. No majority answered in time, but the line may still be agreed later. Ask again with --key fabf4a5e
$ docker compose exec one python say.py --log
  1  term 1   agreed      (the leader begins)
  2  term 1   agreed      announcer-a leads
  3  term 1   not agreed  announcer-b leads
$ docker compose exec one python say.py --who
one: leader in term 1, 3 lines, 2 of them agreed
two: no answer
three: no answer
$ docker compose exec two python say.py --who
one: no answer
two: leader in term 2, 3 lines, 3 of them agreed
three: follower in term 2, 3 lines, 3 of them agreed
$ docker compose exec two python say.py "announcer-c leads"
Agreed. It is line 4.
```

There are two machines that call themselves the leader. This cannot be prevented, and it does no harm: they lead in different terms, and only one of them has a majority. What `one` calls agreed is true. It is only not the newest. Now it comes back:

```
$ docker network connect agree_default one
$ docker compose exec one python say.py --log
  1  term 1   agreed      (the leader begins)
  2  term 1   agreed      announcer-a leads
  3  term 2   agreed      (the leader begins)
  4  term 2   agreed      announcer-c leads
$ docker compose exec one python say.py "announcer-b leads" --key fabf4a5e
Agreed. It is line 5.
$ docker compose exec one python say.py "announcer-b leads" --key fabf4a5e
Agreed. It is line 5.
```

**Stop two of three.** Now `two` leads, and we stop the others. It is healthy, but alone:

```
$ docker compose kill one three
$ docker compose exec two python say.py "announcer-a leads"
Not known. No majority answered in time, but the line may still be agreed later. Ask again with --key 6b3ba643
$ docker compose start one three
$ docker compose exec two python say.py --log
  1  term 1   agreed      (the leader begins)
  2  term 1   agreed      announcer-a leads
  3  term 2   agreed      (the leader begins)
  4  term 2   agreed      announcer-c leads
  5  term 2   agreed      announcer-b leads
  6  term 2   agreed      announcer-a leads
```

Compare the two times you heard "Not known". The first time, the line was lost. This time it was agreed a moment later, without your asking. That is why the program must not say "no". It is the same as the commit without an answer in Challenge 10, and it has the same solution: ask again, with the same key.

**Kill all three**, with `docker compose kill` and `docker compose up -d`. A few seconds later, the six lines are there and agreed, and a seventh, with which the leader of term 3 begins.

### How long is there no leader?

We stopped the leader 15 times in each way, and read in the messages when the next one began. All on one computer with 4 cores, and your numbers will differ.

| The leader is | median | longest |
|---|---|---|
| killed (`docker compose kill`) | 1.2 s | 1.7 s |
| frozen (`pause`) | 1.1 s | 1.8 s |
| cut off (`network disconnect`) | 1.2 s | 2.7 s |

Nearly all of it is the wait of 1 to 2 seconds. The paper advises 150 to 300 ms. We took longer, so that you can watch, and so that a busy laptop does not elect all the time. A shorter wait never breaks a promise. No rule here compares clocks, so a wrong time costs only elections. With a leader, one line after the other, a new line was agreed after 4 ms (median of 300, twice).

## Done When

The PRD's check is: **With the leader stopped or the group split, nothing agreed is lost and a minority can't decide alone.**

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). It has the words of both sides of a split group, and for each mistake the first evening that finds it. The table of mistakes below, with 2,000 runs each, and the times without a leader are from longer runs, and they are not part of the saved run.

| Area | Test |
|---|---|
| Invented evenings | 3,000 runs with three machines and 2,000 with five. Every promise holds after every step |
| Leader stopped | in containers, killed and frozen: another one leads, the old line is there, and the old leader follows when it is back |
| Group split | in containers: the cut-off leader takes a line and cannot get it agreed, the other two go on, and its line is replaced later. Asked again with its key, it is there once |
| Two stopped, then all | nothing is decided and nothing lost. After the start, all three logs are the same |
| A bad minute | three clients ask without a pause for 60 seconds, while containers are killed, frozen and cut off. In one such run, 237 lines were called agreed. All of them were there afterwards, once, and in the same order on all three |
| The rules by hand | the rules of figure 2, one after the other, and the evening of figure 8 |
| The disk | what was saved is there again. A machine saves before it speaks, and one that cannot save is silent |

And the mistakes put in on purpose, each in 2,000 runs with three machines:

| Mistake | Runs that found it | The first |
|---|---|---|
| a vote without looking at the log | 1,473 | run 0 |
| a majority of one | 1,740 | run 0 |
| lines of an old term are counted | 35 | run 20 |
| a vote is saved after the answer | 22 | run 41 |
| copied lines are saved after the answer | 54 | run 53 |
| the line before is not checked | 1,229 | run 2 |
| the log is cut although it fits | 1,484 | run 0 |
| answers from an old term are counted | 10 | run 40 |
| the key is ignored | 611 | run 0 |

**Our first simulator did not find the third one**, in 1,000 runs with three machines and 1,000 with five. Its machines died at any time, and so seldom at the bad moment, right after a decision. Now they die there more often. And there is a second lesson in it. The simulator sometimes lets a leader send only one line in each letter. When we always allowed 100, 10,000 runs found nothing, because an old line then never travelled without the new empty one behind it. The mistake would have slept in the program until the first long log.

## What's Missing

No challenge comes after this one. This is what the walkthrough leaves out, and what a real program of this kind has:

- **The log grows for ever.** Real ones save the result now and then (a **snapshot**) and throw the old lines away.
- **The group is fixed.** Machines `one`, `two` and `three` are written into the program. To replace one for good, the group has to agree on that, too. The paper has a section about it.
- **Reading is not sure to be the newest.** `--log` shows what this machine knows. All that it calls agreed is true, but newer lines may exist, as you saw with `one`. To be sure, the leader has to ask a majority before it answers whether it still leads.
- **Who comes back disturbs.** A follower that was cut off for 8 seconds asked for votes again and again, and came back in term 7 while the others were in term 1. We tried it six times, and each time the healthy leader had to go and there was a new election. Nothing is lost by that, except about a second. The cure is to ask first whether a vote would have a chance (**pre-vote**), without a new term.
- **Machines may be silent, but not lie.** Everybody who reaches port 7000 can claim to lead term 99. Our network has only these three in it. A real group checks who is speaking.

## Notes

- **More than half is the whole idea.** Two majorities share a machine. Everything else on this page makes sure that this machine remembers, and says no at the right moment.
- **Being sure costs an answer.** One machine alone can never know whether it is behind. Whoever has no majority must wait. In a split, the smaller side stands still, and that is the price of never contradicting each other.
- **Believing to be the leader is allowed, deciding is not.** This was so in Challenge 19: a leader that slept is stopped by whoever receives its work.
- **A test that has never failed has not shown anything yet.** Put the mistake in, and see it caught.
- **Keep the rules away from the world.** `raft.py` runs in the containers and in the invented world, without a line of difference. Only so could we try thousands of evenings.

### Where we simplified

The rules of figure 2 are here with these differences. Question and answer are separate letters. The paper hands each agreed line to a program that does something with it; for us the log itself is the result. The paper notes the last request of each client; we look for the key in the whole log. The empty line at the beginning of a term is not in figure 2, but in section 8 of the paper.

### Where this is already in the product

- **Kafka 4 works like this inside.** Which topics exist and who leads each partition is kept in a log, and its documentation says that the controllers use the Raft protocol. With three of them, it "can tolerate 1 controller failure". Ours has one, so it is a group of one.
- **Postgres does not replace itself.** Its documentation says that it "does not provide the system software required to identify a failure on the primary". Tools such as Patroni do that, and ask a group such as etcd who may be the primary. etcd uses Raft.

**Should Challenge 19 ask three machines instead of `people`?** It would gain that any one of the three may die, and an announcer can still be replaced. It would cost three more servers to look after, for one row. And Kafka's fence is needed all the same, because an announcer can fall asleep after any answer, also after that of three machines. With `people` as the only place for members and sessions, nobody can borrow without it anyway. So we would first make `people` itself safe, and for that you would need such a group. Then take one that others have tested for years. Ours is for understanding.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| Three machines with a common log | nothing in the product. The architecture does not draw them | this is its final form |
| `people` decides who announces | the same | 19 was its final form |
| `kafka` with one controller | a group of three, if it ever runs on real machines | no challenge |

### The roadmap is complete

With this page, Phase 5 and milestone **M6, Coordination**, are complete, and with them the roadmap. This was the way:

| Phase | What was built | Milestone |
|---|---|---|
| **0, The rules work** (0 to 2) | one drill and its states, then a calendar, then many people and their permissions, in a terminal | **M0**, working model |
| **1, People can use it** (3 to 5) | many at the same moment, a browser, and a file that survives a crash | **M1**, usable by many, and **M2**, persistent |
| **2, Fast and explainable** (6 to 8) | a cache, pages and indexes, a log and measurements | **M3**, measured |
| **3, Public, on many machines** (9 to 11) | three copies, containers, one Postgres, one common cache | **M4**, distributed |
| **4, Handles growth and failures** (12 to 18) | replicas, shards, workers, events, time limits, ready-made views, one process for each reservation | **M5**, resilient |
| **5, Deeper learning** (19 and 20) | a leader that can be replaced, and a group that agrees | **M6**, coordination |

The parts changed all the time. A few ideas came back again and again:

- **Save first, then speak.** A file in Challenge 5, Postgres in 10, a letter in 14, an event in 15, and here a vote.
- **One item, one place that decides.** `LendingDesk` began as a class. The item then got a lock, a transaction and a shard, and its rules hardly changed. A log with one leader for each term is the same idea.
- **The same request twice.** The key of Challenge 4 made it harmless to ask again, for a browser, a worker, a reader of events, and a line in a log.
- **Ask what is true.** A cache, a list or an event may be old and never decides. Whoever is unsure asks the place that knows.
- **It can stop at every line.** So ask of every line what is left behind if it was the last one.

**What is not built** is what Challenge 18 named. There is no public demo with a private sandbox for each visitor. And nothing is online: no address, no HTTPS, no tested backups, no real mail. If you want to go on, going online is the best next step. It adds no new idea about machines, but it is where the first real person borrows a drill.
