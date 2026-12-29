# Challenge 10, central Postgres: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code efcef9b1fe64. First group begun 2026-12-28 23:57 UTC, last group 2026-12-29 00:17 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. The test of Challenge 9, turned round

- **Done:** Three copies of the program ran on one database. Ben, Cal and Dan each asked another copy for the same drill in the same moment, for 100 drills. Then the database and the three logs were read.
- **Expected:** One winner in every round. No drill is promised twice, nobody was told Confirmed without being saved, and the logs agree with the answers.
- **Happened:** rounds: 100; one confirmed: 100; promised twice: 0; told but not saved: 0
- **Test:** `test_twice.py::test_every_round_has_one_winner`, passed

## 2. What two people read

- **Done:** In Chrome, Ben at copy a and Cal at copy b pressed Borrow now for the same drill in the same moment. Ana opened that drill at all three copies. The number on the screen of the one who was refused went to explain.py, with all three logs. The pictures show a second drill, for which Cal asked after Ben.
- **Expected:** One is confirmed, and the other reads that the slot is taken, and whether there is a later time. Ana reads the same name at a, b and c. The tool names the copy and the reason.
- **Happened:** Ben reads: Confirmed. The item is held for you. R-1 is Confirmed. Collect it by Sat, Jan 9, 2027, 2:30 PM.; Cal reads: Not borrowed. The slot is taken for part of that time. No later time of that length is free. Request 0f07bd60101e4e3e; Ana reads at a: Hand over to Ben; Ana reads at b: Hand over to Ben; Ana reads at c: Hand over to Ben; the tool says: Request 0f07bd60101e4e3e at copy2, Dec 29, 2026, 00:00:35 0.0 ms POST /api/items/EQ-1003/reservations 9.0 ms a thread took it: M-103 is signed in 13.9 ms got a connection and began a transaction 38.0 ms has EQ-1003 to itself, and made its desk 38.9 ms a new request key 39.4 ms refused (NotFree): The slot is taken for part of that time. 40.8 ms asked the database to commit 41.5 ms committed, 1 row 42.7 ms answered 409 The product said no: The slot is taken for part of that time.
- **Test:** `test_browser.py::test_two_people_at_two_copies_and_one_gets_it`, passed
- ![ben-has-it-phone](screens/ben-has-it-phone.png)
- ![cal-is-refused-phone](screens/cal-is-refused-phone.png)

## 3. A copy stops in the middle of booking

- **Done:** 400 rounds with three people through the door, five times. In the middle of the race nothing happened, or b was stopped, killed or frozen for 4 seconds, or the database started again.
- **Expected:** One winner in each round, nothing promised twice, and nothing told that was not saved. Asked again counts how often a person got no answer from the door and repeated the request with the same key.
- **Happened, nothing:** one confirmed: 400; promised twice: 0; told but not saved: 0; asked again: 0
- **Happened, a copy is stopped:** one confirmed: 400; promised twice: 0; told but not saved: 0; asked again: 0
- **Happened, a copy is killed:** one confirmed: 400; promised twice: 0; told but not saved: 0; asked again: 0
- **Happened, a copy hangs:** one confirmed: 400; promised twice: 0; told but not saved: 0; asked again: 1
- **Happened, the database starts again:** one confirmed: 400; promised twice: 0; told but not saved: 0; asked again: 2
- **Test:** `test_container.py::test_every_round_has_one_winner_whatever_happens`, passed

## 4. A copy dies with the lock

- **Done:** The copy that had Ben's request was killed after it had written everything and committed nothing. Cal asked another copy for the same drill.
- **Expected:** Cal has the drill in less than half a second, and there is one reservation.
- **Happened:** seconds until the answer: 0.03; reservations: 1
- **Test:** `test_failures.py::test_a_copy_that_dies_with_the_lock_gives_it_back_at_once`, passed

## 5. A frozen copy

- **Done:** The same, but the copy was stopped with SIGSTOP. Its connection stays open, and it says nothing. Later it was woken up.
- **Expected:** Cal waits about 2 seconds and has the drill. What the frozen copy wanted to save is not saved.
- **Happened:** seconds until the answer: 1.6; saved by the frozen copy: 0
- **Test:** `test_failures.py::test_a_copy_that_freezes_with_the_lock_loses_it_after_two_seconds`, passed

## 6. Frozen between its questions

- **Done:** The copy froze while it was sending its questions, so the database believed that more were coming.
- **Expected:** Cal has the drill after about 8 seconds, and nothing of the frozen copy is saved.
- **Happened:** seconds until the answer: 8.0; saved by the frozen copy: 0
- **Test:** `test_failures.py::test_a_copy_that_freezes_in_the_middle_of_its_questions_loses_the_lock_too`, passed

## 7. Cut at the commit

- **Done:** The line between a copy and the database was cut at the commit, once before the database heard it and once after. Ben sent the same request again with the same key, to another copy.
- **Expected:** First 503, because nobody can know. Then R-1 is Confirmed, both times with exactly one reservation.
- **Happened, before-0:** first answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; second answer: 200: R-1 is Confirmed; reservations: 1
- **Happened, after-1:** first answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; second answer: 200: R-1 is Confirmed; reservations: 1
- **Test:** `test_failures.py::test_a_line_cut_at_the_commit_is_settled_by_the_same_key`, passed

## 8. Replaced one by one

- **Done:** 1,000 rounds while a, b and c were stopped, removed and started again, one after the other, without a pause.
- **Expected:** One winner in each round, and each copy ended politely with exit code 0. Asked again counts how often a person got no answer from the door and repeated the request with the same key.
- **Happened:** one confirmed: 1000; promised twice: 0; told but not saved: 0; asked again: 0; exit codes: 0, 0, 0
- **Test:** `test_container.py::test_the_copies_can_be_replaced_one_by_one_while_people_race`, passed

## 9. A person during all this

- **Done:** In Chrome, through the door: Ben signed in, b was killed, he opened every screen and borrowed a drill. Then all three copies were started again, he loaded the page anew and opened every screen once more.
- **Expected:** No failed screen, one reservation, and he is still signed in.
- **Happened:** Ben reads, with b killed: Confirmed. The item is held for you. R-1 is Confirmed. Collect it by Sat, Jan 9, 2027, 2:30 PM.; screens opened: 28; failed screens: 0; reservations: 1
- **Test:** `test_container.py::test_a_person_does_not_notice_that_a_copy_is_gone`, passed

## 10. A question right after a kill

- **Done:** 15 times a copy was killed. Nobody asked for a moment, and then six questions came through the door.
- **Expected:** All are answered. Whoever comes to the dead copy first waits 0.3 seconds longer.
- **Happened:** copies killed: 15; answers: 90; of these failed: 0
- **Test:** `test_container.py::test_the_door_answers_a_question_right_after_a_kill`, passed

## 11. No database, seen from outside

- **Done:** The container of the database was stopped, and the list of items was asked for, and files of the page 15 times. Then the database was started again, and nothing else.
- **Expected:** 503 with a sentence, and the files of the page still come. Then the answer is there, and Ben is still signed in.
- **Happened:** the answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; files of the page that came meanwhile: 15 of 15; seconds until it was back: 0.9
- **Test:** `test_container.py::test_without_a_database_the_product_says_so_and_comes_back`, passed

## 12. No database, seen from the page

- **Done:** The database of one copy refused every connection. Ben pressed Send request in one tab, and loaded My borrowing anew in another. Then the database was there again.
- **Expected:** After 3 seconds he reads that the page still waits, and after four tries No answer. The other tab says that the page did not load, and shows no sign-in form. When the database is back, Try again shows the screen, and the same press sends the same key: one reservation.
- **Happened:** Ben reads while waiting: Still waiting for an answer.; after the press: No answer. Your request may have arrived. Press again: it will not be done twice. Request a5b9fcf791064334; after a reload: This page did not load. No answer. Try again. Request 499af086ef1d46e6 Try again; when it is back, after Try again: My borrowing; when it is back, after the same press: Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; tries: 5; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_the_page_without_a_database`, passed
- ![still-waiting-phone](screens/still-waiting-phone.png)
- ![page-failed-phone](screens/page-failed-phone.png)

## 13. A restart

- **Done:** Ana listed an item. All five containers were killed, removed and started again. Then everything was started again after down, and after down -v.
- **Expected:** There, there, and gone.
- **Happened:** after a kill: there; after down: there; after down -v: gone
- **Test:** `test_container.py::test_the_data_outlives_every_container_but_not_the_volume`, passed

## 14. The constraint alone

- **Done:** Two raw connections each wrote a Confirmed reservation for the same time, and both waited until the other had written too. No lock and no desk, 50 rounds.
- **Expected:** One is saved in each round, and the database refuses the other.
- **Happened:** rounds: 50; promised twice: 0; refused by the database: 50
- **Test:** `test_guards.py::test_the_constraint_alone`, passed

## 15. Without the constraint

- **Done:** The same, after the constraint was taken out of the table.
- **Expected:** Promised twice in all 50 rounds. This shows that the test above can fail.
- **Happened:** rounds: 50; promised twice: 50
- **Test:** `test_guards.py::test_that_test_without_the_constraint`, passed

## 16. The lock alone

- **Done:** The constraint was taken away. 12 people at three copies asked for the same time, 30 rounds.
- **Expected:** One winner in each round, and the other 11 read that the slot is taken.
- **Happened:** rounds: 30; promised twice: 0
- **Test:** `test_guards.py::test_the_lock_alone`, passed

## 17. Without the lock

- **Done:** The other way round: the constraint is there, and FOR UPDATE was taken out of the question.
- **Expected:** Nobody is promised a slot twice, but some people get an error in place of an answer.
- **Happened:** rounds: 30; promised twice: 0; what the losers get: NotFree, UniqueViolation
- **Test:** `test_guards.py::test_without_the_lock_nobody_is_promised_twice`, passed

## 18. The other faults of Challenge 9

- **Done:** Ben sent the same request with the same key to another copy. Ana listed an item at each of two copies, and two people signed up, one at each. Then Ana handed one drill over at all three copies.
- **Expected:** One reservation, two different codes, two different member IDs, and one handover that is accepted and two that are refused.
- **Happened:** reservations for one request key: 1; listed at a and at b: EQ-1005 and EQ-1006; signed up at a and at b: M-104 and M-105; the handovers: 200, 409, 409
- **Test:** `test_twice.py::test_what_two_copies_got_wrong_is_right`, passed

## 19. Wrong sign-ins

- **Done:** Six wrong passwords for one account, in turn at two copies.
- **Expected:** Five are checked, and the sixth is answered with 429.
- **Happened:** wrong tries counted: 5; the sixth: 429
- **Test:** `test_failures.py::test_wrong_sign_ins_count_at_every_copy`, passed

## 20. Numbers in their order

- **Done:** 12 threads at two copies listed 400 items, while a reader read the numbers again and again. Then the same with a sequence of the database, and with our counter.
- **Expected:** The reader never sees a gap. With a sequence he does, which shows that the test can fail.
- **Happened:** gaps seen in the items: 0; with a sequence of the database: some; with our counter: 0
- **Test:** `test_failures.py::test_numbers_become_visible_in_their_order`, passed

## 21. Three sweeps

- **Done:** Ben missed a pickup. Three copies swept at the same moment, 20 times.
- **Expected:** Each notification arrives once.
- **Happened:** reminders: The reservation of Cordless power drill (EQ-1003), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM, was not collected in time.; the most often that one was sent: 1
- **Test:** `test_failures.py::test_the_sweeps_of_three_copies_send_each_reminder_once`, passed

## 22. Moving

- **Done:** A file of Challenge 8 and one of Challenge 9 were moved into an empty database, and every value of every table was compared.
- **Expected:** Every row is there, with the same values.
- **Happened, 8:** rows: 252; tables with rows: 14
- **Happened, 9:** rows: 46; tables with rows: 10
- **Test:** `test_move.py::test_every_value_arrives`, passed

## 23. A file that breaks a rule

- **Done:** A reservation was copied inside the old file, so that one time was promised twice. Then the file was moved.
- **Expected:** The constraint refuses it, and no row of any table is there.
- **Happened:** rows after: 0
- **Test:** `test_move.py::test_a_file_that_breaks_a_rule_does_not_arrive_at_all`, passed

## 24. The page's files

- **Done:** Every file under web/ was asked for at a, b and c inside the network, and six times through the door, and compared with the folder. Copies b and c were also asked with the ETag that a had given.
- **Expected:** The same bytes and the same ETag everywhere, and the answer 304 to the last question. None is different.
- **Happened:** files: 7; answers of the copies: 21; different: 0
- **Test:** `test_container.py::test_every_copy_serves_the_same_page`, passed

## 25. One command

- **Done:** The folder was copied to a new place, our image was removed, and the one command ran with a PATH on which there was only docker. Then Ana signed in at the door.
- **Expected:** She reads her drill. Only the door and the database are open, and on 127.0.0.1 only.
- **Happened:** Ana reads: Cordless power drill; open ports: 127.0.0.1:5432->5432/tcp, 127.0.0.1:8000->8000/tcp
- **Test:** `test_container.py::test_one_command_starts_everything_on_a_new_machine`, passed

## 26. The door uses all copies

- **Done:** Ben signed in nine times through the door. Then the logs of the copies were read.
- **Expected:** All three were asked.
- **Happened:** copies that were asked: a, b, c
- **Test:** `test_container.py::test_the_door_uses_all_three_copies`, passed

## 27. A polite stop

- **Done:** Half a request was sent, then the container was told to stop, and two seconds later the other half was sent.
- **Expected:** The request is answered and saved, and the program ends with exit code 0. 137 would mean that it was killed.
- **Happened:** the answer: HTTP/1.1 200 OK; exit code: 0; items saved: 1
- **Test:** `test_container.py::test_a_polite_stop_finishes_the_request_under_way`, passed

## 28. Not root

- **Done:** Inside the container, the user was asked for, and /app/main.py was opened for writing.
- **Expected:** A user that is not root, and no permission.
- **Happened:** is root: no; the refusal: PermissionError: [Errno 13] Permission denied: '/app/main.py'
- **Test:** `test_container.py::test_the_program_is_not_root_and_cannot_change_itself`, passed

## 29. Nothing leaks

- **Done:** A database file, two logs and a .env with a secret lay in the folder when the image was built.
- **Expected:** All of our program and its page is in the image, and none of those files. The secret is not in its description or its history either.
- **Happened:** files in the image: 40; of these not ours: 0
- **Test:** `test_container.py::test_nothing_of_this_machine_is_in_the_image`, passed

## 30. The key is not printed

- **Done:** A container was started with an operator's key of our own. Then settle.py ran in it.
- **Expected:** The tool works, and docker logs does not show the key.
- **Happened:** the key is in the output: no
- **Test:** `test_container.py::test_the_operators_key_works_and_is_never_printed`, passed

## 31. Time zones

- **Done:** An item was listed with each of three time zone names. Two of them are older names.
- **Expected:** 200 for each.
- **Happened, America/Detroit:** answer: 200
- **Happened, Asia/Calcutta:** answer: 200
- **Happened, US/Eastern:** answer: 200
- **Test:** `test_container.py::test_the_time_zone_names_that_browsers_send_are_known`, passed

## 32. Another copy shows an old page

- **Done:** Ana changed the name of her drill at copy a. Cal had the page at copy b.
- **Expected:** Cal reads the old name for up to 5 seconds, as the page says. The old page decides nothing.
- **Happened:** old for seconds: 5.0
- **Test:** `test_failures.py::test_another_copy_may_show_the_old_page_for_five_seconds`, passed

## 33. From the number to the reason

- **Done:** Ben asked for a time that is not offered. Then the program broke while he asked again. Each time the number was read from his screen and given to the tool, together with the log and nothing else.
- **Expected:** The first time the tool gives the sentence of his screen. The second time it names what broke, and says: Nothing was saved, so it is safe to ask again.
- **Happened:** Ben reads: Not sent. EQ-1001 has no window that holds the whole period. No later time of that length is free. Request 005ea104015941d1; the tool says: Request 005ea104015941d1 at demo, Dec 28, 2026, 23:59:19 0.0 ms POST /api/items/EQ-1001/reservations 7.6 ms a thread took it: M-102 is signed in 9.4 ms got a connection and began a transaction 19.8 ms has EQ-1001 to itself, and made its desk 21.4 ms a new request key 21.9 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 26.2 ms asked the database to commit 27.0 ms committed, 2 rows 33.2 ms answered 409 The product said no: EQ-1001 has no window that holds the whole period.; Ben reads after the fault: No answer. Your request may have arrived. Press again: it will not be done twice. Request 9af59758a6bd4613; the tool says of the fault: Request 9af59758a6bd4613 at demo, Dec 28, 2026, 23:59:23 0.0 ms POST /api/items/EQ-1001/reservations 2.6 ms a thread took it: M-102 is signed in 3.6 ms got a connection and began a transaction 10.2 ms has EQ-1001 to itself, and made its desk 10.8 ms a new request key 11.6 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 12.1 ms rolled back, nothing is saved 17.6 ms failed: ZeroDivisionError, at api.py:446 reserve > api.py:264 decide > catalog.py:70 desk > test_browser.py:753 &lt;lambda> 17.6 ms answered 500 Something unexpected broke: ZeroDivisionError at test_browser.py:753 &lt;lambda>. Nothing was saved, so it is safe to ask again.
- **Test:** `test_browser.py::test_a_failure_shows_its_id_and_the_tool_explains_it`, passed

## 34. The same by hand

- **Done:** On a phone, one press on the number of a refusal. What was selected was given to explain.py, started as a program. The same after a Show more that failed because the program broke.
- **Expected:** 16 characters are selected and nothing else, and the program prints the reason.
- **Happened:** selected: 89c14579ff944701; the program prints: Request 89c14579ff944701 at demo, Dec 28, 2026, 23:59:28 0.1 ms POST /api/items/EQ-1001/reservations 5.0 ms a thread took it: M-102 is signed in 7.4 ms got a connection and began a transaction 12.2 ms has EQ-1001 to itself, and made its desk 12.5 ms a new request key 12.9 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 14.6 ms asked the database to commit 15.1 ms committed, 1 row 17.2 ms answered 409 The product said no: EQ-1001 has no window that holds the whole period.; the program prints of Show more: Request 03d750e91e444a56 at demo, Dec 28, 2026, 23:59:29 0.0 ms GET /api/items, with after 6.6 ms a thread took it: M-102 is signed in 16.0 ms no kept answer, so ask the database 18.6 ms failed: ZeroDivisionError, at api.py:342 search > cache.py:44 get > api.py:339 make > test_browser.py:802 &lt;lambda> 18.6 ms answered 500 Something unexpected broke: ZeroDivisionError at test_browser.py:802 &lt;lambda>. Nothing was saved, so it is safe to ask again.
- **Test:** `test_browser.py::test_the_number_can_be_taken_from_the_screen`, passed

## 35. A page that failed

- **Done:** On a phone, the connection was cut and Ben opened My borrowing. He pressed Try again, first without the connection and then with it.
- **Expected:** The page says that it did not load, with a number and the button Try again. In the end his list is there, and the message is gone.
- **Happened:** Ben reads: This page did not load. No answer. Try again. Request 760ae3270aa74b03 Try again; Ben reads after Try again: My borrowing
- **Test:** `test_browser.py::test_a_failed_page_can_be_tried_again`, passed

## 36. Another way on after a reload without an answer

- **Done:** Ben loaded the page anew, and the question who he is got no answer. Then he pressed "ResourceHub" at the top, and not "Try again".
- **Expected:** The page still says that it did not load, and shows no sign-in form. As soon as there is an answer, Ben is still signed in.
- **Happened:** after a press on ResourceHub: This page did not load. No answer. Try again. Request f4ca31f350624002 Try again
- **Test:** `test_browser.py::test_no_other_way_on_after_a_reload_without_an_answer_signs_out`, passed

## 37. A request that the network lost

- **Done:** The request of a page never left the browser.
- **Expected:** There is a number all the same. The tool says that no such request arrived, and since when the log goes back.
- **Happened:** Ben reads: No answer. Try again. Request b22ee26a04f34cdb; the tool says: No request b22ee26a04f34cdb arrived since 2026-12-28T23:59:24.921+00:00. It was lost on the way, or it is older than the log.
- **Test:** `test_browser.py::test_a_request_that_the_network_lost_has_an_id_too`, passed

## 38. How often each screen asks

- **Done:** Every screen was opened once, and all requests to the server were counted. Then the times on Reserve were changed quickly, the button was pressed twice, and the clock of the browser was moved by 30 seconds, also in a hidden tab. The clock of the demo is not counted.
- **Expected:** One request for most screens, two for Activity, none for Profile and for the way back to a result, and at most three for Pickup and return. The count is asked for every 10 seconds, and never in a hidden tab.
- **Happened:** requests: opening the page: 2 (GET me, GET items); My borrowing: 1 (GET borrowing); Explore: 1 (GET items); a search: 1 (GET items); Available now: 1 (GET items); Show all items: 1 (GET items); Show more: 1 (GET items); back to the result: 0; Item details: 1 (GET items/EQ-1001); My equipment: 1 (GET equipment); Incoming requests: 1 (GET requests); Manage: 1 (GET items/EQ-1002); Notifications: 1 (GET notifications); Activity: 2 (GET past, GET activity); Profile: 0; Pickup and return, something open: 1 (GET items/EQ-1001); Pickup and return, nothing ever: 2 (GET items/EQ-1002, GET items/EQ-1002/activity); Pickup and return, something ended: 3 (GET items/EQ-1028, GET items/EQ-1028/activity, GET past); Reserve: 1 (GET items/EQ-1001); Reserve, a day and both times: 1 (GET items/EQ-1001/free); Reserve, three quick changes: 1 (GET items/EQ-1001/free); Send request, pressed twice: 2 (POST items/EQ-1001/reservations, GET borrowing); the demo bar: 1 (GET borrowing); the count, in 30 seconds: 3; the count, in 30 seconds of a hidden tab: 0
- **Test:** `test_browser.py::test_how_often_each_screen_asks`, passed

## 39. A refusal of each kind

- **Done:** 14 refusals were caused over HTTP: 401, 403, 404, 409, 422, 429 and a wrong pickup code. The tool got the log and the number.
- **Expected:** For each, the sentence of the screen. For a sign-in also what the screen hides.
- **Happened:** refusals: 14; explained: 401: The product said no: Sign in first. / 401: The product said no: The email or the password is not right. The password was wrong. / 401: The product said no: The email or the password is not right. No account has that email. / 401: The product said no: That is not the operator's key. / 403: The product said no: Only the owner of EQ-1001 can pause it. / 403: The product said no: This request comes from another site. / 404: The product said no: There is no item EQ-9999. / 404: The product said no: There is no step (what was typed). / 409: The product said no: The slot is taken for part of that time. / 409: The product said no: R-1 is Confirmed, so it cannot be approved. / 409: The product said no: R-1 has not started, so it cannot be handed over yet. / 422: The product said no: Give a pickup time and a return time, or neither. / 429: The product said no: Too many wrong sign-ins. Try again in 15 minutes. / 409: The product said no: That is not the pickup code.
- **Test:** `test_explain.py::test_a_refusal_of_each_kind`, passed

## 40. Bad requests

- **Done:** No request key, no JSON, a wrong time, an unknown field, too large, an unknown address and more.
- **Expected:** The tool says which field, or which rule.
- **Happened:** requests: 9; explained: 422: The product said no: Idempotency-Key: Field required. / 422: The product said no: 1: JSON decode error. / 422: The product said no: end: Input should be a valid datetime or date, input is too short. / 422: The product said no: end: Field required. / 422: The product said no: (what was typed): Extra inputs are not permitted. / 413: The body was larger than 64 KB, so it was not read. / 422: The product said no: That is not a place in this list. / 404: There is no page at this address. / 405: This address does not know that method.
- **Test:** `test_explain.py::test_a_bad_request_of_each_kind`, passed

## 41. 2,000 random requests

- **Done:** Three people and the operator sent 2,000 requests of every kind.
- **Expected:** Every one that failed is explained with the reason that was on the screen.
- **Happened:** failed: 1871; explained: 1871
- **Test:** `test_explain.py::test_every_no_that_random_requests_get_is_explained`, passed

## 42. An error in the middle

- **Done:** The program broke after the desk had said yes and before the commit. Counted are the rows of reservations, history and notifications.
- **Expected:** The tool says that nothing was saved, and the rows are the same as before.
- **Happened:** rows before: (0, 3, 0); rows after: (0, 3, 0); the tool says: Something unexpected broke: KeyError at test_explain.py:148 broken. Nothing was saved, so it is safe to ask again.
- **Test:** `test_explain.py::test_an_unexpected_error_in_the_middle_of_a_command`, passed

## 43. An error after the commit

- **Done:** The step after the commit broke.
- **Expected:** The tool says that the change had been saved, and there is one reservation more.
- **Happened:** rows before: (0, 3, 0); rows after: (1, 4, 1); the tool says: Something unexpected broke: ZeroDivisionError at test_explain.py:167 &lt;lambda>. The change had been saved before that.
- **Test:** `test_explain.py::test_an_error_after_the_commit`, passed

## 44. A full disk

- **Done:** The database said that its disk was full.
- **Expected:** The tool says so, and that nothing was saved, and the rows are the same as before.
- **Happened:** rows before: (0, 3, 0); rows after: (0, 3, 0); the tool says: The disk of the database is full, so the change could not be saved. Nothing was saved, so it is safe to ask again.
- **Test:** `test_explain.py::test_a_database_that_cannot_save`, passed

## 45. An item that somebody else holds

- **Done:** Another connection held the row of the tent. Ben looked at it, booked the drill, and then changed the tent.
- **Expected:** Looking and the other item do not wait. The change is given up, and the tool says why and that nothing was saved.
- **Happened:** the tool says: Somebody else was changing this item and did not finish in time. Nothing was saved, so it is safe to ask again. It took 408 ms. 402 ms went by before "rolled back, nothing is saved".
- **Test:** `test_explain.py::test_an_item_that_somebody_else_holds`, passed

## 46. A slow request and the one behind it

- **Done:** A command held an item for 0.6 seconds, and a second one for the same item came meanwhile.
- **Expected:** The second one says that it waited for the item, and both say where the time went.
- **Happened:** the tool says: It took 1,214 ms. 606 ms went by before "asked the database to commit". 601 ms went by before "has EQ-1001 to itself, and made its desk".; about the first it says: The product said no: Only the owner of EQ-1001 can pause it. It took 616 ms. 602 ms went by before "asked the database to commit".
- **Test:** `test_explain.py::test_a_slow_request_and_the_one_that_waits_for_the_same_item`, passed

## 47. Two items at once

- **Done:** The same, with two different items.
- **Expected:** Both are answered in less than the time that they would need one after the other.
- **Happened:** each holds its item for: 0.6 s; both were answered after: 0.6 s
- **Test:** `test_explain.py::test_two_items_do_not_wait_for_each_other`, passed

## 48. A repeated request key

- **Done:** One change was sent twice with the same key.
- **Expected:** The tool names the number of the first request, and gives its reason.
- **Happened:** the first was: e392ad07811deb6e; the tool says: The same request had come before, so it got the first answer again, and nothing was done twice. That was request e392ad07811deb6e. The product said no: Only the owner of EQ-1001 can pause it.
- **Test:** `test_explain.py::test_an_answer_repeated_from_a_request_key`, passed

## 49. A browser that gave up

- **Done:** The browser waited 0.2 seconds for an answer that took 0.5.
- **Expected:** The tool says that nobody was there any more, and that the change is saved.
- **Happened:** the tool says: The browser had closed the connection before the answer was ready. The change is saved all the same. It took 519 ms. 509 ms went by before "asked the database to commit".
- **Test:** `test_explain.py::test_a_client_that_gave_up`, passed

## 50. A program that was killed

- **Done:** The real program was killed while a request waited.
- **Expected:** The tool says that the request never ended, and that nothing is saved.
- **Happened:** the tool says: It never ended. The program stopped, or is still busy, after this: got a connection and began a transaction. Nothing is saved.
- **Test:** `test_explain.py::test_a_program_that_was_killed`, passed

## 51. No secrets

- **Done:** The word SECRET was put into every field, path, query and header. The log and the terminal were searched for it, and for cookies, names, emails, addresses and codes.
- **Expected:** 0 found.
- **Happened:** lines in the log: 260; secrets looked for: 14; found: 0
- **Test:** `test_explain.py::test_what_people_write_never_reaches_the_log`, passed

## 52. The right number

- **Done:** 120 requests of three people at once, in 40 threads. Every line of the log was compared with who had sent the request of that number.
- **Expected:** No line stands under a wrong number.
- **Happened:** requests: 120; lines: 781; under a wrong number: 0
- **Test:** `test_log.py::test_the_id_follows_its_request_through_the_thread_pool`, passed

## 53. Never in the way

- **Done:** The disk of the log took no line. Ben made a request, and later there was room again.
- **Expected:** He gets his answer, and its lines come later.
- **Happened:** answered: 200, while the disk was full; lines that came later: 5
- **Test:** `test_log.py::test_a_full_disk_costs_nobody_a_request`, passed

## 54. A walk to the end, by a person

- **Done:** In Chrome, Cal pressed Show more until the button was gone. The list had 60 items. Before each of the first two presses Ana listed one item, retired one that Cal had seen and one that he had not, and moved one to another area.
- **Expected:** Every item that nobody touched is on the screen exactly once. Of the changed ones, only the item that was moved after it was shown may be there twice.
- **Happened:** presses: 3; lines on the screen: 61; items that nobody touched: 54; of these missing: 0; of these twice: 0; what became of each changed item: EQ-1061, listed: 1 times; EQ-1005, retired after it was shown: 1 times; EQ-1031, retired before it was shown: 0 times; EQ-1008, moved after it was shown: 2 times; EQ-1062, listed: 1 times; EQ-1012, retired after it was shown: 1 times; EQ-1051, retired before it was shown: 0 times; EQ-1056, moved before it was shown: 1 times
- **Test:** `test_browser.py::test_a_person_walks_to_the_end_while_items_change`, passed

## 55. Two quick presses

- **Done:** 47 items. The button Show more was pressed twice in the same moment.
- **Expected:** 40 lines, and all of them different.
- **Happened:** lines: 40; different: 40
- **Test:** `test_browser.py::test_two_quick_presses_bring_one_page`, passed

## 56. A page that does not come

- **Done:** On a phone, the connection was cut before the second page. Then the button was pressed again, with the connection back.
- **Expected:** The message is in the visible part of the page, with the number of the request, and the 20 lines stay. The next press brings the page, and no line moves.
- **Happened:** message in view: True; moved in px: 0.0
- **Test:** `test_browser.py::test_a_page_that_does_not_come_is_said_beside_the_button`, passed

## 57. Back from an item

- **Done:** Cal searched, pressed Show more, opened an item far down in the list, and pressed Back in the browser.
- **Expected:** The same 40 lines at the same place, without a request.
- **Happened:** lines after Back: 40; moved in px: 0
- **Test:** `test_browser.py::test_back_leads_to_the_same_place`, passed

## 58. What ended last

- **Done:** Ben opened Pickup and return after a missed pickup, and again when 21 other things of his in the past list began later. Cal opened it after a loan that was inspected.
- **Expected:** The missed pickup is found. Behind 21 later ones the page shows nothing about the past, and no older ending. Cal reads that his return was acknowledged.
- **Happened:** with a missed pickup Ben reads: Expired: pickup missed; with 21 later ones Ben reads: You have no reservation or loan of this item.; after a passed inspection Cal reads: Return acknowledged
- **Test:** `test_browser.py::test_what_ended_last_is_found_or_left_out`, passed

## 59. 144 walks while the list changes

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

## 60. The one way to see an item twice

- **Done:** Pages of one line. Ana moved EQ-1001 to another area after the reader had passed it.
- **Expected:** EQ-1001 is seen twice, as the page says. This is the one exception.
- **Happened:** the codes in order: EQ-1001, EQ-1002, EQ-1001, EQ-1003
- **Test:** `test_lists.py::test_the_one_way_to_see_an_item_twice`, passed

## 61. By number instead

- **Done:** The same list, asked for with OFFSET and with a place. A new item came near the reader, and later two near the reader were retired.
- **Expected:** By number EQ-1002 comes again, and then EQ-1003 is never shown. By place nothing is repeated or missing.
- **Happened:** page 1: EQ-1001, EQ-1002; page 2 by number, after a new item near the reader: EQ-1002, EQ-1003; page 2 by number, after two near the reader are retired: EQ-1004; page 2 by place: EQ-1003, EQ-1004
- **Test:** `test_lists.py::test_page_numbers_repeat_and_skip`, passed

## 62. The same answers as the desks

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

## 63. The same with one rule taken out

- **Done:** One rule was taken out of the question to the database, and the comparison was run again.
- **Expected:** It finds a wrong line. This shows that the test above can fail.
- **Happened, AND (state = 'Fulfilled' OR pickup_deadline > %(now)s)-:** noticed: in run 1 of 8
- **Happened, AND return_claimed_at &lt;= %(claimed_by)s-AND FALSE:** noticed: in run 5 of 8
- **Happened, AND a."start" &lt; asked."end" AND asked."start" &lt; a."end"-AND FALSE:** noticed: in run 1 of 8
- **Happened, asked.blocked_until AND-asked."end" AND:** noticed: in run 1 of 8
- **Happened, AND outcome IS NULL-AND FALSE:** noticed: in run 1 of 8
- **Test:** `test_lists.py::test_that_test_notices_a_missing_rule`, passed

## 64. New lines on top

- **Done:** New lines arrived during a walk through each of the five lists that begin with the newest.
- **Expected:** The walk gives exactly the lines that were there when it began.
- **Happened, /api/equipment:** lines: 15; twice: 0
- **Happened, /api/notifications:** lines: 12; twice: 0
- **Happened, /api/activity:** lines: 54; twice: 0
- **Happened, /api/past:** lines: 12; twice: 0
- **Happened, /api/items/EQ-1001/activity:** lines: 26; twice: 0
- **Test:** `test_lists.py::test_new_lines_on_top_do_not_disturb_a_walk`, passed

## 65. Texts that are no place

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

## 66. The place of somebody else

- **Done:** Ben sent the places of five lists of Ana.
- **Expected:** He sees no line of hers.
- **Happened:** lines of Ana that Ben sees: 0
- **Test:** `test_lists.py::test_a_place_opens_nothing_to_anybody`, passed

## 67. Items that are not due

- **Done:** 6 runs of 300 random steps. After each step every item that is not due was opened as a test.
- **Expected:** Nothing would have been saved.
- **Happened, 0:** opened: 1026; with something to save: 0
- **Happened, 1:** opened: 1044; with something to save: 0
- **Happened, 2:** opened: 1158; with something to save: 0
- **Happened, 3:** opened: 1091; with something to save: 0
- **Happened, 4:** opened: 1058; with something to save: 0
- **Happened, 5:** opened: 1132; with something to save: 0
- **Test:** `test_lists.py::test_an_item_that_is_not_due_has_nothing_to_save`, passed

## 68. The clock of the item

- **Done:** Ben asked for a drill in Detroit and a saw in Chicago at the same moment. Ana read both notifications on the first page, and again when newer ones had pushed them onto the second.
- **Expected:** 10:00 in Detroit and 9:00 in Chicago, on both pages.
- **Happened:** Detroit: 2027-01-08T10:00:00-05:00; Chicago: 2027-01-08T09:00:00-06:00; in the database: 2027-01-08T15:00:00+00:00; on the second page: 2027-01-08T09:00:00-06:00, 2027-01-08T10:00:00-05:00
- **Test:** `test_notifications.py::test_times_are_on_the_clock_of_the_item`, passed

## 69. A second search

- **Done:** One person searched for a drill, then four more people asked for the same, some in capitals and one of them from another area.
- **Expected:** The database is asked once for each area, and no item is opened.
- **Happened:** questions to the database by the first person: 1; by the next four: 1; items opened: 0
- **Test:** `test_cache.py::test_a_second_search_asks_nothing`, passed

## 70. Bookings from a list that never changes

- **Done:** 20 people booked 50 items at once, over HTTP. The cache was one that never hears of a change, so their results always said that everything is free.
- **Expected:** 50 are confirmed and 950 refused, each with the next free time. No item has more than one reservation.
- **Happened:** answered 200: 50; answered 409: 950; refusals with a next free time: 950; most reservations of one item: 1
- **Test:** `test_cache.py::test_20_people_book_50_items_from_results_that_never_change`, passed

## 71. A slot that has just gone

- **Done:** Cal's result showed the drill. Ben took it until noon, Cal searched again with a cache that never hears of a change, and then tried to borrow it.
- **Expected:** Cal still sees EQ-1001, but he is refused, and the next free time begins at 12:30.
- **Happened:** Cal still sees: EQ-1003, EQ-1001, EQ-1002; the answer: The slot is taken for part of that time.; the next free time begins: 12:30
- **Test:** `test_cache.py::test_search_shows_a_slot_that_has_just_gone`, passed

## 72. Compared with no cache

- **Done:** 250 random steps, four times over. After each step six random readers asked the program with the cache, and their answers were compared with those of a program without one. The text of everything kept was searched for private words.
- **Expected:** Every answer was true less than 5 seconds ago. No private word is kept.
- **Happened, 0:** answers compared: 1500; of these not the newest: 48; oldest answer in seconds: 4; private words kept: 0
- **Happened, 1:** answers compared: 1500; of these not the newest: 50; oldest answer in seconds: 4; private words kept: 0
- **Happened, 2:** answers compared: 1500; of these not the newest: 54; oldest answer in seconds: 4; private words kept: 0
- **Happened, 3:** answers compared: 1500; of these not the newest: 41; oldest answer in seconds: 4; private words kept: 0
- **Test:** `test_cache.py::test_every_cached_answer_was_true_less_than_5_seconds_ago`, passed

## 73. Nothing private

- **Done:** Ana, who owns the drill, and Ben, who reserved it, opened its page. Then a stranger opened the same page.
- **Expected:** The stranger finds no address, no pickup code, no borrower and no reservation number.
- **Happened:** private words found: 0
- **Test:** `test_cache.py::test_no_private_field_reaches_another_member`, passed

## 74. The same with a page kept for the wrong person

- **Done:** The same steps, with a program that keeps the owner's page for everybody.
- **Expected:** Private words are found. This shows that the test above can fail.
- **Happened:** private words found: Benedetto, R-1, Secret Street
- **Test:** `test_cache.py::test_that_test_notices_a_page_kept_for_the_wrong_person`, passed

## 75. 300 changes, 4 readers

- **Done:** The owner saved 300 numbered changes while four people read the item and a search, over HTTP.
- **Expected:** Nobody who asks after a change was answered reads a smaller number.
- **Happened:** answers read: 1384; old answers: 0
- **Test:** `test_cache.py::test_no_reader_gets_an_answer_from_before_a_finished_change`, passed

## 76. The same with old answers put back

- **Done:** The same, with a cache that does not look at the count of changes.
- **Expected:** More than 0 old answers. This shows that the test above can fail.
- **Happened:** answers read: 618; old answers: 50
- **Test:** `test_cache.py::test_that_test_notices_an_old_answer_put_back`, passed

## 77. Changes show at once

- **Done:** With a clock that stands still, a reservation was confirmed and cancelled, Ana changed her name, and she listed a new item. Cal looked after each.
- **Expected:** He sees each of them at once.
- **Happened:** shown at once: a confirmed reservation, a cancellation, a new name, a new item
- **Test:** `test_cache.py::test_changes_show_at_once`, passed

## 78. Free on a kept page

- **Done:** Ben opened the drill at 10:00:57. At 10:01:01 Cal got the kept page, and asked whether the drill is free from the minute that the page works out, and from the one that it would work out without its 10 seconds.
- **Expected:** Free from 10:02. Without the 10 seconds a free drill is called not free.
- **Happened:** the page says: 10:00:57, at 10:01:01; asked from: 10:02; the answer: free; from 10:01, without the 10 seconds: not free
- **Test:** `test_cache.py::test_a_free_item_is_called_free_on_a_page_from_the_cache`, passed

## 79. Borrow now on a kept page

- **Done:** The same in Chrome. Cal opened Borrow now on a page that was made 4 seconds before, filled in the return time and pressed the button.
- **Expected:** The page asks from 10:02, says that the time is free, and the reservation is confirmed.
- **Happened:** the page asks from: 12:00; the page says: Free for this whole time.
- **Test:** `test_browser.py::test_borrow_now_on_a_page_from_the_cache`, passed

## 80. 100 people, one slot, 1,000 times

- **Done:** 100 threads asked for one slot at the same moment, in 1,000 rounds, all through the database.
- **Expected:** One winner in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1; reservations in the database: 1000
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 81. A loan in two browsers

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

## 82. Every screen on a phone and on a desktop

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

## 83. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation. He sent it all the same and was refused, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed

## 84. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed

## 85. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 86. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour. Request eb05f17b74ad47d1; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 87. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed

## 88. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 89. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 90. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 91. A stranger at the door

- **Done:** A stranger typed six wrong passwords for Dee's account at the door, and wrote another made-up address into each request. Then Dee signed in from another place.
- **Expected:** The door replaces the made-up address, so the sixth is refused. Dee signs in.
- **Happened:** answers to the stranger: [401, 401, 401, 401, 401, 429]; answer to Dee elsewhere: 200
- **Test:** `test_container.py::test_a_stranger_at_the_door_cannot_lock_a_member_out`, passed
