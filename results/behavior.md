# Challenge 4, HTTP: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code c0028dc69689. First group begun 2026-12-28 20:40 UTC, last group 2026-12-28 20:40 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. A loan in two browsers

- **Done:** Ana on a desktop and Ben on a phone went through one loan, through the pages only. The test moved the clock. Ben's browser was set to Tokyo.
- **Expected:** Ben reads the times beside the drill, the loan ends as Returned, and no script fails.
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

## 2. One request 10 times, one after another

- **Done:** Ben's request was sent 10 times with the same key.
- **Expected:** One reservation, and the same answer each time.
- **Happened:** different answers: 1; reservations: 1
- **Test:** `test_same_request.py::test_one_request_sent_10_times_one_after_another`, passed

## 3. One request 10 times at the same moment

- **Done:** The same, but all 10 at once, in 20 rounds. Each round used a new key.
- **Expected:** One reservation for each of the 20 rounds, and one answer in each round.
- **Happened:** rounds: 20; most different answers in a round: 1; reservations: 20
- **Test:** `test_same_request.py::test_one_request_sent_10_times_at_the_same_moment`, passed

## 4. The same without a shared key

- **Done:** The request was sent 10 times, each time with another key.
- **Expected:** Ten reservations. This shows that the test above can fail.
- **Happened:** reservations: 10
- **Test:** `test_same_request.py::test_without_a_shared_key_the_same_click_makes_ten`, passed

## 5. Borrow now 10 times at the same moment

- **Done:** Ben's Borrow now was sent 10 times at once with one key.
- **Expected:** One reservation and one pickup code.
- **Happened:** reservations: 1; pickup codes: 4821
- **Test:** `test_same_request.py::test_borrow_now_10_times_at_the_same_moment`, passed

## 6. A handover twice

- **Done:** Ana's handover was sent twice with one key.
- **Expected:** One loan.
- **Happened:** loans: 1
- **Test:** `test_same_request.py::test_a_handover_sent_twice_starts_one_loan`, passed

## 7. The network drops two answers

- **Done:** Ben pressed Send request. The server decided, but the first two answers never reached the page.
- **Expected:** The page asks three times with one key, and there is one reservation.
- **Happened:** tries: 3; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_a_lost_answer_is_asked_for_again_with_the_same_key`, passed

## 8. Another way on after a reload without an answer

- **Done:** Ben loaded the page anew, and the question who he is got no answer. Then he pressed "ResourceHub" at the top, and not "Try again".
- **Expected:** The page still says that it did not load, and shows no sign-in form. As soon as there is an answer, Ben is still signed in.
- **Happened:** after a press on ResourceHub: This page did not load. No answer. Try again. Try again
- **Test:** `test_browser.py::test_no_other_way_on_after_a_reload_without_an_answer_signs_out`, passed

## 9. A form submitted 10 times

- **Done:** The page submitted Ben's form 10 times in a row.
- **Expected:** One reservation.
- **Happened:** reservations: 1
- **Test:** `test_browser.py::test_a_double_click_makes_one_request`, passed

## 10. The owner does not answer: the reminder

- **Done:** Ben said that the drill is back. 24 hours passed, and then 24 more.
- **Expected:** After 24 hours Ana has one reminder that the return is not answered. After 48 hours she is told that it is disputed.
- **Happened:** reminders after 24 hours: Ana: pickup is near, loan is overdue, return not answered; Ben: pickup is near, return is due soon, loan is overdue; told at 48 hours: Return disputed, Issue reported
- **Test:** `test_notifications.py::test_the_reminders_of_one_loan`, passed

## 11. The owner does not answer: 48 hours

- **Done:** The clock moved to one minute before 48 hours, then to 48 hours.
- **Expected:** Return claimed, then Disputed, and the item is Missing.
- **Happened:** one minute before: loan Return claimed, item In service; at 48 hours: loan Disputed, item Missing
- **Test:** `test_deadlines.py::test_no_answer_for_48_hours_disputes_the_return`, passed

## 12. A refusal is repeated too

- **Done:** Cal was refused, then the slot became free. Cal's request came again with the old key, and then with a new one.
- **Expected:** The old key gets the old answer. The new key gets a reservation.
- **Happened:** the first answer: The slot is taken for part of that time. No later time of that length is free.; the same key, when the slot is free: The slot is taken for part of that time. No later time of that length is free.; a new key: R-2 is Pending
- **Test:** `test_same_request.py::test_a_refusal_is_a_first_result_too`, passed

## 13. One wrong pickup code 10 times

- **Done:** One wrong code was sent 10 times with one key.
- **Expected:** It counts as one try.
- **Happened:** wrong tries counted: 1
- **Test:** `test_same_request.py::test_one_wrong_pickup_code_sent_10_times_counts_once`, passed

## 14. Another member's key

- **Done:** Cal sent Ben's request with Ben's key.
- **Expected:** Cal is refused and does not read Ben's pickup code.
- **Happened:** what Cal reads with Ben's key: The slot is taken for part of that time. No later time of that length is free.
- **Test:** `test_same_request.py::test_a_key_belongs_to_one_member`, passed

## 15. 40 wrong passwords at once

- **Done:** 40 wrong passwords for one email arrived at the same moment.
- **Expected:** Five were checked, and 35 were refused without a look.
- **Happened:** guesses that were checked: 5; refused unchecked: 35
- **Test:** `test_accounts.py::test_40_guesses_at_once_are_five_guesses`, passed

## 16. The cookie

- **Done:** Ana signed in, and the test read the header that sets the cookie.
- **Expected:** Scripts cannot read it, other sites do not send it, and it holds no name.
- **Happened:** what the browser is told: HttpOnly, Max-Age=1209600, Path=/, SameSite=lax
- **Test:** `test_accounts.py::test_the_cookie`, passed

## 17. Nothing without signing in

- **Done:** Every route except the open ones was asked without a session.
- **Expected:** Every one answers 401.
- **Happened:** routes: 26; answered 401: 26
- **Test:** `test_api.py::test_everything_but_signing_in_needs_a_session`, passed

## 18. Who sees the code and the address

- **Done:** At each point of a loan, everything that Ben and Cal can read was searched for the pickup code and for the address.
- **Expected:** Ben sees the code only while the reservation is Confirmed. He sees the address until the loan is closed. Cal sees neither.
- **Happened:** Pending: the code: nobody; the address: nobody; Confirmed: the code: Ben; the address: Ben; Active: the code: nobody; the address: Ben; Return claimed: the code: nobody; the address: Ben; Disputed: the code: nobody; the address: Ben; Returned: the code: nobody; the address: nobody
- **Test:** `test_api.py::test_only_the_borrower_sees_the_code_and_only_while_confirmed`, passed

## 19. How many tries are left

- **Done:** Ana typed a wrong pickup code five times.
- **Expected:** She reads 1 to 4 wrong tries, and 0 after the fifth, because Ben has a new code. Ben and Cal never read the number.
- **Happened:** the owner reads after each wrong code: 1, 2, 3, 4, 0; the borrower's code after the fifth: 4822
- **Test:** `test_api.py::test_only_the_owner_sees_how_many_wrong_codes_were_tried`, passed

## 20. How many tries are left, on the page

- **Done:** The same through Pickup and return.
- **Expected:** The number stands under the field. After the fifth the page says that there is a new code.
- **Happened:** said under the field: That is not the pickup code. 4 tries left before a new code is made., That is not the pickup code. 3 tries left before a new code is made., That is not the pickup code. 2 tries left before a new code is made., That is not the pickup code. 1 try left before a new code is made.; said at the top after the fifth: Five wrong tries. A new code was made. Ask Ben to open this reservation again and show the new code.
- **Test:** `test_browser.py::test_the_owner_reads_how_many_tries_are_left`, passed

## 21. A request from another site

- **Done:** Three other sites sent a change with Ana's cookie.
- **Expected:** 403 each time, and nothing changes.
- **Happened:** from another site: 403, This request comes from another site., 403, This request comes from another site., 403, This request comes from another site.
- **Test:** `test_accounts.py::test_another_site_cannot_send_requests_for_a_member`, passed

## 22. A search result never decides

- **Done:** Cal found the drill free. Ben booked it, and then Cal asked for it.
- **Expected:** The desk refuses.
- **Happened:** the answer: The slot is taken for part of that time. No later time of that length is free.
- **Test:** `test_api.py::test_a_search_result_never_decides`, passed

## 23. Every screen on a phone and on a desktop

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

## 24. Contrast

- **Done:** The contrast of every text, field and bar was worked out from its colors, on every screen for Ana and for Ben, at both sizes.
- **Expected:** At least 4.5 for text. For large text, and for the edges of fields and bars, at least 3.
- **Happened, phone:** screens: 42; lowest contrast of a text: 4.52
- **Happened, desktop:** screens: 41; lowest contrast of a text: 6.26
- **Test:** `test_browser.py::test_contrast`, passed

## 25. HTML in a name

- **Done:** Ana named the drill with HTML that would run a script. Ana and Ben opened every screen.
- **Expected:** Both read the characters, and nothing runs.
- **Happened:** the heading reads: &lt;img src=x onerror="document.title='hacked'"> &lt;b>drill&lt;/b>, &lt;img src=x onerror="document.title='hacked'"> &lt;b>drill&lt;/b>
- **Test:** `test_browser.py::test_what_people_write_is_shown_as_text`, passed

## 26. What a day says

- **Done:** Ben, in Tokyo, looked at four days in March around the night in which the clocks change.
- **Expected:** Each day says what is free on the clock beside the drill.
- **Happened:** the line under the calendar: Friday, March 12: not offered., Saturday, March 13: free 9:00 AM to 12:00 AM., Sunday, March 14: free all day., Monday, March 15: free 12:00 AM to 6:00 PM.
- **Test:** `test_browser.py::test_the_calendar_of_another_month`, passed

## 27. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed
- ![time-not-free-phone](screens/time-not-free-phone.png)

## 28. The owner cancels

- **Done:** Ana cancelled R-1, once on Manage and once on Pickup and return.
- **Expected:** Both times it is cancelled by the owner, and Ben is told.
- **Happened, manage:** R-1: cancelled by owner
- **Happened, pickup:** R-1: cancelled by owner
- **Test:** `test_browser.py::test_the_owner_cancels_a_confirmed_reservation`, passed

## 29. What a borrower reads at the end

- **Done:** A lending ended in five ways, and Ben opened Pickup and return afterwards.
- **Expected:** The page names the ending and what Ben can do next.
- **Happened, nobody came:** Ben reads: Expired: pickup missed It was not collected by Sat, Jan 9, 2027, 2:30 PM. The time is free again. Reserve again My borrowing
- **Happened, not ready:** Ben reads: Cancelled: item not ready It was not ready by Sat, Jan 9, 2027, 2:30 PM. This does not count as a missed pickup. Book again Find another item
- **Happened, the owner cancels:** Ben reads: Cancelled by owner Reserve again My borrowing
- **Happened, the owner declines:** Ben reads: Declined Reserve again My borrowing
- **Happened, lost:** Ben reads: This loan is closed as lost The item is retired. The history is kept. My borrowing
- **Test:** `test_browser.py::test_what_a_borrower_reads_at_the_end`, passed

## 30. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed
- ![both-accounts-phone](screens/both-accounts-phone.png)

## 31. 100 requests for one slot

- **Done:** Ten people sent ten requests each for one slot, all at the same moment.
- **Expected:** One 200, 99 times 409, and no error.
- **Happened:** answered 200: 1; answered 409: 99; errors: 0
- **Test:** `test_same_request.py::test_100_requests_race_for_one_slot_through_http`, passed

## 32. 20 browsers at random

- **Done:** 20 clients sent 100 random requests each, in three runs.
- **Expected:** No error in any run, and no rule is broken.
- **Happened, 0:** answered 200: 701; answered 409: 893; answered 403 or 404: 406; errors: 0
- **Happened, 1:** answered 200: 772; answered 409: 797; answered 403 or 404: 431; errors: 0
- **Happened, 2:** answered 200: 754; answered 409: 891; answered 403 or 404: 355; errors: 0
- **Test:** `test_api.py::test_twenty_browsers_at_random`, passed

## 33. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 34. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour.; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 35. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed
- ![damage-after-return-phone](screens/damage-after-return-phone.png)

## 36. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 37. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 38. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 39. A stranger with made-up addresses

- **Done:** The program was started as people start it. A stranger typed eight wrong passwords for Ana's account, and each time claimed to come from another address.
- **Expected:** The stranger is stopped at the sixth all the same.
- **Happened:** answers: [401, 401, 401, 401, 401, 429, 429, 429]
- **Test:** `test_accounts.py::test_a_made_up_address_gives_no_new_tries`, passed
