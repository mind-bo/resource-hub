# Challenge 0, One Item, One Borrower: test report

Written by `run.py`. Do not edit.

Code 5e4f45624851. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

**857 tests: 857 passed.**

## Every test

Cases of one test are one line. Each case is in `raw/`.

| Test | Cases | Result | Seconds |
|---|---|---|---|
| `test_console.py::test_a_passed_deadline_is_announced` | 1 | passed | 0.00 |
| `test_console.py::test_bad_duration` | 5 | passed | 0.00 |
| `test_console.py::test_bad_lines_are_refused_and_the_loop_goes_on` | 10 | passed | 0.00 |
| `test_console.py::test_blank_line_and_quit` | 1 | passed | 0.00 |
| `test_console.py::test_duration` | 3 | passed | 0.00 |
| `test_console.py::test_request_is_read_in_the_items_time_zone` | 1 | passed | 0.00 |
| `test_deadlines.py::test_24_hours_are_24_real_hours_when_the_clocks_change` | 1 | passed | 0.00 |
| `test_deadlines.py::test_a_late_repair_does_not_rewrite_the_reason` | 1 | passed | 0.00 |
| `test_deadlines.py::test_an_entry_carries_the_time_of_the_deadline` | 1 | passed | 0.00 |
| `test_deadlines.py::test_approval_times_out_at_the_deadline` | 1 | passed | 0.00 |
| `test_deadlines.py::test_item_not_ready_when_it_is_not` | 1 | passed | 0.00 |
| `test_deadlines.py::test_no_answer_for_48_hours_disputes_the_return` | 1 | passed | 0.00 |
| `test_deadlines.py::test_pickup_missed_when_the_item_is_ready` | 1 | passed | 0.00 |
| `test_deadlines.py::test_random_steps_never_break_a_rule` | 200 | passed | 0.24 |
| `test_deadlines.py::test_the_loan_on_the_clock` | 1 | passed | 0.00 |
| `test_deadlines.py::test_the_start_is_the_deadline_when_it_comes_first` | 1 | passed | 0.00 |
| `test_desk.py::test_a_booking_lasts_at_least_one_hour` | 2 | passed | 0.00 |
| `test_desk.py::test_borrow_now_counts_from_the_minute_that_has_begun` | 1 | passed | 0.00 |
| `test_desk.py::test_each_record_changed_gets_its_own_entry` | 1 | passed | 0.00 |
| `test_desk.py::test_ending_a_reservation_keeps_who_ended_it` | 4 | passed | 0.00 |
| `test_desk.py::test_every_command_in_every_situation` | 336 | passed | 0.11 |
| `test_desk.py::test_leaving_service_declines_a_pending_request` | 3 | passed | 0.00 |
| `test_desk.py::test_only_a_confirmed_reservation_gets_a_code` | 1 | passed | 0.00 |
| `test_desk.py::test_only_possible_combinations_are_reached` | 20 | passed | 0.02 |
| `test_desk.py::test_retiring_cancels_a_confirmed_reservation` | 1 | passed | 0.00 |
| `test_desk.py::test_second_handover_starts_no_second_loan` | 1 | passed | 0.00 |
| `test_models.py::test_approval_deadline` | 3 | passed | 0.00 |
| `test_models.py::test_ending_keeps_its_reason` | 1 | passed | 0.00 |
| `test_models.py::test_item` | 40 | passed | 0.00 |
| `test_models.py::test_loan` | 30 | passed | 0.00 |
| `test_models.py::test_overdue_is_calculated` | 1 | passed | 0.00 |
| `test_models.py::test_pickup_times` | 4 | passed | 0.00 |
| `test_models.py::test_reservation` | 174 | passed | 0.01 |
| `test_models.py::test_wrong_code` | 1 | passed | 0.00 |
| `test_session.py::test_it_starts_and_stops_on_the_real_clock` | 1 | passed | 0.06 |
| `test_session.py::test_the_session_on_the_page` | 2 | passed | 0.13 |

## Runs on this code

- 2026-12-28 20:39 UTC, rest: 857 passed
