"""The rules of one machine in a group that keeps one log. They follow figure 2 of the Raft paper.

No network, no disk, no clock and no thread in here. A machine is given a message, a tick or a new line, and returns
what it wants to send. Whoever calls it must save term, vote and log before one word of that goes out."""
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class Line:
    term: int                   # of the leader who wrote it first. It never changes
    text: str = ""              # empty: the first line of each leader
    key: str = ""               # the request key, made by whoever asked


START = Line(0)                 # line 0 is the same on every machine, so each line has one before it


@dataclass(frozen=True)
class Message:
    term: int                   # of the sender, when it wrote this
    sender: str


@dataclass(frozen=True)
class AskVote(Message):         # RequestVote in the paper
    last: int                   # number and term of the last line in my log
    last_term: int


@dataclass(frozen=True)
class Vote(Message):
    yes: bool


@dataclass(frozen=True)
class Copy(Message):            # AppendEntries
    before: int                 # number and term of the line before the new ones
    before_term: int
    lines: list[Line]           # often none: then it only says "I am still here"
    agreed: int


@dataclass(frozen=True)
class Copied(Message):
    yes: bool
    number: int                 # yes: equal to the leader's log up to here. No: the line before that did not fit


class Role(StrEnum):
    FOLLOWER = "follower"
    CANDIDATE = "candidate"
    LEADER = "leader"


Post = list[tuple[str, Message]]        # to whom, and what


class Raft:
    AT_ONCE = 100                       # lines in one message, so that it stays small

    def __init__(self, name: str, others: list[str], patience: Callable[[], int], term: int = 0, vote: str = "", log: list[Line] | None = None):
        self.name, self.others, self.patience = name, others, patience
        self.majority = (len(others) + 1) // 2 + 1
        # These three must be on the disk before anybody hears of them.
        self.term, self.vote, self.log = term, vote, log or [START]
        # The rest may be forgotten.
        self.role, self.leader = Role.FOLLOWER, ""
        self.agreed = 0                 # lines 1 to here can never change again (commitIndex)
        self.wait = patience()          # ticks without a leader until I stand for election
        self.votes: set[str] = set()
        self.next: dict[str, int] = {}  # as leader: the next line to send to each of the others
        self.match: dict[str, int] = {} # as leader: up to here, their log is surely the same as mine

    # What can happen to a machine: a tick of its timer, a line from outside, a message.

    def tick(self) -> Post:
        if self.role is Role.LEADER:
            return self._copies()
        self.wait -= 1
        return self._stand() if self.wait <= 0 else []

    def add(self, text: str, key: str) -> Post:
        """Only the leader takes lines. A key that it has already is the same wish, asked again."""
        if self.role is not Role.LEADER or any(line.key == key for line in self.log):
            return []
        self.log.append(Line(self.term, text, key))
        return self._copies()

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

    def number_of(self, key: str) -> int | None:
        """The place of this line, once it is agreed. None says only that I do not know it to be agreed."""
        return next((n for n in range(1, self.agreed + 1) if self.log[n].key == key), None)

    # The election

    def _stand(self) -> Post:
        self.role, self.leader = Role.CANDIDATE, ""
        self.term, self.vote, self.votes = self.term + 1, self.name, {self.name}
        self.wait = self.patience()                     # by chance, so that two rarely stand at the same moment
        return [(to, AskVote(self.term, self.name, len(self.log) - 1, self.log[-1].term)) for to in self.others]

    def _vote(self, m: AskVote) -> Post:
        yes = m.term == self.term and self.vote in ("", m.sender) and self._is_not_behind(m)
        if yes:
            self.vote, self.wait = m.sender, self.patience()
        return [(m.sender, Vote(self.term, self.name, yes))]

    def _is_not_behind(self, m: AskVote) -> bool:
        """Its log ends in a newer term than mine, or in the same term and is at least as long."""
        return (m.last_term, m.last) >= (self.log[-1].term, len(self.log) - 1)

    def _count(self, m: Vote) -> Post:
        if m.yes:
            self.votes.add(m.sender)
        if len(self.votes) < self.majority:
            return []
        self.role, self.leader = Role.LEADER, self.name
        self.next = {to: len(self.log) for to in self.others}
        self.match = {to: 0 for to in self.others}
        self.log.append(Line(self.term))                # an empty line of my own: see _agree
        return self._copies()

    # The log

    def _copies(self) -> Post:
        return [(to, self._copy_for(to)) for to in self.others]

    def _copy_for(self, to: str) -> Copy:
        first = self.next[to]
        return Copy(self.term, self.name, first - 1, self.log[first - 1].term, self.log[first:first + self.AT_ONCE], self.agreed)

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

    def _fits(self, m: Copy) -> bool:
        """Do I have the line before the new ones, from the same term? Then everything before it is the same, too."""
        return m.before < len(self.log) and self.log[m.before].term == m.before_term

    def _note(self, m: Copied) -> Post:
        who = m.sender
        if not m.yes:                                   # it is behind, or has other lines. Go back by one, and try again
            self.next[who] = max(self.match[who] + 1, min(self.next[who], m.number))
            return [(who, self._copy_for(who))]
        self.match[who] = max(self.match[who], m.number)
        self.next[who] = self.match[who] + 1
        self._agree()
        return [(who, self._copy_for(who))] if self.next[who] < len(self.log) else []

    def _agree(self) -> None:
        """The last line that a majority has. It must be of my own term. The lines before it are agreed with it."""
        for n in range(len(self.log) - 1, self.agreed, -1):
            if self._is_mine(n) and 1 + sum(same >= n for same in self.match.values()) >= self.majority:
                self.agreed = n
                return

    def _is_mine(self, n: int) -> bool:
        return self.log[n].term == self.term
