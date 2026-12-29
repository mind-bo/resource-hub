# Challenge 1, Many Items, One Borrower: test report

Written by `run.py`. Do not edit.

Code 68769888d7ca. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

**1,318 tests: 1,318 passed.**

## Every test

Cases of one test are one line. Each case is in `raw/`.

| Test | Cases | Result | Seconds |
|---|---|---|---|
| `test_calendar.py::test_a_block_cannot_override_a_confirmed_reservation` | 4 | passed | 0.00 |
| `test_calendar.py::test_a_booking_lasts_at_least_one_hour` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_failed_inspection_frees_nothing_until_the_repair_passes` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_late_item_cancels_the_next_reservation_as_not_ready` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_missed_pickup_and_a_cancellation_free_the_slot` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_needed_window_stays_until_the_reservation_is_gone` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_past_window_can_go` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_period_fits_in_a_window` | 4 | passed | 0.00 |
| `test_calendar.py::test_a_period_stays_out_of_an_owner_block` | 5 | passed | 0.00 |
| `test_calendar.py::test_a_repeat_has_a_limit` | 2 | passed | 0.00 |
| `test_calendar.py::test_a_repeat_that_lands_on_a_skipped_time_adds_nothing` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_return_on_time_keeps_the_whole_buffer` | 1 | passed | 0.00 |
| `test_calendar.py::test_a_window_can_be_replaced_while_a_reservation_needs_it` | 1 | passed | 0.00 |
| `test_calendar.py::test_an_early_return_frees_the_slot_once_the_inspection_passes` | 1 | passed | 0.00 |
| `test_calendar.py::test_an_item_without_a_window_cannot_be_borrowed` | 1 | passed | 0.00 |
| `test_calendar.py::test_approving_a_request_whose_slot_has_gone_declines_it` | 2 | passed | 0.00 |
| `test_calendar.py::test_bad_periods` | 1 | passed | 0.00 |
| `test_calendar.py::test_borrow_now_cannot_run_into_the_next_reservation` | 1 | passed | 0.00 |
| `test_calendar.py::test_borrow_now_counts_from_the_minute_that_has_begun` | 1 | passed | 0.00 |
| `test_calendar.py::test_borrow_now_declines_overlapping_requests` | 1 | passed | 0.00 |
| `test_calendar.py::test_commands_need_the_right_reservation` | 1 | passed | 0.00 |
| `test_calendar.py::test_overlap_counts_both_buffers` | 1 | passed | 0.00 |
| `test_calendar.py::test_pending_requests_do_not_hold_the_slot` | 1 | passed | 0.00 |
| `test_calendar.py::test_random_bookings_never_overlap` | 100 | passed | 3.16 |
| `test_calendar.py::test_random_loans_keep_every_calendar_rule` | 200 | passed | 4.59 |
| `test_calendar.py::test_the_item_on_loan_keeps_its_window` | 1 | passed | 0.00 |
| `test_calendar.py::test_the_overlap_formula_agrees_with_counting` | 1 | passed | 0.00 |
| `test_calendar.py::test_two_windows_that_touch_are_still_two_windows` | 1 | passed | 0.00 |
| `test_calendar.py::test_weekly_repeat_keeps_the_local_time_when_the_clocks_change` | 1 | passed | 0.00 |
| `test_calendar.py::test_worked_example` | 7 | passed | 0.01 |
| `test_catalog.py::test_identical_units_are_separate_items` | 1 | passed | 0.00 |
| `test_catalog.py::test_items_never_affect_each_other` | 100 | passed | 0.20 |
| `test_catalog.py::test_the_same_slot_can_be_booked_on_every_item` | 1 | passed | 0.00 |
| `test_catalog.py::test_unknown_item` | 1 | passed | 0.00 |
| `test_console.py::test_a_passed_deadline_is_announced` | 1 | passed | 0.00 |
| `test_console.py::test_a_whole_loan` | 1 | passed | 0.00 |
| `test_console.py::test_bad_duration` | 5 | passed | 0.00 |
| `test_console.py::test_bad_lines_are_refused_and_the_loop_goes_on` | 23 | passed | 0.00 |
| `test_console.py::test_blank_line_and_quit` | 1 | passed | 0.00 |
| `test_console.py::test_deadlines_of_several_items_are_announced_in_time_order` | 1 | passed | 0.00 |
| `test_console.py::test_duration` | 3 | passed | 0.00 |
| `test_console.py::test_request_is_read_in_the_items_time_zone` | 1 | passed | 0.01 |
| `test_console.py::test_the_address_is_shown_only_after_confirmation` | 1 | passed | 0.00 |
| `test_deadlines.py::test_24_hours_are_24_real_hours_when_the_clocks_change` | 1 | passed | 0.00 |
| `test_deadlines.py::test_a_late_repair_does_not_rewrite_the_reason` | 1 | passed | 0.00 |
| `test_deadlines.py::test_an_entry_carries_the_time_of_the_deadline` | 1 | passed | 0.00 |
| `test_deadlines.py::test_approval_times_out_at_the_deadline` | 1 | passed | 0.00 |
| `test_deadlines.py::test_item_not_ready_when_it_is_not` | 1 | passed | 0.00 |
| `test_deadlines.py::test_no_answer_for_48_hours_disputes_the_return` | 1 | passed | 0.00 |
| `test_deadlines.py::test_pickup_missed_when_the_item_is_ready` | 1 | passed | 0.00 |
| `test_deadlines.py::test_random_steps_never_break_a_rule` | 200 | passed | 0.22 |
| `test_deadlines.py::test_the_loan_on_the_clock` | 1 | passed | 0.00 |
| `test_deadlines.py::test_the_start_is_the_deadline_when_it_comes_first` | 1 | passed | 0.00 |
| `test_desk.py::test_each_record_changed_gets_its_own_entry` | 1 | passed | 0.00 |
| `test_desk.py::test_ending_a_reservation_keeps_who_ended_it` | 4 | passed | 0.00 |
| `test_desk.py::test_every_command_in_every_situation` | 336 | passed | 0.00 |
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
| `test_models.py::test_reservation` | 174 | passed | 0.00 |
| `test_models.py::test_wrong_code` | 1 | passed | 0.00 |
| `test_session.py::test_it_starts_and_stops_on_the_real_clock` | 1 | passed | 0.04 |
| `test_session.py::test_the_session_on_the_page` | 1 | passed | 0.06 |

## Runs on this code

- 2026-12-28 20:39 UTC, rest: 1,318 passed
