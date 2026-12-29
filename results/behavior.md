# Challenge 14, task queues: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 6495b04e0238. First group begun 2026-12-28 21:54 UTC, last group 2026-12-28 22:24 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. A job stopped halfway

- **Done:** A worker had to end a request, remind two people and send three letters. It was killed before every statement, around every commit, and before and after sending. Each time another worker finished, and the data was compared with a run that nobody disturbed.
- **Expected:** The data is always the same. No letter is lost, and a few come twice: a worker that dies between sending a letter and noting it leaves a job that looks undone.
- **Happened:** points: 173; data that differed: 0; letters lost: 0; letters that came twice: 18
- **Test:** `test_jobs.py::test_a_worker_killed_at_every_point`, passed

## 2. Everything at once

- **Done:** Two real workers were killed at random and started again, while three people booked, the clock went on and buckets moved.
- **Expected:** Each expiry is written once, and each notice is given once. No letter is lost, and few come twice.
- **Happened:** workers killed: 25; expired: 56; letters: 831; lost: 0; twice: 2
- **Test:** `test_jobs.py::test_everybody_at_once_and_workers_die_all_the_time`, passed

## 3. Workers killed in containers

- **Done:** Ben borrowed 60 drills through the door. Meanwhile both worker containers were killed again and again, and nobody collected anything.
- **Expected:** No job is left, and every notice has its letter.
- **Happened:** kills: 14; jobs left: 0; letters: 246; lost: 0; twice: 1
- **Test:** `test_container.py::test_workers_are_killed_again_and_again_and_no_job_is_lost`, passed

## 4. An email outage

- **Done:** The container of the mail server was stopped, or frozen, for 20 seconds. Ben borrowed 50 drills in that time. Then it was back, and the jobs were tried again.
- **Expected:** All 50 are confirmed, 95% of them in less than 500 ms. Every letter comes later.
- **Happened, stop-start:** confirmed: 50; 95% in ms: 29; the tool said meanwhile: EQ-1014 email of N-2 5 tries, again in 17 s: gaierror; letters missing at the end: 0
- **Happened, pause-unpause:** confirmed: 50; 95% in ms: 25; the tool said meanwhile: EQ-1004 email of N-1 3 tries, again in 60 s: a worker has it, or died with it; letters missing at the end: 0
- **Test:** `test_container.py::test_an_email_outage_does_not_stop_borrowing`, passed

## 5. An email outage in one process

- **Done:** The mail server was stopped, refused everything, or took the call and said nothing. Ben collected the drill in that time, and time passed.
- **Expected:** Reminders come to the app, the request that nobody answered expires, and the loan begins. Later every letter arrives, once.
- **Happened, stopped-ConnectionRefusedError:** meanwhile: loan Active, notices in the app 8, letters sent 0; letters that wait: 6; letters in the end: 6
- **Happened, busy-SMTP:** meanwhile: loan Active, notices in the app 8, letters sent 0; letters that wait: 6; letters in the end: 6
- **Happened, hangs-SMTPServerDisconnected:** meanwhile: loan Active, notices in the app 8, letters sent 0; letters that wait: 6; letters in the end: 6
- **Test:** `test_jobs.py::test_an_email_outage_does_not_stop_borrowing`, passed

## 6. A letter, word for word

- **Done:** A drill in Detroit and a saw in Chicago each went through one loan that was late and never came back, with all five reminders. Each letter was compared with the notice that its reader gets from the app.
- **Expected:** The letter has the type, the words and the time of the notice, on the clock of the item, and nothing that the notice does not say.
- **Happened:** the letter: Reminder: pickup is near (EQ-1001): Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. Written Sat, Jan 9, 2027, 1:00 PM. An email can be late. Sign in to see how things stand now.; the app: Reminder: pickup is near: Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. 2027-01-09T13:00:00-05:00; letters compared: 54; kinds of letter: 15; different: 0
- **Test:** `test_jobs.py::test_a_notice_and_its_letter_say_the_same`, passed

## 7. Both ways, and nobody looked

- **Done:** Ben had booked the drill for Saturday, 2 PM. The clock went to Saturday, 1 PM, and nobody opened anything.
- **Expected:** Four letters, and the reminder is in the app.
- **Happened:** letters: ana@example.com: Reminder: pickup is near (EQ-1001); ana@example.com: Reservation requested (EQ-1001); ben@example.com: Reminder: pickup is near (EQ-1001); ben@example.com: Reservation confirmed (EQ-1001); Ben's notices: Reservation confirmed, Reminder: pickup is near
- **Test:** `test_container.py::test_a_reminder_comes_to_the_app_and_by_email_and_nobody_had_to_look`, passed

## 8. The open page

- **Done:** In Chrome at 390 px. On Saturday at noon Ben stood on Notifications and pressed +1 hour. The worker began when the page had been drawn. Then he pressed Show them, and his letter was compared with the row.
- **Expected:** The page says to which address letters go. Within 5 seconds it offers the reminder, and nothing moves before he presses. The letter has the words and the time of the row.
- **Happened:** Ben reads: Times are on the clock of each item. Reminders and important updates also go to ben@example.com.; seconds until the page said so: 2.5; then Ben reads: Reminder: pickup is near / Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. / Sat, Jan 9, 2027, 1:00 PM
- **Test:** `test_browser.py::test_a_reminder_arrives_while_the_list_is_open`, passed
- ![more-has-arrived-phone](screens/more-has-arrived-phone.png)

## 9. What goes by email

- **Done:** Ben borrowed the drill at once, collected it and brought it back. He had a new address by the time the letters were sent.
- **Expected:** Loan started and Loan returned are only in the app. The letters go to the new address, without pickup code and without the address of the pickup.
- **Happened:** by email: Reservation confirmed, Return claimed; only in the app: Loan returned, Loan started; codes or addresses in letters: 0
- **Test:** `test_jobs.py::test_what_goes_by_email_and_what_a_letter_says`, passed

## 10. A frozen worker

- **Done:** A worker took a look and a letter, and slept until others had done both. Then it went on.
- **Expected:** It changes nothing and sends nothing.
- **Happened:** letters it sent: 0; data it changed: 0
- **Test:** `test_jobs.py::test_a_frozen_worker_wakes_up_and_does_no_harm`, passed

## 11. Eight workers

- **Done:** Eight workers at once did the jobs of six items: 36 letters, and what was due.
- **Expected:** Every letter once.
- **Happened:** letters: 36; twice: 0
- **Test:** `test_jobs.py::test_many_workers_share_the_work_and_no_job_is_done_twice`, passed

## 12. No workers

- **Done:** No worker ran, and the time to collect the drill passed. Ana tried to hand it over. Then a worker came.
- **Expected:** She is refused, and the slot is free again. The worker finds it done and tells nobody twice.
- **Happened:** the refusal: R-1 is Expired (pickup missed), so it cannot be handed over.
- **Test:** `test_jobs.py::test_a_deadline_counts_though_no_worker_is_there`, passed

## 13. A job that always fails

- **Done:** The mail server took no letter for Ben. After 40 tries, python jobs.py was asked. Then he could be reached again, and the job was tried with --again.
- **Expected:** The letters of the others go out at once. His job is given up and shown without his address, and in the end it is sent.
- **Happened:** the tool says: EQ-1001 email of N-2 40 tries, GIVEN UP: SMTPRecipientsRefused; other letters sent: 2; sent after --again: 1
- **Test:** `test_jobs.py::test_one_bad_job_does_not_block_the_others_and_is_given_up_in_the_end`, passed

## 14. Jobs of a bucket that moves

- **Done:** Two drills with jobs moved to shard 1. One of the jobs was in the hands of a worker.
- **Expected:** The jobs go with their items, and each is done once.
- **Happened:** jobs before: shard 1: 0, shard 2: 8; jobs after: shard 1: 4, shard 2: 4
- **Test:** `test_jobs.py::test_jobs_move_with_their_bucket`, passed

## 15. A letter on its way while its bucket moves

- **Done:** After each of three letters was sent, and before that was noted, the bucket went to the other shard.
- **Expected:** The note reaches the job in its new shard. No letter comes twice.
- **Happened:** jobs before: shard 1: 0, shard 2: 4; jobs after: shard 1: 1, shard 2: 0; letters: 3, twice: 0
- **Test:** `test_jobs.py::test_a_bucket_moves_while_the_letter_is_on_its_way`, passed

## 16. The wrong clock

- **Done:** A worker and a copy were started without --demo at the databases of a demo, and with --demo at real data.
- **Expected:** They do not start, and the real data stays real.
- **Happened, worker.py:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Happened, main.py:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Test:** `test_jobs.py::test_a_program_with_the_wrong_clock_does_not_start`, passed

## 17. One part only

- **Done:** Ben made 10 bookings through the door. Before and after each, all three Postgres servers were asked how many writing transactions they had begun.
- **Expected:** Each booking is one transaction in the server that has the item, and none in the other two.
- **Happened:** bookings: 10; transactions in the item's server: 10; in the other two: 0
- **Test:** `test_container.py::test_a_booking_is_one_transaction_in_one_server`, passed

## 18. A whole loan

- **Done:** A drill was requested, approved, handed over, brought back and inspected, and a tent was requested. The log says which database began a transaction.
- **Expected:** One transaction for each step, in the shard of its item.
- **Happened:** steps: 8; transactions: 8; in the shard of the item: 8
- **Test:** `test_shards.py::test_every_change_of_a_whole_loan_opens_one_transaction_in_one_shard`, passed

## 19. Moving loses nothing

- **Done:** The program that moves a bucket was killed before every statement and around every commit. After each kill the bucket was looked for, and the program was run again.
- **Expected:** The bucket is never in two shards. After the next run every row is there once. If the bucket was in none, its items waited.
- **Happened:** points: 64; bucket in the old shard: 38; in none: 18; in the new one: 8; rows lost: 0
- **Test:** `test_move_items.py::test_killed_at_every_point_and_run_again`, passed

## 20. Moves under load

- **Done:** Eight people at two copies booked and cancelled on six items while their buckets moved 20 times. Two more read the whole catalog again and again.
- **Expected:** What was confirmed is in the databases, once, and nothing else. No walk through the catalog has a gap or a repeat.
- **Happened:** moves: 20; confirmed: 2004; lost: 0; twice: 0; walks: 189; walks with a gap: 0; longest booking in milliseconds: 1126
- **Test:** `test_move_items.py::test_moves_under_load_lose_nothing_and_do_nothing_twice`, passed

## 21. Moves in containers

- **Done:** 600 rounds with three people through the door, while buckets moved and the mover was killed at random moments.
- **Expected:** One winner in each round, and every row in the right shard at the end.
- **Happened:** one confirmed: 600; promised twice: 0; told but not saved: 0; asked again: 0; moves: 10; killed: 7; of these between giving and taking: 0
- **Test:** `test_container.py::test_buckets_move_while_people_race_and_the_mover_is_killed`, passed

## 22. Two movers

- **Done:** One mover slept between two of its transactions. A second one was started.
- **Expected:** The second one is refused. The first one finishes when it wakes up.
- **Happened:** the second one reads: Somebody else is moving items, or a booking takes long. Try again.; the first one reads: Bucket 1 is in shard 2. 3 items with 481 other rows moved in 4.33 s.
- **Test:** `test_move_items.py::test_two_movers_at_once`, passed

## 23. A frozen mover

- **Done:** The mover froze in the middle of the copy. A second one did the work, and somebody changed the item. Then the first one woke up.
- **Expected:** It has lost its locks and can write nothing.
- **Happened:** seconds that a booking waited: 0.0; the frozen one reads: shard 2 does not answer. Run it again when it does: whatever was begun is finished or done again then.; rows it wrote: 0
- **Test:** `test_move_items.py::test_a_mover_that_freezes_with_the_lock_loses_everything`, passed

## 24. A late copy

- **Done:** The drill moved to shard 1. A copy that had not heard of it booked it.
- **Expected:** The old shard refuses, and the booking is in the new one.
- **Happened:** asked first: shard 2; booked in: shard 1
- **Test:** `test_shards.py::test_a_late_copy_is_refused_by_the_old_shard_and_goes_to_the_new_one`, passed

## 25. Lists during a move

- **Done:** One bucket went to and fro, and the list of six items was asked for 300 times. Then the same with a program that does not count the buckets of an answer.
- **Expected:** No answer is wrong. Without the count some are, which shows that the check can fail.
- **Happened:** answers: 300; wrong: 0; wrong without the count: 97
- **Test:** `test_move_items.py::test_no_list_lacks_an_item_or_has_it_twice_during_a_move`, passed

## 26. One shard away

- **Done:** Shard 2 was stopped, and in another run frozen. Many people asked for its items. Meanwhile Ben borrowed 20 items of shard 1, and after each booking a search and his activity were asked for.
- **Expected:** All 20 are booked, and every list carries the note. When the shard is back, lists are whole again.
- **Happened, stop-start:** booked: 20 of 20; lists with the note: 40 of 40; answers that took over a second: 1; longest in seconds: 3.0
- **Happened, pause-unpause:** booked: 20 of 20; lists with the note: 40 of 40; answers that took over a second: 1; longest in seconds: 3.0
- **Test:** `test_container.py::test_one_shard_is_away_and_the_other_goes_on`, passed

## 27. What a person reads

- **Done:** In Chrome at 390 px. Ben had three requests and three unread notifications of the drill, and the tent is his. Then the database with the drill was away, and he opened every screen. Later it was back, and he pressed Try again.
- **Expected:** The note stands on the six lists and on no other screen. No screen says that he has nothing, and the count stays at 3. Try again shows all three requests, without the note.
- **Happened:** Ben reads on My borrowing: Nothing to show right now Some items cannot be reached. What you look for may be among them. Try again; is the note there?: explore: yes; borrowing: yes; equipment: yes; requests: yes; notifications: yes; activity: yes; item/EQ-1002: no; reserve/EQ-1002: no; manage/EQ-1002: no; edit/EQ-1002: no; pickup/EQ-1002: no; activity/EQ-1002: no; new: no; profile: no; the count: 3 before, 3 while the database is away
- **Test:** `test_browser.py::test_only_a_list_that_lacks_something_says_so`, passed
- ![list-lacks-items-phone](screens/list-lacks-items-phone.png)
- ![nothing-to-show-phone](screens/nothing-to-show-phone.png)

## 28. A part goes and comes back

- **Done:** In Chrome, with 52 items. The first page came while one database was away, and the second when it was back. Then the other way round, with a look at an item and back.
- **Expected:** The note stays with a list that lacks something, also after Back. No line is there twice. If a later page lacks something, the sentence also stands beside the button.
- **Happened:** began while a part was away: 32 of 52 items, and the note stays; a new list later: 51 of 51 tents, without the note
- **Test:** `test_browser.py::test_pages_while_a_part_goes_and_comes_back`, passed

## 29. One item away

- **Done:** In Chrome. The database of the drill was away. Cal opened its page in one tab, pressed Send request for it in another, and asked for the tent in a third. When the database was back, he pressed again.
- **Expected:** The page did not load, and the press has no answer. The tent can be requested all the while. Later there is one reservation of the drill.
- **Happened:** the page: This page did not load. No answer. Try again. Request 315d09ca7e754366 Try again; after the press: No answer. Your request may have arrived. Press again: it will not be done twice. Request b07a0ae4cd394f08; the tent meanwhile: Request sent. R-1 is Pending. Ben has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; tries: 5; reservations later: 1
- **Test:** `test_browser.py::test_an_item_that_cannot_be_reached_and_one_that_can`, passed

## 30. One notification

- **Done:** In Chrome, with 25 unread notifications of three items, each with an N-1 of its own. Ana marked the fifth as read. Then she loaded the second page, a new one arrived, and she pressed Mark these as read.
- **Expected:** One press marks exactly one, and nothing moves. The second press marks exactly those on the page. The new one stays unread.
- **Happened:** sent after one press: EQ-1001 N-21; unread at the server then: 24; sent after Mark these as read: 23; unread on the page: 0; unread at the server: 1
- **Test:** `test_browser.py::test_one_notice_is_read_and_the_page_stays`, passed

## 31. A listing killed in the middle

- **Done:** A listing got its number from people and died before or after the shard had saved it. The same key was sent three times, once with other listings in between.
- **Expected:** One item. If it was not saved and others have been listed since, it gets a new number.
- **Happened, before-0-EQ-1001:** the code, three times: EQ-1001, EQ-1001, EQ-1001; items of this listing: 1
- **Happened, after-0-EQ-1001:** the code, three times: EQ-1001, EQ-1001, EQ-1001; items of this listing: 1
- **Happened, before-2-EQ-1004:** the code, three times: EQ-1004, EQ-1004, EQ-1004; items of this listing: 1
- **Happened, after-2-EQ-1001:** the code, three times: EQ-1001, EQ-1001, EQ-1001; items of this listing: 1
- **Test:** `test_shards.py::test_a_listing_that_died_between_the_databases_is_finished_by_its_key`, passed

## 32. A question right after a kill

- **Done:** 15 times a copy was killed. Nobody asked for a moment, and then six questions came through the door.
- **Expected:** All are answered. Whoever comes to the dead copy first waits 0.3 seconds longer.
- **Happened:** copies killed: 15; answers: 90; of these failed: 0
- **Test:** `test_container.py::test_the_door_answers_a_question_right_after_a_kill`, passed

## 33. 5 seconds behind, and the new booking is there

- **Done:** Thirteen containers. Both replicas were set 5 seconds behind, and there was no limit on their age. Ben borrowed a drill and at once asked for his activity, six times through the door, so at all copies.
- **Expected:** All six answers have the booking. The replica gets it about 5 seconds later.
- **Happened:** answers with the booking: 6 of 6; seconds until the replica had it: 4.8
- **Test:** `test_container.py::test_with_the_replica_5_seconds_behind_a_new_booking_shows_at_once`, passed

## 34. The same with the replay paused

- **Done:** The replicas got everything and repeated nothing. Ben borrowed three drills, and asked six times after each.
- **Expected:** The same, three times.
- **Happened:** answers with the booking: 6 of 6, 6 of 6, 6 of 6
- **Test:** `test_container.py::test_with_the_replay_paused_too`, passed

## 35. That check can fail

- **Done:** Two copies, the replicas 5 seconds behind, and a program that never compares the number of the member's changes. Ben booked and asked for his lists for 6 seconds.
- **Expected:** The booking is missing in most answers from the replica. This shows that the checks above can fail.
- **Happened:** answers with the booking: 100 of 216
- **Test:** `test_replica.py::test_that_test_without_the_number`, passed

## 36. What two people read

- **Done:** In Chrome, while both replicas stood still. Ben cancelled his reservation, and then both opened Activity. Ana also opened Notifications and the page of her drill. Then the replica caught up, and she opened Activity again.
- **Expected:** Ben reads his change at once. Ana's Activity does not have it yet, but her notification and the page of the drill are right. Later her Activity has it too.
- **Happened:** Ben's newest line: Ben cancelled EQ-1001 · R-1; Ana's newest line: Ana approved EQ-1001 · R-1; Ana's newest line later: Ben cancelled EQ-1001 · R-1
- **Test:** `test_browser.py::test_ben_reads_his_own_change_while_the_replica_stands_still`, passed

## 37. What ended last, from two databases

- **Done:** Ben missed the pickup of R-1 long ago. While the replica stood still, Ana declined R-2, and Ben opened Pickup and return. Then the page got its history from one database and its past list from the other, once each way round.
- **Expected:** It never shows R-1 as the last one, and never a wrong time. As long as the two do not agree, it shows nothing about the past. After the replica has caught up, it shows R-2.
- **Happened:** while the replica stands still Ben reads: You have no reservation or loan of this item.; with a new history and an old past list: You have no reservation or loan of this item.; after it has caught up: Declined; with an old history and a new past list: You have no reservation or loan of this item.
- **Test:** `test_browser.py::test_what_ended_last_is_never_an_older_one`, passed

## 38. Every kind of own change

- **Done:** While the replica stood still, Ana renamed an item and listed one, and Ben requested, withdrew, and changed his name. After each, the member looked at the other copy too, and it was looked up what the replica had. Before each change the replica was let go until it had the one before.
- **Expected:** The member sees all five at once. The replica has none of them yet. The new name is in people, which has no replica.
- **Happened:** changes: 5; seen by the member: 5; seen by a stranger: 0
- **Test:** `test_replica.py::test_every_kind_of_own_change_shows_at_once_while_the_replica_stands_still`, passed

## 39. Random steps

- **Done:** 4 runs of 150 random steps, while the replicas stopped and went on. After each step five lists were compared, for each shard, with what was right there at each moment since they stopped.
- **Expected:** Many lists are behind, and none lacks a change of its own reader.
- **Happened, 0:** lists compared: 750; of these behind: 46; own changes missing: 0
- **Happened, 1:** lists compared: 750; of these behind: 96; own changes missing: 0
- **Happened, 2:** lists compared: 750; of these behind: 43; own changes missing: 0
- **Happened, 3:** lists compared: 750; of these behind: 49; own changes missing: 0
- **Test:** `test_replica.py::test_random_changes_and_a_replica_that_stops_and_goes`, passed

## 40. An old search is not kept

- **Done:** Ana renamed her drill to Hammer drill while the replica stood still, and Cal searched. The replica caught up, and Ana searched. Then the same with a program that keeps every answer.
- **Expected:** Ana finds Hammer drill. With the other program she finds the old name.
- **Happened:** Ana finds: Hammer drill; Ana finds, if everything is kept: Cordless power drill
- **Test:** `test_replica.py::test_what_a_stranger_makes_from_an_old_replica_is_not_kept_for_the_owner`, passed

## 41. Under 5 seconds

- **Done:** Ana numbered her changes, about 5 a second, and three people searched all the time at two copies. The replica was 0, 2 and 5 seconds behind.
- **Expected:** No answer is 5 seconds old.
- **Happened, 0:** oldest answer in seconds: 0.0
- **Happened, 2:** oldest answer in seconds: 2.0
- **Happened, 5:** oldest answer in seconds: 3.8
- **Test:** `test_replica.py::test_nobody_reads_a_search_that_is_5_seconds_old`, passed

## 42. Too old

- **Done:** A limit of half a second. The replica stood still after a change of Ana, and Cal searched at once and 0.6 seconds later.
- **Expected:** At first the replica answers him, and later the shard itself.
- **Happened:** read from: main; why: too old
- **Test:** `test_replica.py::test_too_far_behind_and_the_main_one_reads_again`, passed

## 43. Pages from both in turn

- **Done:** 4 walks through all items and through Activity. Of each page, each shard gave its part itself or let its replica give it, by chance, and items were listed and changed between the pages.
- **Expected:** No item twice, and none missing that was there at the start.
- **Happened:** lines: 98; twice: 0; missing: 0
- **Test:** `test_replica.py::test_a_walk_that_changes_between_the_two`, passed

## 44. The number of changes

- **Done:** Ana and Ben made 400 changes to 20 items, in 20 threads at two copies.
- **Expected:** All are counted, and no two wait for each other for ever.
- **Happened:** changes: 400; counted: 400
- **Test:** `test_replica.py::test_many_changes_of_one_member_at_once_wait_for_each_other_and_never_in_a_circle`, passed

## 45. Both replicas stopped or frozen

- **Done:** The containers of both replicas were stopped, or frozen, for 12 seconds. Cal asked for his past borrowings all the time, and Ben borrowed a drill.
- **Expected:** No answer fails, and a few take longer than 0.4 seconds. Afterwards the replicas catch up.
- **Happened, stop-start:** answers: 244; answers that failed: 0; answers that took over 0.4 seconds: 7; longest in seconds: 1.04; seconds until it had caught up: 0.2
- **Happened, pause-unpause:** answers: 201; answers that failed: 0; answers that took over 0.4 seconds: 7; longest in seconds: 1.03; seconds until it had caught up: 0.1
- **Test:** `test_container.py::test_without_the_replica_everything_goes_on_and_it_catches_up`, passed

## 46. One copy reaches only the replicas

- **Done:** The line between one of two copies and the main databases was cut, once to all three and once only to people. Its lines to the replicas were still there. Ben asked it for the items, the drill, his activity, his past borrowings and his account, and then asked the other copy.
- **Expected:** 503 with a sentence, and nothing from the replicas. The other copy answers all of it. When the line is back, so are the answers, and Ben is still signed in.
- **Happened, every main one:** answers: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; answers of the other copy meanwhile: 200; answers when the line is back: 200
- **Happened, only people:** answers: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; answers of the other copy meanwhile: 200; answers when the line is back: 200
- **Test:** `test_replica.py::test_a_copy_that_reaches_only_the_replica_says_so`, passed

## 47. A shard stopped, and its replica

- **Done:** The container of shard 2 was stopped. Its replica was asked for the number of bookings and told to delete something. Ben asked the product for a drill of that shard.
- **Expected:** The replica has every booking and refuses the change. The product says 503, and nobody takes over.
- **Happened:** bookings in the shard: 509; bookings at its replica: 509; the product says: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.
- **Test:** `test_container.py::test_the_main_one_stops_and_nobody_takes_over`, passed

## 48. All copies show a change

- **Done:** Ben renamed his item. Cal asked 12 times through the door, so all three copies answered. Once with the cache, once after it was stopped, and once while it was frozen.
- **Expected:** 12 new names each time.
- **Happened, nothing:** new names: 12 of 12; milliseconds: 247
- **Happened, stop:** new names: 12 of 12; milliseconds: 351
- **Happened, pause:** new names: 12 of 12; milliseconds: 469
- **Test:** `test_container.py::test_all_copies_show_a_change_at_once`, passed

## 49. The same between two copies

- **Done:** Ana renamed her drill 50 times at one copy, and after each answer Cal read the name at the other one. In Challenge 10 he read the old name for 5 seconds.
- **Expected:** No old name.
- **Happened:** changes: 50; old names at the other copy: 0
- **Test:** `test_failures.py::test_another_copy_shows_a_change_at_once`, passed

## 50. A change that the cache missed

- **Done:** The cache was frozen during the commit and woken up afterwards, three times.
- **Expected:** The new name is there within 5 seconds. 0.0 means that the first answers were new already.
- **Happened:** seconds until it was new: 0.0 at most
- **Test:** `test_container.py::test_a_change_that_the_cache_missed_shows_within_5_seconds`, passed

## 51. A copy that cannot reach the cache

- **Done:** One copy had no way to Redis, so it could not tell anybody. Ana renamed her drill there, and Cal asked at the two others until he read the new name.
- **Expected:** New within 5 seconds. This is the worst case.
- **Happened:** seconds until it was new: 4.0
- **Test:** `test_shared.py::test_a_change_at_a_copy_that_cannot_reach_redis_shows_elsewhere_within_5_seconds`, passed

## 52. Booking without the cache

- **Done:** 400 rounds with three people through the door, once for each fault. In the middle of the race nothing happened, or people or a shard started again, or a bucket moved three times, or a replica was stopped or frozen for 4 seconds, or the cache was stopped, frozen or started again, or a copy was stopped, killed or frozen.
- **Expected:** One winner in each round, nothing promised twice, and nothing told that was not saved. Asked again counts how often a person got no answer from the door and repeated the request with the same key.
- **Happened, in 14 cases:** one confirmed: 5,600; promised twice: 0; told but not saved: 0; asked again: 0
- **Test:** `test_container.py::test_every_round_has_one_winner_whatever_happens`, passed

## 53. A whole loan without Redis

- **Done:** Request, approval, handover, return and inspection, once with a Redis that is not there and once with one that takes every connection and never answers.
- **Expected:** The loan is Returned both times.
- **Happened, stopped:** the loan at the end: L-1 is Returned
- **Happened, hanging:** the loan at the end: L-1 is Returned
- **Test:** `test_shared.py::test_a_whole_loan_without_redis`, passed

## 54. Quick while it hangs

- **Done:** 60 approvals while Redis took every connection and never answered.
- **Expected:** The slowest takes less than 500 milliseconds.
- **Happened:** approvals: 60; slowest in ms: 129
- **Test:** `test_shared.py::test_confirming_stays_quick_while_redis_hangs`, passed

## 55. 300 changes and readers at two copies

- **Done:** An owner numbered 300 changes. Four people read all the time, two at each of two copies.
- **Expected:** Nobody who asked after a change was answered reads an older number.
- **Happened:** reads: 1498; older ones: 0
- **Test:** `test_cache.py::test_no_reader_at_any_copy_gets_an_answer_from_before_a_finished_change`, passed

## 56. The same with one key and a delete

- **Done:** The same with the usual way: one key without a version, which a change removes.
- **Expected:** Somebody reads an older number. This shows that the test above can fail.
- **Happened:** reads: 2822; older ones: 2719
- **Test:** `test_cache.py::test_that_test_notices_an_old_answer_put_back`, passed

## 57. The slow reader

- **Done:** Ben read the database. Then a commit came at another copy, and only then did Ben's copy keep what it had read.
- **Expected:** The next reader gets the new page. With one key that a change removes, he gets the old one.
- **Happened:** the next reader gets: new; with one key that a change removes: old
- **Test:** `test_cache.py::test_a_slow_reader_cannot_put_an_old_answer_back`, passed

## 58. Nothing private

- **Done:** 4 runs of 250 random steps. After each step six people looked, and each answer was compared with what is saved. Then everything in Redis was searched for addresses, codes, borrowers and accounts.
- **Expected:** Every answer was true less than 4 seconds ago, and no private word is found.
- **Happened, 0:** answers compared: 1500; of these not the newest: 40; oldest answer in seconds: 3; entries searched: 6433; private words found: 0
- **Happened, 1:** answers compared: 1500; of these not the newest: 46; oldest answer in seconds: 3; entries searched: 7336; private words found: 0
- **Happened, 2:** answers compared: 1500; of these not the newest: 49; oldest answer in seconds: 3; entries searched: 6805; private words found: 0
- **Happened, 3:** answers compared: 1500; of these not the newest: 41; oldest answer in seconds: 3; entries searched: 6633; private words found: 0
- **Test:** `test_cache.py::test_every_cached_answer_was_true_less_than_4_seconds_ago`, passed

## 59. Starting without the cache

- **Done:** The cache was stopped, and all copies were started again. Cal used the product. Then the cache came back.
- **Expected:** It works without the cache, and later there are pages in it.
- **Happened:** pages kept afterwards: 1
- **Test:** `test_container.py::test_the_product_starts_without_the_cache_and_finds_it_later`, passed

## 60. Only for the copies

- **Done:** The cache was started again, and its port was tried from this machine.
- **Expected:** It is empty after the restart, and nobody outside reaches it.
- **Happened:** entries after a restart: 0
- **Test:** `test_container.py::test_the_cache_is_only_for_the_copies_and_keeps_nothing`, passed

## 61. The limit over all copies

- **Done:** Two copies that allow 20 requests in 10 seconds. Ben asked 24 times, in turn at both. Then Cal asked, and Ben waited as he was told.
- **Expected:** 20 answers and 4 times later. Cal is not held up, and after the wait Ben is not either.
- **Happened:** answered 200: 20; answered 429: 4; the sentence: That was too fast. Try again in 10 seconds.; Cal gets: 200
- **Test:** `test_limit.py::test_a_person_has_one_limit_at_all_copies`, passed

## 62. 100 at one moment

- **Done:** A limit of 30 at three copies, and 100 requests of one person at the same moment.
- **Expected:** 30 are allowed.
- **Happened:** allowed: 30
- **Test:** `test_limit.py::test_100_at_the_same_moment_count_as_100`, passed

## 63. The key is still open

- **Done:** Ben's request came too fast. He sent it again later with the same key, twice.
- **Expected:** It is done once.
- **Happened:** the first answer: 429; the same key later, twice: R-1, R-1; reservations: 1
- **Test:** `test_limit.py::test_a_request_that_was_refused_like_this_is_still_open`, passed

## 64. Too fast after a lost answer

- **Done:** In Chrome, the first answer was lost and the second try was refused as too fast. Ben pressed the button again and touched nothing else.
- **Expected:** The message is yellow, the times still stand in their fields, and the next press sends the same key. There is one reservation.
- **Happened:** Ben reads: Not sent. That was too fast. Try again in 7 seconds. Request db3a5724a04e4d59; tries: 3; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_too_fast_after_a_lost_answer_keeps_the_key_for_the_next_press`, passed

## 65. Too fast, at every place

- **Done:** The real limit of 100, in Chrome at 390 and 1280 px. Whenever Ana had used up her requests, she pressed Approve, sent a form, pressed Show more, searched, opened a screen and loaded the page anew. After the seconds in the sentence she did the same again. A person without an account did it with the sign-in form, and then typed a wrong password six times.
- **Expected:** The server's sentence in yellow at each place. What was typed and the lines of the list stay, the second press works with the same key, and nobody is signed out. Too many wrong passwords are a no, and red.
- **Happened, phone:** a press: Not approved. That was too fast. Try again in 10 seconds. Request 19b10917fef4447b; a form: Not added. That was too fast. Try again in 9 seconds. Request 5a2a04661afa4009; Show more: More lines could not be loaded. That was too fast. Try again in 9 seconds. Request 14dcfd1dac9b475a; a screen: This page did not load. That was too fast. Try again in 9 seconds. Request f727bfc8f7e84ee6 Try again; signing in: Not signed in. That was too fast. Try again in 9 seconds. Request 2eb10eb491044468; too many wrong tries: Not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request 422ab643be764788
- **Happened, desktop:** a press: Not approved. That was too fast. Try again in 8 seconds. Request 889fed9bd8b6484c; a form: Not added. That was too fast. Try again in 9 seconds. Request 809b9fa08d9b4a29; Show more: More lines could not be loaded. That was too fast. Try again in 10 seconds. Request be5b5e5bf2c34dac; a screen: This page did not load. That was too fast. Try again in 9 seconds. Request 89bc6dddcc8d429c Try again; signing in: Not signed in. That was too fast. Try again in 10 seconds. Request 499c9b7757224bd3; too many wrong tries: Not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request 03a04f32a0e642e6
- **Test:** `test_browser.py::test_every_place_says_too_fast_in_yellow`, passed

## 66. A saved change, and a screen that is too fast

- **Done:** Ana had one request left, and pressed Paused.
- **Expected:** The message says that it is saved. Only the screen below says too fast, and Try again shows it later.
- **Happened:** the message: Saved. Paused: on.; the screen: This page did not load. That was too fast. Try again in 9 seconds. Request 0df3bf611b63406a Try again; after Try again: Manage: Cordless power drill, Paused is on
- **Test:** `test_browser.py::test_a_change_that_was_saved_is_said_even_if_the_next_screen_is_too_fast`, passed

## 67. A reload that is too fast

- **Done:** Ben had no request left and loaded the page anew. He pressed Try again at once, and once more after the seconds in the sentence.
- **Expected:** No sign-in form. The early press does not make the wait longer, and the later one shows his screen.
- **Happened:** the screen: This page did not load. That was too fast. Try again in 9 seconds. Request 47b6040fdc2b4385 Try again; after Try again: My borrowing
- **Test:** `test_browser.py::test_a_reload_that_is_too_fast_does_not_sign_out`, passed

## 68. Another way on after a reload without an answer

- **Done:** Ben loaded the page anew, and the question who he is got no answer. Then he pressed "ResourceHub" at the top, and not "Try again".
- **Expected:** The page still says that it did not load, and shows no sign-in form. As soon as there is an answer, Ben is still signed in.
- **Happened:** after a press on ResourceHub: This page did not load. No answer. Try again. Request b7776af0cedc481e Try again
- **Test:** `test_browser.py::test_no_other_way_on_after_a_reload_without_an_answer_signs_out`, passed

## 69. What the page asks by itself

- **Done:** Ben had no request left and chose two times. The page asked if they are free, and for the count, and got neither. Then he pressed Send request, and once more after the seconds in the sentence.
- **Expected:** No message at the top before he presses anything, and the old count stays. Then yellow, and at last one reservation.
- **Happened:** beside the times: We could not check this time. You can send the request all the same. Request 8374d1bf8ce44887; after a press that is too early: Not sent. That was too fast. Try again in 8 seconds. Request 836b739c04f4466e; after the next press: Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_a_refused_check_of_a_time_is_no_red_message`, passed

## 70. An account that was made

- **Done:** Dee had one request left and pressed Create account, which needs two.
- **Expected:** She reads that her account is made, and signs in later.
- **Happened:** Dee reads: Your account is made, but you are not signed in. That was too fast. Try again in 9 seconds. Request fbbd20ddaa424f47
- **Test:** `test_browser.py::test_an_account_that_was_made_is_said_as_made`, passed

## 71. An account after wrong sign-ins

- **Done:** Eli tried to sign in five times before he had an account. Then he created one.
- **Expected:** He reads that his account is made, and that signing in has to wait.
- **Happened:** Eli reads: Your account is made, but you are not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request 0f211e571ad347cb
- **Test:** `test_browser.py::test_an_account_is_said_as_made_also_after_five_wrong_sign_ins`, passed

## 72. An account, and no answer after it

- **Done:** Eli created an account, and the request that signs him in was lost on the way. Then he used the form Sign in.
- **Expected:** He reads that his account is made and that he has to sign in, and signing in works.
- **Happened:** Eli reads: Your account is made, but you are not signed in. No answer came. Sign in with your email and your password. Request d62cf3344f934b9f
- **Test:** `test_browser.py::test_an_account_is_said_as_made_also_without_an_answer_to_the_sign_in`, passed

## 73. A quick person

- **Done:** In Chrome, within 10 seconds: every screen twice, a search with two pages, 12 arrow keys in a time, four presses in the bar of the demo, and one request.
- **Expected:** Fewer than 100 requests, and none refused.
- **Happened, phone:** requests: 70; refused: 0; seconds: 4.9
- **Happened, desktop:** requests: 70; refused: 0; seconds: 4.9
- **Test:** `test_browser.py::test_a_person_who_works_quickly_stays_inside_the_limit`, passed

## 74. From outside, and with a made-up address

- **Done:** 130 requests through the door without an account, each with another X-Real-IP that the sender had written. Then app.js was asked for 130 times.
- **Expected:** 100 are answered with 401 and 30 with 429. The files of the page do not count.
- **Happened:** answers without an account: {401: 100, 429: 30}; files that came: 130 of 130
- **Test:** `test_container.py::test_too_many_requests_and_a_made_up_address_does_not_help`, passed

## 75. No Redis, no limit

- **Done:** 50 requests with a limit of 5, and nobody at the address of Redis.
- **Expected:** All 50 are answered.
- **Happened:** answered 200: 50
- **Test:** `test_limit.py::test_without_redis_there_is_no_limit`, passed

## 76. The test of Challenge 9, turned round

- **Done:** Three copies of the program ran on people and two shards. Ben, Cal and Dan each asked another copy for the same drill in the same moment, for 100 drills. Then the databases and the three logs were read.
- **Expected:** One winner in every round. No drill is promised twice, nobody was told Confirmed without being saved, and the logs agree with the answers.
- **Happened:** rounds: 100; one confirmed: 100; promised twice: 0; told but not saved: 0
- **Test:** `test_twice.py::test_every_round_has_one_winner`, passed

## 77. What two people read

- **Done:** In Chrome, Ben at copy a and Cal at copy b pressed Borrow now for the same drill in the same moment. Ana opened that drill at all three copies. The number on the screen of the one who was refused went to explain.py, with all three logs.
- **Expected:** One is confirmed, and the other reads that the slot is taken, and whether there is a later time. Ana reads the same name at a, b and c. The tool names the copy and the reason.
- **Happened:** Ben reads: Confirmed. The item is held for you. R-1 is Confirmed. Collect it by Sat, Jan 9, 2027, 2:30 PM.; Cal reads: Not borrowed. The slot is taken for part of that time. No later time of that length is free. Request f176083f5aae42b9; Ana reads at a: Hand over to Ben; Ana reads at b: Hand over to Ben; Ana reads at c: Hand over to Ben; the tool says: Request f176083f5aae42b9 at copy2, Dec 28, 2026, 22:01:59 0.1 ms POST /api/items/EQ-1003/reservations 14.1 ms a thread took it: M-103 is signed in 18.6 ms got a connection to shard 2 and began a transaction 54.6 ms has EQ-1003 to itself, and made its desk 57.1 ms a new request key 58.5 ms refused (NotFree): The slot is taken for part of that time. 62.0 ms asked the database to commit 63.1 ms committed, 2 rows 65.6 ms answered 409 The product said no: The slot is taken for part of that time.
- **Test:** `test_browser.py::test_two_people_at_two_copies_and_one_gets_it`, passed

## 78. A copy dies with the lock

- **Done:** The copy that had Ben's request was killed after it had written everything and committed nothing. Cal asked another copy for the same drill.
- **Expected:** Cal has the drill in less than half a second, and there is one reservation.
- **Happened:** seconds until the answer: 0.06; reservations: 1
- **Test:** `test_failures.py::test_a_copy_that_dies_with_the_lock_gives_it_back_at_once`, passed

## 79. A frozen copy

- **Done:** The same, but the copy was stopped with SIGSTOP. Its connection stays open, and it says nothing. Later it was woken up.
- **Expected:** Cal waits about 2 seconds and has the drill. What the frozen copy wanted to save is not saved.
- **Happened:** seconds until the answer: 1.7; saved by the frozen copy: 0
- **Test:** `test_failures.py::test_a_copy_that_freezes_with_the_lock_loses_it_after_two_seconds`, passed

## 80. Frozen between its questions

- **Done:** The copy froze while it was sending its questions, so the database believed that more were coming.
- **Expected:** Cal has the drill after about 8 seconds, and nothing of the frozen copy is saved.
- **Happened:** seconds until the answer: 8.1; saved by the frozen copy: 0
- **Test:** `test_failures.py::test_a_copy_that_freezes_in_the_middle_of_its_questions_loses_the_lock_too`, passed

## 81. Cut at the commit

- **Done:** The line between a copy and the database was cut at the commit, once before the database heard it and once after. Ben sent the same request again with the same key, to another copy.
- **Expected:** First 503, because nobody can know. Then R-1 is Confirmed, both times with exactly one reservation.
- **Happened, before-0:** first answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; second answer: 200: R-1 is Confirmed; reservations: 1
- **Happened, after-1:** first answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; second answer: 200: R-1 is Confirmed; reservations: 1
- **Test:** `test_failures.py::test_a_line_cut_at_the_commit_is_settled_by_the_same_key`, passed

## 82. Replaced one by one

- **Done:** 1,000 rounds while a, b and c were stopped, removed and started again, one after the other, without a pause.
- **Expected:** One winner in each round, and each copy ended politely with exit code 0. Asked again counts how often a person got no answer from the door and repeated the request with the same key.
- **Happened:** one confirmed: 1000; promised twice: 0; told but not saved: 0; asked again: 0; exit codes: 0, 0, 0
- **Test:** `test_container.py::test_the_copies_can_be_replaced_one_by_one_while_people_race`, passed

## 83. A person during all this

- **Done:** In Chrome, through the door: Ben signed in, b was killed, he opened every screen and borrowed a drill. Then all three copies were started again, he loaded the page anew and opened every screen once more.
- **Expected:** No failed screen, one reservation, and he is still signed in.
- **Happened:** Ben reads, with b killed: Confirmed. The item is held for you. R-1 is Confirmed. Collect it by Sat, Jan 9, 2027, 2:30 PM.; screens opened: 28; failed screens: 0; reservations: 1
- **Test:** `test_container.py::test_a_person_does_not_notice_that_a_copy_is_gone`, passed

## 84. No people, seen from the page

- **Done:** people refused every connection, and both shards were there. Ben pressed Send request in one tab, and loaded My borrowing anew in another. Then the database was there again.
- **Expected:** After 3 seconds he reads that the page still waits, and after four tries No answer. The other tab says that the page did not load, and shows no sign-in form. When people is back, Try again shows the screen, and the same press sends the same key: one reservation.
- **Happened:** Ben reads while waiting: Still waiting for an answer.; after the press: No answer. Your request may have arrived. Press again: it will not be done twice. Request 3f4e92af933a46af; after a reload: This page did not load. No answer. Try again. Request 4382600e416e4958 Try again; when it is back, after Try again: My borrowing; when it is back, after the same press: Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; tries: 5; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_the_page_without_a_database`, passed
- ![page-failed-phone](screens/page-failed-phone.png)

## 85. A restart

- **Done:** Ana listed an item. All thirteen containers were killed, removed and started again. Then everything was started again after down, and after down -v.
- **Expected:** There, there, and gone.
- **Happened:** after a kill: there; after down: there; after down -v: gone
- **Test:** `test_container.py::test_the_data_outlives_every_container_but_not_the_volume`, passed

## 86. The constraint alone

- **Done:** Two raw connections each wrote a Confirmed reservation for the same time, and both waited until the other had written too. No lock and no desk, 50 rounds.
- **Expected:** One is saved in each round, and the database refuses the other.
- **Happened:** rounds: 50; promised twice: 0; refused by the database: 50
- **Test:** `test_guards.py::test_the_constraint_alone`, passed

## 87. Without the constraint

- **Done:** The same, after the constraint was taken out of the table.
- **Expected:** Promised twice in all 50 rounds. This shows that the test above can fail.
- **Happened:** rounds: 50; promised twice: 50
- **Test:** `test_guards.py::test_that_test_without_the_constraint`, passed

## 88. The lock alone

- **Done:** The constraint was taken away. 12 people at three copies asked for the same time, 30 rounds.
- **Expected:** One winner in each round, and the other 11 read that the slot is taken.
- **Happened:** rounds: 30; promised twice: 0
- **Test:** `test_guards.py::test_the_lock_alone`, passed

## 89. Without the lock

- **Done:** The other way round: the constraint is there, and FOR UPDATE was taken out of the question.
- **Expected:** Nobody is promised a slot twice, but some people get an error in place of an answer.
- **Happened:** rounds: 30; promised twice: 0; what the losers get: NotFree, UniqueViolation
- **Test:** `test_guards.py::test_without_the_lock_nobody_is_promised_twice`, passed

## 90. The other faults of Challenge 9

- **Done:** Ben sent the same request with the same key to another copy. Ana listed an item at each of two copies, and two people signed up, one at each. Then Ana handed one drill over at all three copies.
- **Expected:** One reservation, two different codes, two different member IDs, and one handover that is accepted and two that are refused.
- **Happened:** reservations for one request key: 1; listed at a and at b: EQ-1005 and EQ-1006; signed up at a and at b: M-104 and M-105; the handovers: 200, 409, 409
- **Test:** `test_twice.py::test_what_two_copies_got_wrong_is_right`, passed

## 91. Wrong sign-ins

- **Done:** Six wrong passwords for one account, in turn at two copies.
- **Expected:** Five are checked, and the sixth is answered with 429.
- **Happened:** wrong tries counted: 5; the sixth: 429
- **Test:** `test_failures.py::test_wrong_sign_ins_count_at_every_copy`, passed

## 92. Numbers in their order

- **Done:** 12 threads at two copies listed 400 items, while a reader read the numbers again and again. Then the same with a sequence of the database, and with our counter.
- **Expected:** The reader never sees a gap. With a sequence he does, which shows that the test can fail.
- **Happened:** gaps seen in the items: 0; with a sequence of the database: some; with our counter: 0
- **Test:** `test_failures.py::test_numbers_become_visible_in_their_order`, passed

## 93. Three workers and three members

- **Done:** Ben missed a pickup. Three workers looked for jobs at the same moment, 20 times, and each time three copies did what was due as well.
- **Expected:** Each notification arrives once.
- **Happened:** reminders: The reservation of Cordless power drill (EQ-1003), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM, was not collected in time.; the most often that one was sent: 1
- **Test:** `test_failures.py::test_three_workers_at_once_give_each_reminder_once`, passed

## 94. The page's files

- **Done:** Every file under web/ was asked for at a, b and c inside the network, and six times through the door, and compared with the folder. Copies b and c were also asked with the ETag that a had given.
- **Expected:** The same bytes and the same ETag everywhere, and the answer 304 to the last question. None is different.
- **Happened:** files: 7; answers of the copies: 21; different: 0
- **Test:** `test_container.py::test_every_copy_serves_the_same_page`, passed

## 95. One command

- **Done:** The folder was copied to a new place, our image was removed, and the one command ran with a PATH on which there was only docker. Then Ana signed in at the door.
- **Expected:** She reads her drill. Only the door and the three databases are open, and on 127.0.0.1 only.
- **Happened:** Ana reads: Cordless power drill; open ports: 127.0.0.1:5432->5432/tcp, 127.0.0.1:5433->5432/tcp, 127.0.0.1:5434->5432/tcp, 127.0.0.1:8000->8000/tcp, 127.0.0.1:8025->8025/tcp
- **Test:** `test_container.py::test_one_command_starts_everything_on_a_new_machine`, passed

## 96. The door uses all copies

- **Done:** Ben signed in nine times through the door. Then the logs of the copies were read.
- **Expected:** All three were asked.
- **Happened:** copies that were asked: a, b, c
- **Test:** `test_container.py::test_the_door_uses_all_three_copies`, passed

## 97. A polite stop

- **Done:** Half a request was sent, then the container was told to stop, and two seconds later the other half was sent.
- **Expected:** The request is answered and saved, and the program ends with exit code 0. 137 would mean that it was killed.
- **Happened:** the answer: HTTP/1.1 200 OK; exit code: 0; items saved: 1
- **Test:** `test_container.py::test_a_polite_stop_finishes_the_request_under_way`, passed

## 98. Not root

- **Done:** Inside the container, the user was asked for, and /app/main.py was opened for writing.
- **Expected:** A user that is not root, and no permission.
- **Happened:** is root: no; the refusal: PermissionError: [Errno 13] Permission denied: '/app/main.py'
- **Test:** `test_container.py::test_the_program_is_not_root_and_cannot_change_itself`, passed

## 99. Nothing leaks

- **Done:** A database file, two logs and a .env with a secret lay in the folder when the image was built.
- **Expected:** All of our program and its page is in the image, and none of those files. The secret is not in its description or its history either.
- **Happened:** files in the image: 50; of these not ours: 0
- **Test:** `test_container.py::test_nothing_of_this_machine_is_in_the_image`, passed

## 100. The key is not printed

- **Done:** A container was started with an operator's key of our own. Then settle.py ran in it.
- **Expected:** The tool works, and docker logs does not show the key.
- **Happened:** the key is in the output: no
- **Test:** `test_container.py::test_the_operators_key_works_and_is_never_printed`, passed

## 101. Time zones

- **Done:** An item was listed with each of three time zone names. Two of them are older names.
- **Expected:** 200 for each.
- **Happened, America/Detroit:** answer: 200
- **Happened, Asia/Calcutta:** answer: 200
- **Happened, US/Eastern:** answer: 200
- **Test:** `test_container.py::test_the_time_zone_names_that_browsers_send_are_known`, passed

## 102. From the number to the reason

- **Done:** Ben asked for a time that is not offered. Then the program broke while he asked again. Each time the number was read from his screen and given to the tool, together with the log and nothing else.
- **Expected:** The first time the tool gives the sentence of his screen. The second time it names what broke, and says: Nothing was saved, so it is safe to ask again.
- **Happened:** Ben reads: Not sent. EQ-1001 has no window that holds the whole period. No later time of that length is free. Request 2f881809c2dd4c96; the tool says: Request 2f881809c2dd4c96 at demo, Dec 28, 2026, 22:00:26 0.0 ms POST /api/items/EQ-1001/reservations 4.1 ms a thread took it: M-102 is signed in 7.5 ms got a connection to shard 2 and began a transaction 14.6 ms has EQ-1001 to itself, and made its desk 15.1 ms a new request key 15.4 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 18.5 ms asked the database to commit 18.7 ms committed, 3 rows 20.4 ms answered 409 The product said no: EQ-1001 has no window that holds the whole period.; Ben reads after the fault: No answer. Your request may have arrived. Press again: it will not be done twice. Request 997c2c63281a4acd; the tool says of the fault: Request 997c2c63281a4acd at demo, Dec 28, 2026, 22:00:30 0.0 ms POST /api/items/EQ-1001/reservations 10.9 ms a thread took it: M-102 is signed in 12.7 ms got a connection to shard 2 and began a transaction 18.6 ms has EQ-1001 to itself, and made its desk 22.5 ms a new request key 23.2 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 23.6 ms rolled back, nothing is saved 28.7 ms failed: ZeroDivisionError, at api.py:488 reserve > api.py:289 decide > catalog.py:101 desk > test_browser.py:1055 &lt;lambda> 28.7 ms answered 500 Something unexpected broke: ZeroDivisionError at test_browser.py:1055 &lt;lambda>. Nothing was saved, so it is safe to ask again.
- **Test:** `test_browser.py::test_a_failure_shows_its_id_and_the_tool_explains_it`, passed

## 103. The same by hand

- **Done:** On a phone, one press on the number of a refusal. What was selected was given to explain.py, started as a program. The same after a Show more that failed because the program broke.
- **Expected:** 16 characters are selected and nothing else, and the program prints the reason.
- **Happened:** selected: aa0841c644104a07; the program prints: Request aa0841c644104a07 at demo, Dec 28, 2026, 22:00:37 0.0 ms POST /api/items/EQ-1001/reservations 8.9 ms a thread took it: M-102 is signed in 14.0 ms got a connection to shard 2 and began a transaction 27.9 ms has EQ-1001 to itself, and made its desk 33.5 ms a new request key 37.0 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 46.7 ms asked the database to commit 49.4 ms committed, 2 rows 51.0 ms answered 409 The product said no: EQ-1001 has no window that holds the whole period.; the program prints of Show more: Request b2508ebcb3a8412b at demo, Dec 28, 2026, 22:00:38 0.0 ms GET /api/items, with after 12.4 ms a thread took it: M-102 is signed in 18.1 ms no kept answer, so ask the database 27.5 ms failed: ZeroDivisionError, at api.py:371 search > cache.py:31 search > cache.py:60 _get > api.py:367 make > gather.py:39 search > gather.py:86 _gather > replica.py:36 read > gather.py:84 &lt;lambda> > lists.py:157 at_one_moment > gather.py:39 &lt;lambda> > test_browser.py:1104 &lt;lambda> 27.6 ms answered 500 Something unexpected broke: ZeroDivisionError at test_browser.py:1104 &lt;lambda>. Nothing was saved, so it is safe to ask again.
- **Test:** `test_browser.py::test_the_number_can_be_taken_from_the_screen`, passed

## 104. A page that failed

- **Done:** On a phone, the connection was cut and Ben opened My borrowing. He pressed Try again, first without the connection and then with it.
- **Expected:** The page says that it did not load, with a number and the button Try again. In the end his list is there, and the message is gone.
- **Happened:** Ben reads: This page did not load. No answer. Try again. Request e025c918d32d42f1 Try again; Ben reads after Try again: My borrowing
- **Test:** `test_browser.py::test_a_failed_page_can_be_tried_again`, passed

## 105. A request that the network lost

- **Done:** The request of a page never left the browser.
- **Expected:** There is a number all the same. The tool says that no such request arrived, and since when the log goes back.
- **Happened:** Ben reads: No answer. Try again. Request 306d69e7035b4956; the tool says: No request 306d69e7035b4956 arrived since 2026-12-28T22:00:32.489+00:00. It was lost on the way, or it is older than the log.
- **Test:** `test_browser.py::test_a_request_that_the_network_lost_has_an_id_too`, passed

## 106. How often each screen asks

- **Done:** Every screen was opened once, and all requests to the server were counted. Then the times on Reserve were changed quickly, the button was pressed twice, and the clock of the browser was moved by 30 seconds, also in a hidden tab. The clock of the demo is not counted.
- **Expected:** One request for most screens, two for Activity, none for Profile and for the way back to a result, and at most three for Pickup and return. The count is asked for every 10 seconds, and never in a hidden tab.
- **Happened:** requests: opening the page: 2 (GET me, GET items); My borrowing: 1 (GET borrowing); Explore: 1 (GET items); a search: 1 (GET items); Available now: 1 (GET items); Show all items: 1 (GET items); Show more: 1 (GET items); back to the result: 0; Item details: 1 (GET items/EQ-1001); My equipment: 1 (GET equipment); Incoming requests: 1 (GET requests); Manage: 1 (GET items/EQ-1002); Notifications: 1 (GET notifications); Activity: 2 (GET past, GET activity); Profile: 0; Pickup and return, something open: 1 (GET items/EQ-1001); Pickup and return, nothing ever: 2 (GET items/EQ-1002, GET items/EQ-1002/activity); Pickup and return, something ended: 3 (GET items/EQ-1028, GET items/EQ-1028/activity, GET past); Reserve: 1 (GET items/EQ-1001); Reserve, a day and both times: 1 (GET items/EQ-1001/free); Reserve, three quick changes: 1 (GET items/EQ-1001/free); Send request, pressed twice: 2 (POST items/EQ-1001/reservations, GET borrowing); the demo bar: 1 (GET borrowing); Notifications, with news: 1 (GET notifications); one notice read, pressed twice: 1 (POST notifications/read); Mark these as read: 1 (POST notifications/read); the count, in 30 seconds: 3; the count, in 30 seconds of a hidden tab: 0
- **Test:** `test_browser.py::test_how_often_each_screen_asks`, passed

## 107. A refusal of each kind

- **Done:** 14 refusals were caused over HTTP: 401, 403, 404, 409, 422, 429 and a wrong pickup code. The tool got the log and the number.
- **Expected:** For each, the sentence of the screen. For a sign-in also what the screen hides.
- **Happened:** refusals: 14; explained: 401: The product said no: Sign in first. / 401: The product said no: The email or the password is not right. The password was wrong. / 401: The product said no: The email or the password is not right. No account has that email. / 401: The product said no: That is not the operator's key. / 403: The product said no: Only the owner of EQ-1001 can pause it. / 403: The product said no: This request comes from another site. / 404: The product said no: There is no item EQ-9999. / 404: The product said no: There is no step (what was typed). / 409: The product said no: The slot is taken for part of that time. / 409: The product said no: R-1 is Confirmed, so it cannot be approved. / 409: The product said no: R-1 has not started, so it cannot be handed over yet. / 422: The product said no: Give a pickup time and a return time, or neither. / 429: The product said no: Too many wrong sign-ins. Try again in 15 minutes. / 409: The product said no: That is not the pickup code.
- **Test:** `test_explain.py::test_a_refusal_of_each_kind`, passed

## 108. Bad requests

- **Done:** No request key, no JSON, a wrong time, an unknown field, too large, an unknown address and more.
- **Expected:** The tool says which field, or which rule.
- **Happened:** requests: 9; explained: 422: The product said no: Idempotency-Key: Field required. / 422: The product said no: 1: JSON decode error. / 422: The product said no: end: Input should be a valid datetime or date, input is too short. / 422: The product said no: end: Field required. / 422: The product said no: (what was typed): Extra inputs are not permitted. / 413: The body was larger than 64 KB, so it was not read. / 422: The product said no: That is not a place in this list. / 404: There is no page at this address. / 405: This address does not know that method.
- **Test:** `test_explain.py::test_a_bad_request_of_each_kind`, passed

## 109. 2,000 random requests

- **Done:** Three people and the operator sent 2,000 requests of every kind.
- **Expected:** Every one that failed is explained with the reason that was on the screen.
- **Happened:** failed: 1869; explained: 1869
- **Test:** `test_explain.py::test_every_no_that_random_requests_get_is_explained`, passed

## 110. An error in the middle

- **Done:** The program broke after the desk had said yes and before the commit. Counted are the rows of reservations, history and notifications.
- **Expected:** The tool says that nothing was saved, and the rows are the same as before.
- **Happened:** rows before: (0, 3, 0); rows after: (0, 3, 0); the tool says: Something unexpected broke: KeyError at test_explain.py:148 broken. Nothing was saved, so it is safe to ask again.
- **Test:** `test_explain.py::test_an_unexpected_error_in_the_middle_of_a_command`, passed

## 111. An error after the commit

- **Done:** The step after the commit broke.
- **Expected:** The tool says that the change had been saved, and there is one reservation more.
- **Happened:** rows before: (0, 3, 0); rows after: (1, 4, 1); the tool says: Something unexpected broke: ZeroDivisionError at test_explain.py:167 &lt;lambda>. The change had been saved before that.
- **Test:** `test_explain.py::test_an_error_after_the_commit`, passed

## 112. A full disk

- **Done:** The database said that its disk was full.
- **Expected:** The tool says so, and that nothing was saved, and the rows are the same as before.
- **Happened:** rows before: (0, 3, 0); rows after: (0, 3, 0); the tool says: The disk of the database is full, so the change could not be saved. Nothing was saved, so it is safe to ask again.
- **Test:** `test_explain.py::test_a_database_that_cannot_save`, passed

## 113. An item that somebody else holds

- **Done:** Another connection held the row of the tent. Ben looked at it, booked the drill, and then changed the tent.
- **Expected:** Looking and the other item do not wait. The change is given up, and the tool says why and that nothing was saved.
- **Happened:** the tool says: Somebody else was changing this item and did not finish in time. Nothing was saved, so it is safe to ask again. It took 409 ms. 402 ms went by before "rolled back, nothing is saved".
- **Test:** `test_explain.py::test_an_item_that_somebody_else_holds`, passed

## 114. A slow request and the one behind it

- **Done:** A command held an item for 0.6 seconds, and a second one for the same item came meanwhile.
- **Expected:** The second one says that it waited for the item, and both say where the time went.
- **Happened:** the tool says: It took 1,224 ms. 609 ms went by before "asked the database to commit". 599 ms went by before "has EQ-1001 to itself, and made its desk".; about the first it says: The product said no: Only the owner of EQ-1001 can pause it. It took 616 ms. 604 ms went by before "asked the database to commit".
- **Test:** `test_explain.py::test_a_slow_request_and_the_one_that_waits_for_the_same_item`, passed

## 115. Two items at once

- **Done:** The same, with two different items.
- **Expected:** Both are answered in less than the time that they would need one after the other.
- **Happened:** each holds its item for: 0.6 s; both were answered after: 0.6 s
- **Test:** `test_explain.py::test_two_items_do_not_wait_for_each_other`, passed

## 116. A repeated request key

- **Done:** One change was sent twice with the same key.
- **Expected:** The tool names the number of the first request, and gives its reason.
- **Happened:** the first was: 1551a4149e9c36de; the tool says: The same request had come before, so it got the first answer again, and nothing was done twice. That was request 1551a4149e9c36de. The product said no: Only the owner of EQ-1001 can pause it.
- **Test:** `test_explain.py::test_an_answer_repeated_from_a_request_key`, passed

## 117. A browser that gave up

- **Done:** The browser waited 0.2 seconds for an answer that took 0.5.
- **Expected:** The tool says that nobody was there any more, and that the change is saved.
- **Happened:** the tool says: The browser had closed the connection before the answer was ready. The change is saved all the same. It took 527 ms. 513 ms went by before "asked the database to commit".
- **Test:** `test_explain.py::test_a_client_that_gave_up`, passed

## 118. A program that was killed

- **Done:** The real program was killed while a request waited.
- **Expected:** The tool says that the request never ended, and that nothing is saved.
- **Happened:** the tool says: It never ended. The program stopped, or is still busy, after this: got a connection to shard 2 and began a transaction. Nothing is saved.
- **Test:** `test_explain.py::test_a_program_that_was_killed`, passed

## 119. No secrets

- **Done:** The word SECRET was put into every field, path, query and header. The log and the terminal were searched for it, and for cookies, names, emails, addresses and codes.
- **Expected:** 0 found.
- **Happened:** lines in the log: 258; secrets looked for: 14; found: 0
- **Test:** `test_explain.py::test_what_people_write_never_reaches_the_log`, passed

## 120. The right number

- **Done:** 120 requests of three people at once, in 40 threads. Every line of the log was compared with who had sent the request of that number.
- **Expected:** No line stands under a wrong number.
- **Happened:** requests: 120; lines: 781; under a wrong number: 0
- **Test:** `test_log.py::test_the_id_follows_its_request_through_the_thread_pool`, passed

## 121. Never in the way

- **Done:** The disk of the log took no line. Ben made a request, and later there was room again.
- **Expected:** He gets his answer, and its lines come later.
- **Happened:** answered: 200, while the disk was full; lines that came later: 6
- **Test:** `test_log.py::test_a_full_disk_costs_nobody_a_request`, passed

## 122. A walk to the end, by a person

- **Done:** In Chrome, Cal pressed Show more until the button was gone. The list had 60 items. Before each of the first two presses Ana listed one item, retired one that Cal had seen and one that he had not, and moved one to another area.
- **Expected:** Every item that nobody touched is on the screen exactly once. Of the changed ones, only the item that was moved after it was shown may be there twice.
- **Happened:** presses: 3; lines on the screen: 61; items that nobody touched: 54; of these missing: 0; of these twice: 0; what became of each changed item: EQ-1061, listed: 1 times; EQ-1005, retired after it was shown: 1 times; EQ-1031, retired before it was shown: 0 times; EQ-1008, moved after it was shown: 2 times; EQ-1062, listed: 1 times; EQ-1012, retired after it was shown: 1 times; EQ-1051, retired before it was shown: 0 times; EQ-1056, moved before it was shown: 1 times
- **Test:** `test_browser.py::test_a_person_walks_to_the_end_while_items_change`, passed

## 123. Two quick presses

- **Done:** 47 items. The button Show more was pressed twice in the same moment.
- **Expected:** 40 lines, and all of them different.
- **Happened:** lines: 40; different: 40
- **Test:** `test_browser.py::test_two_quick_presses_bring_one_page`, passed

## 124. A page that does not come

- **Done:** On a phone, the connection was cut before the second page. Then the button was pressed again, with the connection back.
- **Expected:** The message is in the visible part of the page, with the number of the request, and the 20 lines stay. The next press brings the page, and no line moves.
- **Happened:** message in view: True; moved in px: 0.0
- **Test:** `test_browser.py::test_a_page_that_does_not_come_is_said_beside_the_button`, passed

## 125. Back from an item

- **Done:** Cal searched, pressed Show more, opened an item far down in the list, and pressed Back in the browser.
- **Expected:** The same 40 lines at the same place, without a request.
- **Happened:** lines after Back: 40; moved in px: 0
- **Test:** `test_browser.py::test_back_leads_to_the_same_place`, passed

## 126. What ended last

- **Done:** Ben opened Pickup and return after a missed pickup, and again when 21 other things of his in the past list began later. Cal opened it after a loan that was inspected.
- **Expected:** The missed pickup is found. Behind 21 later ones the page shows nothing about the past, and no older ending. Cal reads that his return was acknowledged.
- **Happened:** with a missed pickup Ben reads: Expired: pickup missed; with 21 later ones Ben reads: You have no reservation or loan of this item.; after a passed inspection Cal reads: Return acknowledged
- **Test:** `test_browser.py::test_what_ended_last_is_found_or_left_out`, passed

## 127. 144 walks while the list changes

- **Done:** 12 walks for each of 12 starts, with random filters and pages of 3 lines. Between the pages items were listed, changed, retired and moved. Counted are the items that stayed in the list and in their place.
- **Expected:** Each of these is shown once. None is repeated, and none is missing.
- **Happened, 0:** walks: 12; shown once: 264; repeated: 0; missing: 0
- **Happened, 1:** walks: 12; shown once: 344; repeated: 0; missing: 0
- **Happened, 2:** walks: 12; shown once: 310; repeated: 0; missing: 0
- **Happened, 3:** walks: 12; shown once: 259; repeated: 0; missing: 0
- **Happened, 4:** walks: 12; shown once: 489; repeated: 0; missing: 0
- **Happened, 5:** walks: 12; shown once: 555; repeated: 0; missing: 0
- **Happened, 6:** walks: 12; shown once: 204; repeated: 0; missing: 0
- **Happened, 7:** walks: 12; shown once: 178; repeated: 0; missing: 0
- **Happened, 8:** walks: 12; shown once: 202; repeated: 0; missing: 0
- **Happened, 9:** walks: 12; shown once: 301; repeated: 0; missing: 0
- **Happened, 10:** walks: 12; shown once: 492; repeated: 0; missing: 0
- **Happened, 11:** walks: 12; shown once: 214; repeated: 0; missing: 0
- **Test:** `test_lists.py::test_a_walk_while_the_list_changes`, passed

## 128. The one way to see an item twice

- **Done:** Pages of one line. Ana moved EQ-1001 to another area after the reader had passed it.
- **Expected:** EQ-1001 is seen twice, as the page says. This is the one exception.
- **Happened:** the codes in order: EQ-1001, EQ-1002, EQ-1001, EQ-1003
- **Test:** `test_lists.py::test_the_one_way_to_see_an_item_twice`, passed

## 129. By number instead

- **Done:** The same list, asked for with OFFSET and with a place. A new item came near the reader, and later two near the reader were retired.
- **Expected:** By number EQ-1002 comes again, and then EQ-1003 is never shown. By place nothing is repeated or missing.
- **Happened:** page 1: EQ-1001, EQ-1002; page 2 by number, after a new item near the reader: EQ-1002, EQ-1003; page 2 by number, after two near the reader are retired: EQ-1004; page 2 by place: EQ-1003, EQ-1004
- **Test:** `test_lists.py::test_page_numbers_repeat_and_skip`, passed

## 130. The same answers as the desks

- **Done:** 8 runs of 200 random steps, often to the very moment of a deadline, and no worker was there. After each step the lists were compared with what the desks of all items say.
- **Expected:** No difference.
- **Happened, 0:** lines compared: /api/activity: 1,254, /api/borrowing: 8, /api/disputes: 5, /api/equipment: 45, /api/items/EQ-1002/activity: 126, /api/past: 334, /api/requests: 1, a search without a time: 492, available now: 388, a search by time: 315
- **Happened, 1:** lines compared: /api/activity: 1,077, /api/borrowing: 6, /api/disputes: 0, /api/equipment: 35, /api/items/EQ-1002/activity: 245, /api/past: 272, /api/requests: 5, a search without a time: 398, available now: 434, a search by time: 301
- **Happened, 2:** lines compared: /api/activity: 499, /api/borrowing: 1, /api/disputes: 0, /api/equipment: 60, /api/items/EQ-1002/activity: 118, /api/past: 172, /api/requests: 0, a search without a time: 550, available now: 200, a search by time: 158
- **Happened, 3:** lines compared: /api/activity: 739, /api/borrowing: 8, /api/disputes: 0, /api/equipment: 50, /api/items/EQ-1002/activity: 263, /api/past: 389, /api/requests: 6, a search without a time: 432, available now: 502, a search by time: 314
- **Happened, 4:** lines compared: /api/activity: 1,438, /api/borrowing: 11, /api/disputes: 5, /api/equipment: 60, /api/items/EQ-1002/activity: 120, /api/past: 348, /api/requests: 6, a search without a time: 416, available now: 450, a search by time: 332
- **Happened, 5:** lines compared: /api/activity: 1,035, /api/borrowing: 4, /api/disputes: 0, /api/equipment: 60, /api/items/EQ-1002/activity: 133, /api/past: 349, /api/requests: 2, a search without a time: 434, available now: 288, a search by time: 178
- **Happened, 6:** lines compared: /api/activity: 1,286, /api/borrowing: 14, /api/disputes: 2, /api/equipment: 50, /api/items/EQ-1002/activity: 339, /api/past: 400, /api/requests: 10, a search without a time: 547, available now: 504, a search by time: 274
- **Happened, 7:** lines compared: /api/activity: 700, /api/borrowing: 7, /api/disputes: 8, /api/equipment: 65, /api/items/EQ-1002/activity: 125, /api/past: 360, /api/requests: 6, a search without a time: 441, available now: 401, a search by time: 253
- **Test:** `test_lists.py::test_every_list_says_what_the_desks_say_at_any_moment`, passed

## 131. The same with one rule taken out

- **Done:** One rule was taken out of the question to the database, and the comparison was run again.
- **Expected:** It finds a wrong line. This shows that the test above can fail.
- **Happened, AND (state = 'Fulfilled' OR pickup_deadline > %(now)s)-:** noticed: in run 1 of 8
- **Happened, AND return_claimed_at &lt;= %(claimed_by)s-AND FALSE:** noticed: in run 1 of 8
- **Happened, AND a."start" &lt; asked."end" AND asked."start" &lt; a."end"-AND FALSE:** noticed: in run 1 of 8
- **Happened, asked.blocked_until AND-asked."end" AND:** noticed: in run 2 of 8
- **Happened, AND outcome IS NULL-AND FALSE:** noticed: in run 1 of 8
- **Test:** `test_lists.py::test_that_test_notices_a_missing_rule`, passed

## 132. New lines on top

- **Done:** New lines arrived during a walk through each of the five lists that begin with the newest.
- **Expected:** The walk gives exactly the lines that were there when it began.
- **Happened, /api/equipment:** lines: 15; twice: 0
- **Happened, /api/notifications:** lines: 12; twice: 0
- **Happened, /api/activity:** lines: 54; twice: 0
- **Happened, /api/past:** lines: 12; twice: 0
- **Happened, /api/items/EQ-1001/activity:** lines: 26; twice: 0
- **Test:** `test_lists.py::test_new_lines_on_top_do_not_disturb_a_walk`, passed

## 133. Texts that are no place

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

## 134. The place of somebody else

- **Done:** Ben sent the places of five lists of Ana.
- **Expected:** He sees no line of hers.
- **Happened:** lines of Ana that Ben sees: 0
- **Test:** `test_lists.py::test_a_place_opens_nothing_to_anybody`, passed

## 135. Items that are not due

- **Done:** 6 runs of 300 random steps. After each step every item that is not due was opened as a test.
- **Expected:** Nothing would have been saved.
- **Happened, 0:** opened: 1040; with something to save: 0
- **Happened, 1:** opened: 1087; with something to save: 0
- **Happened, 2:** opened: 1155; with something to save: 0
- **Happened, 3:** opened: 1095; with something to save: 0
- **Happened, 4:** opened: 1089; with something to save: 0
- **Happened, 5:** opened: 1177; with something to save: 0
- **Test:** `test_lists.py::test_an_item_that_is_not_due_has_nothing_to_save`, passed

## 136. The clock of the item

- **Done:** Ben asked for a drill in Detroit and a saw in Chicago at the same moment. Ana read both notifications on the first page, and again when newer ones had pushed them onto the second.
- **Expected:** 10:00 in Detroit and 9:00 in Chicago, on both pages.
- **Happened:** Detroit: 2027-01-08T10:00:00-05:00; Chicago: 2027-01-08T09:00:00-06:00; in the two shards: 2027-01-08T15:00:00+00:00, 2027-01-08T15:00:00+00:00; on the second page: 2027-01-08T09:00:00-06:00, 2027-01-08T10:00:00-05:00
- **Test:** `test_notifications.py::test_times_are_on_the_clock_of_the_item`, passed

## 137. A second search

- **Done:** One person searched for a drill, then four more people asked for the same, some in capitals and one of them from another area.
- **Expected:** Each of the two shards is asked once for each area, and no item is opened.
- **Happened:** questions to the database by the first person: 2; by the next four: 2; items opened: 0
- **Test:** `test_cache.py::test_a_second_search_asks_nothing`, passed

## 138. Bookings from a list that never changes

- **Done:** 20 people booked 50 items at once, over HTTP. The cache was one that never hears of a change, so their results always said that everything is free.
- **Expected:** 50 are confirmed and 950 refused, each with the next free time. No item has more than one reservation.
- **Happened:** answered 200: 50; answered 409: 950; refusals with a next free time: 950; most reservations of one item: 1
- **Test:** `test_cache.py::test_20_people_book_50_items_from_results_that_never_change`, passed

## 139. A slot that has just gone

- **Done:** Cal's result showed the drill. Ben took it until noon, Cal searched again with a cache that never hears of a change, and then tried to borrow it.
- **Expected:** Cal still sees EQ-1001, but he is refused, and the next free time begins at 12:30.
- **Happened:** Cal still sees: EQ-1003, EQ-1001, EQ-1002; the answer: The slot is taken for part of that time.; the next free time begins: 12:30
- **Test:** `test_cache.py::test_search_shows_a_slot_that_has_just_gone`, passed

## 140. Nothing private

- **Done:** Ana, who owns the drill, and Ben, who reserved it, opened its page. Then a stranger opened the same page.
- **Expected:** The stranger finds no address, no pickup code, no borrower and no reservation number.
- **Happened:** private words found: 0
- **Test:** `test_cache.py::test_no_private_field_reaches_another_member`, passed

## 141. The same with a page kept for the wrong person

- **Done:** The same steps, with a program that keeps the owner's page for everybody.
- **Expected:** Private words are found. This shows that the test above can fail.
- **Happened:** private words found: Benedetto, R-1, Secret Street
- **Test:** `test_cache.py::test_that_test_notices_a_page_kept_for_the_wrong_person`, passed

## 142. Changes show at once

- **Done:** With a clock that stands still, a reservation was confirmed and cancelled, Ana changed her name, and she listed a new item. Cal looked after each.
- **Expected:** He sees each of them at once.
- **Happened:** shown at once: a confirmed reservation, a cancellation, a new name, a new item
- **Test:** `test_cache.py::test_changes_show_at_once`, passed

## 143. Free on a kept page

- **Done:** Ben opened the drill at 10:00:58. At 10:01:01 Cal got the kept page, and asked whether the drill is free from the minute that the page works out, and from the one that it would work out without its 10 seconds.
- **Expected:** Free from 10:02. Without the 10 seconds a free drill is called not free.
- **Happened:** the page says: 10:00:58, at 10:01:01; asked from: 10:02; the answer: free; from 10:01, without the 10 seconds: not free
- **Test:** `test_cache.py::test_a_free_item_is_called_free_on_a_page_from_the_cache`, passed

## 144. Borrow now on a kept page

- **Done:** The same in Chrome. Cal opened Borrow now on a page that was made 3 seconds before, filled in the return time and pressed the button.
- **Expected:** The page asks from 10:02, says that the time is free, and the reservation is confirmed.
- **Happened:** the page asks from: 12:00; the page says: Free for this whole time.
- **Test:** `test_browser.py::test_borrow_now_on_a_page_from_the_cache`, passed

## 145. 100 people, one slot, 1,000 times

- **Done:** 100 threads asked for one slot at the same moment, in 1,000 rounds, all through the database.
- **Expected:** One winner in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1; reservations in the database: 1000
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 146. A loan in two browsers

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

## 147. Every screen on a phone and on a desktop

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

## 148. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation. He sent it all the same and was refused, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed

## 149. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed

## 150. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 151. No people, seen from outside

- **Done:** The container of people was stopped, and both shards were there, and the list of items was asked for, and files of the page 15 times. Then people was started again, and nothing else.
- **Expected:** 503 with a sentence, and the files of the page still come. Then the answer is there, and Ben is still signed in.
- **Happened:** the answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; files of the page that came meanwhile: 15 of 15; seconds until it was back: 1.0
- **Test:** `test_container.py::test_without_people_the_product_says_so_and_comes_back`, passed

## 152. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour. Request b6b4cd10388a4a4e; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 153. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed

## 154. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 155. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 156. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 157. A stranger at the door

- **Done:** A stranger typed six wrong passwords for Dee's account at the door, and wrote another made-up address into each request. Then Dee signed in from another place.
- **Expected:** The door replaces the made-up address, so the sixth is refused. Dee signs in.
- **Happened:** answers to the stranger: [401, 401, 401, 401, 401, 429]; answer to Dee elsewhere: 200
- **Test:** `test_container.py::test_a_stranger_at_the_door_cannot_lock_a_member_out`, passed
