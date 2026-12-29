# Challenge 3, Multiple Clients, Concurrent Access: test report

Written by `run.py`. Do not edit.

Code 9a8fcd9bb243. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

**1,739 tests: 1,739 passed.**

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
| `test_calendar.py::test_random_bookings_never_overlap` | 100 | passed | 5.06 |
| `test_calendar.py::test_random_loans_keep_every_calendar_rule` | 200 | passed | 4.90 |
| `test_calendar.py::test_the_item_on_loan_keeps_its_window` | 1 | passed | 0.00 |
| `test_calendar.py::test_the_overlap_formula_agrees_with_counting` | 1 | passed | 0.00 |
| `test_calendar.py::test_two_windows_that_touch_are_still_two_windows` | 1 | passed | 0.00 |
| `test_calendar.py::test_weekly_repeat_keeps_the_local_time_when_the_clocks_change` | 1 | passed | 0.00 |
| `test_calendar.py::test_worked_example` | 7 | passed | 0.01 |
| `test_catalog.py::test_identical_units_are_separate_items` | 1 | passed | 0.00 |
| `test_catalog.py::test_items_never_affect_each_other` | 100 | passed | 0.41 |
| `test_catalog.py::test_the_same_slot_can_be_booked_on_every_item` | 1 | passed | 0.00 |
| `test_catalog.py::test_unknown_item` | 1 | passed | 0.00 |
| `test_console.py::test_a_passed_deadline_is_announced` | 1 | passed | 0.00 |
| `test_console.py::test_a_pending_borrower_sees_no_address` | 1 | passed | 0.00 |
| `test_console.py::test_a_whole_loan` | 1 | passed | 0.00 |
| `test_console.py::test_another_member_sees_that_a_slot_is_taken_and_not_by_whom` | 1 | passed | 0.00 |
| `test_console.py::test_bad_duration` | 5 | passed | 0.00 |
| `test_console.py::test_bad_lines_are_refused_and_the_loop_goes_on` | 32 | passed | 0.00 |
| `test_console.py::test_blank_line_and_quit` | 1 | passed | 0.00 |
| `test_console.py::test_deadlines_of_several_items_are_announced_in_time_order` | 1 | passed | 0.00 |
| `test_console.py::test_duration` | 3 | passed | 0.00 |
| `test_console.py::test_edit` | 1 | passed | 0.00 |
| `test_console.py::test_only_the_borrower_sees_the_code_and_the_address` | 1 | passed | 0.01 |
| `test_console.py::test_people_read_what_others_did_when_they_come_back` | 1 | passed | 0.00 |
| `test_console.py::test_request_is_read_in_the_items_time_zone` | 1 | passed | 0.01 |
| `test_console.py::test_the_address_is_hidden_again_when_the_reservation_is_no_longer_confirmed` | 3 | passed | 0.00 |
| `test_console.py::test_the_operator_sees_a_loan_only_while_it_is_disputed` | 1 | passed | 0.00 |
| `test_deadlines.py::test_24_hours_are_24_real_hours_when_the_clocks_change` | 1 | passed | 0.00 |
| `test_deadlines.py::test_a_late_repair_does_not_rewrite_the_reason` | 1 | passed | 0.00 |
| `test_deadlines.py::test_an_entry_carries_the_time_of_the_deadline` | 1 | passed | 0.00 |
| `test_deadlines.py::test_approval_times_out_at_the_deadline` | 1 | passed | 0.00 |
| `test_deadlines.py::test_item_not_ready_when_it_is_not` | 1 | passed | 0.00 |
| `test_deadlines.py::test_no_answer_for_48_hours_disputes_the_return` | 1 | passed | 0.00 |
| `test_deadlines.py::test_pickup_missed_when_the_item_is_ready` | 1 | passed | 0.00 |
| `test_deadlines.py::test_random_steps_never_break_a_rule` | 200 | passed | 0.28 |
| `test_deadlines.py::test_the_loan_on_the_clock` | 1 | passed | 0.00 |
| `test_deadlines.py::test_the_start_is_the_deadline_when_it_comes_first` | 1 | passed | 0.00 |
| `test_desk.py::test_each_record_changed_gets_its_own_entry` | 1 | passed | 0.00 |
| `test_desk.py::test_ending_a_reservation_keeps_who_ended_it` | 4 | passed | 0.00 |
| `test_desk.py::test_every_command_in_every_situation` | 336 | passed | 0.04 |
| `test_desk.py::test_leaving_service_declines_a_pending_request` | 3 | passed | 0.00 |
| `test_desk.py::test_only_a_confirmed_reservation_gets_a_code` | 1 | passed | 0.00 |
| `test_desk.py::test_only_possible_combinations_are_reached` | 20 | passed | 0.04 |
| `test_desk.py::test_retiring_cancels_a_confirmed_reservation` | 1 | passed | 0.00 |
| `test_desk.py::test_second_handover_starts_no_second_loan` | 1 | passed | 0.00 |
| `test_exceptions.py::test_a_fault_found_while_the_item_is_not_on_loan` | 2 | passed | 0.00 |
| `test_exceptions.py::test_a_lost_item_that_was_not_on_loan` | 3 | passed | 0.00 |
| `test_exceptions.py::test_a_lost_item_that_was_on_loan` | 2 | passed | 0.00 |
| `test_exceptions.py::test_a_request_is_pending_when_the_item_leaves_service` | 3 | passed | 0.00 |
| `test_exceptions.py::test_an_item_damaged_while_on_loan` | 2 | passed | 0.00 |
| `test_exceptions.py::test_an_item_on_loan_cannot_be_removed` | 1 | passed | 0.00 |
| `test_exceptions.py::test_an_item_that_comes_back_late` | 1 | passed | 0.00 |
| `test_exceptions.py::test_an_item_that_is_still_not_ready_for_the_next_borrower` | 4 | passed | 0.00 |
| `test_exceptions.py::test_approving_a_request_whose_slot_has_gone` | 1 | passed | 0.00 |
| `test_exceptions.py::test_borrow_now_while_overdue_or_awaiting_inspection` | 1 | passed | 0.00 |
| `test_exceptions.py::test_owner_and_borrower_disagree_about_a_return` | 2 | passed | 0.00 |
| `test_exceptions.py::test_the_borrower_never_collects` | 1 | passed | 0.00 |
| `test_exceptions.py::test_the_owner_cancels_and_frees_or_blocks_the_slot` | 1 | passed | 0.00 |
| `test_exceptions.py::test_the_owner_never_answers_a_request` | 1 | passed | 0.00 |
| `test_exceptions.py::test_the_owner_never_answers_it_is_back` | 1 | passed | 0.00 |
| `test_exceptions.py::test_two_people_want_the_same_slot` | 1 | passed | 0.00 |
| `test_issues.py::test_a_damage_report_closes_when_the_item_is_retired` | 1 | passed | 0.00 |
| `test_issues.py::test_a_loss_closes_when_the_item_is_found_and_the_damage_stays_open` | 1 | passed | 0.00 |
| `test_issues.py::test_a_lost_and_found_item_is_still_checked_for_its_loan` | 1 | passed | 0.00 |
| `test_issues.py::test_a_switch_that_is_already_set_changes_nothing` | 1 | passed | 0.00 |
| `test_issues.py::test_a_wrong_code_changes_one_number_and_nothing_else` | 1 | passed | 0.00 |
| `test_issues.py::test_borrow_now_off_stops_only_borrow_now` | 1 | passed | 0.00 |
| `test_issues.py::test_damage_found_after_the_return_belongs_to_the_loan_that_just_ended` | 1 | passed | 0.00 |
| `test_issues.py::test_damage_found_while_awaiting_inspection_waits_for_the_inspection` | 1 | passed | 0.00 |
| `test_issues.py::test_each_account_is_given_once` | 1 | passed | 0.00 |
| `test_issues.py::test_one_person_lends_one_item_and_borrows_another` | 1 | passed | 0.00 |
| `test_issues.py::test_only_a_real_try_is_counted` | 1 | passed | 0.00 |
| `test_issues.py::test_only_the_next_reservation_is_at_risk` | 1 | passed | 0.00 |
| `test_issues.py::test_settling_a_dispute_closes_the_loss_too` | 1 | passed | 0.00 |
| `test_issues.py::test_the_checks_of_a_loan_and_of_a_repair` | 1 | passed | 0.00 |
| `test_issues.py::test_the_fifth_wrong_code_replaces_the_code` | 1 | passed | 0.00 |
| `test_issues.py::test_the_switches_leave_existing_reservations_alone` | 1 | passed | 0.00 |
| `test_issues.py::test_the_time_zone_cannot_be_edited` | 1 | passed | 0.00 |
| `test_models.py::test_a_code_is_not_even_read_outside_its_time` | 4 | passed | 0.00 |
| `test_models.py::test_approval_deadline` | 3 | passed | 0.00 |
| `test_models.py::test_ending_keeps_its_reason` | 1 | passed | 0.00 |
| `test_models.py::test_item` | 40 | passed | 0.00 |
| `test_models.py::test_loan` | 30 | passed | 0.00 |
| `test_models.py::test_overdue_is_calculated` | 1 | passed | 0.00 |
| `test_models.py::test_pickup_times` | 4 | passed | 0.00 |
| `test_models.py::test_reservation` | 174 | passed | 0.01 |
| `test_models.py::test_wrong_code_changes_one_number` | 1 | passed | 0.00 |
| `test_next_free.py::test_borrow_now_while_the_item_is_not_ready` | 1 | passed | 0.00 |
| `test_next_free.py::test_no_next_time_is_named_for_an_item_that_takes_no_requests` | 1 | passed | 0.00 |
| `test_next_free.py::test_seconds_are_rounded_up_to_a_time_you_can_type` | 1 | passed | 0.00 |
| `test_next_free.py::test_the_loser_reads_the_next_free_time_and_not_who_won` | 1 | passed | 0.00 |
| `test_next_free.py::test_the_next_free_time` | 5 | passed | 0.00 |
| `test_next_free.py::test_the_next_free_time_agrees_with_trying_every_minute` | 200 | passed | 0.29 |
| `test_people.py::test_a_past_borrower_is_another_member` | 1 | passed | 0.00 |
| `test_people.py::test_every_public_step_of_the_desk_is_in_the_table` | 1 | passed | 0.00 |
| `test_people.py::test_nobody_borrows_their_own_item` | 1 | passed | 0.00 |
| `test_people.py::test_permission_comes_before_every_other_check` | 1 | passed | 0.00 |
| `test_people.py::test_who_may_do_each_step` | 120 | passed | 0.00 |
| `test_races.py::test_100_competing_requests_are_approved_at_once` | 1 | passed | 1.20 |
| `test_races.py::test_100_people_race_for_one_slot_1000_times` | 1 | passed | 11.55 |
| `test_races.py::test_a_block_and_a_booking_at_once` | 2 | passed | 0.22 |
| `test_races.py::test_a_block_and_a_booking_without_the_lock_both_succeed` | 1 | passed | 0.00 |
| `test_races.py::test_a_handover_as_the_deadline_passes` | 1 | passed | 0.17 |
| `test_races.py::test_approvals_without_the_lock_can_confirm_two` | 1 | passed | 0.03 |
| `test_races.py::test_items_listed_at_once_get_different_codes` | 1 | passed | 0.02 |
| `test_races.py::test_looking_waits_for_a_change_and_other_items_do_not` | 1 | passed | 0.00 |
| `test_races.py::test_no_hour_and_no_pickup_code_is_lost` | 1 | passed | 0.02 |
| `test_races.py::test_the_lock_covers_the_whole_gap` | 1 | passed | 0.19 |
| `test_races.py::test_the_same_race_without_the_lock_is_lost` | 1 | passed | 0.31 |
| `test_races.py::test_time_spent_waiting_for_the_lock_counts` | 1 | passed | 0.05 |
| `test_races.py::test_twenty_terminals_type_at_random` | 1 | passed | 13.33 |
| `test_server.py::test_100_terminals_race_for_each_of_20_slots` | 1 | passed | 1.08 |
| `test_server.py::test_a_terminal_that_does_not_read_holds_up_nobody` | 1 | passed | 0.30 |
| `test_server.py::test_a_whole_line_counts_even_if_nobody_reads_the_answer` | 1 | passed | 0.00 |
| `test_server.py::test_each_terminal_has_its_own_person` | 1 | passed | 0.00 |
| `test_server.py::test_half_a_line_is_not_a_command` | 1 | passed | 0.00 |
| `test_server.py::test_help_has_no_empty_line` | 1 | passed | 0.00 |
| `test_server.py::test_quit_ends_one_terminal` | 1 | passed | 0.00 |
| `test_server.py::test_strange_input_does_not_stop_the_server` | 2 | passed | 0.01 |
| `test_server.py::test_the_loser_is_shown_the_next_free_time` | 1 | passed | 0.00 |
| `test_session.py::test_the_three_terminals_on_the_page` | 1 | passed | 0.12 |

## Runs on this code

- 2026-12-28 20:39 UTC, rest: 1,739 passed
