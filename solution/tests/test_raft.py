"""The rules one by one, by hand, without time and without chance."""
import pytest

from raft import START, AskVote, Copied, Copy, Line, Raft, Role, Vote
from simulate import CountsOldLines

A, B, C = "one", "two", "three"


def machine(name: str = A, term: int = 0, *terms: int, vote: str = "", size: int = 3, rules: type[Raft] = Raft) -> Raft:
    """With one line for each given term."""
    others = [other for other in [A, B, C, "four", "five"][:size] if other != name]
    return rules(name, others, lambda: 10, term, vote, [START] + [Line(t, f"line of term {t}") for t in terms])


def stand(raft: Raft) -> list:
    raft.wait = 1
    return raft.tick()


def lead(raft: Raft) -> list:
    stand(raft)
    return raft.receive(Vote(raft.term, raft.others[0], True))


def test_nobody_leads_until_a_majority_votes():
    one = machine(size=5)
    assert [to for to, _ in stand(one)] == [B, C, "four", "five"]
    assert (one.role, one.term, one.vote) == (Role.CANDIDATE, 1, A)
    one.receive(Vote(1, B, True))
    one.receive(Vote(1, B, True))                       # the same letter twice is one vote
    one.receive(Vote(1, C, False))
    assert one.role is Role.CANDIDATE
    one.receive(Vote(1, "four", True))
    assert one.role is Role.LEADER and one.log[1:] == [Line(1)]


def test_one_vote_in_a_term():
    two = machine(B)
    assert two.receive(AskVote(1, A, 0, 0)) == [(A, Vote(1, B, True))]
    assert two.receive(AskVote(1, C, 0, 0)) == [(C, Vote(1, B, False))]
    assert two.receive(AskVote(1, A, 0, 0)) == [(A, Vote(1, B, True))]      # asked again: the same answer
    assert two.receive(AskVote(2, C, 0, 0)) == [(C, Vote(2, B, True))]      # a new term, a new vote


@pytest.mark.parametrize("last, last_term, yes", [(2, 3, True), (3, 3, True), (1, 3, False), (9, 2, False), (1, 4, True), (0, 0, False)])
def test_a_log_that_is_behind_gets_no_vote(last, last_term, yes, record_property):
    two = machine(B, 5, 1, 3)
    post = two.receive(AskVote(6, A, last, last_term))
    record_property("vote", ", ".join("yes" if vote.yes else "no" for _, vote in post))
    assert post == [(A, Vote(6, B, yes))]
    assert two.term == 6                                # the newer term counts in any case


def test_an_old_term_is_refused_and_hears_the_new_one():
    two = machine(B, 5)
    assert two.receive(AskVote(4, A, 0, 0)) == [(A, Vote(5, B, False))]
    assert two.receive(Copy(4, A, 0, 0, [Line(4)], 0)) == [(A, Copied(5, B, False, 0))]
    one = machine(A, 3)
    lead(one)
    one.receive(Copied(5, B, False, 0))
    assert (one.role, one.term, one.vote) == (Role.FOLLOWER, 5, "")


def test_a_vote_or_a_leader_calms_the_timer_and_nothing_else_does():
    two = machine(B, 5, 1, 3)
    for message, wait in [(AskVote(6, A, 0, 0), 3), (Copy(5, A, 0, 0, [], 0), 3), (AskVote(6, C, 2, 3), 10), (Copy(6, C, 9, 9, [], 0), 10)]:
        two.wait = 3
        two.receive(message)
        assert two.wait == wait, message


def test_other_lines_give_way_and_agreed_ones_are_counted():
    two = machine(B, 3, 1, 2, 2, 2)
    new = [Line(3, "x"), Line(3, "y")]
    assert two.receive(Copy(3, A, 2, 3, new, 0)) == [(A, Copied(3, B, False, 2))]       # line 2 is of term 2, not 3
    assert len(two.log) == 5                                                           # and nothing was cut
    assert two.receive(Copy(3, A, 1, 1, new, 2)) == [(A, Copied(3, B, True, 3))]
    assert two.log[2:] == new and two.agreed == 2


def test_a_late_letter_cuts_nothing():
    two = machine(B, 3, 1, 1, 3)
    two.agreed = 3
    assert two.receive(Copy(3, A, 1, 1, [Line(1, "line of term 1")], 1)) == [(A, Copied(3, B, True, 2))]
    assert len(two.log) == 4 and two.agreed == 3


def test_what_i_do_not_have_is_not_agreed_for_me():
    two = machine(B, 3, 1)
    two.receive(Copy(3, A, 1, 1, [Line(3)], 7))
    assert two.agreed == 2


def test_a_leader_goes_back_until_it_fits():
    one, two = machine(A, 2, 1, 1, 2), machine(B, 2, 1)
    _, letter = lead(one)[0]
    seen = []
    while True:
        seen.append(letter.before)
        _, answer = two.receive(letter)[0]
        post = one.receive(answer)
        if not post:
            break
        _, letter = post[0]
    assert seen == [3, 2, 1] and one.log == two.log and one.agreed == 4


def test_a_no_heard_twice_goes_back_once():
    one = machine(A, 2, 1, 1, 2)
    lead(one)
    for _ in range(3):
        one.receive(Copied(3, B, False, 3))
    assert one.next[B] == 3
    one.receive(Copied(3, B, True, 3))
    one.receive(Copied(3, B, False, 1))                 # it is late
    assert one.next[B] == 4


def test_the_same_wish_twice_is_one_line():
    one = machine()
    lead(one)
    assert one.add("announcer-a leads", "k1") and not one.add("announcer-a leads", "k1")
    assert one.number_of("k1") is None
    one.receive(Copied(1, B, True, 2))
    assert one.number_of("k1") == 2
    assert machine(B).add("x", "k2") == []              # and only a leader takes one


@pytest.mark.parametrize("rules, lost", [(Raft, False), (CountsOldLines, True)])
def test_figure_8(rules, lost, record_property):
    """Line 1 of term 2 is on two of three machines, but in term 4. Three has a newer line, of term 3, and can still win."""
    one, two, three = machine(A, 3, 2, rules=rules), machine(B, 3), machine(C, 3, 3)
    one.AT_ONCE = 1
    stand(one)
    one.receive(Vote(4, B, two.receive(AskVote(4, A, 1, 2))[0][1].yes))
    one.next[B] = 1
    _, letter = one._copies()[0]
    one.receive(two.receive(letter)[0][1])
    record_property("lines that one calls agreed", one.agreed)
    assert (one.agreed == 1) is lost                    # is it agreed? Now one dies
    three.term = 4
    _, asks = stand(three)[0]
    three.receive(two.receive(asks)[0][1])
    assert three.role is Role.LEADER
    three.next[B] = 1
    two.receive(three._copies()[1][1])
    record_property("on two afterwards", two.log[1].text)
    record_property("agreed lines lost", sum(two.log[n] != one.log[n] for n in range(1, one.agreed + 1)))
    assert two.log[1].term == 3                         # the line of term 2 is gone
