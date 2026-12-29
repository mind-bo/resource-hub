# Challenge 19, two announcers and one leader: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 30baf7d184fe. First group begun 2026-12-29 01:01 UTC, last group 2026-12-29 01:44 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. Frozen at every point

- **Done:** A real announcer led, and was frozen before each statement, around each commit, and before and after each word with Kafka, once at each point. Another one took over and sent what waited, the bucket moved, and Ben cancelled. Then the first one woke up and went on.
- **Expected:** All events are in the topic, in order, and no event of an earlier leader comes after one of a later leader. The old one is refused by Kafka, or asks people first and hears that somebody else leads. An event may come twice.
- **Happened:** points: 50; refused by Kafka: 24; asked people first: 26; events missing: 0; events twice: after around a commit: 3 times, after before a statement: 5 times
- **Test:** `test_leader.py::test_a_leader_is_frozen_at_every_point_and_wakes_up_after_its_successor_has_worked`, passed

## 2. The leader stops in containers

- **Done:** In containers, while Ben borrowed and gave back without a pause. The leader was frozen, killed, or told to stop, three times each. Each time the seconds until an event went out again were taken, and then the old leader came back.
- **Expected:** Less than 5 seconds, and less than 3 if it was told to stop. The new one goes on leading, the terms never go down, everybody is told once, and the views made again from the topic are the same as the shards.
- **Happened, pause-unpause-5:** seconds until the next event: 4.1, 2.3, 3.3; events: 919; leaders: 4
- **Happened, kill-start-5:** seconds until the next event: 3.5, 3.3, 3.3; events: 935; leaders: 4
- **Happened, stop-start-3:** seconds until the next event: 0.5, 0.2, 0.2; events: 725; leaders: 4
- **Test:** `test_container.py::test_a_leader_that_stops_is_replaced_and_can_undo_nothing_when_it_returns`, passed

## 3. Random stops of announcers

- **Done:** Two and then five real announcers were frozen, killed and stopped again and again for 25 seconds, while people booked and buckets moved.
- **Expected:** No event is missing, and one leader comes after the other.
- **Happened, 2:** what was done to them: kill: 4, pause: 13, stop: 2; events: 292; events missing: 0; twice: 0; leaders: 7
- **Happened, 5:** what was done to them: kill: 18, pause: 32, stop: 9; events: 337; events missing: 0; twice: 2; leaders: 13
- **Test:** `test_leader.py::test_announcers_are_frozen_killed_and_stopped_at_random`, passed

## 4. Without the fence

- **Done:** A mistake put in on purpose: Kafka took events from everybody. A leader had taken the first four events of the drill and slept. Another one sent them, and a fifth. Then the first one woke up.
- **Expected:** The old events come once more, behind the new ones: 1, 2, 3, 4, 5, 1, 2, 3, 4. The lease alone does not prevent it.
- **Happened:** the topic: events 1, 2, 3, 4, 5, 1, 2, 3, 4, from the leaders of term 2, 2, 2, 2, 2, 1, 1, 1, 1
- **Test:** `test_leader.py::test_a_lease_alone_does_not_stop_who_sleeps_in_the_middle_of_a_line`, passed

## 5. With the fence

- **Done:** The same story with the real program.
- **Expected:** The topic is 1, 2, 3, 4, 5. Kafka refuses the old leader with _FENCED.
- **Happened:** the topic: events 1, 2, 3, 4, 5, from the leaders of term 2, 2, 2, 2, 2; the refusal: _FENCED
- **Test:** `test_leader.py::test_with_the_fence_its_events_are_refused`, passed

## 6. Shut out in the middle of sending

- **Done:** Two producers with the same name. The older one sent three events, half a second apart, so the library heard of the refusal between two of them.
- **Expected:** produce only says _FATAL. Our program asks for the commit, which says why: _FENCED. Nothing of the older one is in the topic.
- **Happened:** produce said: _FATAL; the refusal: _FENCED
- **Test:** `test_leader.py::test_whoever_is_shut_out_in_the_middle_of_sending_says_why`, passed

## 7. Without the second look

- **Done:** A new leader slept before its first word to Kafka, and woke up when another one was at work. Once it looked again whether it leads, as it should. Once this look was taken out on purpose.
- **Expected:** With the look (True) there is nothing of term 1 in the topic. Without it (False), events of term 1 were sent after those of term 2.
- **Happened, True:** terms in the topic: partition 0: 2, 2; partition 1: 2, 2
- **Happened, False:** terms in the topic: partition 0: 2, 2; partition 1: 2, 2; partition 2: 1, 1, 1, 1, 1, 1
- **Test:** `test_leader.py::test_whoever_shuts_out_others_must_look_again_whether_it_leads`, passed

## 8. The lease

- **Done:** Twenty asked for the lease at the same moment. When it was over, they asked again, five times in all.
- **Expected:** One of them leads each time, and the term grows by one.
- **Happened:** asked: 20, in each of 5 terms; lead: 1, 1, 1, 1, 1
- **Test:** `test_leader.py::test_of_many_who_ask_at_once_one_leads`, passed

## 9. Given back and lost

- **Done:** The leader a was silent for longer than its lease, and b took it. Then a tried to renew it and to give it back.
- **Expected:** It can do neither. The leader is b, in term 2.
- **Happened:** the old leader could renew, and give back: False, False; the leader: b; the term: 2
- **Test:** `test_leader.py::test_a_lease_is_renewed_given_back_and_lost`, passed

## 10. A lock is not enough

- **Done:** A program held a lock of Postgres. It was killed, and in a second run frozen. Somebody else asked for the lock.
- **Expected:** Free at once after the kill. Not free after 5 seconds while its holder is frozen.
- **Happened, 9-True:** after the kill: free after 0.01 s
- **Happened, 19-False:** while frozen: not free after 5 s
- **Test:** `test_leader.py::test_a_lock_of_the_connection_is_gone_with_the_dead_but_not_with_the_frozen`, passed

## 11. Kafka is away for longer than a transaction may take

- **Done:** Two announcers ran, and Kafka was frozen for 8 seconds. Ben cancelled in the meantime. Then Kafka went on.
- **Expected:** The two take turns. The event goes out when Kafka is back, and none is lost.
- **Happened:** seconds until it was back: 0.3; events lost: 0
- **Test:** `test_leader.py::test_without_kafka_the_announcers_take_turns_and_nothing_is_lost`, passed

## 12. people is away: the events

- **Done:** The leader a was at work, and people did not answer any more. A second announcer, b, started. Then two items were booked.
- **Expected:** Their ten events go out, and b does not begin.
- **Happened:** events while people was away: 10; leaders: a in term 1, b in term 0
- **Test:** `test_leader.py::test_without_people_the_events_still_go_out`, passed

## 13. people is away: the lease

- **Done:** people did not answer, for longer than the lease. The leader asked whether it still leads, and another one asked for the lease.
- **Expected:** The leader goes on, and nobody else begins.
- **Happened:** leaders while people was away: 1, in term 1
- **Test:** `test_leader.py::test_without_people_the_leader_goes_on_and_nobody_else_begins`, passed

## 14. Who leads?

- **Done:** announcer-a led, and leader.py was asked. Then it slept, announcer-b took over, and a was refused. explain.py read the log of a.
- **Expected:** The tool names the leader and its term. The log says that a led, that Kafka refused its events, and that it was replaced.
- **Happened:** the tool says: announcer-a leads in term 1, since Dec 29, 01:22:04 UTC. Its lease ends in 0.5 s; the log says: Request 95ffbcf8a776e128 at a, Dec 29, 2026, 01:22:04 1.3 ms leads the announcers now, in term 1 1,583.2 ms Kafka refused its events, for somebody newer has shut it out. They are not marked as sent 1,585.4 ms its lease was over, and somebody else has it now It was replaced. The new leader sends what it left.
- **Test:** `test_leader.py::test_the_log_and_the_tool_say_who_leads`, passed

## 15. Stopped at every step

- **Done:** Five stories of a loan: in time, late, missed, lost, and taken back. In each run a program was stopped once, at the start or around the commit of a transaction that saves something, and another one went on. At the end everything was compared with a run without a stop.
- **Expected:** Records, history, reminders, processes and places are the same each time. Ends that differed are 0.
- **Happened, in time:** points: 212; ends that differed: 0; steps at a stop: waits for the pickup: 72, waits for the return: 45, waits for the owner to confirm the return: 31, waits for the approval: 28, finished: 18, gives the place back: 4
- **Happened, late, and nobody answers:** points: 320; ends that differed: 0; steps at a stop: waits for the pickup: 72, waits for the operator: 64, waits for the owner to confirm the return: 44, waits for the return: 36, waits for a late return: 36, waits for the approval: 28, finished: 22, gives the place back: 4
- **Happened, nobody approves, nobody collects:** points: 216; ends that differed: 0; steps at a stop: finished: 156, waits for the approval: 108, waits for the pickup: 104, gives the place back: 8
- **Happened, lost, with others waiting:** points: 260; ends that differed: 0; steps at a stop: waits for the pickup: 144, waits for the return: 100, waits for a late return: 80, finished: 44, waits for the approval: 32, gives the place back: 8
- **Happened, taken back:** points: 188; ends that differed: 0; steps at a stop: finished: 198, waits for the approval: 120, waits for the pickup: 40, gives the place back: 4
- **Test:** `test_workflow.py::test_stopped_once_at_every_point_of_the_story`, passed

## 16. Random stops

- **Done:** Ten times, two people borrowed six items for about a week, in every way there is. About every fiftieth step a program ended in the middle.
- **Expected:** Every process is finished, no place is left over, and no reminder came twice.
- **Happened, 0:** processes: 30; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 1:** processes: 25; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 2:** processes: 26; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 3:** processes: 22; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 4:** processes: 24; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 5:** processes: 34; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 6:** processes: 20; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 7:** processes: 35; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 8:** processes: 33; unfinished: 0; places left over: 0; reminders twice: 0
- **Happened, 9:** processes: 32; unfinished: 0; places left over: 0; reminders twice: 0
- **Test:** `test_workflow.py::test_random_loans_and_programs_that_stop_again_and_again`, passed

## 17. A booking that is killed or frozen

- **Done:** Ben had two open borrowings. A copy was killed or frozen before each statement and around each commit of his third, of an approval, of a refusal, and of a cancellation. After half a minute he borrowed as much as he could, and the frozen copy woke up.
- **Expected:** He gets as far as three, and never has four. Every place belongs to an open borrowing.
- **Happened, killed-borrow:** points: 52; places in use afterwards: 2 at 51 points, 3 at 1 points
- **Happened, killed-borrow a taken one:** points: 49; places in use afterwards: 2 at 49 points
- **Happened, killed-approve:** points: 52; places in use afterwards: 2 at 51 points, 3 at 1 points
- **Happened, killed-cancel:** points: 42; places in use afterwards: 1 at 6 points, 2 at 36 points
- **Happened, frozen-borrow:** points: 52; places in use afterwards: 2 at 50 points, 3 at 2 points
- **Happened, frozen-borrow a taken one:** points: 49; places in use afterwards: 2 at 49 points
- **Happened, frozen-approve:** database.Unreachable: people
- **Happened, frozen-approve, second try:** points: 52; places in use afterwards: 2 at 51 points, 3 at 1 points
- **Happened, frozen-cancel:** points: 42; places in use afterwards: 1 at 7 points, 2 at 35 points
- **Test:** `test_places.py::test_a_copy_stops_at_every_point_of_a_booking`, passed, passed at the second try

## 18. Twenty phones

- **Done:** Ben borrowed six drills with twenty phones at once, 1,000 times, while the buckets of the drills moved between the shards.
- **Expected:** Never more than three in a round.
- **Happened:** most in a round: 3; rounds: 1000; rounds with three: 922; told 503: 12; buckets moved: 429
- **Test:** `test_places.py::test_twenty_devices_of_one_member_race_for_places`, passed

## 19. A move that broke off

- **Done:** A drill that Ben had borrowed moved to the other shard, and the move broke off between giving it away and taking it.
- **Expected:** Until the move is finished, one of the three is in no shard. It keeps its place, and a fourth is refused.
- **Happened:** in the shards before the move, while it was broken off, and afterwards: 3, 2, 3; a fourth borrowing: 409, You already have 3 open borrowings, the most at one time.
- **Test:** `test_places.py::test_a_move_that_broke_off_hides_a_borrowing_until_somebody_finishes_it`, passed

## 20. Everything is killed in containers

- **Done:** Ten people grabbed five drills each at the same moment, eight times. They lent one to the end and gave the others back. Meanwhile each program and each database was killed at least once and started again.
- **Expected:** Nobody has more than three. At the end every process of theirs is finished, and no place is left over.
- **Happened:** kills: 16; most for one person: 3; places left over: 0; processes finished: 240; got at once: 3 of five: 80 times
- **Test:** `test_container.py::test_nobody_gets_a_fourth_and_no_place_is_lost_whatever_is_killed`, passed

## 21. One loan on the clock

- **Done:** One loan from the request on Friday, 10 AM, to the return on Saturday. After each step the process was read. The times are day and hour.
- **Expected:** Five steps, each at its time, and three reminders: pickup is near for both, and return is due soon for the borrower.
- **Happened:** the process: 08 10:00 waits for the approval; 08 18:00 waits for the pickup; 09 14:10 waits for the return; 09 16:55 waits for the owner to confirm the return; 09 17:05 finished; reminders: 09 13:00 pickup is near, M-101; 09 13:00 pickup is near, M-102; 09 16:00 return is due soon, M-102
- **Test:** `test_workflow.py::test_one_loan_on_the_clock`, passed

## 22. A late return that nobody answers

- **Done:** The drill was due on Saturday, 5 PM. The borrower said two hours later that it is back, and the owner never answered. An operator settled it on the fourth day.
- **Expected:** Both are told that it is overdue, and the owner is reminded after 24 hours. After 48 hours the product makes it Disputed.
- **Happened:** reminders: 09 17:00 loan is overdue, M-101; 09 17:00 loan is overdue, M-102; 10 19:00 return not answered, M-101; Disputed: 11 19:00 by product
- **Test:** `test_workflow.py::test_a_late_return_that_nobody_answers`, passed

## 23. The process without Kafka

- **Done:** No event came through. One reservation was requested before that and approved after it. Another one was requested, approved, collected and not brought back. Only the workers were there.
- **Expected:** All seven reminders at their time, and both processes at the right step.
- **Happened:** reminders in time: 7 of 7; the processes: EQ-1001 R-1: finished; EQ-1001 R-2: waits for a late return
- **Test:** `test_workflow.py::test_without_kafka_every_story_goes_on_in_time`, passed

## 24. Woken for nothing

- **Done:** A story was over. Then the process of each item was woken three more times.
- **Expected:** Nothing changes.
- **Happened:** woken again: 6; differences: 0
- **Test:** `test_workflow.py::test_events_twice_late_and_in_any_order_change_nothing`, passed

## 25. Deadlines without any program

- **Done:** No reader and no worker ran. The time to collect the drill passed, and Ana tried to hand it over.
- **Expected:** She is refused, the reservation is Expired, and the borrower's place is free.
- **Happened:** the refusal: R-1 is Expired (pickup missed), so it cannot be handed over.; the reservation: Expired; places used: 0
- **Test:** `test_workflow.py::test_deadlines_need_no_process`, passed

## 26. people is away when a place should go back

- **Done:** The pickup was missed while people took no change. A worker and the workflow came. Then people was back.
- **Expected:** The reservation is Expired at once. The process stays at its last step until the place is back.
- **Happened:** the process meanwhile: gives the place back; used before: 1; used after: 0
- **Test:** `test_workflow.py::test_people_is_away_when_a_place_should_go_back`, passed

## 27. The data of Challenge 17

- **Done:** Ben had four open borrowings from before the rule. The tool ran twice, and then he tried to borrow one more.
- **Expected:** He keeps the four. Before two are left he gets no new one.
- **Happened:** the tool says: 5 processes, 4 places in use; used: 4; the processes: waits for the approval: 1, waits for the pickup: 3, waits for the return: 1
- **Test:** `test_workflow.py::test_databases_of_challenge_17_get_places_and_processes`, passed

## 28. The tool finds what is wrong

- **Done:** One place was taken away by hand and one was added that nobody uses. The tool looked, mended, and looked again.
- **Expected:** It names both, and afterwards nothing.
- **Happened:** the tool says: EQ-1003 R-1 is open, and M-102 has no place for it; M-102 has a place for EQ-1006, and nothing is open there; wrong afterwards: 0
- **Test:** `test_places.py::test_the_tool_finds_what_is_wrong_and_mends_it`, passed

## 29. What a person reads: the fourth borrowing

- **Done:** In Chrome at 390 px. Ben had three open borrowings. He pressed Borrow now, went to My borrowing, sent a request for later, and cancelled a reservation. Then he pressed Borrow now again.
- **Expected:** Both buttons are always on. Borrow now is refused with a link to My borrowing, and the times stay in the form. The request is Pending. After the cancellation 2 of 3 places are used, and Borrow now works.
- **Happened:** My borrowing: 3 of 3 places used. A confirmed reservation or an open loan uses one. A request uses none.; Borrow now: Not borrowed. You already have 3 open borrowings, the most at one time. Go to My borrowing Request 345eb69e31a24135; the request: Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; after one is given back: 2 of 3 places used
- **Test:** `test_browser.py::test_the_fourth_borrowing_on_the_page`, passed
- ![limit-borrow-now-phone](screens/limit-borrow-now-phone.png)
- ![limit-request-phone](screens/limit-request-phone.png)

## 30. What a person reads: an approval at the limit

- **Done:** In Chrome at 390 px. Ben had three open borrowings and one request. Ana approved it. Then Ben cancelled one, and she pressed the same button again.
- **Expected:** Ana reads nothing about Ben's places before she presses. The request stays where it is, with Approve, Decline and its deadline. The second press confirms it.
- **Happened:** Ana reads: Not approved. The request stays Pending. The borrower already has 3 open borrowings, the most at one time. Request b902aeab161447b7; after one is given back: Approved. R-1 is Confirmed. Ben has it from Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.
- **Test:** `test_browser.py::test_an_approval_at_the_limit_leaves_the_request`, passed
- ![limit-approve-phone](screens/limit-approve-phone.png)

## 31. What a person reads: places before and after a loan

- **Done:** In Chrome at 390 px. One loan was disputed and settled by the operator, and another one was reported missing and lost. Ben and Ana opened Pickup and return at each state.
- **Expected:** Ben reads that a place is in use until this is settled, and later that it is free. Ana reads nothing about places.
- **Happened:** Confirmed: nothing about places; Active: nothing about places; Return claimed: nothing about places; Disputed: Until this is settled, it uses one of your three places.; Returned: Your place is free.; Missing: Until this is settled, it uses one of your three places.; Lost: Your place is free.
- **Test:** `test_browser.py::test_places_free_before_and_after_a_loan`, passed

## 32. Without the number of places

- **Done:** In Chrome at 390 px. The question for the places was refused with 503, or had no answer. Ben opened My borrowing and Reserve, sent a request, and pressed Borrow now with three open borrowings and with two.
- **Expected:** Both screens are there without the line, and no message speaks of a fault. The refusal has the server's sentence and no link.
- **Happened, refused:** Borrow now: Not borrowed. You already have 3 open borrowings, the most at one time. Request 474712e4be784ab1
- **Happened, no answer:** Borrow now: Not borrowed. You already have 3 open borrowings, the most at one time. Request 5b7c4edd10964c86
- **Test:** `test_browser.py::test_the_page_works_without_the_number_of_places`, passed

## 33. Within 5 seconds

- **Done:** In containers. One person changed something, and another one asked through the door until the list had it. Once in quiet, and once while people raced for drills and 30 searched all the time.
- **Expected:** Less than 5 seconds for each of the five lists.
- **Happened, quiet:** My equipment, quiet: longest 47 ms, 95% 47 ms; My borrowing, quiet: longest 72 ms, 95% 72 ms; Incoming requests, quiet: longest 292 ms, 95% 292 ms; next free slot, quiet: longest 267 ms, 95% 267 ms; search, quiet: longest 302 ms, 95% 302 ms
- **Happened, people race and search:** My equipment, people race and search: longest 110 ms, 95% 110 ms; My borrowing, people race and search: longest 50 ms, 95% 50 ms; Incoming requests, people race and search: longest 267 ms, 95% 267 ms; next free slot, people race and search: longest 321 ms, 95% 321 ms; search, people race and search: longest 223 ms, 95% 223 ms
- **Test:** `test_container.py::test_every_view_shows_a_change_within_5_seconds`, passed

## 34. Deleted and made again

- **Done:** For 12 seconds Ben booked and withdrew, and looked five times after each step. Meanwhile the views were emptied and made again without a pause.
- **Expected:** He always finds what he did. Wrong answers are 0.
- **Happened:** steps: 104; rebuilds: 56; wrong answers: 0
- **Test:** `test_views.py::test_ben_is_told_the_truth_all_the_time_while_the_views_are_made_again_and_again`, passed

## 35. Killed in the middle of making them

- **Done:** The program that makes the views was killed before each of its statements. After each kill it was run again.
- **Expected:** The views are whole, or nobody reads them. The next run finishes the work.
- **Happened:** points: 152; views not complete: 147; half views read: 0
- **Test:** `test_views.py::test_a_rebuild_that_is_killed_at_any_statement_leaves_no_half_view_to_read`, passed

## 36. Broken by hand

- **Done:** A view was emptied or dropped. A line was changed, taken away or added, and a period was changed. Then the tool compared, and made the views again.
- **Expected:** The tool finds what is wrong, and nobody reads the views until they are mended.
- **Happened, one view is emptied:** the tool says: one view is emptied: WRONG for 1 items: EQ-1002. The shards answer now, until the views are made again
- **Happened, one view is gone:** the tool says: one view is gone: made again, without a comparison before
- **Happened, a line is wrong:** the tool says: a line is wrong: WRONG for 1 items: EQ-1002. The shards answer now, until the views are made again
- **Happened, a line is missing:** the tool says: a line is missing: WRONG for 1 items: EQ-1003. The shards answer now, until the views are made again
- **Happened, a period is wrong:** the tool says: a period is wrong: WRONG for 3 items: EQ-1002 EQ-1003 EQ-1004. The shards answer now, until the views are made again
- **Happened, a line too many:** the tool says: a line too many: WRONG for 1 items: EQ-1004. The shards answer now, until the views are made again
- **Test:** `test_views.py::test_what_somebody_broke_by_hand_is_found_and_made_again`, passed

## 37. The views are away

- **Done:** In containers. The views were stopped (case 0), frozen (case 1), or thrown away with their volume (case 2). Ana, Ben and Cal asked for five lists all the time, also while the views came back.
- **Expected:** Every list is right at every moment. Wrong is 0.
- **Happened, fault0-back0:** seconds until they caught up: 23; lists compared: 600; wrong: 0
- **Happened, fault1-back1:** seconds until they caught up: 23; lists compared: 600; wrong: 0
- **Happened, fault2-back2:** seconds until they caught up: 24; lists compared: 600; wrong: 0
- **Test:** `test_container.py::test_without_the_views_every_list_is_right_and_afterwards_they_catch_up`, passed

## 38. Is it free?

- **Done:** 3,000 random calendars with windows, blocks and bookings. For each, eight times were asked of the ready periods and of the desk: is it free, and when is the next free time?
- **Expected:** The same answers. Different is 0.
- **Happened:** calendars: 3,000; questions: 7,048 that the ready periods called free, 16,952 that they called taken; different: 0
- **Test:** `test_views.py::test_the_free_periods_say_what_the_desk_says_for_3000_random_calendars`, passed

## 39. Old lines

- **Done:** A builder had read an item and slept. The item was booked, and another builder wrote its new lines. Then the first one woke up and wrote the old ones, and the new ones came a second time.
- **Expected:** The new lines stay.
- **Happened:** written: the new lines, then the old ones, then the new ones once more; lines that differ from the new ones: 0
- **Test:** `test_views.py::test_an_old_line_never_takes_the_place_of_a_newer_one`, passed

## 40. Your own change in every list

- **Done:** The builder stood still. Ana approved a request and gave her drill the name Hammer drill. She and Cal read all lists. Then the builder went on.
- **Expected:** Ana has the new name at once. Cal has the old one until the builder goes on.
- **Happened:** the owner reads: Hammer drill; the stranger reads: Cordless power drill; afterwards: Hammer drill
- **Test:** `test_views.py::test_your_own_change_shows_at_once_in_every_list_and_others_see_it_when_the_builder_has_it`, passed

## 41. Time that passes

- **Done:** Ben had the drill until Saturday, 5 PM. He read My borrowing one second before, and at 5 PM. No program worked in between.
- **Expected:** Overdue one second later.
- **Happened:** one second later: overdue
- **Test:** `test_views.py::test_time_that_passes_needs_no_event`, passed

## 42. Nothing private is in the views

- **Done:** 200 random steps. After each, every row of the views was searched for pickup codes, addresses, names and emails of members.
- **Expected:** None is found.
- **Happened:** rows searched: 20,903; found: 0
- **Test:** `test_views.py::test_nothing_private_is_in_the_views`, passed

## 43. What a person reads: no code

- **Done:** In Chrome at 390 px. Ben had a confirmed reservation of the drill and the loan of a tent, and the database with both was away. He opened My borrowing. Later it was back, and he pressed Try again.
- **Expected:** The reservation is there, with the sentence that its code and address cannot be reached. Then the code and the address are there.
- **Happened:** the row: The pickup code and the address cannot be reached right now. Try again; code shown later: yes
- **Test:** `test_browser.py::test_a_reservation_without_its_code_says_so`, passed

## 44. Seven days

- **Done:** 200 random steps in three time zones, while the clocks changed. After each, somebody searched for a day or for none, and opened each item.
- **Expected:** The strip is the calendar of the page, cut to seven days by the clock of the item. No number of a reservation is in it, also for the owner.
- **Happened:** items compared: 718; different: 0; other names in it: 0
- **Test:** `test_views.py::test_the_strip_is_what_a_stranger_sees_on_the_page`, passed

## 45. What a person reads: seven days

- **Done:** In Chrome at 390 and 1280 px. Explore was opened with items that were free, taken, paused and in another time zone. Then the views were away.
- **Expected:** The strip and the sentence for a screen reader say the same, and nothing is wider than the screen. Without the views the rows stand without a strip, and a line says so.
- **Happened, phone:** a screen reader says: Seven days: Friday not offered, Saturday partly free, Sunday not offered, Monday not offered, Tuesday not offered, Wednesday not offered, Thursday not offered.; questions for the list without a strip: 1
- **Happened, desktop:** a screen reader says: Seven days: Friday not offered, Saturday partly free, Sunday not offered, Monday not offered, Tuesday not offered, Wednesday not offered, Thursday not offered.; questions for the list without a strip: 1
- **Test:** `test_browser.py::test_explore_shows_seven_days`, passed

## 46. No views, no strip

- **Done:** Ana cancelled a reservation, and the event was held back. She searched. Then the views were not complete, and all three searched.
- **Expected:** The same lines, without the seven days. With the views they are back.
- **Happened:** lines with a strip: 0 for Ana before her change is in the views, 0 for all three without the views, 6 of 6 with them
- **Test:** `test_views.py::test_the_shards_answer_without_a_strip`, passed

## 47. Confirming, whatever hangs

- **Done:** In containers. Three people raced for 60 drills, while 60 others searched. The mail server, the cache, both replicas or the views were frozen, then all five and the workflow. Then each search by words took 3 seconds for every item, and at last all of it together.
- **Expected:** 95% of the answers to a booking in less than 500 ms each time (QR-04), and one winner in each round. Slow searches are refused.
- **Happened, mail frozen:** median in ms: 36; 95% in ms: 67; longest in ms: 89; won: 60 of 60 rounds have one winner; what the searches were told: 1,153 answered
- **Happened, cache frozen:** median in ms: 31; 95% in ms: 98; longest in ms: 144; won: 60 of 60 rounds have one winner; what the searches were told: 1,228 answered
- **Happened, both replicas frozen:** median in ms: 32; 95% in ms: 63; longest in ms: 83; won: 60 of 60 rounds have one winner; what the searches were told: 1,115 answered
- **Happened, views frozen:** median in ms: 31; 95% in ms: 62; longest in ms: 148; won: 60 of 60 rounds have one winner; what the searches were told: 48 told to try again (503), 1,053 answered
- **Happened, all five frozen:** median in ms: 30; 95% in ms: 78; longest in ms: 141; won: 60 of 60 rounds have one winner; what the searches were told: 132 told to try again (503), 1,007 answered
- **Happened, searches slow:** median in ms: 27; 95% in ms: 56; longest in ms: 96; won: 60 of 60 rounds have one winner; what the searches were told: 818 told to try again (503)
- **Happened, all five frozen and searches slow:** median in ms: 30; 95% in ms: 70; longest in ms: 138; won: 60 of 60 rounds have one winner; what the searches were told: 910 told to try again (503)
- **Test:** `test_container.py::test_confirming_meets_qr_04_whatever_hangs`, passed

## 48. What a person reads: a search

- **Done:** In Chrome at 390 and 1280 px. Ben had a list of four drills. Then every search was refused, as when all places are taken, and he searched for a tent. He waited 5 seconds, pressed Try again, and later Search.
- **Expected:** In yellow: the server's sentence, and that the list is from before. All lines and the typed word stay, and on a phone the form stays open. The page asks nothing by itself. Later the tent is there, and no message.
- **Happened, phone:** the message: Not searched. Below is the list from before. Many people are searching at this moment. Try again in a few seconds. Try again Request 6d2978c0a0e044e7; lines on the screen: 4; questions sent without a press: 0
- **Happened, desktop:** the message: Not searched. Below is the list from before. Many people are searching at this moment. Try again in a few seconds. Try again Request 211b886e7f054e4d; lines on the screen: 4; questions sent without a press: 0
- **Test:** `test_browser.py::test_a_search_that_is_refused_says_why`, passed

## 49. What a person reads: no first list

- **Done:** In Chrome at 390 px. Every search was refused, and Ben opened Explore. He waited 5 seconds, searched for a tent, went to an item and back, and later pressed Try again.
- **Expected:** The form and the sentence stand there, and nothing says that there are no items. The page asks nothing by itself. A list that never came is not kept for the way back. Try again shows the list.
- **Happened:** the message: This list did not load. Many people are searching at this moment. Try again in a few seconds. Request e3e63a098797413b; lines on the screen: 0; questions sent without a press: 0
- **Test:** `test_browser.py::test_the_first_list_is_refused_and_the_form_is_there`, passed

## 50. What a person reads: half of Activity

- **Done:** In Chrome at 390 px. Ben had a finished loan. Once his past lending was refused, and once the log. Then both.
- **Expected:** The refused half has the sentence and Try again, the other one has its lines. One press asks one question. If both are refused, the page did not load.
- **Happened:** the message: This list did not load. Many people are searching at this moment. Try again in a few seconds. Request 3c053f1315ab4650, This list did not load. Many people are searching at this moment. Try again in a few seconds. Request 8451ecc881624444; lines of the other half: 8, 1
- **Test:** `test_browser.py::test_one_half_of_activity_is_refused`, passed

## 51. A whole loan with a full share

- **Done:** In Chrome. Search, Activity and Past were refused all the time. Ben asked for the drill, Ana approved it and handed it over, Ben said that it is back, and Ana acknowledged and inspected it.
- **Expected:** Everything works from the page. Nothing is said about the past, and no message about a fault appears. The loan is Returned.
- **Happened:** the loan: L-1 is Returned
- **Test:** `test_browser.py::test_pickup_and_return_does_not_need_the_history`, passed

## 52. What a person reads: every other place

- **Done:** In Chrome at 390 and 1280 px. Show more, the history of an item, the question whether a time is free, and the first question after a reload were refused with 503. So was a press on Send request.
- **Expected:** The server's sentence in yellow, and the lines stay. The question about the time says that it could not be checked. The press says No answer, and the next one works. Nobody sees the sign-in form.
- **Happened, phone:** Show more: More lines could not be loaded. Many people are searching at this moment. Try again in a few seconds. Request 0b9240383f9845d0; a screen: This page did not load. Many people are searching at this moment. Try again in a few seconds. Request a541d00bb9be423b Try again Explore; a reload: This page did not load. ResourceHub cannot reach its data. Try again: nothing is done twice. Request 935817ac51a744d9 Try again
- **Happened, desktop:** Show more: More lines could not be loaded. Many people are searching at this moment. Try again in a few seconds. Request a87d2b47ec1b4d95; a screen: This page did not load. Many people are searching at this moment. Try again in a few seconds. Request a4129d44878a4f2f Try again Explore; a reload: This page did not load. ResourceHub cannot reach its data. Try again: nothing is done twice. Request c55137b605b747f3 Try again
- **Test:** `test_browser.py::test_every_other_place_says_not_now_in_yellow`, passed

## 53. The three states

- **Done:** A breaker had one failure. 40 threads asked at once: before it, during the rest, after it, and after an answer.
- **Expected:** All, none, one, all.
- **Happened:** tried: 1; refused at once: 39
- **Test:** `test_breaker.py::test_one_failure_opens_it_one_request_tries_and_one_success_closes_it`, passed

## 54. The one that tries dies

- **Done:** After a rest one request was let through, and never came back. Three times.
- **Expected:** One request in each rest.
- **Happened:** tried: 3 in 3 rests; refused at once: 6
- **Test:** `test_breaker.py::test_if_the_one_that_tries_dies_another_one_tries_after_one_more_rest`, passed

## 55. Redis is silent

- **Done:** 20 threads asked for 3.5 seconds without a pause, and Redis took every connection and never answered.
- **Expected:** One request in each second waits. The others go on at once.
- **Happened:** requests: 61833; waited: 3
- **Test:** `test_shared.py::test_while_redis_hangs_one_request_a_second_waits_for_it_and_no_other`, passed

## 56. What opens the breaker of a database

- **Done:** A shard took a question and said nothing for longer than any limit of its own.
- **Expected:** Open, and the next question is refused in less than 50 ms.
- **Happened:** the breaker: open
- **Test:** `test_breaker.py::test_silence_opens_it`, passed

## 57. What does not: a refusal, or a question given up

- **Done:** One question was for a table that is not there. Another one took longer than a second.
- **Expected:** Closed.
- **Happened:** the breaker: closed
- **Test:** `test_breaker.py::test_a_question_that_the_database_refuses_or_gives_up_does_not_open_it`, passed

## 58. What does not: a line that breaks

- **Done:** The connection was ended in the middle of a transaction.
- **Expected:** Closed. The next question gets another connection.
- **Happened:** the breaker: closed
- **Test:** `test_breaker.py::test_a_line_that_breaks_does_not_open_it`, passed

## 59. What does not: a lock

- **Done:** Somebody else held the table for longer than anybody waits.
- **Expected:** Closed.
- **Happened:** the breaker: closed
- **Test:** `test_breaker.py::test_a_wait_for_a_lock_does_not_open_it`, passed

## 60. What does not: a full pool

- **Done:** All connections of the copy were in use, and one more request came.
- **Expected:** Closed.
- **Happened:** the breaker: closed
- **Test:** `test_breaker.py::test_a_full_pool_does_not_open_it`, passed

## 61. people is silent

- **Done:** 20 threads asked people at once, and it said nothing. Then one more asked.
- **Expected:** Everybody is told when the limit of 4 seconds is over, and the next one at once.
- **Happened:** longest in seconds: 4.1; the next one in ms: 0.0
- **Test:** `test_breaker.py::test_people_is_not_waited_for_without_an_end`, passed

## 62. A slow search

- **Done:** Each search by words took 20 seconds for every item. Cal searched for a drill.
- **Expected:** The person has the sentence after a second, and nothing goes on in the database.
- **Happened:** seconds: 1.0; the person reads: 503: That takes too long at this moment. Try again, or ask for less.; still running in the database: 0
- **Test:** `test_breaker.py::test_the_database_gives_up_a_slow_search_and_the_person_is_told`, passed

## 63. The share

- **Done:** 60 people searched at one copy without a pause, and every search was slow. Meanwhile ten requests were approved.
- **Expected:** No approval takes 2 seconds, although all searches are refused.
- **Happened:** longest confirmation in ms: 324; searches answered: 0; searches refused: 646
- **Test:** `test_breaker.py::test_confirming_stays_quick_while_many_search`, passed

## 64. Without the share

- **Done:** The same with 1,000 places for searches.
- **Expected:** Longer than a second. The limit of one second for each search is not enough.
- **Happened:** longest confirmation in ms: 3942
- **Test:** `test_breaker.py::test_without_a_share_the_searches_take_every_thread`, passed

## 65. The mail server is silent

- **Done:** Nine letters waited in two shards, and the mail server never answered. A deadline passed. Then the server was well again.
- **Expected:** One letter tries, and one more after the rest. The deadline is kept meanwhile. Afterwards every letter comes, none twice.
- **Happened:** letters that tried: 1 of 9; letters that came: 18; twice: 0
- **Test:** `test_jobs.py::test_while_the_mail_server_rests_letters_wait_and_looks_do_not`, passed

## 66. Whoever waits asks less

- **Done:** The bucket of the drill was between two shards for longer than anybody waits. One request looked for it.
- **Expected:** Between 8 and 25 questions in the 2 seconds.
- **Happened:** questions in 2 seconds: 15
- **Test:** `test_breaker.py::test_whoever_waits_for_a_bucket_does_not_ask_all_the_time`, passed

## 67. The history is the original

- **Done:** 300 random steps: bookings, returns, disputes and issues of four items. Four members read all their activity and that of two items, page by page. Once from the shards, and once from the history that was made from the events.
- **Expected:** The same lines in the same order. Different is 0.
- **Happened:** lines: 748; different: 0
- **Test:** `test_events.py::test_the_history_says_the_same_as_the_shards`, passed

## 68. Rebuilt while people book

- **Done:** Three people booked all the time, with a real Kafka. The views were emptied three times and made again, and once more at the end. Each time the tool compared them with the shards, line by line.
- **Expected:** All the same, every time.
- **Happened:** the tool says: 4 items and 417 lines of history compared with the shards: all the same. 0 events are not announced yet
- **Test:** `test_events.py::test_the_views_are_made_again_while_people_book`, passed

## 69. Killed in the middle of a rebuild

- **Done:** The views were emptied, and there the tool died. Ana read her activity. Then the tool was run again.
- **Expected:** She reads the same lines, from the shards. After the next run they come from the views.
- **Happened:** lines that people read: 10 before, 10 after it was killed
- **Test:** `test_events.py::test_a_rebuild_that_was_killed_leaves_the_originals_to_read`, passed

## 70. A wrong line

- **Done:** In the shards, one line was changed by hand and one was deleted. Then the tool compared.
- **Expected:** It names both items, and people go on reading the originals.
- **Happened:** the tool says: WRONG for 2 items: EQ-1001 EQ-1002. The shards answer now, until the views are made again
- **Test:** `test_events.py::test_a_wrong_line_is_found`, passed

## 71. Everything twice

- **Done:** After 300 random steps every event was sent once more, behind the others. Then all three readers lost their place and began at the start, so each had every event four times.
- **Expected:** No second line, notice or letter.
- **Happened:** events: 170; delivered to each reader: 680; lines: 170 before, 170 after; notices: 82 before, 82 after; letters ordered: 59 before, 59 after
- **Test:** `test_events.py::test_every_event_delivered_twice_changes_nothing`, passed

## 72. Programs killed at every point

- **Done:** Two bookings. Each of the four programs was killed before every statement, around every commit, before and after sending, and around saving its place. After each kill it was started again.
- **Expected:** The result is always the same as without a kill.
- **Happened, announcer:** points: 50; results that differed: 0
- **Happened, builder:** points: 48; results that differed: 0
- **Happened, notifier:** points: 54; results that differed: 0
- **Happened, workflow:** points: 64; results that differed: 0
- **Test:** `test_events.py::test_killed_at_every_point`, passed

## 73. Programs and Kafka killed in containers

- **Done:** 300 rounds with three people through the door, while buckets moved. Meanwhile both announcers, their three readers and Kafka were killed in turn. At the end the lines of the history were compared with those in the shards.
- **Expected:** Different is 0, and nobody has a notice twice.
- **Happened:** kills: 18; lines: 1205; different: 0; the tool says: 302 items and 1,205 lines of history compared with the shards: all the same. 0 events are not announced yet
- **Test:** `test_container.py::test_the_announcer_its_readers_and_kafka_are_killed_again_and_again`, passed

## 74. Kafka is away

- **Done:** The container of Kafka was stopped, or frozen, for 20 seconds. Ben borrowed 50 drills, and Ana handed one over. The seconds are counted from the moment when Kafka was started again, until he had all 50 notices.
- **Expected:** All 50 are booked, 95% of them in less than 500 ms, and he sees his own changes at once. A reminder comes while Kafka is away. The notices come later, each once.
- **Happened, stop-start:** booked: 50; 95% of confirmations, milliseconds: 17; events that waited: 104; seconds until the notice: 10.9
- **Happened, pause-unpause:** booked: 50; 95% of confirmations, milliseconds: 17; events that waited: 104; seconds until the notice: 0.9
- **Test:** `test_container.py::test_without_kafka_everything_can_be_booked_and_the_news_come_later`, passed

## 75. What two people read

- **Done:** In Chrome. Ana had Notifications open at 390 px, and every other screen at 1280 px. Ben asked for the drill, and the event was held back. Then it came, and later it came once more.
- **Expected:** At first she reads the request, and Notifications says nothing. No screen speaks of a fault. Then the open page offers Show them, and she has one notice. The second time changes nothing.
- **Happened:** her notices before: 0; Ana's requests before: 0; Ana's requests after: 1; her notices after: 1; after the second time: 1
- **Test:** `test_browser.py::test_news_that_comes_a_moment_later`, passed

## 76. Your own changes

- **Done:** Ben borrowed Ana's drill while no event was passed on. Both asked for their activity. Then the events came.
- **Expected:** Ben has his line at once. Ana has it later.
- **Happened:** Ben's newest line: borrowed now R-1; Ana's newest line: added W-1 EQ-1001; Ana's newest line later: borrowed now R-1
- **Test:** `test_events.py::test_members_see_their_own_changes_at_once_and_others_a_moment_later`, passed

## 77. A walk while the history catches up

- **Done:** Ana read the first page of her activity from the shards. Then the history had everything, and she read the other pages.
- **Expected:** No line twice, and none missing.
- **Happened:** lines: 48; twice: 0; missing: 0
- **Test:** `test_events.py::test_a_walk_goes_on_when_the_history_catches_up_between_two_pages`, passed

## 78. Together or not at all

- **Done:** A request failed in the middle and was rolled back. Then a request and an approval went through.
- **Expected:** The first leaves no event. The others leave one each.
- **Happened:** new events after a change that was rolled back: 0; new events after a request and an approval: Reservation requested, Reservation confirmed
- **Test:** `test_events.py::test_the_events_are_saved_with_the_change_or_not_at_all`, passed

## 79. An event that nobody can read

- **Done:** Four odd messages were put into the topic, in front of ten good events. Two of them are not events at all.
- **Expected:** The log says where they are, and all ten lines behind them arrive.
- **Happened:** the log says: nobody can read the event at partition 2, offset 0, so go on without it; lines behind it: 10
- **Test:** `test_events.py::test_an_event_that_nobody_can_read_does_not_block_the_others`, passed

## 80. What an event says

- **Done:** A drill was borrowed, handed over and brought back, and the return was disputed. Everything that the events say was searched for the pickup code, the address, the account of the dispute and the names of both people.
- **Expected:** None of them is found.
- **Happened:** events: 9; secrets found: 0
- **Test:** `test_notifications.py::test_an_event_holds_no_secret`, passed

## 81. Notices made again

- **Done:** Ben asked for a drill in Detroit and a saw in Chicago, and Ana approved both. All notices were taken away, and an hour later the notifier began at the start of the topic.
- **Expected:** The same notices, word for word. The time is that of the new notice, on the clock of the item.
- **Happened:** notices: 4 before, 4 after; the saw in Chicago: Ben asks for Circular saw (EQ-1003), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. Written 2027-01-08T09:00:00-06:00, and again 2027-01-08T10:00:00-06:00
- **Test:** `test_events.py::test_notices_made_again_from_the_events_say_the_same`, passed

## 82. Events of a bucket that moves

- **Done:** The bucket of the drill moved to the other shard before the announcer had come. Then Ben cancelled, and the announcer came.
- **Expected:** No event is lost, and they are in the topic in their order.
- **Happened:** events before: 10; events after: 10; in the topic, with one more: 1, 2, 3, 4, 5
- **Test:** `test_events.py::test_a_bucket_moves_while_its_events_wait`, passed

## 83. A job stopped halfway

- **Done:** A worker had to end a request, remind two people and send three letters. It was killed before every statement, around every commit, and before and after sending. Each time another worker finished, and the data was compared with a run that nobody disturbed.
- **Expected:** The data is always the same. No letter is lost, and a few come twice: a worker that dies between sending a letter and noting it leaves a job that looks undone.
- **Happened:** points: 156; data that differed: 0; letters lost: 0; letters that came twice: 12
- **Test:** `test_jobs.py::test_a_worker_killed_at_every_point`, passed

## 84. Workers die while everybody is busy

- **Done:** Two real workers were killed at random and started again, while three people booked, the clock went on and buckets moved.
- **Expected:** Each expiry is written once, and each notice is given once. No letter is lost, and few come twice.
- **Happened:** workers killed: 25; expired: 58; letters: 746; lost: 0; twice: 3
- **Test:** `test_jobs.py::test_everybody_at_once_and_workers_die_all_the_time`, passed

## 85. Workers killed in containers

- **Done:** Ben borrowed 60 drills through the door. Meanwhile both worker containers were killed again and again, and nobody collected anything.
- **Expected:** No job is left, and every notice has its letter.
- **Happened:** kills: 14; jobs left: 0; letters: 246; lost: 0; twice: 0
- **Test:** `test_container.py::test_workers_are_killed_again_and_again_and_no_job_is_lost`, passed

## 86. An email outage

- **Done:** The container of the mail server was stopped, or frozen, for 20 seconds. Ben borrowed 50 drills in that time. Then it was back, and the jobs were tried again.
- **Expected:** All 50 are confirmed, 95% of them in less than 500 ms. Every letter comes later.
- **Happened, stop-start:** confirmed: 50; 95% in ms: 21; the tool said meanwhile: EQ-1004 email of N-1 1 tries, again in 0 s: gaierror; letters missing at the end: 0
- **Happened, pause-unpause:** confirmed: 50; 95% in ms: 21; the tool said meanwhile: EQ-1004 email of N-1 1 tries, again in 0 s: SMTPServerDisconnected; letters missing at the end: 0
- **Test:** `test_container.py::test_an_email_outage_does_not_stop_borrowing`, passed

## 87. An email outage in one process

- **Done:** The mail server was stopped, refused everything, or took the call and said nothing. Ben collected the drill in that time, and time passed.
- **Expected:** Reminders come to the app, the request that nobody answered expires, and the loan begins. One letter tries, and the others keep all their tries. Later every letter arrives, once.
- **Happened, stopped-ConnectionRefusedError:** meanwhile: loan Active, notices in the app 6, letters sent 0; letters that wait: 6; letters that tried: 1, 1 time; letters in the end: 6
- **Happened, busy-SMTP:** meanwhile: loan Active, notices in the app 6, letters sent 0; letters that wait: 6; letters that tried: 1, 1 time; letters in the end: 6
- **Happened, hangs-SMTPServerDisconnected:** meanwhile: loan Active, notices in the app 6, letters sent 0; letters that wait: 6; letters that tried: 1, 1 time; letters in the end: 6
- **Test:** `test_jobs.py::test_an_email_outage_does_not_stop_borrowing`, passed

## 88. A letter, word for word

- **Done:** A drill in Detroit and a saw in Chicago each went through one loan that was late and never came back, with all five reminders. Each letter was compared with the notice that its reader gets from the app.
- **Expected:** The letter has the type, the words and the time of the notice, on the clock of the item, and nothing that the notice does not say.
- **Happened:** the letter: Reminder: pickup is near (EQ-1001): Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. Written Sat, Jan 9, 2027, 1:00 PM. An email can be late. Sign in to see how things stand now.; the app: Reminder: pickup is near: Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. 2027-01-09T13:00:00-05:00; letters compared: 54; kinds of letter: 15; different: 0
- **Test:** `test_jobs.py::test_a_notice_and_its_letter_say_the_same`, passed

## 89. Both ways, and nobody looked

- **Done:** Ben had booked the drill for Saturday, 2 PM. The clock went to Saturday, 1 PM, and nobody opened anything.
- **Expected:** Four letters, and the reminder is in the app.
- **Happened:** letters: ana@example.com: Reminder: pickup is near (EQ-1001); ana@example.com: Reservation requested (EQ-1001); ben@example.com: Reminder: pickup is near (EQ-1001); ben@example.com: Reservation confirmed (EQ-1001); Ben's notices: Reservation confirmed, Reminder: pickup is near
- **Test:** `test_container.py::test_a_reminder_comes_to_the_app_and_by_email_and_nobody_had_to_look`, passed

## 90. The open page

- **Done:** In Chrome at 390 px. On Saturday at noon Ben stood on Notifications and pressed +1 hour. The worker began when the page had been drawn. Then he pressed Show them, and his letter was compared with the row.
- **Expected:** The page says to which address letters go. Within 5 seconds it offers the reminder, and nothing moves before he presses. The letter has the words and the time of the row.
- **Happened:** Ben reads: Times are on the clock of each item. Reminders and important updates also go to ben@example.com.; seconds until the page said so: 2.4; then Ben reads: Reminder: pickup is near / Ben collects Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. / Sat, Jan 9, 2027, 1:00 PM
- **Test:** `test_browser.py::test_a_reminder_arrives_while_the_list_is_open`, passed

## 91. What goes by email

- **Done:** Ben borrowed the drill at once, collected it and brought it back. He had a new address by the time the letters were sent.
- **Expected:** Loan started and Loan returned are only in the app. The letters go to the new address, without pickup code and without the address of the pickup.
- **Happened:** by email: Reservation confirmed, Return claimed; only in the app: Loan returned, Loan started; codes or addresses in letters: 0
- **Test:** `test_jobs.py::test_what_goes_by_email_and_what_a_letter_says`, passed

## 92. A frozen worker

- **Done:** A worker took a look and a letter, and slept until others had done both. Then it went on.
- **Expected:** It changes nothing and sends nothing.
- **Happened:** letters it sent: 0; data it changed: 0
- **Test:** `test_jobs.py::test_a_frozen_worker_wakes_up_and_does_no_harm`, passed

## 93. Eight workers

- **Done:** Eight workers at once did the jobs of six items: 36 letters, and what was due.
- **Expected:** Every letter once.
- **Happened:** letters: 36; twice: 0
- **Test:** `test_jobs.py::test_many_workers_share_the_work_and_no_job_is_done_twice`, passed

## 94. No workers

- **Done:** No worker ran, and the time to collect the drill passed. Ana tried to hand it over. Then a worker came.
- **Expected:** She is refused, and the slot is free again. The worker finds it done and tells nobody twice.
- **Happened:** the refusal: R-1 is Expired (pickup missed), so it cannot be handed over.
- **Test:** `test_jobs.py::test_a_deadline_counts_though_no_worker_is_there`, passed

## 95. A job that always fails

- **Done:** The mail server took no letter for Ben. After 40 tries, python jobs.py was asked. Then he could be reached again, and the job was tried with --again.
- **Expected:** The letters of the others go out at once, and the breaker for the mail server stays closed. His job is given up and shown without his address, and in the end it is sent.
- **Happened:** the tool says: EQ-1001 email of N-2 40 tries, GIVEN UP: SMTPRecipientsRefused; other letters sent: 2; sent after --again: 1
- **Test:** `test_jobs.py::test_one_bad_job_does_not_block_the_others_and_is_given_up_in_the_end`, passed

## 96. Jobs of a bucket that moves

- **Done:** Two drills with jobs moved to shard 1. One of the jobs was in the hands of a worker.
- **Expected:** The jobs go with their items, and each is done once.
- **Happened:** jobs before: shard 1: 0, shard 2: 8; jobs after: shard 1: 4, shard 2: 4
- **Test:** `test_jobs.py::test_jobs_move_with_their_bucket`, passed

## 97. A letter on its way while its bucket moves

- **Done:** After each of three letters was sent, and before that was noted, the bucket went to the other shard.
- **Expected:** The note reaches the job in its new shard. No letter comes twice.
- **Happened:** jobs before: shard 1: 0, shard 2: 4; jobs after: shard 1: 1, shard 2: 0; letters: 3, twice: 0
- **Test:** `test_jobs.py::test_a_bucket_moves_while_the_letter_is_on_its_way`, passed

## 98. The wrong clock

- **Done:** A worker, a copy and the three readers were started without --demo at the databases of a demo, and with --demo at real data.
- **Expected:** They do not start, and the real data stays real.
- **Happened, worker.py:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Happened, main.py:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Happened, reader.py builder:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Happened, reader.py notifier:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Happened, reader.py workflow:** at a demo, without --demo: This database holds a demo. Give the product one of its own.
- **Test:** `test_jobs.py::test_a_program_with_the_wrong_clock_does_not_start`, passed

## 99. Two parts only

- **Done:** Ben made 10 bookings through the door, and cancelled each. Before and after each step, all three Postgres servers were asked how many writing transactions they had begun.
- **Expected:** Each booking is one transaction in the server that has the item, and one in people, which claims the place. The other shard has none. To cancel takes one of each again.
- **Happened:** bookings: 10; transactions in the item's server: 10; in the other two: 0
- **Test:** `test_container.py::test_a_booking_is_one_transaction_in_people_and_one_in_one_shard`, passed

## 100. A whole loan

- **Done:** A drill was requested, approved, handed over, brought back and inspected, and a tent was requested. The log says which database began a transaction.
- **Expected:** One transaction for each step in the shard of its item. Before an approval there is one in people, to claim a place, and after the return there is one, to give it back.
- **Happened:** steps: 8; transactions: 10; in the shard of the item: 8
- **Test:** `test_shards.py::test_every_change_of_a_whole_loan_opens_one_transaction_in_one_shard`, passed

## 101. Moving loses nothing

- **Done:** The program that moves a bucket was killed before every statement and around every commit. After each kill the bucket was looked for, and the program was run again.
- **Expected:** The bucket is never in two shards. After the next run every row is there once. If the bucket was in none, its items waited.
- **Happened:** points: 67; bucket in the old shard: 40; in none: 20; in the new one: 7; rows lost: 0
- **Test:** `test_move_items.py::test_killed_at_every_point_and_run_again`, passed

## 102. Moves under load

- **Done:** Eight people at two copies booked and cancelled on six items while their buckets moved 20 times. Two more read the whole catalog again and again.
- **Expected:** What was confirmed is in the databases, once, and nothing else. No walk through the catalog has a gap or a repeat.
- **Happened:** moves: 20; confirmed: 2529; lost: 0; twice: 0; walks: 222; walks with a gap: 0; longest booking in milliseconds: 2150
- **Test:** `test_move_items.py::test_moves_under_load_lose_nothing_and_do_nothing_twice`, passed

## 103. Moves in containers

- **Done:** 600 rounds with three people through the door, while buckets moved and the mover was killed at random moments.
- **Expected:** One winner in each round, and every row in the right shard at the end.
- **Happened:** one confirmed: 600; promised twice: 0; told but not saved: 0; asked again: 0; moves: 14; killed: 10; of these between giving and taking: 0
- **Test:** `test_container.py::test_buckets_move_while_people_race_and_the_mover_is_killed`, passed

## 104. Two movers

- **Done:** One mover slept between two of its transactions. A second one was started.
- **Expected:** The second one is refused. The first one finishes when it wakes up.
- **Happened:** the second one reads: Somebody else is moving items, or a booking takes long. Try again.; the first one reads: Bucket 1 is in shard 2. 3 items with 515 other rows moved in 4.30 s.
- **Test:** `test_move_items.py::test_two_movers_at_once`, passed

## 105. A frozen mover

- **Done:** The mover froze in the middle of the copy. A second one did the work, and somebody changed the item. Then the first one woke up.
- **Expected:** It has lost its locks and can write nothing.
- **Happened:** seconds that a booking waited: 0.0; the frozen one reads: shard 2 does not answer. Run it again when it does: whatever was begun is finished or done again then.; rows it wrote: 0
- **Test:** `test_move_items.py::test_a_mover_that_freezes_with_the_lock_loses_everything`, passed

## 106. A late copy

- **Done:** The drill moved to shard 1. A copy that had not heard of it booked it.
- **Expected:** The old shard refuses, and the booking is in the new one.
- **Happened:** asked first: shard 2; booked in: shard 1
- **Test:** `test_shards.py::test_a_late_copy_is_refused_by_the_old_shard_and_goes_to_the_new_one`, passed

## 107. Lists during a move

- **Done:** One bucket went to and fro, and the list of six items was asked for 300 times. Then the same with a program that does not count the buckets of an answer.
- **Expected:** No answer is wrong. Without the count some are, which shows that the check can fail.
- **Happened:** answers: 300; wrong: 0; wrong without the count: 84
- **Test:** `test_move_items.py::test_no_list_lacks_an_item_or_has_it_twice_during_a_move`, passed

## 108. One shard away

- **Done:** Shard 2 was stopped, and in another run frozen. Many people asked for its items. Meanwhile Ben borrowed 20 items of shard 1, and after each booking a search and his activity were asked for.
- **Expected:** All 20 are booked, 95% of them in less than 500 ms, and every list carries the note. When the shard is back, lists are whole again.
- **Happened, stop-start:** booked: 20 of 20; 95% in ms: 65; lists with the note: 40 of 40; answers that took over a second: 1; longest in seconds: 3.0
- **Happened, pause-unpause:** booked: 20 of 20; 95% in ms: 59; lists with the note: 40 of 40; answers that took over a second: 1; longest in seconds: 3.0
- **Test:** `test_container.py::test_one_shard_is_away_and_the_other_goes_on`, passed

## 109. What a person reads

- **Done:** In Chrome at 390 px. Ben had three requests and three unread notifications of the drill, and the tent is his. Then the database with the drill was away, and he opened every screen. Later it was back, and he pressed Try again.
- **Expected:** The note stands on the six lists and on no other screen. No screen says that he has nothing, and the count stays at 3. Try again shows all three requests, without the note.
- **Happened:** the views still have: 3 requests; Ben reads on My borrowing: Nothing to show right now Some items cannot be reached. What you look for may be among them. Try again; is the note there?: explore: yes; borrowing: yes; equipment: yes; requests: yes; notifications: yes; activity: yes; item/EQ-1002: no; reserve/EQ-1002: no; manage/EQ-1002: no; edit/EQ-1002: no; pickup/EQ-1002: no; activity/EQ-1002: no; new: no; profile: no; the count: 3 before, 3 while the database is away
- **Test:** `test_browser.py::test_only_a_list_that_lacks_something_says_so`, passed

## 110. A part goes and comes back

- **Done:** In Chrome, with 52 items. The first page came while one database was away, and the second when it was back. Then the other way round, with a look at an item and back.
- **Expected:** The note stays with a list that lacks something, also after Back. No line is there twice. If a later page lacks something, the sentence also stands beside the button.
- **Happened:** began while a part was away: 32 of 52 items, and the note stays; a new list later: 51 of 51 tents, without the note
- **Test:** `test_browser.py::test_pages_while_a_part_goes_and_comes_back`, passed

## 111. One item away

- **Done:** In Chrome. The database of the drill was away. Cal opened its page in one tab, pressed Send request for it in another, and asked for the tent in a third. When the database was back, he pressed again.
- **Expected:** The page says that the data cannot be reached, with Try again and a link to Explore, and the press has no answer. The tent can be requested all the while. Later there is one reservation of the drill.
- **Happened:** the page: This page did not load. ResourceHub cannot reach its data. Try again: nothing is done twice. Request 372dcdb318ff4442 Try again Explore; after the press: No answer. Your request may have arrived. Press again: it will not be done twice. Request 7e2d8f60ccc24e10; the tent meanwhile: Request sent. R-1 is Pending. Ben has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; tries: 5; reservations later: 1
- **Test:** `test_browser.py::test_an_item_that_cannot_be_reached_and_one_that_can`, passed

## 112. One notification

- **Done:** In Chrome, with 25 unread notifications of three items, each with an N-1 of its own. Ana marked the fifth as read. Then she loaded the second page, a new one arrived, and she pressed Mark these as read.
- **Expected:** One press marks exactly one, and nothing moves. The second press marks exactly those on the page. The new one stays unread.
- **Happened:** sent after one press: EQ-1001 N-21; unread at the server then: 24; sent after Mark these as read: 23; unread on the page: 0; unread at the server: 1
- **Test:** `test_browser.py::test_one_notice_is_read_and_the_page_stays`, passed

## 113. A listing killed in the middle

- **Done:** A listing got its number from people and died before or after the shard had saved it. The same key was sent three times, once with other listings in between.
- **Expected:** One item. If it was not saved and others have been listed since, it gets a new number.
- **Happened, before-0-EQ-1001:** the code, three times: EQ-1001, EQ-1001, EQ-1001; items of this listing: 1
- **Happened, after-0-EQ-1001:** the code, three times: EQ-1001, EQ-1001, EQ-1001; items of this listing: 1
- **Happened, before-2-EQ-1004:** the code, three times: EQ-1004, EQ-1004, EQ-1004; items of this listing: 1
- **Happened, after-2-EQ-1001:** the code, three times: EQ-1001, EQ-1001, EQ-1001; items of this listing: 1
- **Test:** `test_shards.py::test_a_listing_that_died_between_the_databases_is_finished_by_its_key`, passed

## 114. A question right after a kill

- **Done:** 15 times a copy was killed. Nobody asked for a moment, and then six questions came through the door.
- **Expected:** All are answered. Whoever comes to the dead copy first waits 0.3 seconds longer.
- **Happened:** copies killed: 15; answers: 90; of these failed: 0
- **Test:** `test_container.py::test_the_door_answers_a_question_right_after_a_kill`, passed

## 115. 5 seconds behind, and the new booking is there

- **Done:** Nineteen containers. Both replicas were set 5 seconds behind, and there was no limit on their age. Ben borrowed a drill and at once asked for his activity, six times through the door, so at all copies.
- **Expected:** All six answers have the booking. The replica gets it about 5 seconds later.
- **Happened:** answers with the booking: 6 of 6; seconds until the replica had it: 4.8
- **Test:** `test_container.py::test_with_the_replica_5_seconds_behind_a_new_booking_shows_at_once`, passed

## 116. The same with the replay paused

- **Done:** The replicas got everything and repeated nothing. Ben borrowed three drills, and asked six times after each.
- **Expected:** The same, three times.
- **Happened:** answers with the booking: 6 of 6, 6 of 6, 6 of 6
- **Test:** `test_container.py::test_with_the_replay_paused_too`, passed

## 117. That check can fail

- **Done:** Two copies, the replicas 5 seconds behind, and a program that never compares the number of the member's changes. Ben booked and asked for his lists for 6 seconds.
- **Expected:** The booking is missing in most answers from the replica. This shows that the checks above can fail.
- **Happened:** answers with the booking: 111 of 246
- **Test:** `test_replica.py::test_that_test_without_the_number`, passed

## 118. Your own change, and that of somebody else

- **Done:** In Chrome, while the event was held back and both replicas stood still. Ben cancelled his reservation, and then both opened Activity. Ana also opened Notifications and the page of her drill. Then the event came, and she opened both again.
- **Expected:** Ben reads his change at once. Ana's Activity and her notifications do not have it yet, but on the page of the drill her slot is free. With the event, she reads it in both.
- **Happened:** Ben's newest line: Ben cancelled EQ-1001 · R-1; Ana's newest line: Ana approved EQ-1001 · R-1; Ana's newest line later: Ben cancelled EQ-1001 · R-1
- **Test:** `test_browser.py::test_ben_reads_his_own_change_while_the_replica_stands_still`, passed

## 119. What ended last, from two sources

- **Done:** Ben missed the pickup of R-1 long ago. While the event was held back and the replica stood still, Ana declined R-2, and Ben opened Pickup and return. Then only the event came, and later only the replica was up to date, after a pickup that was missed.
- **Expected:** It never shows R-1 as the last one, and never a wrong time. As long as the two do not agree, it says only which one has ended, and not how. When both are up to date, it shows how it ended.
- **Happened:** while both are behind Ben reads: You have no reservation or loan of this item. The last one, R-2, has ended. The history says how, sometimes a few seconds later.; with a new history and an old past list: You have no reservation or loan of this item. The last one, R-2, has ended. The history says how, sometimes a few seconds later.; after both have caught up: Declined; with an old history and a new past list: You have no reservation or loan of this item. The last one, R-3, has ended. The history says how, sometimes a few seconds later.
- **Test:** `test_browser.py::test_what_ended_last_is_never_an_older_one`, passed

## 120. Every kind of own change

- **Done:** While the replica stood still, Ana renamed an item and listed one, and Ben requested, withdrew, and changed his name. After each, the member looked at the other copy too, and it was looked up what the replica had. Before each change the replica was let go until it had the one before.
- **Expected:** The member sees all five at once. The replica has none of them yet. The new name is in people, which has no replica.
- **Happened:** changes: 5; seen by the member: 5; seen by a stranger: 0
- **Test:** `test_replica.py::test_every_kind_of_own_change_shows_at_once_while_the_replica_stands_still`, passed

## 121. Random steps

- **Done:** 4 runs of 150 random steps, while the replicas stopped and went on. After each step five lists were compared, for each shard, with what was right there at each moment since they stopped.
- **Expected:** Many lists are behind, and none lacks a change of its own reader.
- **Happened, 0:** lists compared: 750; of these behind: 48; own changes missing: 0
- **Happened, 1:** lists compared: 750; of these behind: 96; own changes missing: 0
- **Happened, 2:** lists compared: 750; of these behind: 44; own changes missing: 0
- **Happened, 3:** lists compared: 750; of these behind: 50; own changes missing: 0
- **Test:** `test_replica.py::test_random_changes_and_a_replica_that_stops_and_goes`, passed

## 122. An old search is not kept

- **Done:** Ana renamed her drill to Hammer drill while the replica stood still, and Cal searched. The replica caught up, and Ana searched. Then the same with a program that keeps every answer.
- **Expected:** Ana finds Hammer drill. With the other program she finds the old name.
- **Happened:** Ana finds: Hammer drill; Cal finds: Hammer drill
- **Test:** `test_replica.py::test_what_a_stranger_makes_from_an_old_replica_is_not_kept_for_the_owner`, passed

## 123. Under 5 seconds

- **Done:** Ana numbered her changes, about 5 a second, and three people searched all the time at two copies. The replica was 0, 2 and 5 seconds behind.
- **Expected:** No answer is 5 seconds old.
- **Happened, 0:** oldest answer in seconds: 0.0
- **Happened, 2:** oldest answer in seconds: 2.0
- **Happened, 5:** oldest answer in seconds: 3.8
- **Test:** `test_replica.py::test_nobody_reads_a_search_that_is_5_seconds_old`, passed

## 124. Too old

- **Done:** A limit of half a second. The replica stood still after a change of Ana, and Cal searched at once and 0.6 seconds later.
- **Expected:** At first the replica answers him, and later the shard itself.
- **Happened:** read from: main; why: too old
- **Test:** `test_replica.py::test_too_far_behind_and_the_main_one_reads_again`, passed

## 125. Pages from both in turn

- **Done:** 4 walks through all items and through Activity. Of each page, each shard gave its part itself or let its replica give it, by chance, and items were listed and changed between the pages.
- **Expected:** No item twice, and none missing that was there at the start.
- **Happened:** lines: 98; twice: 0; missing: 0
- **Test:** `test_replica.py::test_a_walk_that_changes_between_the_two`, passed

## 126. The number of changes

- **Done:** Ana and Ben made 400 changes to 20 items, in 20 threads at two copies.
- **Expected:** All are counted, and no two wait for each other for ever.
- **Happened:** changes: 400; counted: 400
- **Test:** `test_replica.py::test_many_changes_of_one_member_at_once_wait_for_each_other_and_never_in_a_circle`, passed

## 127. Both replicas stopped or frozen

- **Done:** The containers of both replicas were stopped, or frozen, for 12 seconds. Cal asked for his past borrowings all the time, and Ben borrowed a drill.
- **Expected:** No answer fails, and a few take longer than 0.4 seconds. Afterwards the replicas catch up.
- **Happened, stop-start:** answers: 304; answers that failed: 0; answers that took over 0.4 seconds: 7; longest in seconds: 1.03; seconds until it had caught up: 0.2
- **Happened, pause-unpause:** answers: 295; answers that failed: 0; answers that took over 0.4 seconds: 7; longest in seconds: 1.08; seconds until it had caught up: 0.1
- **Test:** `test_container.py::test_without_the_replica_everything_goes_on_and_it_catches_up`, passed

## 128. One copy reaches only the replicas

- **Done:** The line between one of two copies and the main databases was cut, once to all three and once only to people. Its lines to the replicas were still there. Ben asked it for the items, the drill, his activity, his past borrowings and his account, and then asked the other copy.
- **Expected:** 503 with a sentence, and nothing from the replicas. The other copy answers all of it. When the line is back and each breaker has rested, so are the answers, and Ben is still signed in.
- **Happened, every main one:** answers: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; answers of the other copy meanwhile: 200; answers when the line is back: 200
- **Happened, only people:** answers: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; answers of the other copy meanwhile: 200; answers when the line is back: 200
- **Test:** `test_replica.py::test_a_copy_that_reaches_only_the_replica_says_so`, passed

## 129. A shard stopped, and its replica

- **Done:** The container of shard 2 was stopped. Its replica was asked for the number of bookings and told to delete something. Ben asked the product for a drill of that shard.
- **Expected:** The replica has every booking and refuses the change. The product says 503, and nobody takes over.
- **Happened:** bookings in the shard: 509; bookings at its replica: 509; the product says: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.
- **Test:** `test_container.py::test_the_main_one_stops_and_nobody_takes_over`, passed

## 130. All copies show a change

- **Done:** Ben renamed his item. Cal asked 12 times through the door, so all three copies answered. Once with the cache, once after it was stopped, and once while it was frozen.
- **Expected:** 12 new names each time.
- **Happened, nothing:** new names: 18 of 18; milliseconds: 292
- **Happened, stop:** new names: 18 of 18; milliseconds: 322
- **Happened, pause:** new names: 18 of 18; milliseconds: 310
- **Test:** `test_container.py::test_all_copies_show_a_change_at_once`, passed

## 131. The same between two copies

- **Done:** Ana renamed her drill 50 times at one copy, and after each answer Cal read the name at the other one. In Challenge 10 he read the old name for 5 seconds.
- **Expected:** No old name.
- **Happened:** changes: 50; old names at the other copy: 0
- **Test:** `test_failures.py::test_another_copy_shows_a_change_at_once`, passed

## 132. A change that the cache missed

- **Done:** The cache was frozen during the commit and woken up afterwards, three times.
- **Expected:** The new name is there within 5 seconds. 0.0 means that the first answers were new already.
- **Happened:** seconds until it was new: 0.1 at most
- **Test:** `test_container.py::test_a_change_that_the_cache_missed_shows_within_5_seconds`, passed

## 133. A copy that cannot reach the cache

- **Done:** One copy had no way to Redis, so it could not tell anybody. Ana renamed her drill there, and Cal asked at the two others until he read the new name.
- **Expected:** New within 5 seconds. This is the worst case.
- **Happened:** seconds until it was new: 4.0
- **Test:** `test_shared.py::test_a_change_at_a_copy_that_cannot_reach_redis_shows_elsewhere_within_5_seconds`, passed

## 134. Booking without the cache

- **Done:** 400 rounds with three people through the door, once for each fault. In the middle of the race nothing happened, or people or a shard started again, or a bucket moved three times, or a replica was stopped or frozen for 4 seconds, or the cache was stopped, frozen or started again, or Kafka was stopped, or both announcers and their readers were killed, or a copy was stopped, killed or frozen.
- **Expected:** One winner in each round, nothing promised twice, and nothing told that was not saved. Asked again counts how often a person got no answer from the door and repeated the request with the same key.
- **Happened, in 18 cases:** one confirmed: 7,200; promised twice: 0; told but not saved: 0; asked again: 0
- **Test:** `test_container.py::test_every_round_has_one_winner_whatever_happens`, passed

## 135. A whole loan without Redis

- **Done:** Request, approval, handover, return and inspection, once with a Redis that is not there and once with one that takes every connection and never answers.
- **Expected:** The loan is Returned both times.
- **Happened, stopped:** the loan at the end: L-1 is Returned
- **Happened, hanging:** the loan at the end: L-1 is Returned
- **Test:** `test_shared.py::test_a_whole_loan_without_redis`, passed

## 136. Quick while it hangs

- **Done:** 60 approvals while Redis took every connection and never answered.
- **Expected:** The slowest takes less than 500 milliseconds.
- **Happened:** approvals: 60; slowest in ms: 115
- **Test:** `test_shared.py::test_confirming_stays_quick_while_redis_hangs`, passed

## 137. 300 changes and readers at two copies

- **Done:** An owner numbered 300 changes. Four people read all the time, two at each of two copies.
- **Expected:** Nobody who asked after a change was answered reads an older number.
- **Happened:** reads: 2838; older ones: 0
- **Test:** `test_cache.py::test_no_reader_at_any_copy_gets_an_answer_from_before_a_finished_change`, passed

## 138. The same with one key and a delete

- **Done:** The same with the usual way: one key without a version, which a change removes.
- **Expected:** Somebody reads an older number. This shows that the test above can fail.
- **Happened:** reads: 3874; older ones: 1876
- **Test:** `test_cache.py::test_that_test_notices_an_old_answer_put_back`, passed

## 139. The slow reader

- **Done:** Ben read the database. Then a commit came at another copy, and only then did Ben's copy keep what it had read.
- **Expected:** The next reader gets the new page. With one key that a change removes, he gets the old one.
- **Happened:** the next reader gets: new; with one key that a change removes: old
- **Test:** `test_cache.py::test_a_slow_reader_cannot_put_an_old_answer_back`, passed

## 140. Nothing private

- **Done:** 4 runs of 250 random steps. After each step six people looked, and each answer was compared with what is saved. Then everything in Redis was searched for addresses, codes, borrowers and accounts.
- **Expected:** Every answer was true less than 4 seconds ago, and no private word is found.
- **Happened, 0:** answers compared: 1500; of these not the newest: 45; oldest answer in seconds: 3; entries searched: 7687; private words found: 0
- **Happened, 1:** answers compared: 1500; of these not the newest: 47; oldest answer in seconds: 3; entries searched: 7612; private words found: 0
- **Happened, 2:** answers compared: 1500; of these not the newest: 48; oldest answer in seconds: 3; entries searched: 6581; private words found: 0
- **Happened, 3:** answers compared: 1500; of these not the newest: 42; oldest answer in seconds: 3; entries searched: 6874; private words found: 0
- **Test:** `test_cache.py::test_every_cached_answer_was_true_less_than_4_seconds_ago`, passed

## 141. Starting without the cache

- **Done:** The cache was stopped, and all copies were started again. Cal used the product. Then the cache came back.
- **Expected:** It works without the cache, and later there are pages in it.
- **Happened:** pages kept afterwards: 1
- **Test:** `test_container.py::test_the_product_starts_without_the_cache_and_finds_it_later`, passed

## 142. Only for the copies

- **Done:** The cache was started again, and its port was tried from this machine.
- **Expected:** It is empty after the restart, and nobody outside reaches it.
- **Happened:** entries after a restart: 0
- **Test:** `test_container.py::test_the_cache_is_only_for_the_copies_and_keeps_nothing`, passed

## 143. The limit over all copies

- **Done:** Two copies that allow 20 requests in 10 seconds. Ben asked 24 times, in turn at both. Then Cal asked, and Ben waited as he was told.
- **Expected:** 20 answers and 4 times later. Cal is not held up, and after the wait Ben is not either.
- **Happened:** answered 200: 20; answered 429: 4; the sentence: That was too fast. Try again in 10 seconds.; Cal gets: 200
- **Test:** `test_limit.py::test_a_person_has_one_limit_at_all_copies`, passed

## 144. 100 at one moment

- **Done:** A limit of 30 at three copies, and 100 requests of one person at the same moment.
- **Expected:** 30 are allowed.
- **Happened:** allowed: 30
- **Test:** `test_limit.py::test_100_at_the_same_moment_count_as_100`, passed

## 145. The key is still open

- **Done:** Ben's request came too fast. He sent it again later with the same key, twice.
- **Expected:** It is done once.
- **Happened:** the first answer: 429; the same key later, twice: R-1, R-1; reservations: 1
- **Test:** `test_limit.py::test_a_request_that_was_refused_like_this_is_still_open`, passed

## 146. Too fast after a lost answer

- **Done:** In Chrome, the first answer was lost and the second try was refused as too fast. Ben pressed the button again and touched nothing else.
- **Expected:** The message is yellow, the times still stand in their fields, and the next press sends the same key. There is one reservation.
- **Happened:** Ben reads: Not sent. That was too fast. Try again in 7 seconds. Request ef1a03278e904754; tries: 3; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_too_fast_after_a_lost_answer_keeps_the_key_for_the_next_press`, passed

## 147. Too fast, at every place

- **Done:** The real limit of 100, in Chrome at 390 and 1280 px. Whenever Ana had used up her requests, she pressed Approve, sent a form, pressed Show more, searched, opened a screen and loaded the page anew. After the seconds in the sentence she did the same again. A person without an account did it with the sign-in form, and then typed a wrong password six times.
- **Expected:** The server's sentence in yellow at each place. What was typed and the lines of the list stay, the second press works with the same key, and nobody is signed out. Too many wrong passwords are a no, and red.
- **Happened, phone:** a press: Not approved. That was too fast. Try again in 8 seconds. Request 95f11d221d3740e2; a form: Not added. That was too fast. Try again in 9 seconds. Request 759955f9c6a44f71; Show more: More lines could not be loaded. That was too fast. Try again in 9 seconds. Request cda2415fdae647f4; a screen: This page did not load. That was too fast. Try again in 10 seconds. Request 2ca7475f87f44c8f Try again; signing in: Not signed in. That was too fast. Try again in 10 seconds. Request 2dfe9cc2ae9e4f9a; too many wrong tries: Not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request 95b6b0713d6d453a
- **Happened, desktop:** a press: Not approved. That was too fast. Try again in 10 seconds. Request 3d5d571b61224a20; a form: Not added. That was too fast. Try again in 9 seconds. Request 4f905f06f0a74492; Show more: More lines could not be loaded. That was too fast. Try again in 9 seconds. Request 86e34a6e20154bbd; a screen: This page did not load. That was too fast. Try again in 10 seconds. Request d93ff50323ee4748 Try again; signing in: Not signed in. That was too fast. Try again in 10 seconds. Request 1f4934222f9f40db; too many wrong tries: Not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request fd7e2bf5bb8a411c
- **Test:** `test_browser.py::test_every_place_says_too_fast_in_yellow`, passed

## 148. A saved change, and a screen that is too fast

- **Done:** Ana had one request left, and pressed Paused.
- **Expected:** The message says that it is saved. Only the screen below says too fast, and Try again shows it later.
- **Happened:** the message: Saved. Paused: on.; the screen: This page did not load. That was too fast. Try again in 9 seconds. Request a6be977fa34c4940 Try again; after Try again: Manage: Cordless power drill, Paused is on
- **Test:** `test_browser.py::test_a_change_that_was_saved_is_said_even_if_the_next_screen_is_too_fast`, passed

## 149. A reload that is too fast

- **Done:** Ben had no request left and loaded the page anew. He pressed Try again at once, and once more after the seconds in the sentence.
- **Expected:** No sign-in form. The early press does not make the wait longer, and the later one shows his screen.
- **Happened:** the screen: This page did not load. That was too fast. Try again in 10 seconds. Request 7b4da33a283847f7 Try again; after Try again: My borrowing
- **Test:** `test_browser.py::test_a_reload_that_is_too_fast_does_not_sign_out`, passed

## 150. What the page asks by itself

- **Done:** Ben had no request left and chose two times. The page asked if they are free, and for the count, and got neither. Then he pressed Send request, and once more after the seconds in the sentence.
- **Expected:** No message at the top before he presses anything, and the old count stays. Then yellow, and at last one reservation.
- **Happened:** beside the times: We could not check this time. You can send the request all the same. Request 7ad94b0c1f1c4a27; after a press that is too early: Not sent. That was too fast. Try again in 8 seconds. Request 99eea854403f4351; after the next press: Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_a_refused_check_of_a_time_is_no_red_message`, passed

## 151. An account that was made

- **Done:** Dee had one request left and pressed Create account, which needs two.
- **Expected:** She reads that her account is made, and signs in later.
- **Happened:** Dee reads: Your account is made, but you are not signed in. That was too fast. Try again in 9 seconds. Request 2c361649b52b4592
- **Test:** `test_browser.py::test_an_account_that_was_made_is_said_as_made`, passed

## 152. An account after wrong sign-ins

- **Done:** Eli tried to sign in five times before he had an account. Then he created one.
- **Expected:** He reads that his account is made, and that signing in has to wait.
- **Happened:** Eli reads: Your account is made, but you are not signed in. Too many wrong sign-ins. Try again in 15 minutes. Request b6cceee4ffaa47e8
- **Test:** `test_browser.py::test_an_account_is_said_as_made_also_after_five_wrong_sign_ins`, passed

## 153. An account, and no answer after it

- **Done:** Eli created an account, and the request that signs him in was lost on the way. Then he used the form Sign in.
- **Expected:** He reads that his account is made and that he has to sign in, and signing in works.
- **Happened:** Eli reads: Your account is made, but you are not signed in. No answer came. Sign in with your email and your password. Request f94e8781c4b941b0
- **Test:** `test_browser.py::test_an_account_is_said_as_made_also_without_an_answer_to_the_sign_in`, passed

## 154. A quick person

- **Done:** In Chrome, within 10 seconds: every screen twice, a search with two pages, 12 arrow keys in a time, four presses in the bar of the demo, and one request.
- **Expected:** Fewer than 100 requests, and none refused.
- **Happened, phone:** requests: 79; refused: 0; seconds: 5.0
- **Happened, desktop:** requests: 81; refused: 0; seconds: 5.2
- **Test:** `test_browser.py::test_a_person_who_works_quickly_stays_inside_the_limit`, passed

## 155. From outside, and with a made-up address

- **Done:** 130 requests through the door without an account, each with another X-Real-IP that the sender had written. Then app.js was asked for 130 times.
- **Expected:** 100 are answered with 401 and 30 with 429. The files of the page do not count.
- **Happened:** answers without an account: {401: 100, 429: 30}; files that came: 130 of 130
- **Test:** `test_container.py::test_too_many_requests_and_a_made_up_address_does_not_help`, passed

## 156. No Redis, no limit

- **Done:** 50 requests with a limit of 5, and nobody at the address of Redis.
- **Expected:** All 50 are answered.
- **Happened:** answered 200: 50
- **Test:** `test_limit.py::test_without_redis_there_is_no_limit`, passed

## 157. The test of Challenge 9, turned round

- **Done:** Three copies of the program ran on people and two shards. Ben, Cal and Dan each asked another copy for the same drill in the same moment, for 100 drills. Then the databases and the three logs were read.
- **Expected:** One winner in every round. No drill is promised twice, nobody was told Confirmed without being saved, and the logs agree with the answers.
- **Happened:** rounds: 100; one confirmed: 100; promised twice: 0; told but not saved: 0
- **Test:** `test_twice.py::test_every_round_has_one_winner`, passed

## 158. What two people read

- **Done:** In Chrome, Ben at copy a and Cal at copy b pressed Borrow now for the same drill in the same moment. Ana opened that drill at all three copies. The number on the screen of the one who was refused went to explain.py, with all three logs.
- **Expected:** One is confirmed, and the other reads that the slot is taken, and whether there is a later time. Ana reads the same name at a, b and c. The tool names the copy and the reason.
- **Happened:** Ben reads: Confirmed. The item is held for you. R-1 is Confirmed. Collect it by Sat, Jan 9, 2027, 2:30 PM.; Cal reads: Not borrowed. The slot is taken for part of that time. No later time of that length is free. Request f5597d1c1c4c4b13; Ana reads at a: Hand over to Ben; Ana reads at b: Hand over to Ben; Ana reads at c: Hand over to Ben; the tool says: Request f5597d1c1c4c4b13 at copy2, Dec 29, 2026, 01:30:22 0.0 ms POST /api/items/EQ-1003/reservations 10.9 ms a thread took it: M-103 is signed in 15.9 ms got a connection to people and began a transaction 20.0 ms asked the database to commit 20.5 ms committed, 1 row 20.6 ms the borrower has 0 other places in use, so claimed one 26.2 ms got a connection to shard 2 and began a transaction 33.0 ms has EQ-1003 to itself, and made its desk 36.1 ms a new request key 38.8 ms refused (NotFree): The slot is taken for part of that time. 45.5 ms asked the database to commit 45.9 ms committed, 1 row 47.7 ms got a connection to people and began a transaction 48.5 ms asked the database to commit 48.9 ms committed, 1 row 49.0 ms gave 1 place back 51.2 ms answered 409 The product said no: The slot is taken for part of that time.
- **Test:** `test_browser.py::test_two_people_at_two_copies_and_one_gets_it`, passed

## 159. A copy dies with the lock

- **Done:** The copy that had Ben's request was killed after it had written everything and committed nothing. Cal asked another copy for the same drill.
- **Expected:** Cal has the drill in less than half a second, and there is one reservation.
- **Happened:** seconds until the answer: 0.04; reservations: 1
- **Test:** `test_failures.py::test_a_copy_that_dies_with_the_lock_gives_it_back_at_once`, passed

## 160. A frozen copy

- **Done:** The same, but the copy was stopped with SIGSTOP. Its connection stays open, and it says nothing. Later it was woken up.
- **Expected:** Cal waits about 2 seconds and has the drill. What the frozen copy wanted to save is not saved.
- **Happened:** seconds until the answer: 1.6; saved by the frozen copy: 0
- **Test:** `test_failures.py::test_a_copy_that_freezes_with_the_lock_loses_it_after_two_seconds`, passed

## 161. Frozen between its questions

- **Done:** The copy froze while it was sending its questions, so the database believed that more were coming.
- **Expected:** Cal has the drill after about 8 seconds, and nothing of the frozen copy is saved.
- **Happened:** seconds until the answer: 8.0; saved by the frozen copy: 0
- **Test:** `test_failures.py::test_a_copy_that_freezes_in_the_middle_of_its_questions_loses_the_lock_too`, passed

## 162. Cut at the commit

- **Done:** The line between a copy and the database was cut at the commit, once before the database heard it and once after. Ben sent the same request again with the same key, to another copy.
- **Expected:** First 503, because nobody can know. Then R-1 is Confirmed, both times with exactly one reservation.
- **Happened, before-0:** first answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; second answer: 200: R-1 is Confirmed; reservations: 1
- **Happened, after-1:** first answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; second answer: 200: R-1 is Confirmed; reservations: 1
- **Test:** `test_failures.py::test_a_line_cut_at_the_commit_is_settled_by_the_same_key`, passed

## 163. Replaced one by one

- **Done:** 1,000 rounds while a, b and c were stopped, removed and started again, one after the other, without a pause.
- **Expected:** One winner in each round, and each copy ended politely with exit code 0. Asked again counts how often a person got no answer from the door and repeated the request with the same key.
- **Happened:** one confirmed: 1000; promised twice: 0; told but not saved: 0; asked again: 0; exit codes: 0, 0, 0
- **Test:** `test_container.py::test_the_copies_can_be_replaced_one_by_one_while_people_race`, passed

## 164. A person during all this

- **Done:** In Chrome, through the door: Ben signed in, b was killed, he opened every screen and borrowed a drill. Then all three copies were started again, he loaded the page anew and opened every screen once more.
- **Expected:** No failed screen, one reservation, and he is still signed in.
- **Happened:** Ben reads, with b killed: Confirmed. The item is held for you. R-1 is Confirmed. Collect it by Sat, Jan 9, 2027, 2:30 PM.; screens opened: 28; failed screens: 0; reservations: 1
- **Test:** `test_container.py::test_a_person_does_not_notice_that_a_copy_is_gone`, passed

## 165. No people, seen from the page

- **Done:** people refused every connection, and both shards were there. Ben pressed Send request in one tab, and loaded My borrowing anew in another. Then the database was there again.
- **Expected:** After 3 seconds he reads that the page still waits, and after four tries No answer. The other tab says that the data cannot be reached, with Try again, and shows no sign-in form. When people is back, Try again shows the screen, and the same press sends the same key: one reservation.
- **Happened:** Ben reads while waiting: Still waiting for an answer.; after the press: No answer. Your request may have arrived. Press again: it will not be done twice. Request af9e2a715e324b14; after a reload: This page did not load. ResourceHub cannot reach its data. Try again: nothing is done twice. Request bbfa649f9dc54dc6 Try again; when it is back, after Try again: My borrowing; when it is back, after the same press: Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.; tries: 5; different keys: 1; reservations: 1
- **Test:** `test_browser.py::test_the_page_without_a_database`, passed
- ![page-failed-phone](screens/page-failed-phone.png)

## 166. A restart

- **Done:** Ana listed an item. All thirteen containers were killed, removed and started again. Then everything was started again after down, and after down -v.
- **Expected:** There, there, and gone.
- **Happened:** after a kill: there; after down: there; after down -v: gone
- **Test:** `test_container.py::test_the_data_outlives_every_container_but_not_the_volume`, passed

## 167. The constraint alone

- **Done:** Two raw connections each wrote a Confirmed reservation for the same time, and both waited until the other had written too. No lock and no desk, 50 rounds.
- **Expected:** One is saved in each round, and the database refuses the other.
- **Happened:** rounds: 50; promised twice: 0; refused by the database: 50
- **Test:** `test_guards.py::test_the_constraint_alone`, passed

## 168. Without the constraint

- **Done:** The same, after the constraint was taken out of the table.
- **Expected:** Promised twice in all 50 rounds. This shows that the test above can fail.
- **Happened:** rounds: 50; promised twice: 50
- **Test:** `test_guards.py::test_that_test_without_the_constraint`, passed

## 169. The lock alone

- **Done:** The constraint was taken away. 12 people at three copies asked for the same time, 30 rounds.
- **Expected:** One winner in each round, and the other 11 read that the slot is taken.
- **Happened:** rounds: 30; promised twice: 0
- **Test:** `test_guards.py::test_the_lock_alone`, passed

## 170. Without the lock

- **Done:** The other way round: the constraint is there, and FOR UPDATE was taken out of the question.
- **Expected:** Nobody is promised a slot twice, but some people get an error in place of an answer.
- **Happened:** rounds: 30; promised twice: 0; what the losers get: NotFree, UniqueViolation
- **Test:** `test_guards.py::test_without_the_lock_nobody_is_promised_twice`, passed

## 171. The other faults of Challenge 9

- **Done:** Ben sent the same request with the same key to another copy. Ana listed an item at each of two copies, and two people signed up, one at each. Then Ana handed one drill over at all three copies.
- **Expected:** One reservation, two different codes, two different member IDs, and one handover that is accepted and two that are refused.
- **Happened:** reservations for one request key: 1; listed at a and at b: EQ-1005 and EQ-1006; signed up at a and at b: M-104 and M-105; the handovers: 200, 409, 409
- **Test:** `test_twice.py::test_what_two_copies_got_wrong_is_right`, passed

## 172. Wrong sign-ins

- **Done:** Six wrong passwords for one account, in turn at two copies.
- **Expected:** Five are checked, and the sixth is answered with 429.
- **Happened:** wrong tries counted: 5; the sixth: 429
- **Test:** `test_failures.py::test_wrong_sign_ins_count_at_every_copy`, passed

## 173. Numbers in their order

- **Done:** 12 threads at two copies listed 400 items, while a reader read the numbers again and again. Then the same with a sequence of the database, and with our counter.
- **Expected:** The reader never sees a gap. With a sequence he does, which shows that the test can fail.
- **Happened:** gaps seen in the items: 0; with a sequence of the database: some; with our counter: 0
- **Test:** `test_failures.py::test_numbers_become_visible_in_their_order`, passed

## 174. Three workers and three members

- **Done:** Ben missed a pickup. Three workers looked for jobs at the same moment, 20 times, and each time three copies did what was due as well.
- **Expected:** Each notification arrives once.
- **Happened:** reminders: The reservation of Cordless power drill (EQ-1003), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM, was not collected in time.; the most often that one was sent: 1
- **Test:** `test_failures.py::test_three_workers_at_once_give_each_reminder_once`, passed

## 175. The page's files

- **Done:** Every file under web/ was asked for at a, b and c inside the network, and six times through the door, and compared with the folder. Copies b and c were also asked with the ETag that a had given.
- **Expected:** The same bytes and the same ETag everywhere, and the answer 304 to the last question. None is different.
- **Happened:** files: 7; answers of the copies: 21; different: 0
- **Test:** `test_container.py::test_every_copy_serves_the_same_page`, passed

## 176. One command

- **Done:** The folder was copied to a new place, our image was removed, and the one command ran with a PATH on which there was only docker. Then Ana signed in at the door.
- **Expected:** She reads her drill. Only the door and the three databases are open, and on 127.0.0.1 only.
- **Happened:** Ana reads: Cordless power drill; open ports: 127.0.0.1:5432->5432/tcp, 127.0.0.1:5433->5432/tcp, 127.0.0.1:5434->5432/tcp, 127.0.0.1:8000->8000/tcp, 127.0.0.1:8025->8025/tcp
- **Test:** `test_container.py::test_one_command_starts_everything_on_a_new_machine`, passed

## 177. The door uses all copies

- **Done:** Ben signed in nine times through the door. Then the logs of the copies were read.
- **Expected:** All three were asked.
- **Happened:** copies that were asked: a, b, c
- **Test:** `test_container.py::test_the_door_uses_all_three_copies`, passed

## 178. A polite stop

- **Done:** Half a request was sent, then the container was told to stop, and two seconds later the other half was sent.
- **Expected:** The request is answered and saved, and the program ends with exit code 0. 137 would mean that it was killed.
- **Happened:** the answer: HTTP/1.1 200 OK; exit code: 0; items saved: 1
- **Test:** `test_container.py::test_a_polite_stop_finishes_the_request_under_way`, passed

## 179. Not root

- **Done:** Inside the container, the user was asked for, and /app/main.py was opened for writing.
- **Expected:** A user that is not root, and no permission.
- **Happened:** is root: no; the refusal: PermissionError: [Errno 13] Permission denied: '/app/main.py'
- **Test:** `test_container.py::test_the_program_is_not_root_and_cannot_change_itself`, passed

## 180. Nothing leaks

- **Done:** A database file, two logs and a .env with a secret lay in the folder when the image was built.
- **Expected:** All of our program and its page is in the image, and none of those files. The secret is not in its description or its history either.
- **Happened:** files in the image: 65; of these not ours: 0
- **Test:** `test_container.py::test_nothing_of_this_machine_is_in_the_image`, passed

## 181. The key is not printed

- **Done:** A container was started with an operator's key of our own. Then settle.py ran in it.
- **Expected:** The tool works, and docker logs does not show the key.
- **Happened:** the key is in the output: no
- **Test:** `test_container.py::test_the_operators_key_works_and_is_never_printed`, passed

## 182. Time zones

- **Done:** An item was listed with each of three time zone names. Two of them are older names.
- **Expected:** 200 for each.
- **Happened, America/Detroit:** answer: 200
- **Happened, Asia/Calcutta:** answer: 200
- **Happened, US/Eastern:** answer: 200
- **Test:** `test_container.py::test_the_time_zone_names_that_browsers_send_are_known`, passed

## 183. From the number to the reason

- **Done:** Ben asked for a time that is not offered. Then the program broke while he asked again. Each time the number was read from his screen and given to the tool, together with the log and nothing else.
- **Expected:** The first time the tool gives the sentence of his screen. The second time it names what broke, and says: Nothing was saved, so it is safe to ask again.
- **Happened:** Ben reads: Not sent. EQ-1001 has no window that holds the whole period. No later time of that length is free. Request 3ecbf6fadbfe4a60; the tool says: Request 3ecbf6fadbfe4a60 at demo, Dec 29, 2026, 01:28:13 0.0 ms POST /api/items/EQ-1001/reservations 16.7 ms a thread took it: M-102 is signed in 20.9 ms got a connection to shard 2 and began a transaction 27.9 ms has EQ-1001 to itself, and made its desk 29.0 ms a new request key 30.4 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 33.0 ms asked the database to commit 33.1 ms committed, 1 row 35.3 ms answered 409 The product said no: EQ-1001 has no window that holds the whole period.; Ben reads after the fault: No answer. Your request may have arrived. Press again: it will not be done twice. Request e07dd21d26964ddc; the tool says of the fault: Request e07dd21d26964ddc at demo, Dec 29, 2026, 01:28:16 0.0 ms POST /api/items/EQ-1001/reservations 2.7 ms a thread took it: M-102 is signed in 4.6 ms got a connection to shard 2 and began a transaction 11.0 ms has EQ-1001 to itself, and made its desk 12.0 ms a new request key 12.8 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 13.3 ms rolled back, nothing is saved 13.9 ms failed: ZeroDivisionError, at api.py:511 reserve > api.py:306 decide > catalog.py:120 desk > test_browser.py:1076 &lt;lambda> 13.9 ms answered 500 Something unexpected broke: ZeroDivisionError at test_browser.py:1076 &lt;lambda>. Nothing was saved, so it is safe to ask again.
- **Test:** `test_browser.py::test_a_failure_shows_its_id_and_the_tool_explains_it`, passed

## 184. The same by hand

- **Done:** On a phone, one press on the number of a refusal. What was selected was given to explain.py, started as a program. The same after a Show more that failed because the program broke.
- **Expected:** 16 characters are selected and nothing else, and the program prints the reason.
- **Happened:** selected: 813d924194b94582; the program prints: Request 813d924194b94582 at demo, Dec 29, 2026, 01:28:23 0.0 ms POST /api/items/EQ-1001/reservations 14.8 ms a thread took it: M-102 is signed in 17.0 ms got a connection to shard 2 and began a transaction 21.6 ms has EQ-1001 to itself, and made its desk 22.5 ms a new request key 23.3 ms refused (NotFree): EQ-1001 has no window that holds the whole period. 25.5 ms asked the database to commit 26.0 ms committed, 1 row 27.7 ms answered 409 The product said no: EQ-1001 has no window that holds the whole period.; the program prints of Show more: Request 1fd4052a99784333 at demo, Dec 29, 2026, 01:28:24 0.0 ms GET /api/items, with after 8.2 ms a thread took it: M-102 is signed in 23.0 ms no kept answer, so ask the database 28.2 ms failed: ZeroDivisionError, at api.py:390 search > gather.py:71 search > gather.py:63 _ready_made > gather.py:71 &lt;lambda> > cache.py:30 search > cache.py:66 _get > gather.py:72 &lt;lambda> > test_browser.py:1125 &lt;lambda> 28.3 ms answered 500 Something unexpected broke: ZeroDivisionError at test_browser.py:1125 &lt;lambda>. Nothing was saved, so it is safe to ask again.
- **Test:** `test_browser.py::test_the_number_can_be_taken_from_the_screen`, passed

## 185. A page that failed

- **Done:** On a phone, the connection was cut and Ben opened My borrowing. He pressed Try again, first without the connection and then with it.
- **Expected:** The page says that it did not load, with a number and the button Try again. In the end his list is there, and the message is gone.
- **Happened:** Ben reads: This page did not load. No answer. Try again. Request 9d277a7d3adc45ac Try again; Ben reads after Try again: My borrowing
- **Test:** `test_browser.py::test_a_failed_page_can_be_tried_again`, passed

## 186. A request that the network lost

- **Done:** The request of a page never left the browser.
- **Expected:** There is a number all the same. The tool says that no such request arrived, and since when the log goes back.
- **Happened:** Ben reads: No answer. Try again. Request 8eb27cbd68304276; the tool says: No request 8eb27cbd68304276 arrived since 2026-12-29T01:28:18.064+00:00. It was lost on the way, or it is older than the log.
- **Test:** `test_browser.py::test_a_request_that_the_network_lost_has_an_id_too`, passed

## 187. How often each screen asks

- **Done:** Every screen was opened once, and all requests to the server were counted. Then the times on Reserve were changed quickly, the button was pressed twice, and the clock of the browser was moved by 30 seconds, also in a hidden tab. The clock of the demo is not counted.
- **Expected:** One request for most screens, two for Activity, none for Profile and for the way back to a result, and at most three for Pickup and return. The count is asked for every 10 seconds, and never in a hidden tab.
- **Happened:** requests: opening the page: 2 (GET me, GET items); My borrowing: 2 (GET borrowing, GET places); Explore: 1 (GET items); a search: 1 (GET items); Available now: 1 (GET items); Show all items: 1 (GET items); Show more: 1 (GET items); back to the result: 0; Item details: 1 (GET items/EQ-1001); My equipment: 1 (GET equipment); Incoming requests: 1 (GET requests); Manage: 1 (GET items/EQ-1002); Notifications: 1 (GET notifications); Activity: 2 (GET past, GET activity); Profile: 0; Pickup and return, something open: 1 (GET items/EQ-1001); Pickup and return, nothing ever: 2 (GET items/EQ-1002, GET items/EQ-1002/activity); Pickup and return, something ended: 3 (GET items/EQ-1028, GET items/EQ-1028/activity, GET past); Reserve: 2 (GET items/EQ-1001, GET places); Reserve, a day and both times: 1 (GET items/EQ-1001/free); Reserve, three quick changes: 1 (GET items/EQ-1001/free); Send request, pressed twice: 3 (POST items/EQ-1001/reservations, GET borrowing, GET places); the demo bar: 2 (GET borrowing, GET places); Borrow now, refused: 2 (POST items/EQ-1029/reservations, GET places); Notifications, with news: 1 (GET notifications); one notice read, pressed twice: 1 (POST notifications/read); Mark these as read: 1 (POST notifications/read); the count, in 30 seconds: 3; the count, in 30 seconds of a hidden tab: 0
- **Test:** `test_browser.py::test_how_often_each_screen_asks`, passed

## 188. A refusal of each kind

- **Done:** 14 refusals were caused over HTTP: 401, 403, 404, 409, 422, 429 and a wrong pickup code. The tool got the log and the number.
- **Expected:** For each, the sentence of the screen. For a sign-in also what the screen hides.
- **Happened:** refusals: 14; explained: 401: The product said no: Sign in first. / 401: The product said no: The email or the password is not right. The password was wrong. / 401: The product said no: The email or the password is not right. No account has that email. / 401: The product said no: That is not the operator's key. / 403: The product said no: Only the owner of EQ-1001 can pause it. / 403: The product said no: This request comes from another site. / 404: The product said no: There is no item EQ-9999. / 404: The product said no: There is no step (what was typed). / 409: The product said no: The slot is taken for part of that time. / 409: The product said no: R-1 is Confirmed, so it cannot be approved. / 409: The product said no: R-1 has not started, so it cannot be handed over yet. / 422: The product said no: Give a pickup time and a return time, or neither. / 429: The product said no: Too many wrong sign-ins. Try again in 15 minutes. / 409: The product said no: That is not the pickup code.
- **Test:** `test_explain.py::test_a_refusal_of_each_kind`, passed

## 189. Bad requests

- **Done:** No request key, no JSON, a wrong time, an unknown field, too large, an unknown address and more.
- **Expected:** The tool says which field, or which rule.
- **Happened:** requests: 9; explained: 422: The product said no: Idempotency-Key: Field required. / 422: The product said no: 1: JSON decode error. / 422: The product said no: end: Input should be a valid datetime or date, input is too short. / 422: The product said no: end: Field required. / 422: The product said no: (what was typed): Extra inputs are not permitted. / 413: The body was larger than 64 KB, so it was not read. / 422: The product said no: That is not a place in this list. / 404: There is no page at this address. / 405: This address does not know that method.
- **Test:** `test_explain.py::test_a_bad_request_of_each_kind`, passed

## 190. 2,000 random requests

- **Done:** Three people and the operator sent 2,000 requests of every kind.
- **Expected:** Every one that failed is explained with the reason that was on the screen.
- **Happened:** failed: 1878; explained: 1878
- **Test:** `test_explain.py::test_every_no_that_random_requests_get_is_explained`, passed

## 191. An error in the middle

- **Done:** The program broke after the desk had said yes and before the commit. Counted are the rows of reservations, history and notifications.
- **Expected:** The tool says that nothing was saved, and the rows are the same as before.
- **Happened:** rows before: (0, 3, 0); rows after: (0, 3, 0); the tool says: Something unexpected broke: KeyError at test_explain.py:148 broken. Nothing was saved, so it is safe to ask again.
- **Test:** `test_explain.py::test_an_unexpected_error_in_the_middle_of_a_command`, passed

## 192. An error after the commit

- **Done:** The step after the commit broke.
- **Expected:** The tool says that the change had been saved, and there is one reservation more.
- **Happened:** rows before: (0, 3, 0); rows after: (1, 4, 0); the tool says: Something unexpected broke: ZeroDivisionError at test_explain.py:167 &lt;lambda>. The change had been saved before that.
- **Test:** `test_explain.py::test_an_error_after_the_commit`, passed

## 193. A full disk

- **Done:** The database said that its disk was full.
- **Expected:** The tool says so, and that nothing was saved, and the rows are the same as before.
- **Happened:** rows before: (0, 3, 0); rows after: (0, 3, 0); the tool says: The disk of the database is full, so the change could not be saved. Nothing was saved, so it is safe to ask again.
- **Test:** `test_explain.py::test_a_database_that_cannot_save`, passed

## 194. An item that somebody else holds

- **Done:** Another connection held the row of the tent. Ben looked at it, booked the drill, and then changed the tent.
- **Expected:** Looking and the other item do not wait. The change is given up, and the tool says why and that nothing was saved.
- **Happened:** the tool says: Somebody else was changing this item and did not finish in time. Nothing was saved, so it is safe to ask again. It took 405 ms. 402 ms went by before "rolled back, nothing is saved".
- **Test:** `test_explain.py::test_an_item_that_somebody_else_holds`, passed

## 195. A slow request and the one behind it

- **Done:** A command held an item for 0.6 seconds, and a second one for the same item came meanwhile.
- **Expected:** The second one says that it waited for the item, and both say where the time went.
- **Happened:** the tool says: It took 1,214 ms. 605 ms went by before "asked the database to commit". 598 ms went by before "has EQ-1001 to itself, and made its desk".; about the first it says: The product said no: Only the owner of EQ-1001 can pause it. It took 611 ms. 602 ms went by before "asked the database to commit".
- **Test:** `test_explain.py::test_a_slow_request_and_the_one_that_waits_for_the_same_item`, passed

## 196. Two items at once

- **Done:** The same, with two different items.
- **Expected:** Both are answered in less than the time that they would need one after the other.
- **Happened:** each holds its item for: 0.6 s; both were answered after: 0.6 s
- **Test:** `test_explain.py::test_two_items_do_not_wait_for_each_other`, passed

## 197. A repeated request key

- **Done:** One change was sent twice with the same key.
- **Expected:** The tool names the number of the first request, and gives its reason.
- **Happened:** the first was: cca7de3c64077595; the tool says: The same request had come before, so it got the first answer again, and nothing was done twice. That was request cca7de3c64077595. The product said no: Only the owner of EQ-1001 can pause it.
- **Test:** `test_explain.py::test_an_answer_repeated_from_a_request_key`, passed

## 198. A browser that gave up

- **Done:** The browser waited 0.2 seconds for an answer that took 0.5.
- **Expected:** The tool says that nobody was there any more, and that the change is saved.
- **Happened:** the tool says: The browser had closed the connection before the answer was ready. The change is saved all the same. It took 513 ms. 505 ms went by before "asked the database to commit".
- **Test:** `test_explain.py::test_a_client_that_gave_up`, passed

## 199. A program that was killed

- **Done:** The real program was killed while a request waited.
- **Expected:** The tool says that the request never ended, and that nothing is saved.
- **Happened:** the tool says: It never ended. The program stopped, or is still busy, after this: got a connection to shard 2 and began a transaction. Nothing is saved.
- **Test:** `test_explain.py::test_a_program_that_was_killed`, passed

## 200. No secrets

- **Done:** The word SECRET was put into every field, path, query and header. The log and the terminal were searched for it, and for cookies, names, emails, addresses and codes.
- **Expected:** 0 found.
- **Happened:** lines in the log: 262; secrets looked for: 14; found: 0
- **Test:** `test_explain.py::test_what_people_write_never_reaches_the_log`, passed

## 201. The right number

- **Done:** 120 requests of three people at once, in 40 threads. Every line of the log was compared with who had sent the request of that number.
- **Expected:** No line stands under a wrong number.
- **Happened:** requests: 120; lines: 781; under a wrong number: 0
- **Test:** `test_log.py::test_the_id_follows_its_request_through_the_thread_pool`, passed

## 202. Never in the way

- **Done:** The disk of the log took no line. Ben made a request, and later there was room again.
- **Expected:** He gets his answer, and its lines come later.
- **Happened:** answered: 200, while the disk was full; lines that came later: 6
- **Test:** `test_log.py::test_a_full_disk_costs_nobody_a_request`, passed

## 203. A walk to the end, by a person

- **Done:** In Chrome, Cal pressed Show more until the button was gone. The list had 60 items. Before each of the first two presses Ana listed one item, retired one that Cal had seen and one that he had not, and moved one to another area.
- **Expected:** Every item that nobody touched is on the screen exactly once. Of the changed ones, only the item that was moved after it was shown may be there twice.
- **Happened:** presses: 3; lines on the screen: 61; items that nobody touched: 54; of these missing: 0; of these twice: 0; what became of each changed item: EQ-1061, listed: 1 times; EQ-1005, retired after it was shown: 1 times; EQ-1031, retired before it was shown: 0 times; EQ-1008, moved after it was shown: 2 times; EQ-1062, listed: 1 times; EQ-1012, retired after it was shown: 1 times; EQ-1051, retired before it was shown: 0 times; EQ-1056, moved before it was shown: 1 times
- **Test:** `test_browser.py::test_a_person_walks_to_the_end_while_items_change`, passed

## 204. Two quick presses

- **Done:** 47 items. The button Show more was pressed twice in the same moment.
- **Expected:** 40 lines, and all of them different.
- **Happened:** lines: 40; different: 40
- **Test:** `test_browser.py::test_two_quick_presses_bring_one_page`, passed

## 205. A page that does not come

- **Done:** On a phone, the connection was cut before the second page. Then the button was pressed again, with the connection back.
- **Expected:** The message is in the visible part of the page, with the number of the request, and the 20 lines stay. The next press brings the page, and no line moves.
- **Happened:** message in view: True; moved in px: 0.0
- **Test:** `test_browser.py::test_a_page_that_does_not_come_is_said_beside_the_button`, passed

## 206. Back from an item

- **Done:** Cal searched, pressed Show more, opened an item far down in the list, and pressed Back in the browser.
- **Expected:** The same 40 lines at the same place, without a request.
- **Happened:** lines after Back: 40; moved in px: 0
- **Test:** `test_browser.py::test_back_leads_to_the_same_place`, passed

## 207. What ended last

- **Done:** Ben opened Pickup and return after a missed pickup, and again when 21 other things of his in the past list began later. Cal opened it after a loan that was inspected.
- **Expected:** The missed pickup is found. Behind 21 later ones the page says only that R-2 has ended, and shows no older ending. Cal reads that his return was acknowledged.
- **Happened:** with a missed pickup Ben reads: Expired: pickup missed; with 21 later ones Ben reads: You have no reservation or loan of this item. The last one, R-2, has ended. The history says how, sometimes a few seconds later.; after a passed inspection Cal reads: Return acknowledged
- **Test:** `test_browser.py::test_what_ended_last_is_found_or_left_out`, passed

## 208. 144 walks while the list changes

- **Done:** 12 walks for each of 12 starts, with random filters and pages of 3 lines. Between the pages items were listed, changed, retired and moved. Counted are the items that stayed in the list and in their place.
- **Expected:** Each of these is shown once. None is repeated, and none is missing.
- **Happened, 0:** walks: 12; shown once: 160; repeated: 0; missing: 0
- **Happened, 1:** walks: 12; shown once: 310; repeated: 0; missing: 0
- **Happened, 2:** walks: 12; shown once: 219; repeated: 0; missing: 0
- **Happened, 3:** walks: 12; shown once: 472; repeated: 0; missing: 0
- **Happened, 4:** walks: 12; shown once: 292; repeated: 0; missing: 0
- **Happened, 5:** walks: 12; shown once: 236; repeated: 0; missing: 0
- **Happened, 6:** walks: 12; shown once: 342; repeated: 0; missing: 0
- **Happened, 7:** walks: 12; shown once: 204; repeated: 0; missing: 0
- **Happened, 8:** walks: 12; shown once: 134; repeated: 0; missing: 0
- **Happened, 9:** walks: 12; shown once: 299; repeated: 0; missing: 0
- **Happened, 10:** walks: 12; shown once: 315; repeated: 0; missing: 0
- **Happened, 11:** walks: 12; shown once: 416; repeated: 0; missing: 0
- **Test:** `test_lists.py::test_a_walk_while_the_list_changes`, passed

## 209. The one way to see an item twice

- **Done:** Pages of one line. Ana moved EQ-1001 to another area after the reader had passed it.
- **Expected:** EQ-1001 is seen twice, as the page says. This is the one exception.
- **Happened:** the codes in order: EQ-1001, EQ-1002, EQ-1001, EQ-1003
- **Test:** `test_lists.py::test_the_one_way_to_see_an_item_twice`, passed

## 210. By number instead

- **Done:** The same list, asked for with OFFSET and with a place. A new item came near the reader, and later two near the reader were retired.
- **Expected:** By number EQ-1002 comes again, and then EQ-1003 is never shown. By place nothing is repeated or missing.
- **Happened:** page 1: EQ-1001, EQ-1002; page 2 by number, after a new item near the reader: EQ-1002, EQ-1003; page 2 by number, after two near the reader are retired: EQ-1004; page 2 by place: EQ-1003, EQ-1004
- **Test:** `test_lists.py::test_page_numbers_repeat_and_skip`, passed

## 211. The same answers as the desks

- **Done:** 8 runs of 200 random steps, often to the very moment of a deadline, and no worker was there. After each step the lists were compared with what the desks of all items say. Sometimes the views answered, and sometimes the shards.
- **Expected:** No difference.
- **Happened, 0:** lines compared: /api/activity: 1,173, /api/borrowing: 16, /api/disputes: 10, /api/equipment: 35, /api/items/EQ-1002/activity: 185, /api/past: 336, /api/requests: 6, a search without a time: 501, available now: 346, a search by time: 233; different: 0
- **Happened, 1:** lines compared: /api/activity: 1,071, /api/borrowing: 2, /api/disputes: 0, /api/equipment: 35, /api/items/EQ-1002/activity: 229, /api/past: 472, /api/requests: 6, a search without a time: 510, available now: 448, a search by time: 361; different: 0
- **Happened, 2:** lines compared: /api/activity: 788, /api/borrowing: 5, /api/disputes: 0, /api/equipment: 30, /api/items/EQ-1002/activity: 201, /api/past: 248, /api/requests: 1, a search without a time: 419, available now: 253, a search by time: 174; different: 0
- **Happened, 3:** lines compared: /api/activity: 749, /api/borrowing: 4, /api/disputes: 0, /api/equipment: 50, /api/items/EQ-1002/activity: 258, /api/past: 250, /api/requests: 4, a search without a time: 457, available now: 366, a search by time: 242; different: 0
- **Happened, 4:** lines compared: /api/activity: 606, /api/borrowing: 8, /api/disputes: 6, /api/equipment: 40, /api/items/EQ-1002/activity: 115, /api/past: 373, /api/requests: 5, a search without a time: 383, available now: 333, a search by time: 229; different: 0
- **Happened, 5:** lines compared: /api/activity: 829, /api/borrowing: 17, /api/disputes: 0, /api/equipment: 40, /api/items/EQ-1002/activity: 336, /api/past: 571, /api/requests: 7, a search without a time: 478, available now: 554, a search by time: 339; different: 0
- **Happened, 6:** lines compared: /api/activity: 1,121, /api/borrowing: 16, /api/disputes: 0, /api/equipment: 65, /api/items/EQ-1002/activity: 374, /api/past: 261, /api/requests: 8, a search without a time: 388, available now: 341, a search by time: 258; different: 0
- **Happened, 7:** lines compared: /api/activity: 1,075, /api/borrowing: 9, /api/disputes: 0, /api/equipment: 55, /api/items/EQ-1002/activity: 198, /api/past: 494, /api/requests: 1, a search without a time: 387, available now: 393, a search by time: 247; different: 0
- **Test:** `test_lists.py::test_every_list_says_what_the_desks_say_at_any_moment`, passed

## 212. The same with one rule taken out

- **Done:** One rule was taken out of the question to the database, and the comparison was run again.
- **Expected:** It finds a wrong line. This shows that the test above can fail.
- **Happened, AND (state = 'Fulfilled' OR pickup_deadline > %(now)s)-:** noticed: in run 1 of 8
- **Happened, AND return_claimed_at &lt;= %(claimed_by)s-AND FALSE:** noticed: in run 1 of 8
- **Happened, AND a."start" &lt; asked."end" AND asked."start" &lt; a."end"-AND FALSE:** noticed: in run 1 of 8
- **Happened, asked.blocked_until AND-asked."end" AND:** noticed: in run 2 of 8
- **Happened, AND outcome IS NULL-AND FALSE:** noticed: in run 1 of 8
- **Test:** `test_lists.py::test_that_test_notices_a_missing_rule`, passed

## 213. New lines on top

- **Done:** New lines arrived during a walk through each of the five lists that begin with the newest.
- **Expected:** The walk gives exactly the lines that were there when it began.
- **Happened, /api/equipment:** lines: 15; twice: 0
- **Happened, /api/notifications:** lines: 12; twice: 0
- **Happened, /api/activity:** lines: 54; twice: 0
- **Happened, /api/past:** lines: 12; twice: 0
- **Happened, /api/items/EQ-1001/activity:** lines: 26; twice: 0
- **Test:** `test_lists.py::test_new_lines_on_top_do_not_disturb_a_walk`, passed

## 214. Texts that are no place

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

## 215. The place of somebody else

- **Done:** Ben sent the places of five lists of Ana.
- **Expected:** He sees no line of hers.
- **Happened:** lines of Ana that Ben sees: 0
- **Test:** `test_lists.py::test_a_place_opens_nothing_to_anybody`, passed

## 216. Items that are not due

- **Done:** 6 runs of 300 random steps. After each step every item that is not due was opened as a test.
- **Expected:** Nothing would have been saved.
- **Happened, 0:** opened: 1040; with something to save: 0
- **Happened, 1:** opened: 1087; with something to save: 0
- **Happened, 2:** opened: 1155; with something to save: 0
- **Happened, 3:** opened: 1095; with something to save: 0
- **Happened, 4:** opened: 1089; with something to save: 0
- **Happened, 5:** opened: 1177; with something to save: 0
- **Test:** `test_lists.py::test_an_item_that_is_not_due_has_nothing_to_save`, passed

## 217. The clock of the item

- **Done:** Ben asked for a drill in Detroit and a saw in Chicago at the same moment. Ana read both notifications on the first page, and again when newer ones had pushed them onto the second.
- **Expected:** 10:00 in Detroit and 9:00 in Chicago, on both pages.
- **Happened:** Detroit: 2027-01-08T10:00:00-05:00; Chicago: 2027-01-08T09:00:00-06:00; in the two shards: 2027-01-08T15:00:00+00:00, 2027-01-08T15:00:00+00:00; on the second page: 2027-01-08T09:00:00-06:00, 2027-01-08T10:00:00-05:00
- **Test:** `test_notifications.py::test_times_are_on_the_clock_of_the_item`, passed

## 218. A second search

- **Done:** One person searched for a drill, then four more people asked for the same, some in capitals and one of them from another area.
- **Expected:** Each of the two shards is asked once for each area, and no item is opened.
- **Happened:** questions to the database by the first person: 1; by the next four: 1; items opened: 0
- **Test:** `test_cache.py::test_a_second_search_asks_nothing`, passed

## 219. Bookings from a list that never changes

- **Done:** 20 people booked 50 items at once, over HTTP. The cache was one that never hears of a change, so their results always said that everything is free.
- **Expected:** 50 are confirmed and 950 refused, each with the next free time. No item has more than one reservation.
- **Happened:** answered 200: 50; answered 409: 950; refusals with a next free time: 950; most reservations of one item: 1
- **Test:** `test_cache.py::test_20_people_book_50_items_from_results_that_never_change`, passed

## 220. A slot that has just gone

- **Done:** Cal's result showed the drill. Ben took it until noon, Cal searched again with a cache that never hears of a change, and then tried to borrow it.
- **Expected:** Cal still sees EQ-1001, but he is refused, and the next free time begins at 12:30.
- **Happened:** Cal still sees: EQ-1003, EQ-1001, EQ-1002; the answer: The slot is taken for part of that time.; the next free time begins: 12:30
- **Test:** `test_cache.py::test_search_shows_a_slot_that_has_just_gone`, passed

## 221. Nothing private

- **Done:** Ana, who owns the drill, and Ben, who reserved it, opened its page. Then a stranger opened the same page.
- **Expected:** The stranger finds no address, no pickup code, no borrower and no reservation number.
- **Happened:** private words found: 0
- **Test:** `test_cache.py::test_no_private_field_reaches_another_member`, passed

## 222. The same with a page kept for the wrong person

- **Done:** The same steps, with a program that keeps the owner's page for everybody.
- **Expected:** Private words are found. This shows that the test above can fail.
- **Happened:** private words found: Benedetto, R-1, Secret Street
- **Test:** `test_cache.py::test_that_test_notices_a_page_kept_for_the_wrong_person`, passed

## 223. Changes show in the lists and on the page

- **Done:** With a clock that stands still, a reservation was confirmed and cancelled, Ana changed her name, and she listed a new item. After each, the builder had the event, and Cal looked.
- **Expected:** He sees each of them at once.
- **Happened:** shown at once: a confirmed reservation, a cancellation, a new name, a new item
- **Test:** `test_cache.py::test_changes_show_as_soon_as_the_builder_has_them`, passed

## 224. Free on a kept page

- **Done:** Ben opened the drill at 10:00:58. At 10:01:01 Cal got the kept page, and asked whether the drill is free from the minute that the page works out, and from the one that it would work out without its 10 seconds.
- **Expected:** Free from 10:02. Without the 10 seconds a free drill is called not free.
- **Happened:** the page says: 10:00:58, at 10:01:01; asked from: 10:02; the answer: free; from 10:01, without the 10 seconds: not free
- **Test:** `test_cache.py::test_a_free_item_is_called_free_on_a_page_from_the_cache`, passed

## 225. Borrow now on a kept page

- **Done:** The same in Chrome. Cal opened Borrow now on a page that was made 3 seconds before, filled in the return time and pressed the button.
- **Expected:** The page asks from 10:02, says that the time is free, and the reservation is confirmed.
- **Happened:** the page asks from: 12:00; the page says: Free for this whole time.
- **Test:** `test_browser.py::test_borrow_now_on_a_page_from_the_cache`, passed

## 226. 100 people, one slot, 1,000 times

- **Done:** 100 threads asked for one slot at the same moment, in 1,000 rounds, all through the database.
- **Expected:** One winner in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1; reservations in the database: 1000
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 227. A loan in two browsers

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

## 228. Every screen on a phone and on a desktop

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

## 229. A time that is taken

- **Done:** Cal asked for a time inside Ben's reservation. He sent it all the same and was refused, and then took the next free time that the page offered.
- **Expected:** The reservation begins at 5:30 PM.
- **Happened:** R-2 begins at: 2027-01-09T17:30:00-05:00
- **Test:** `test_browser.py::test_the_loser_can_take_the_next_free_time_with_one_press`, passed

## 230. Both sides of a disputed return

- **Done:** Nobody answered for 48 hours. Then Ana and Ben each gave their account.
- **Expected:** Each reads what the other wrote.
- **Happened:** Ben reads: Report I-1, dispute Ana said The garage was empty You said I left it in the garage
- **Test:** `test_browser.py::test_both_accounts_after_48_hours`, passed

## 231. The name operator

- **Done:** Ana changed her name in her profile to operator and to Product, and to the words that the history shows for them.
- **Expected:** Each is refused, and she is still called Ana. In the history these names stand for whoever is no member.
- **Happened, operator:** Ana reads: Nobody can be called operator.
- **Happened, Product:** Ana reads: Nobody can be called Product.
- **Happened, The operator:** Ana reads: Nobody can be called The operator.
- **Happened, ResourceHub:** Ana reads: Nobody can be called ResourceHub.
- **Test:** `test_accounts.py::test_nobody_takes_the_name_operator_later`, passed

## 232. No people, seen from outside

- **Done:** The container of people was stopped, and both shards were there, and the list of items was asked for, and files of the page 15 times. Then people was started again, and nothing else.
- **Expected:** 503 with a sentence, and the files of the page still come. Then the answer is there, and Ben is still signed in.
- **Happened:** the answer: 503: ResourceHub cannot reach its data. Try again: nothing is done twice.; files of the page that came meanwhile: 15 of 15; seconds until it was back: 1.1
- **Test:** `test_container.py::test_without_people_the_product_says_so_and_comes_back`, passed

## 233. At least one hour

- **Done:** Cal asked in Chrome for 59 minutes, and then for an hour. The next day, at 10 AM, Cal borrowed at once, first until 10:59 and then until 11.
- **Expected:** The page says that a booking lasts at least one hour, and so does the desk. The hour is accepted, both times.
- **Happened:** 59 minutes: Not sent. A booking lasts at least one hour. Request 7554787a086643de; an hour, for later and from now: R-2 10:00 to 11:00: Confirmed
- **Test:** `test_browser.py::test_a_booking_under_an_hour_is_refused`, passed

## 234. Damage found after the return

- **Done:** Ana acknowledged the return, found damage and reported it before her inspection. Ben opened the notice on his phone and answered.
- **Expected:** Ben is told, reads what Ana wrote and answers once. Ana reads his answer.
- **Happened:** Ben reads: Report I-1, damage Ana said The chuck is bent You said It was bent before
- **Test:** `test_browser.py::test_damage_found_after_the_return_is_told_to_the_last_borrower`, passed

## 235. Who reads a report of damage

- **Done:** The same through the API. Cal tried to answer too, and then borrowed the drill next.
- **Expected:** Ben can answer once. Cal gets a 404, and reads nothing of it, also as the next borrower.
- **Happened:** Ben is told: A report about Cordless power drill (EQ-1001) was opened: damage.; answers to an account: Cal: 404, Ben: 200, Ben, once more: 409
- **Test:** `test_api.py::test_damage_found_after_the_return_can_be_answered_by_the_last_borrower_only`, passed

## 236. A new pickup address

- **Done:** Ben's reservation was Confirmed and Cal's still waited. Ana changed the address, saved the same address again, and changed something else.
- **Expected:** Ben gets one notice, without the address in it, and finds the new address in his reservation. Cal is told nothing.
- **Happened:** Ben is told: Ana changed the pickup address of Cordless power drill (EQ-1001), Sat, Jan 9, 2027, 2:00 PM to 5:00 PM. See Pickup and return.; notices for Ben, Ana and Cal: 1, 0 and 0
- **Test:** `test_notifications.py::test_a_new_pickup_address_is_told_to_the_borrower_who_needs_it`, passed

## 237. A stranger guesses a password

- **Done:** A stranger typed six wrong passwords for Ana's account. Then Ana signed in from another address.
- **Expected:** The stranger is stopped at the sixth. Ana signs in.
- **Happened:** wrong passwords: [401, 401, 401, 401, 401, 429]; the right one, from the stranger and from Ana's place: [429, 200]
- **Test:** `test_accounts.py::test_wrong_passwords_count_for_the_visitor_who_typed_them`, passed

## 238. A stranger at the door

- **Done:** A stranger typed six wrong passwords for Dee's account at the door, and wrote another made-up address into each request. Then Dee signed in from another place.
- **Expected:** The door replaces the made-up address, so the sixth is refused. Dee signs in.
- **Happened:** answers to the stranger: [401, 401, 401, 401, 401, 429]; answer to Dee elsewhere: 200
- **Test:** `test_container.py::test_a_stranger_at_the_door_cannot_lock_a_member_out`, passed
