# Challenge 3, Multiple Clients, Concurrent Access: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 9a8fcd9bb243. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. 100 people race for one slot

- **Done:** 100 people borrowed the same slot at the same moment, in 1,000 rounds. Python changed threads as often as it could.
- **Expected:** Exactly one Confirmed in every round.
- **Happened:** rounds: 1000; most winners in a round: 1; fewest winners in a round: 1
- **Test:** `test_races.py::test_100_people_race_for_one_slot_1000_times`, passed

## 2. The same race without the lock

- **Done:** The lock was taken out, and the pickup code took 1 ms. 100 people borrowed the same slot, in 20 rounds.
- **Expected:** At least two Confirmed in every round. This shows that the race can catch a double booking.
- **Happened:** rounds: 20; rounds with two or more winners: 20
- **Test:** `test_races.py::test_the_same_race_without_the_lock_is_lost`, passed

## 3. 100 approvals at once

- **Done:** 100 people had asked for one slot, and all 100 requests were approved at the same moment, in 50 rounds. The numbers are the sums over all rounds.
- **Expected:** 1 Confirmed and 99 Declined in every round.
- **Happened:** rounds: 50; confirmed: 50; declined: 4950
- **Test:** `test_races.py::test_100_competing_requests_are_approved_at_once`, passed

## 4. The approvals without the lock

- **Done:** The lock was taken out, and the 100 approvals were repeated until a round had two Confirmed reservations, at most 1,000 times.
- **Expected:** Such a round appears. Its number differs from run to run.
- **Happened:** rounds until two were confirmed: 1
- **Test:** `test_races.py::test_approvals_without_the_lock_can_confirm_two`, passed

## 5. 100 terminals, through real connections

- **Done:** 100 connected terminals raced for a slot of each of 20 items. The numbers are the sums over all 20 slots.
- **Expected:** For each slot one terminal reads Confirmed, and 99 read "The slot is taken".
- **Happened:** slots: 20; confirmed: 20; slot is taken: 1980
- **Test:** `test_server.py::test_100_terminals_race_for_each_of_20_slots`, passed

## 6. The loser reads the next free time

- **Done:** One member had borrowed the drill until 5 PM. Another asked for it until 2:30 PM.
- **Expected:** Refused, with the next free time: 5:30 PM to 6:30 PM.
- **Happened:** the answer: Refused: The slot is taken for part of that time. The next free time is Sat, Jan 9, 2027, 5:30 PM to 6:30 PM.
- **Test:** `test_server.py::test_the_loser_is_shown_the_next_free_time`, passed

## 7. The next free time is the right one

- **Done:** In 200 random calendars, the answer was compared with the result of trying every minute of a day.
- **Expected:** The same answer in all 200, also where no time is free.
- **Happened, in 200 cases:** agreed: 200; a free time existed: 181
- **Test:** `test_next_free.py::test_the_next_free_time_agrees_with_trying_every_minute`, passed

## 8. The owner blocks a date while someone books it

- **Done:** The owner blocked a time at the same moment as someone booked it: 300 rounds against approve, and 300 against borrow.
- **Expected:** Always exactly one of the two, and each side is first at least once.
- **Happened, approve:** the block won: 149; the booking won: 151; neither or both: 0
- **Happened, borrow:** the block won: 150; the booking won: 150; neither or both: 0
- **Test:** `test_races.py::test_a_block_and_a_booking_at_once`, passed

## 9. Handover as the pickup deadline passes

- **Done:** The owner handed the drill over at the same moment as the last minute before the pickup deadline passed, in 500 rounds.
- **Expected:** Fulfilled with one loan, or Expired with none, and both happen.
- **Happened:** Fulfilled: 248, with 248 loans; Expired: 252, with 0 loans
- **Test:** `test_races.py::test_a_handover_as_the_deadline_passes`, passed

## 10. Time spent waiting for the lock counts

- **Done:** Another thread held the drill's lock at 2:29 PM. The owner began the handover and had to wait. The clock moved to 2:30 PM, and the lock was given back.
- **Expected:** Refused, because R-1 is Expired. There is no loan.
- **Happened:** the answer: R-1 is Expired (pickup missed), so it cannot be handed over.
- **Test:** `test_races.py::test_time_spent_waiting_for_the_lock_counts`, passed

## 11. Everything at once

- **Done:** 20 terminals typed 300 random commands each at the same time, on three items, 10 times.
- **Expected:** 60,000 commands are answered, so no thread is stuck. No rule is broken on any of the 30 items, and some of the commands led to loans.
- **Happened:** commands: 60000; items: 30; items with a broken rule: 0; loans: 21
- **Test:** `test_races.py::test_twenty_terminals_type_at_random`, passed

## 12. The three terminals of the page

- **Done:** The real main.py and three copies of client.py were started. The 13 lines that the page shows were typed into them in the order of their numbers.
- **Expected:** Each terminal prints every line as on the page.
- **Happened:** Ana: lines printed as on the page: 14; Ana: lines on the page: 14; Ben: lines printed as on the page: 11; Ben: lines on the page: 11; Cal: lines printed as on the page: 14; Cal: lines on the page: 14
- **Test:** `test_session.py::test_the_three_terminals_on_the_page`, passed

## 13. At least one hour

- **Done:** A booking of 59 minutes was asked for, and one of an hour, for later and for now.
- **Expected:** 59 minutes are refused, and an hour is accepted.
- **Happened:** 59 minutes, for later and for now: refused; an hour for later: Pending; an hour from now: Confirmed
- **Test:** `test_calendar.py::test_a_booking_lasts_at_least_one_hour`, passed

## 14. Damage found after the return

- **Done:** Ana acknowledged the return and then reported damage, before her inspection. After the inspection she reported damage again.
- **Expected:** The first report belongs to Ben's loan. He reads it and answers once, and nobody else sees it. The second belongs to no loan.
- **Happened:** the first report belongs to: L-1; the borrower's account: It was bent before; how it closed: passed inspection; the second report belongs to: None
- **Test:** `test_issues.py::test_damage_found_after_the_return_belongs_to_the_loan_that_just_ended`, passed
