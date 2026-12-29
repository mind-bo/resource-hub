# Challenge 20, consensus, a Raft walkthrough: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code d0efaf2730ac. First group begun 2026-12-28 06:16 UTC, last group 2026-12-28 06:17 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. The leader stops

- **Done:** Three containers agreed on a line. The one that led was killed, and in a second run frozen. The others were asked for a second line. Then it was started or woken up again.
- **Expected:** Another one leads after it, and the old one gets both lines. At the end the old one and another one name the same leader.
- **Happened, kill-start:** led before: two; leads after: one; the old one's log: announcer-a leads, announcer-b leads; leader at the end, asked at another one and at the old one: one and one
- **Happened, pause-unpause:** led before: two; leads after: three; the old one's log: announcer-a leads, announcer-b leads; leader at the end, asked at another one and at the old one: three and three
- **Test:** `test_container.py::test_a_leader_that_stops_is_replaced`, passed

## 2. A minority cannot decide

- **Done:** The leader was cut off from the other two and asked for the line "announcer-a leads". The other side was asked for "announcer-b leads". Then the network was joined again, and the first line was asked for twice more, with its key and at two machines.
- **Expected:** The cut-off machine still believes that it leads, takes its line, and cannot get it agreed. The other two choose a leader and go on. Afterwards the line that was not agreed is replaced, and asked again it is there once.
- **Happened:** asked for a line, the cut-off machine says: Not known. No majority answered in time, but the line may still be agreed later. Ask again with --key ...; its log: 1 term 1 agreed (the leader begins) / 2 term 1 not agreed announcer-a leads; who leads, asked there: one: no answer / two: leader in term 1, 2 lines, 1 of them agreed / three: no answer; asked for a line, the other side says: Agreed. It is line 3.; who leads, asked on the other side: one: leader in term 2, 3 lines, 3 of them agreed / two: no answer / three: follower in term 2, 3 lines, 3 of them agreed; its log afterwards: 1 term 1 agreed (the leader begins) / 2 term 2 agreed (the leader begins) / 3 term 2 agreed announcer-b leads; agreed there, after its line was asked twice more with the same key: announcer-b leads, announcer-a leads
- **Test:** `test_container.py::test_a_minority_cannot_decide`, passed

## 3. Two stopped, then all

- **Done:** The line "announcer-a leads" was agreed. Two machines were killed, and the one left alone was asked for "announcer-b leads". Then it was killed too, all three were started, and "announcer-c leads" was asked for.
- **Expected:** Alone it decides nothing. After the start all three logs are the same, and the first line is still there. The line of the lonely machine may have been kept or not, because nobody was told that it is agreed.
- **Happened:** the one alone says: Not known. No majority answered in time, but the line may still be agreed later. Ask again with --key ...; agreed there: announcer-a leads; the three logs: one: announcer-a leads, announcer-c leads / two: announcer-a leads, announcer-c leads / three: announcer-a leads, announcer-c leads
- **Test:** `test_container.py::test_two_stopped_then_all`, passed

## 4. A minute of bad luck

- **Done:** For 60 seconds, three clients asked for lines without a pause, while one machine after the other was killed, frozen or cut off, and brought back. Then one last line was asked for.
- **Expected:** Every line that was called agreed is in the log, once, and all three logs are the same. The log may have more lines than were called agreed: the last one, and those whose answer was "Not known" or did not arrive.
- **Happened:** called agreed: 210; in the log: 211; missing: 0; twice: 0; logs that differ: 0; at the end: one: follower in term 9, 216 lines, 216 of them agreed / two: follower in term 9, 216 lines, 216 of them agreed / three: leader in term 9, 216 lines, 216 of them agreed
- **Test:** `test_container.py::test_a_minute_of_bad_luck`, passed

## 5. Invented evenings

- **Done:** The simulator played 3,000 evenings with three machines and 2,000 with five. It lost and repeated letters, split the network, and froze and killed machines, and looked at all of them after every step.
- **Expected:** No promise is broken. The case is the number of machines and of runs.
- **Happened, 3-3000:** runs: 3000; broken: 0
- **Happened, 5-2000:** runs: 2000; broken: 0
- **Test:** `test_simulate.py::test_every_promise_holds`, passed

## 6. Mistakes put in on purpose

- **Done:** Nine mistakes were put into the rules, one at a time. The simulator played one evening after another with three machines until a promise broke, 3,000 at most. Then the same evening was played again from its number.
- **Expected:** Each mistake breaks a promise, and the number brings the same broken promise back. The evenings are numbered from 0.
- **Happened, votes-blindly:** run: 0; the broken promise: line 4, '', was agreed in term 7, and two, the leader of term 9, does not have it
- **Happened, votes-late:** run: 41; the broken promise: two leaders in term 3: two and one
- **Happened, copies-late:** run: 53; the broken promise: the network is whole, and the group does not find together
- **Happened, counts-old-lines:** run: 20; the broken promise: line 1, '', was agreed in term 19, and one, the leader of term 22, does not have it
- **Happened, majority-of-one:** run: 0; the broken promise: line 7, 'wish-20', was agreed in term 10, and one, the leader of term 14, does not have it
- **Happened, no-line-before:** run: 2; the broken promise: two logs have the same term at line 11, and differ before it
- **Happened, cuts-what-fits:** run: 0; the broken promise: three has lost line 7, which it knew to be agreed
- **Happened, hears-old-answers:** run: 40; the broken promise: two leaders in term 6: one and two
- **Happened, forgets-the-key:** run: 0; the broken promise: a client was told 'agreed', and its line is not there exactly once
- **Test:** `test_simulate.py::test_every_mistake_is_found`, passed

## 7. An old log asks for votes

- **Done:** A machine with two lines, the last one of term 3, was asked for its vote six times, each time from the same beginning. The case names the number and the term of the last line of whoever asks, and whether it should get the vote.
- **Expected:** The vote is yes for a last line of a newer term, or of term 3 if the log is at least as long. Otherwise it is no.
- **Happened, 2-3-True:** vote: yes
- **Happened, 3-3-True:** vote: yes
- **Happened, 1-3-False:** vote: no
- **Happened, 9-2-False:** vote: no
- **Happened, 1-4-True:** vote: yes
- **Happened, 0-0-False:** vote: no
- **Test:** `test_raft.py::test_a_log_that_is_behind_gets_no_vote`, passed

## 8. The evening of figure 8

- **Done:** The evening from the page, once with the rules of `raft.py` (`Raft`) and once without the rule that a leader counts only lines of its own term (`CountsOldLines`). A line of term 2 was copied to two of three machines in term 4. Then three, with a newer line of term 3, became the leader.
- **Expected:** Three replaces the line in both cases. With the rule nobody had called it agreed. Without the rule an agreed line is lost.
- **Happened, Raft-False:** lines that one calls agreed: 0; on two afterwards: line of term 3; agreed lines lost: 0
- **Happened, CountsOldLines-True:** lines that one calls agreed: 1; on two afterwards: line of term 3; agreed lines lost: 1
- **Test:** `test_raft.py::test_figure_8`, passed

## 9. Save first, then speak

- **Done:** A machine was asked for its vote, and then got a line to copy. The test wrote down when it saved and when it handed over an answer.
- **Expected:** It saves before each of the two answers.
- **Happened:** what came first: save, then Vote, then save, then Copied
- **Test:** `test_machine.py::test_it_saves_before_it_speaks`, passed

## 10. A disk that is full

- **Done:** A machine was asked for its vote, and the test made saving fail with the error of a full disk. It also caught the call that ends the program, so that it could look at the letters.
- **Expected:** The program ends, and no letter was sent.
- **Happened:** letters sent: 0
- **Test:** `test_machine.py::test_a_machine_that_cannot_save_is_silent`, passed
