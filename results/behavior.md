# Challenge 7, pagination: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code eb59016df5db. First group begun 2026-12-28 20:45 UTC, last group 2026-12-28 20:45 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. A walk to the end, by a person

- **Done:** In Chrome, Cal pressed Show more until the button was gone. The list had 60 items. Before each of the first two presses Ana listed one item, retired one that Cal had seen and one that he had not, and moved one to another area.
- **Expected:** Every item that nobody touched is on the screen exactly once. Of the changed ones, only the item that was moved after it was shown may be there twice.
- **Happened:** presses: 3; lines on the screen: 61; items that nobody touched: 54; of these missing: 0; of these twice: 0; what became of each changed item: EQ-1061, listed: 1 times; EQ-1005, retired after it was shown: 1 times; EQ-1031, retired before it was shown: 0 times; EQ-1008, moved after it was shown: 2 times; EQ-1062, listed: 1 times; EQ-1012, retired after it was shown: 1 times; EQ-1051, retired before it was shown: 0 times; EQ-1056, moved before it was shown: 1 times
- **Test:** `test_browser.py::test_a_person_walks_to_the_end_while_items_change`, passed

## 2. Two quick presses

- **Done:** 47 items. The button Show more was pressed twice in the same moment.
- **Expected:** 40 lines, and all of them different.
- **Happened:** lines: 40; different: 40
- **Test:** `test_browser.py::test_two_quick_presses_bring_one_page`, passed

## 3. A page that does not come

- **Done:** On a phone, the connection was cut before the second page. Then the button was pressed again, with the connection back.
- **Expected:** The message is in the visible part of the page, and the 20 lines stay. The next press brings the page, and no line moves.
- **Happened:** message in view: True; moved in px: 0.0
- **Test:** `test_browser.py::test_a_page_that_does_not_come_is_said_beside_the_button`, passed
- ![show-more-phone](screens/show-more-phone.png)
- ![lines-not-loaded-phone](screens/lines-not-loaded-phone.png)

## 4. Another way on after a reload without an answer

- **Done:** Ben loaded the page anew, and the question who he is got no answer. Then he pressed "ResourceHub" at the top, and not "Try again".
- **Expected:** The page still says that it did not load, and shows no sign-in form. As soon as there is an answer, Ben is still signed in.
- **Happened:** after a press on ResourceHub: This page did not load. No answer. Try again. Try again
- **Test:** `test_browser.py::test_no_other_way_on_after_a_reload_without_an_answer_signs_out`, passed

## 5. Back from an item

- **Done:** Cal searched, pressed Show more, opened an item far down in the list, and pressed Back in the browser.
- **Expected:** The same 40 lines at the same place, without a request.
- **Happened:** lines after Back: 40; moved in px: 0
- **Test:** `test_browser.py::test_back_leads_to_the_same_place`, passed

## 6. What ended last

- **Done:** Ben opened Pickup and return after a missed pickup, and again when 21 other things of his in the past list began later. Cal opened it after a loan that was inspected.
- **Expected:** The missed pickup is found. Behind 21 later ones the page shows nothing about the past, and no older ending. Cal reads that his return was acknowledged.
- **Happened:** with a missed pickup Ben reads: Expired: pickup missed; with 21 later ones Ben reads: You have no reservation or loan of this item.; after a passed inspection Cal reads: Return acknowledged
- **Test:** `test_browser.py::test_what_ended_last_is_found_or_left_out`, passed

## 7. 144 walks while the list changes

- **Done:** 12 walks for each of 12 starts, with random filters and pages of 3 lines. Between the pages items were listed, changed, retired and moved. Counted are the items that stayed in the list and in their place.
- **Expected:** Each of these is shown once. None is repeated, and none is missing.
- **Happened, 0:** walks: 12; shown once: 264; repeated: 0; missing: 0
- **Happened, 1:** walks: 12; shown once: 528; repeated: 0; missing: 0
- **Happened, 2:** walks: 12; shown once: 233; repeated: 0; missing: 0
- **Happened, 3:** walks: 12; shown once: 259; repeated: 0; missing: 0
- **Happened, 4:** walks: 12; shown once: 307; repeated: 0; missing: 0
- **Happened, 5:** walks: 12; shown once: 556; repeated: 0; missing: 0
- **Happened, 6:** walks: 12; shown once: 165; repeated: 0; missing: 0
- **Happened, 7:** walks: 12; shown once: 179; repeated: 0; missing: 0
- **Happened, 8:** walks: 12; shown once: 261; repeated: 0; missing: 0
- **Happened, 9:** walks: 12; shown once: 302; repeated: 0; missing: 0
- **Happened, 10:** walks: 12; shown once: 342; repeated: 0; missing: 0
- **Happened, 11:** walks: 12; shown once: 214; repeated: 0; missing: 0
- **Test:** `test_lists.py::test_a_walk_while_the_list_changes`, passed

## 8. The one way to see an item twice

- **Done:** Pages of one line. Ana moved EQ-1001 to another area after the reader had passed it.
- **Expected:** EQ-1001 is seen twice, as the page says. This is the one exception.
- **Happened:** the codes in order: EQ-1001, EQ-1002, EQ-1001, EQ-1003
- **Test:** `test_lists.py::test_the_one_way_to_see_an_item_twice`, passed

## 9. By number instead

- **Done:** The same list, asked for with OFFSET and with a place. A new item came near the reader, and later two near the reader were retired.
- **Expected:** By number EQ-1002 comes again, and then EQ-1003 is never shown. By place nothing is repeated or missing.
- **Happened:** page 1: EQ-1001, EQ-1002; page 2 by number, after a new item near the reader: EQ-1002, EQ-1003; page 2 by number, after two near the reader are retired: EQ-1004; page 2 by place: EQ-1003, EQ-1004
- **Test:** `test_lists.py::test_page_numbers_repeat_and_skip`, passed

## 10. Page 1,000 as fast as page 1

- **Done:** Every page of three searches in a file with 4,000 items. Counted were the steps that SQLite needs, which are the same on every machine.
- **Expected:** No page needs four times the steps of the usual one.
- **Happened:** all items: pages: 196; all items: steps of the usual page: 2548; all items: most steps: 2643; the name "tent": pages: 24; the name "tent": steps of the usual page: 3962; the name "tent": most steps: 4073; available now: pages: 171; available now: steps of the usual page: 16904; available now: most steps: 17112
- **Test:** `test_fill.py::test_the_last_page_is_as_much_work_as_the_first`, passed

## 11. An index for each question

- **Done:** SQLite was asked how it would search for each question of the lists.
- **Expected:** No table is read whole.
- **Happened:** questions: 16; whole tables read: 0
- **Test:** `test_fill.py::test_an_index_answers_every_question`, passed

## 12. The same answers as the desks

- **Done:** 8 runs of 200 random steps, often to the very moment of a deadline, and nobody sweeps. After each step the lists were compared with what the desks of all items say.
- **Expected:** No difference.
- **Happened, 0:** lines compared: /api/activity: 1,248, /api/borrowing: 18, /api/disputes: 4, /api/equipment: 55, /api/items/EQ-1002/activity: 252, /api/past: 265, /api/requests: 15, a search without a time: 544, available now: 349, a search by time: 345
- **Happened, 1:** lines compared: /api/activity: 1,062, /api/borrowing: 4, /api/disputes: 0, /api/equipment: 35, /api/items/EQ-1002/activity: 286, /api/past: 283, /api/requests: 3, a search without a time: 416, available now: 461, a search by time: 325
- **Happened, 2:** lines compared: /api/activity: 499, /api/borrowing: 1, /api/disputes: 0, /api/equipment: 60, /api/items/EQ-1002/activity: 118, /api/past: 172, /api/requests: 0, a search without a time: 550, available now: 200, a search by time: 158
- **Happened, 3:** lines compared: /api/activity: 669, /api/borrowing: 3, /api/disputes: 1, /api/equipment: 55, /api/items/EQ-1002/activity: 184, /api/past: 383, /api/requests: 4, a search without a time: 432, available now: 477, a search by time: 299
- **Happened, 4:** lines compared: /api/activity: 1,438, /api/borrowing: 12, /api/disputes: 5, /api/equipment: 60, /api/items/EQ-1002/activity: 120, /api/past: 347, /api/requests: 7, a search without a time: 416, available now: 450, a search by time: 332
- **Happened, 5:** lines compared: /api/activity: 1,035, /api/borrowing: 4, /api/disputes: 0, /api/equipment: 60, /api/items/EQ-1002/activity: 133, /api/past: 349, /api/requests: 2, a search without a time: 434, available now: 288, a search by time: 178
- **Happened, 6:** lines compared: /api/activity: 1,361, /api/borrowing: 16, /api/disputes: 0, /api/equipment: 55, /api/items/EQ-1002/activity: 315, /api/past: 455, /api/requests: 9, a search without a time: 567, available now: 517, a search by time: 299
- **Happened, 7:** lines compared: /api/activity: 700, /api/borrowing: 7, /api/disputes: 8, /api/equipment: 65, /api/items/EQ-1002/activity: 125, /api/past: 360, /api/requests: 7, a search without a time: 446, available now: 377, a search by time: 250
- **Test:** `test_lists.py::test_every_list_says_what_the_desks_say_at_any_moment`, passed

## 13. The same with one rule taken out

- **Done:** One rule was taken out of the question to the database, and the comparison was run again.
- **Expected:** It finds a wrong line. This shows that the test above can fail.
- **Happened, AND (state = 'Fulfilled' OR pickup_deadline > :now)-:** noticed: in run 1 of 8
- **Happened, AND return_claimed_at &lt;= :claimed_by-AND FALSE:** noticed: in run 5 of 8
- **Happened, AND a."start" &lt; asked."end" AND asked."start" &lt; a."end"-AND FALSE:** noticed: in run 1 of 8
- **Happened, asked.blocked_until AND-asked."end" AND:** noticed: in run 1 of 8
- **Happened, AND outcome IS NULL-AND FALSE:** noticed: in run 1 of 8
- **Test:** `test_lists.py::test_that_test_notices_a_missing_rule`, passed

## 14. New lines on top

- **Done:** New lines arrived during a walk through each of the five lists that begin with the newest.
- **Expected:** The walk gives exactly the lines that were there when it began.
- **Happened, /api/equipment:** lines: 15; twice: 0
- **Happened, /api/notifications:** lines: 12; twice: 0
- **Happened, /api/activity:** lines: 54; twice: 0
- **Happened, /api/past:** lines: 12; twice: 0
- **Happened, /api/items/EQ-1001/activity:** lines: 26; twice: 0
- **Test:** `test_lists.py::test_new_lines_on_top_do_not_disturb_a_walk`, passed

## 15. Texts that are no place

- **Done:** 11 texts that are no place were sent as after.
- **Expected:** Each is refused with a sentence.
- **Happened, /api/items-1040:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/items-here,1040:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/items-near,-1:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/items-near,1e3:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/items-near,9999999999999999999999999999999999999999:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/items-near,1,2:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/equipment-x:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/equipment-\u0663:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/notifications-N-3:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/activity-2027:** the answer: {"refused": "That is not a place in this list."}
- **Happened, /api/past-2027,1001:** the answer: {"refused": "That is not a place in this list."}
- **Test:** `test_lists.py::test_a_place_that_is_none_is_refused`, passed

## 16. The place of somebody else

- **Done:** Ben sent the places of five lists of Ana.
- **Expected:** He sees no line of hers.
- **Happened:** lines of Ana that Ben sees: 0
- **Test:** `test_lists.py::test_a_place_opens_nothing_to_anybody`, passed

## 17. Items that are not due

- **Done:** 6 runs of 300 random steps. After each step every item that is not due was opened as a test.
- **Expected:** Nothing would have been saved.
- **Happened, 0:** opened: 1026; with something to save: 0
- **Happened, 1:** opened: 1044; with something to save: 0
- **Happened, 2:** opened: 1158; with something to save: 0
- **Happened, 3:** opened: 1091; with something to save: 0
- **Happened, 4:** opened: 1058; with something to save: 0
- **Happened, 5:** opened: 1132; with something to save: 0
- **Test:** `test_lists.py::test_an_item_that_is_not_due_has_nothing_to_save`, passed

## 18. An old file

- **Done:** A file that Challenge 5 made was opened with this program.
- **Expected:** Every row is still there, and the file has version 2.
- **Happened:** rows before: 35; rows after: 35; version: 2
- **Test:** `test_upgrade.py::test_an_old_file_keeps_every_row`, passed

## 19. An upgrade that fails

- **Done:** The last step of the upgrade failed. Then the program was started again.
- **Expected:** The file is still version 1 with every row, and the next start makes it version 2.
- **Happened:** version after the failure: 1; version after the next start: 2
- **Test:** `test_upgrade.py::test_an_upgrade_that_fails_changes_nothing`, passed

## 20. The clock of the item

- **Done:** Ben asked for a drill in Detroit and a saw in Chicago at the same moment. Ana read both notifications on the first page, and again when newer ones had pushed them onto the second.
- **Expected:** 10:00 in Detroit and 9:00 in Chicago, on both pages.
- **Happened:** Detroit: 2027-01-08T10:00:00-05:00; Chicago: 2027-01-08T09:00:00-06:00; in the file: 2027-01-08T15:00:00.000000+00:00; on the second page: 2027-01-08T09:00:00-06:00, 2027-01-08T10:00:00-05:00
- **Test:** `test_notifications.py::test_times_are_on_the_clock_of_the_item`, passed

## 21. A second search

- **Done:** One person searched for a drill, then four more people asked for the same, some in capitals and one of them from another area.
- **Expected:** The database is asked once for each area, and no item is opened.
- **Happened:** questions to the database by the first person: 1; by the next four: 1; items opened: 0
- **Test:** `test_cache.py::test_a_second_search_asks_nothing`, passed

## 22. Bookings from a list that never changes

- **Done:** 20 people booked 50 items at once, over HTTP. The cache was one that never hears of a change, so their results always said that everything is free.
- **Expected:** 50 are confirmed and 950 refused, each with the next free time. No item has more than one reservation.
- **Happened:** answered 200: 50; answered 409: 950; refusals with a next free time: 950; most reservations of one item: 1
- **Test:** `test_cache.py::test_20_people_book_50_items_from_results_that_never_change`, passed

## 23. A slot that has just gone

- **Done:** Cal's result showed the drill. Ben took it until noon, Cal searched again with a cache that never hears of a change, and then tried to borrow it.
- **Expected:** Cal still sees EQ-1001, but he is refused, and the next free time begins at 12:30.
- **Happened:** Cal still sees: EQ-1003, EQ-1001, EQ-1002; the answer: The slot is taken for part of that time.; the next free time begins: 12:30
- **Test:** `test_cache.py::test_search_shows_a_slot_that_has_just_gone`, passed

## 24. Compared with no cache

- **Done:** 250 random steps, four times over. After each step six random readers asked the program with the cache, and their answers were compared with those of a program without one. The text of everything kept was searched for private words.
- **Expected:** Every answer was true less than 5 seconds ago, and not before the last change. No private word is kept.
- **Happened, 0:** answers compared: 1500; of these not the newest: 50; oldest answer in seconds: 4; private words kept: 0
- **Happened, 1:** answers compared: 1500; of these not the newest: 52; oldest answer in seconds: 4; private words kept: 0
- **Happened, 2:** answers compared: 1500; of these not the newest: 56; oldest answer in seconds: 4; private words kept: 0
- **Happened, 3:** answers compared: 1500; of these not the newest: 44; oldest answer in seconds: 4; private words kept: 0
- **Test:** `test_cache.py::test_every_cached_answer_was_true_less_than_5_seconds_ago_and_since_the_last_change`, passed

## 25. Nothing private

- **Done:** Ana, who owns the drill, and Ben, who reserved it, opened its page. Then a stranger opened the same page.
- **Expected:** The stranger finds no address, no pickup code, no borrower and no reservation number.
- **Happened:** private words found: 0
- **Test:** `test_cache.py::test_no_private_field_reaches_another_member`, passed

## 26. The same with a page kept for the wrong person

- **Done:** The same steps, with a program that keeps the owner's page for everybody.
- **Expected:** Private words are found. This shows that the test above can fail.
- **Happened:** private words found: Benedetto, R-1, Secret Street
- **Test:** `test_cache.py::test_that_test_notices_a_page_kept_for_the_wrong_person`, passed

## 27. 300 changes, 4 readers

- **Done:** The owner saved 300 numbered changes while four people read the item and a search, over HTTP.
- **Expected:** Nobody who asks after a change was answered reads a smaller number.
- **Happened:** answers read: 1874; old answers: 0
- **Test:** `test_cache.py::test_no_reader_gets_an_answer_from_before_a_finished_change`, passed

## 28. The same with old answers put back

- **Done:** The same, with a cache that does not look at the count of changes.
- **Expected:** More than 0 old answers. This shows that the test above can fail.
- **Happened:** answers read: 1394; old answers: 33
- **Test:** `test_cache.py::test_that_test_notices_an_old_answer_put_back`, passed

## 29. Changes show at once

- **Done:** With a clock that stands still, a reservation was confirmed and cancelled, Ana changed her name, and she listed a new item. Cal looked after each.
- **Expected:** He sees each of them at once.
- **Happened:** shown at once: a confirmed reservation, a cancellation, a new name, a new item
- **Test:** `test_cache.py::test_changes_show_at_once`, passed

## 30. Free on a kept page

- **Done:** Ben opened the drill at 10:00:57. At 10:01:01 Cal got the kept page, and asked whether the drill is free from the minute that the page works out, and from the one that it would work out without its 10 seconds.
- **Expected:** Free from 10:02. Without the 10 seconds a free drill is called not free.
- **Happened:** the page says: 10:00:57, at 10:01:01; asked from: 10:02; the answer: free; from 10:01, without the 10 seconds: not free
- **Test:** `test_cache.py::test_a_free_item_is_called_free_on_a_page_from_the_cache`, passed

## 31. Borrow now on a kept page

- **Done:** The same in Chrome. Cal opened Borrow now on a page that was made 4 seconds before, filled in the return time and pressed the button.
- **Expected:** The page asks from 10:02, says that the time is free, and the reservation is confirmed.
- **Happened:** the page asks from: 12:00; the page says: Free for this whole time.
- **Test:** `test_browser.py::test_borrow_now_on_a_page_from_the_cache`, passed

## 32. 100 people, one slot, 1,000 times

- **Done:** 100 threads asked for one slot at the same moment, in 1,000 rounds, all through the file.
- **Expected:** One winner in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1; reservations in the file: 1000
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 33. A loan in two browsers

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

## 34. Every screen on a phone and on a desktop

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

## 35. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed
- ![time-not-free-phone](screens/time-not-free-phone.png)

## 36. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed
- ![both-accounts-phone](screens/both-accounts-phone.png)

## 37. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 38. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour.; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 39. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed

## 40. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 41. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 42. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 43. A stranger with made-up addresses

- **Done:** The program was started as people start it. A stranger typed eight wrong passwords for Ana's account, and each time claimed to come from another address.
- **Expected:** The stranger is stopped at the sixth all the same.
- **Happened:** answers: [401, 401, 401, 401, 401, 429, 429, 429]
- **Test:** `test_accounts.py::test_a_made_up_address_gives_no_new_tries`, passed
