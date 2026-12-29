# Challenge 6, caching: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 9e039a521a68. First group begun 2026-12-28 20:45 UTC, last group 2026-12-28 20:45 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. Faster

- **Done:** One person searched for a drill, then four more people asked for the same, some in capitals. The test counted how often an item was opened.
- **Expected:** Only the first search opens items.
- **Happened:** items opened by the first search: 3; by the next four: 0
- **Test:** `test_cache.py::test_a_second_search_opens_no_item`, passed

## 2. Bookings from a list that never changes

- **Done:** 20 people booked 50 items at once, over HTTP. The cache was one that never hears of a change, so their results always said that everything is free.
- **Expected:** 50 are confirmed and 950 refused, each with the next free time. No item has more than one reservation.
- **Happened:** answered 200: 50; answered 409: 950; refusals with a next free time: 950; most reservations of one item: 1
- **Test:** `test_cache.py::test_20_people_book_50_items_from_results_that_never_change`, passed

## 3. Random bookings from old results

- **Done:** Six threads booked random times from results that were made before the first booking.
- **Expected:** No two confirmed reservations of an item overlap.
- **Happened:** confirmed: 21; refused: 339; overlaps: 0
- **Test:** `test_cache.py::test_random_bookings_from_out_of_date_results_never_overlap`, passed

## 4. A slot that has just gone

- **Done:** Cal's result showed the drill. Ben took it until noon, Cal searched again with a cache that never hears of a change, and then tried to borrow it.
- **Expected:** Cal still sees EQ-1001, but he is refused, and the next free time begins at 12:30.
- **Happened:** Cal still sees: EQ-1003, EQ-1001, EQ-1002; the answer: The slot is taken for part of that time.; the next free time begins: 12:30
- **Test:** `test_cache.py::test_search_shows_a_slot_that_has_just_gone`, passed

## 5. Compared with no cache

- **Done:** 250 random steps, four times over. After each step six random readers asked the program with the cache, and their answers were compared with those of a program without one. The text of everything kept was searched for private words.
- **Expected:** Every answer was true less than 5 seconds ago, and not before the last change. No private word is kept.
- **Happened, 0:** answers compared: 1500; of these not the newest: 50; oldest answer in seconds: 4; private words kept: 0
- **Happened, 1:** answers compared: 1500; of these not the newest: 52; oldest answer in seconds: 4; private words kept: 0
- **Happened, 2:** answers compared: 1500; of these not the newest: 56; oldest answer in seconds: 4; private words kept: 0
- **Happened, 3:** answers compared: 1500; of these not the newest: 44; oldest answer in seconds: 4; private words kept: 0
- **Test:** `test_cache.py::test_every_cached_answer_was_true_less_than_5_seconds_ago_and_since_the_last_change`, passed

## 6. Nothing private

- **Done:** Ana, who owns the drill, and Ben, who reserved it, opened its page. Then a stranger opened the same page.
- **Expected:** The stranger finds no address, no pickup code, no borrower and no reservation number.
- **Happened:** private words found: 0
- **Test:** `test_cache.py::test_no_private_field_reaches_another_member`, passed

## 7. The same with a page kept for the wrong person

- **Done:** The same steps, with a program that keeps the owner's page for everybody.
- **Expected:** Private words are found. This shows that the test above can fail.
- **Happened:** private words found: Benedetto, R-1, Secret Street
- **Test:** `test_cache.py::test_that_test_notices_a_page_kept_for_the_wrong_person`, passed

## 8. The slow reader

- **Done:** A reader stopped between reading and keeping, and a change came in that moment. Then somebody else asked. The same was done with a cache that does not look at the count of changes.
- **Expected:** The next reader gets the new state. Without the count he gets the old one.
- **Happened:** the next reader sees: new; without the count of changes: old
- **Test:** `test_cache.py::test_a_slow_reader_cannot_put_an_old_answer_back`, passed

## 9. Whoever waits for the slow reader

- **Done:** The next reader came after the change, while the slow one was still reading, and waited for his turn.
- **Expected:** He gets the new state.
- **Happened:** the slow reader sees: old; the next reader sees: new
- **Test:** `test_cache.py::test_whoever_asks_after_a_commit_does_not_get_what_was_read_before_it`, passed

## 10. 300 changes, 4 readers

- **Done:** The owner saved 300 numbered changes while four people read the item and a search, over HTTP.
- **Expected:** Nobody who asks after a change was answered reads a smaller number.
- **Happened:** answers read: 1802; old answers: 0
- **Test:** `test_cache.py::test_no_reader_gets_an_answer_from_before_a_finished_change`, passed

## 11. The same with old answers put back

- **Done:** The same, with a cache that does not look at the count of changes.
- **Expected:** More than 0 old answers. This shows that the test above can fail.
- **Happened:** answers read: 1324; old answers: 32
- **Test:** `test_cache.py::test_that_test_notices_an_old_answer_put_back`, passed

## 12. 40 people miss at once

- **Done:** 40 threads asked for the same at the same moment, and nothing was kept yet.
- **Expected:** All 40 get the answer, and it is made once.
- **Happened:** people who got it: 40; times made: 1
- **Test:** `test_cache.py::test_40_people_who_miss_at_once_make_one_answer`, passed

## 13. A deadline that nobody saved

- **Done:** Ben's pickup deadline passed, and nothing was saved. Cal's page had been made one second before. Both opened the page at the deadline, and Cal again 4 seconds later.
- **Expected:** Ben sees at once that the time is free. Cal sees it when his page is 5 seconds old.
- **Happened:** Ben at 0 seconds: free; Cal at 0 seconds: taken; Cal at 4 seconds: free
- **Test:** `test_cache.py::test_a_deadline_that_passes_is_seen_after_5_seconds_and_at_once_by_those_it_concerns`, passed

## 14. Changes show at once

- **Done:** With a clock that stands still, a reservation was confirmed and cancelled, Ana changed her name, and she listed a new item. Cal looked after each.
- **Expected:** He sees each of them at once.
- **Happened:** shown at once: a confirmed reservation, a cancellation, a new name, a new item
- **Test:** `test_cache.py::test_changes_show_at_once`, passed

## 15. Free on a kept page

- **Done:** Ben opened the drill at 10:00:57. At 10:01:01 Cal got the kept page, and asked whether the drill is free from the minute that the page works out, and from the one that it would work out without its 10 seconds.
- **Expected:** Free from 10:02. Without the 10 seconds a free drill is called not free.
- **Happened:** the page says: 10:00:57, at 10:01:01; asked from: 10:02; the answer: free; from 10:01, without the 10 seconds: not free
- **Test:** `test_cache.py::test_a_free_item_is_called_free_on_a_page_from_the_cache`, passed

## 16. Borrow now on a kept page

- **Done:** The same in Chrome. Cal opened Borrow now on a page that was made 4 seconds before, filled in the return time and pressed the button.
- **Expected:** The page asks from 10:02, says that the time is free, and the reservation is confirmed.
- **Happened:** the page asks from: 12:00; the page says: Free for this whole time.
- **Test:** `test_browser.py::test_borrow_now_on_a_page_from_the_cache`, passed

## 17. 100 people, one slot, 1,000 times

- **Done:** 100 threads asked for one slot at the same moment, in 1,000 rounds, all through the file.
- **Expected:** One winner in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1; reservations in the file: 1000
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 18. A loan in two browsers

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

## 19. Every screen on a phone and on a desktop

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

## 20. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed
- ![time-not-free-phone](screens/time-not-free-phone.png)

## 21. Another way on after a reload without an answer

- **Done:** Ben loaded the page anew, and the question who he is got no answer. Then he pressed "ResourceHub" at the top, and not "Try again".
- **Expected:** The page still says that it did not load, and shows no sign-in form. As soon as there is an answer, Ben is still signed in.
- **Happened:** after a press on ResourceHub: This page did not load. No answer. Try again. Try again
- **Test:** `test_browser.py::test_no_other_way_on_after_a_reload_without_an_answer_signs_out`, passed

## 22. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed
- ![both-accounts-phone](screens/both-accounts-phone.png)

## 23. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 24. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour.; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 25. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed

## 26. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 27. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 28. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 29. A stranger with made-up addresses

- **Done:** The program was started as people start it. A stranger typed eight wrong passwords for Ana's account, and each time claimed to come from another address.
- **Expected:** The stranger is stopped at the sixth all the same.
- **Happened:** answers: [401, 401, 401, 401, 401, 429, 429, 429]
- **Test:** `test_accounts.py::test_a_made_up_address_gives_no_new_tries`, passed
