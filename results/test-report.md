# Challenge 20, consensus, a Raft walkthrough: test report

Written by `run.py`. Do not edit.

Code d0efaf2730ac. First group begun 2026-12-28 06:16 UTC, last group 2026-12-28 06:17 UTC.
Python 3.13.18, Linux, 4 processors.

**40 tests: 40 passed.**

## Every test

Cases of one test are one line. Each case is in `raw/`.

| Test | Cases | Result | Seconds |
|---|---|---|---|
| `test_container.py::test_a_leader_that_stops_is_replaced` | 2 | passed | 17.76 |
| `test_container.py::test_a_minority_cannot_decide` | 1 | passed | 14.85 |
| `test_container.py::test_a_minute_of_bad_luck` | 1 | passed | 70.80 |
| `test_container.py::test_two_stopped_then_all` | 1 | passed | 17.15 |
| `test_machine.py::test_a_full_queue_holds_nobody_up` | 1 | passed | 0.00 |
| `test_machine.py::test_a_machine_that_cannot_save_is_silent` | 1 | passed | 0.00 |
| `test_machine.py::test_it_saves_before_it_speaks` | 1 | passed | 0.00 |
| `test_machine.py::test_the_disk_gives_back_what_it_was_given` | 1 | passed | 0.11 |
| `test_raft.py::test_a_late_letter_cuts_nothing` | 1 | passed | 0.00 |
| `test_raft.py::test_a_leader_goes_back_until_it_fits` | 1 | passed | 0.00 |
| `test_raft.py::test_a_log_that_is_behind_gets_no_vote` | 6 | passed | 0.00 |
| `test_raft.py::test_a_no_heard_twice_goes_back_once` | 1 | passed | 0.00 |
| `test_raft.py::test_a_vote_or_a_leader_calms_the_timer_and_nothing_else_does` | 1 | passed | 0.00 |
| `test_raft.py::test_an_old_term_is_refused_and_hears_the_new_one` | 1 | passed | 0.00 |
| `test_raft.py::test_figure_8` | 2 | passed | 0.00 |
| `test_raft.py::test_nobody_leads_until_a_majority_votes` | 1 | passed | 0.00 |
| `test_raft.py::test_one_vote_in_a_term` | 1 | passed | 0.00 |
| `test_raft.py::test_other_lines_give_way_and_agreed_ones_are_counted` | 1 | passed | 0.00 |
| `test_raft.py::test_the_same_wish_twice_is_one_line` | 1 | passed | 0.00 |
| `test_raft.py::test_what_i_do_not_have_is_not_agreed_for_me` | 1 | passed | 0.00 |
| `test_simulate.py::test_a_number_is_a_story` | 1 | passed | 0.02 |
| `test_simulate.py::test_every_mistake_is_found` | 9 | passed | 2.96 |
| `test_simulate.py::test_every_promise_holds` | 2 | passed | 55.62 |
| `test_simulate.py::test_the_storm_does_something` | 1 | passed | 0.62 |

## Runs on this code

- 2026-12-28 06:16 UTC, container, rest: 40 passed
