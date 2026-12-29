# Challenge 5, SQLite: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code deb8b2b35067. First group begun 2026-12-28 20:40 UTC, last group 2026-12-28 20:40 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. Killed in a burst of bookings

- **Done:** Eight clients booked as fast as they could. The program was killed at a random moment and started again on the same file, 8 times. The same was done with a program that answers before it saves (LateCommit, 8 times) and with one that saves statement by statement (NoTransactions, 16 times).
- **Expected:** The real program has no round with a problem: nothing that was said is lost, nothing is half saved, and asking again is safe. Both broken programs have at least one.
- **Happened, the real program:** Pending and Confirmed answers: 645 Pending, 617 Confirmed; requests without an answer: 64; of these saved: 9; rounds with a problem: 0 of 8
- **Happened, LateCommit:** Pending and Confirmed answers: 763 Pending, 733 Confirmed; requests without an answer: 64; of these saved: 0; rounds with a problem: 8 of 8
- **Happened, NoTransactions:** Pending and Confirmed answers: 1062 Pending, 997 Confirmed; requests without an answer: 128; of these saved: 6; rounds with a problem: 14 of 16
- **Test:** `test_crash.py::test_killed_in_a_burst_of_bookings`, passed

## 2. A crash at every step of a handover

- **Done:** The program was killed before each statement of a handover, and once more after the commit. Then it was started again, and the same request was sent again.
- **Expected:** Nothing is saved at every place before the commit, everything after it, and never a half. Asking again always ends with one loan.
- **Happened:** places: 38; nothing saved: 37; all saved: 1; half saved: 0
- **Test:** `test_crash.py::test_a_crash_at_every_step_of_a_handover`, passed

## 3. The same without transactions

- **Done:** The same handover, with a program that saves statement by statement.
- **Expected:** At least 5 places leave half a handover. This shows that the test above can fail.
- **Happened:** places: 36; half saved: 8
- **Test:** `test_crash.py::test_the_test_above_finds_half_a_handover`, passed

## 4. Every screen after a restart

- **Done:** The program stopped in the middle of a dispute and started again. What Ana, Ben and Cal read on every screen was compared with what they read before.
- **Expected:** No answer is different.
- **Happened:** answers compared: 33; different: 0
- **Test:** `test_restart.py::test_every_screen_is_the_same_after_a_restart`, passed

## 5. The same request key after a restart

- **Done:** Ben sent a request. The program started again, and he sent it once more with the same key.
- **Expected:** He gets the first answer, letter by letter, and there is one reservation.
- **Happened:** the answer: 200, R-1 Pending; answers that differ from the first: 0
- **Test:** `test_restart.py::test_the_same_key_gives_the_first_answer_after_a_restart`, passed

## 6. Off for three days

- **Done:** R-1 was Confirmed and R-2 was Pending when the program stopped on Friday. It started again on Monday.
- **Expected:** Both are Expired, each at its own time on Saturday, on the first look and also after the sweep has saved it.
- **Happened:** times in the history, only looked at: R-2 expired: approval timed out, Sat, Jan 9, 2027, 10:00 AM; R-1 expired: pickup missed, Sat, Jan 9, 2027, 2:30 PM; times in the history, saved by the sweep: R-2 expired: approval timed out, Sat, Jan 9, 2027, 10:00 AM; R-1 expired: pickup missed, Sat, Jan 9, 2027, 2:30 PM
- **Test:** `test_restart.py::test_deadlines_that_passed_while_the_program_was_off`, passed

## 7. The real program sweeps by itself

- **Done:** A request ran out while the program was off. Then main.py was started, and nobody asked it for anything.
- **Expected:** The file has the request as Expired.
- **Happened:** R-1 in the file: Expired
- **Test:** `test_restart.py::test_the_program_starts_the_sweep`, passed

## 8. Reminders without a visitor

- **Done:** Time passed to one hour before the pickup, and nobody opened the item.
- **Expected:** The sweep reminds Ana and Ben once each.
- **Happened:** reminders: Ana: pickup is near; Ben: pickup is near
- **Test:** `test_notifications.py::test_reminders_come_without_a_visitor`, passed

## 9. One item fails in the sweep

- **Done:** A deadline passed on three items, and an error was put into the second.
- **Expected:** The first and the third are saved as finished.
- **Happened:** items finished: EQ-1001, EQ-1003
- **Test:** `test_restart.py::test_the_sweep_goes_on_when_one_item_fails`, passed

## 10. Saved and loaded, or kept in memory

- **Done:** 300 random commands for three items were given to desks that are loaded and saved each time, and to desks that stay in memory. This was done 30 times.
- **Expected:** All 9,000 commands have the same answer, and all 90 items are equal at the end.
- **Happened, in 30 cases:** commands with the same answer: 9,000; items equal at the end: 90
- **Test:** `test_catalog.py::test_a_saved_desk_is_the_same_as_one_that_stays_in_memory`, passed

## 11. A full disk

- **Done:** The file was not allowed to grow, and 100 requests were written in one transaction. Then it could grow again.
- **Expected:** The transaction fails, no row is added, and the next command works.
- **Happened:** rows before: 304; rows after: 304
- **Test:** `test_restart.py::test_a_full_disk_leaves_nothing_behind`, passed

## 12. What the file refuses by itself

- **Done:** Nine wrong changes were made straight in the file, past the program.
- **Expected:** SQLite refuses each of them and names the rule.
- **Happened, a second open loan:** the refusal: UNIQUE constraint failed: loans.item_id
- **Happened, a second loan for one reservation:** the refusal: UNIQUE constraint failed: loans.item_id, loans.reservation_id
- **Happened, an email used twice:** the refusal: UNIQUE constraint failed: members.email
- **Happened, an item code used twice:** the refusal: UNIQUE constraint failed: items.display_code
- **Happened, deleting an item:** the refusal: FOREIGN KEY constraint failed
- **Happened, a borrower without an account:** the refusal: FOREIGN KEY constraint failed
- **Happened, expired without a reason:** the refusal: CHECK constraint failed: (state IN ('Declined', 'Cancelled', 'Expired')) = (end_reason IS NOT NULL)
- **Happened, a state that does not exist:** the refusal: CHECK constraint failed: state IN ('Pending', 'Confirmed', 'Fulfilled', 'Declined', 'Cancelled', 'Expired')
- **Happened, a word for a number:** the refusal: cannot store TEXT value in INTEGER column items.paused
- **Test:** `test_restart.py::test_what_the_file_refuses_by_itself`, passed

## 13. 100 people, one slot, 1,000 times

- **Done:** 100 threads asked for one slot at the same moment, in 1,000 rounds, all through the file.
- **Expected:** One winner in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1; reservations in the file: 1000
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 14. Times of notifications

- **Done:** At one moment Ben asked for a drill in Detroit and for a saw in Chicago. Ana read her notifications, and the test read the file.
- **Expected:** 10:00 in Detroit and 9:00 in Chicago. The file holds one time, 15:00 in UTC.
- **Happened:** Detroit: 2027-01-08T10:00:00-05:00; Chicago: 2027-01-08T09:00:00-06:00; in the file: 2027-01-08T15:00:00.000000+00:00
- **Test:** `test_notifications.py::test_times_are_on_the_clock_of_the_item`, passed

## 15. A loan in two browsers

- **Done:** Ana on a desktop and Ben on a phone went through one loan, through the pages only. Under Notifications, Ana read when Ben had asked. Ben's browser was set to Tokyo.
- **Expected:** Ben's request reads 10:00 AM, Ben reads the times beside the drill, the loan ends as Returned, and no script fails.
- **Happened:** the code Ben reads: 4821; the time Ben reads in Tokyo: Sat, Jan 9, 2027, 2:00 PM. Collect it by 2:30 PM; the loan at the end: Returned; script errors: 0
- **Test:** `test_browser.py::test_an_owner_and_a_borrower_complete_a_loan_in_two_browsers`, passed
- ![loan-1-request-sent-phone](screens/loan-1-request-sent-phone.png)
- ![loan-2-request-waits-desktop](screens/loan-2-request-waits-desktop.png)
- ![loan-3-code-phone](screens/loan-3-code-phone.png)
- ![loan-4-hand-over-desktop](screens/loan-4-hand-over-desktop.png)
- ![loan-5-on-loan-phone](screens/loan-5-on-loan-phone.png)
- ![loan-6-is-it-back-desktop](screens/loan-6-is-it-back-desktop.png)
- ![loan-7-inspect-desktop](screens/loan-7-inspect-desktop.png)
- ![loan-8-returned-phone](screens/loan-8-returned-phone.png)

## 16. Every screen on a phone and on a desktop

- **Done:** Every screen was opened at 390 and at 1280 pixels, and also a dialog, a settled report and a long list of windows. On the phone the menu and the search were opened too.
- **Expected:** Nothing is wider than the window, and nothing to press is lower than 40 pixels.
- **Happened, phone:** screens: 19; wider than the window: 0; lower than 40 px: 0
- **Happened, desktop:** screens: 17; wider than the window: 0; lower than 40 px: 0
- **Test:** `test_browser.py::test_every_screen_is_usable`, passed
- ![sign-in-phone](screens/sign-in-phone.png)
- ![sign-in-desktop](screens/sign-in-desktop.png)
- ![explore-phone](screens/explore-phone.png)
- ![explore-desktop](screens/explore-desktop.png)
- ![item-phone](screens/item-phone.png)
- ![item-desktop](screens/item-desktop.png)
- ![reserve-phone](screens/reserve-phone.png)
- ![reserve-desktop](screens/reserve-desktop.png)
- ![borrowing-phone](screens/borrowing-phone.png)
- ![borrowing-desktop](screens/borrowing-desktop.png)
- ![equipment-phone](screens/equipment-phone.png)
- ![equipment-desktop](screens/equipment-desktop.png)
- ![manage-phone](screens/manage-phone.png)
- ![manage-desktop](screens/manage-desktop.png)
- ![new-phone](screens/new-phone.png)
- ![new-desktop](screens/new-desktop.png)
- ![edit-phone](screens/edit-phone.png)
- ![edit-desktop](screens/edit-desktop.png)
- ![requests-phone](screens/requests-phone.png)
- ![requests-desktop](screens/requests-desktop.png)
- ![pickup-phone](screens/pickup-phone.png)
- ![pickup-desktop](screens/pickup-desktop.png)
- ![notifications-phone](screens/notifications-phone.png)
- ![notifications-desktop](screens/notifications-desktop.png)
- ![activity-phone](screens/activity-phone.png)
- ![activity-desktop](screens/activity-desktop.png)
- ![profile-phone](screens/profile-phone.png)
- ![profile-desktop](screens/profile-desktop.png)
- ![dialog-retire-phone](screens/dialog-retire-phone.png)
- ![menu-open-phone](screens/menu-open-phone.png)

## 17. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed
- ![time-not-free-phone](screens/time-not-free-phone.png)

## 18. Another way on after a reload without an answer

- **Done:** Ben loaded the page anew, and the question who he is got no answer. Then he pressed "ResourceHub" at the top, and not "Try again".
- **Expected:** The page still says that it did not load, and shows no sign-in form. As soon as there is an answer, Ben is still signed in.
- **Happened:** after a press on ResourceHub: This page did not load. No answer. Try again. Try again
- **Test:** `test_browser.py::test_no_other_way_on_after_a_reload_without_an_answer_signs_out`, passed

## 19. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed
- ![both-accounts-phone](screens/both-accounts-phone.png)

## 20. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 21. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour.; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 22. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed

## 23. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 24. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 25. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 26. A stranger with made-up addresses

- **Done:** The program was started as people start it. A stranger typed eight wrong passwords for Ana's account, and each time claimed to come from another address.
- **Expected:** The stranger is stopped at the sixth all the same.
- **Happened:** answers: [401, 401, 401, 401, 401, 429, 429, 429]
- **Test:** `test_accounts.py::test_a_made_up_address_gives_no_new_tries`, passed
