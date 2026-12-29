"""Machines, network, disks and time, all invented, in one thread. It breaks what can break, and looks at everything after every step.

python simulate.py                        1,000 runs with three machines, and 1,000 with five
python simulate.py --run 17               one run again, told line by line
python simulate.py --mistake votes-late   put a mistake into the rules, and look for a run that finds it"""
import argparse
import heapq
import random
from collections.abc import Callable
from dataclasses import replace

from raft import AskVote, Copied, Copy, Line, Message, Post, Raft, Role, Vote

TICK = 10                               # all times are in invented milliseconds
STORM = 4_000                           # for so long things break. Then everything is repaired
CALM = 5_000                            # and in this time the group must find together again


class Broken(Exception):
    """A promise of the log does not hold."""


class World:
    def __init__(self, run: int, size: int = 3, rules: type[Raft] = Raft, late: type[Message] | None = None, tell: Callable[[str], None] = lambda _: None):
        self.chance = random.Random(run)            # the same number gives the same run
        self.rules, self.late, self.tell = rules, late, tell
        self.now, self.count, self.events = 0, 0, []
        self.names = ["one", "two", "three", "four", "five"][:size]
        self.at_once = self.chance.choice([1, 100])
        self.loss = self.chance.choice([0, 0.05, 0.2])
        self.danger = self.chance.choice([0.01, 0.3, 0.6])     # that a leader dies when it has just decided something
        self.storm = True
        self.cut: set[str] = set()                  # these can only reach each other
        self.asleep = dict.fromkeys(self.names, 0)  # frozen until then
        self.disk = {name: (0, "", []) for name in self.names}
        self.machines: dict[str, Raft | None] = dict.fromkeys(self.names)
        self.waiting: dict[str, set[str]] = {name: set() for name in self.names}    # clients who wait for an answer
        # What we remember of the whole history, as nobody inside could.
        self.leaders: dict[int, str] = {}           # term: who
        self.agreed: list[tuple[Line, int]] = []    # line, and the term in which it was agreed
        self.told: set[str] = set()                 # a client heard "agreed"
        self.wishes = 0
        for name in self.names:
            self.start(name)
            self.after(self.chance.randint(1, TICK), self.tick, name)
        self.after(150, self.trouble)
        self.after(150, self.client)

    def after(self, time: float, do: Callable, *what: object) -> None:
        self.count += 1
        heapq.heappush(self.events, (self.now + time, self.count, do, what))

    def go_on(self, until: float) -> None:
        while self.events and self.events[0][0] <= until:
            self.now, _, do, what = heapq.heappop(self.events)
            do(*what)
        self.now = until

    # One machine

    def start(self, name: str) -> None:
        if self.machines[name] is None:
            term, vote, log = self.disk[name]
            raft = self.rules(name, [other for other in self.names if other != name], lambda: self.chance.randint(10, 20), term, vote, list(log))
            raft.AT_ONCE = self.at_once
            self.machines[name] = raft

    def crash(self, name: str) -> None:
        self.tell(f"{name} crashes")
        self.machines[name] = None
        self.waiting[name].clear()
        self.after(self.chance.randint(5, 500), self.start, name)

    def save(self, name: str) -> None:
        raft = self.machines[name]
        self.disk[name] = raft.term, raft.vote, list(raft.log)

    def step(self, name: str, do: Callable[[Raft], Post]) -> None:
        """As in machine.py: the rules, the disk, the network. And at any time, the power can go."""
        raft = self.machines[name]
        was = raft.role, raft.agreed, raft.vote
        post = do(raft)
        risk = 0.002
        if was != (raft.role, raft.agreed, raft.vote):          # it has just decided something: the worst moment to die
            risk = self.danger if raft.role is Role.LEADER else 0.05
        dies = self.storm and self.chance.random() < risk
        if self.late and any(isinstance(message, self.late) for _, message in post):    # a mistake: it speaks first
            self.send(name, post)
            if not dies:
                self.save(name)
        else:
            self.save(name)
            if not dies:
                self.send(name, post)
        self.look(name, was)
        if dies:
            self.crash(name)

    def tick(self, name: str) -> None:
        if self.asleep[name] > self.now:
            return self.after(self.asleep[name] - self.now, self.tick, name)
        if self.machines[name]:
            self.step(name, lambda raft: raft.tick())
        self.after(TICK + self.chance.random(), self.tick, name)

    # The network

    def send(self, name: str, post: Post) -> None:
        for to, message in post:
            for _ in range(self.chance.choice([1, 1, 1, 1, 2]) if self.storm else 1):
                if not self.storm or self.chance.random() >= self.loss:
                    slow = self.chance.random() < 0.05 and self.storm
                    self.after(self.chance.uniform(1, 400 if slow else 15), self.arrive, to, message)

    def arrive(self, to: str, message: Message) -> None:
        if self.asleep[to] > self.now:
            return self.after(self.asleep[to] - self.now, self.arrive, to, message)
        if self.machines[to] and (to in self.cut) == (message.sender in self.cut):
            self.step(to, lambda raft: raft.receive(message))

    # What people and bad luck do

    def client(self) -> None:
        """Somebody wants a line, or did not hear an answer and asks again, perhaps somebody else."""
        if self.storm:
            if self.chance.random() < 0.6:
                self.wishes += 1
            if self.wishes:
                self.ask(self.chance.choice(self.names), f"wish-{self.chance.randint(max(1, self.wishes - 3), self.wishes)}")
            self.after(self.chance.randint(20, 150), self.client)

    def ask(self, name: str, key: str) -> None:
        raft = self.machines[name]
        if raft and raft.role is Role.LEADER and self.asleep[name] <= self.now:
            self.tell(f"{name} is asked for {key}")
            self.waiting[name].add(key)
            self.step(name, lambda raft: raft.add(key, key))

    def trouble(self) -> None:
        if not self.storm:
            return
        leaders = [name for name, raft in self.machines.items() if raft and raft.role is Role.LEADER]
        name = self.chance.choice(leaders or self.names)            # to hit a leader is worth more
        name = name if self.chance.random() < 0.6 else self.chance.choice(self.names)
        kind = self.chance.choice(["crash", "freeze", "cut", "join"])
        if kind == "crash" and self.machines[name]:
            self.crash(name)
        elif kind == "freeze":
            self.asleep[name] = self.now + self.chance.randint(100, 600)
            self.tell(f"{name} freezes for {self.asleep[name] - self.now:.0f} ms")
        elif kind == "cut":
            self.cut = {name} | set(self.chance.sample(self.names, self.chance.randint(0, len(self.names) // 2)))
            self.tell(f"the network is split: {', '.join(sorted(self.cut))} on one side")
        elif self.cut:
            self.cut = set()
            self.tell("the network is whole again")
        self.after(self.chance.randint(30, 400), self.trouble)

    # What must be true after every step

    def look(self, name: str, was: tuple[Role, int, str]) -> None:
        raft = self.machines[name]
        if raft.vote not in (was[2], "", name):
            self.tell(f"{name} votes for {raft.vote} in term {raft.term}")
        if raft.role is not was[0]:
            self.tell(f"{name} is now a {raft.role} in term {raft.term}, with {len(raft.log) - 1} lines")
        if raft.role is Role.LEADER and self.leaders.setdefault(raft.term, name) != name:
            raise Broken(f"two leaders in term {raft.term}: {self.leaders[raft.term]} and {name}")
        for other in self.machines.values():
            if other and other is not raft:
                self.compare(raft.log, other.log)
        if raft.agreed >= len(raft.log):
            raise Broken(f"{name} has lost line {raft.agreed}, which it knew to be agreed")
        if raft.agreed > was[1]:
            self.tell(f"{name} says that lines 1 to {raft.agreed} are agreed")
        for n in range(was[1] + 1, raft.agreed + 1):
            if n > len(self.agreed):
                self.agreed.append((raft.log[n], raft.term))
            elif self.agreed[n - 1][0] != raft.log[n]:
                raise Broken(f"line {n} was agreed as '{self.agreed[n - 1][0].text}', and {name} now says '{raft.log[n].text}'")
        if raft.role is Role.LEADER:
            for n, (line, term) in enumerate(self.agreed, 1):
                if term < raft.term and (n >= len(raft.log) or raft.log[n] != line):
                    raise Broken(f"line {n}, '{line.text}', was agreed in term {term}, and {name}, the leader of term {raft.term}, does not have it")
        for key in list(self.waiting[name]):
            if raft.number_of(key):
                self.waiting[name].remove(key)
                self.told.add(key)
        keys = [line.key for line, _ in self.agreed if line.key]
        if len(keys) != len(set(keys)) or not self.told <= set(keys):
            raise Broken("a client was told 'agreed', and its line is not there exactly once")

    @staticmethod
    def compare(mine: list[Line], other: list[Line]) -> None:
        """Two logs with the same term at one line are the same up to there."""
        same = next((n for n in range(min(len(mine), len(other)) - 1, 0, -1) if mine[n].term == other[n].term), 0)
        if mine[:same + 1] != other[:same + 1]:
            raise Broken(f"two logs have the same term at line {same}, and differ before it")

    def play(self) -> None:
        self.go_on(STORM)
        self.tell("everything is repaired")
        self.storm, self.cut = False, set()
        for name in self.names:
            self.asleep[name] = 0
            self.start(name)
        while "last" not in self.told or any(raft.log != self.machines["one"].log or raft.agreed != len(raft.log) - 1 for raft in self.machines.values()):
            if self.now > STORM + CALM:
                raise Broken("the network is whole, and the group does not find together")
            for name in self.names:
                if "last" not in self.told:
                    self.ask(name, "last")
            self.go_on(self.now + 100)


# Mistakes, put in on purpose. If no run finds them, the simulator is worth nothing.

class VotesBlindly(Raft):
    def _is_not_behind(self, m: AskVote) -> bool:
        return True


class CountsOldLines(Raft):
    def _is_mine(self, n: int) -> bool:
        return True


class MajorityOfOne(Raft):
    def __init__(self, *args: object):
        super().__init__(*args)
        self.majority = 1


class DoesNotCheckTheLineBefore(Raft):
    def _fits(self, m: Copy) -> bool:
        return m.before < len(self.log)


class CutsWhatFits(Raft):
    def _copy(self, m: Copy) -> Post:
        if m.term == self.term and self._fits(m):
            del self.log[m.before + 1:]
        return super()._copy(m)


class HearsOldAnswers(Raft):
    def receive(self, m: Message) -> Post:
        return super().receive(replace(m, term=self.term) if isinstance(m, Vote | Copied) and m.term < self.term else m)


class ForgetsTheKey(Raft):
    def add(self, text: str, key: str) -> Post:
        if self.role is not Role.LEADER:
            return []
        self.log.append(Line(self.term, text, key))
        return self._copies()


MISTAKES: dict[str, dict] = {
    "votes-blindly": {"rules": VotesBlindly},
    "votes-late": {"late": Vote},
    "copies-late": {"late": Copied},
    "counts-old-lines": {"rules": CountsOldLines},
    "majority-of-one": {"rules": MajorityOfOne},
    "no-line-before": {"rules": DoesNotCheckTheLineBefore},
    "cuts-what-fits": {"rules": CutsWhatFits},
    "hears-old-answers": {"rules": HearsOldAnswers},
    "forgets-the-key": {"rules": ForgetsTheKey},
}


def first_broken(runs: range, size: int, **mistake: object) -> tuple[int, Broken] | None:
    for run in runs:
        try:
            World(run, size, **mistake).play()
        except Broken as broken:
            return run, broken
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=1000)
    parser.add_argument("--run", type=int)
    parser.add_argument("--size", type=int, choices=[3, 5])
    parser.add_argument("--mistake", choices=MISTAKES, default=None)
    wanted = parser.parse_args()
    mistake = MISTAKES.get(wanted.mistake, {})
    if wanted.run is not None:
        world = World(wanted.run, wanted.size or 3, **mistake, tell=lambda text: print(f"{world.now:6.0f} ms  {text}"))
        try:
            world.play()
            print(f"All promises held. {len(world.agreed)} lines are agreed.")
        except Broken as broken:
            print(f"BROKEN: {broken}")
        return
    for size in [wanted.size] if wanted.size else [3, 5]:
        found = first_broken(range(wanted.runs), size, **mistake)
        print(f"{size} machines: " + (f"run {found[0]} broke a promise: {found[1]}" if found else f"{wanted.runs:,} runs, and every promise held"))


if __name__ == "__main__":
    main()
