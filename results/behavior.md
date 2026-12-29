# Challenge 1, Many Items, One Borrower: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 68769888d7ca. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. The worked example of the PRD

- **Done:** The drill is open from 9 AM to 6:30 PM and has one Confirmed reservation from 2 to 5 PM. Each of seven requests was made on a new desk of its own, and approved if it was accepted.
- **Expected:** 9 to 12, 9 to 1, 9 to 1:30 and 5:30 to 6:30 are Confirmed. 9 to 1:31, 9 to 3 and 3 to 4 are refused: the slot is taken.
- **Happened, 9:00 to 12:00:** answer: Confirmed
- **Happened, 9:00 to 13:00:** answer: Confirmed
- **Happened, 9:00 to 13:30:** answer: Confirmed
- **Happened, 9:00 to 13:31:** answer: The slot is taken: R-1 blocks part of that time.
- **Happened, 9:00 to 15:00:** answer: The slot is taken: R-1 blocks part of that time.
- **Happened, 15:00 to 16:00:** answer: The slot is taken: R-1 blocks part of that time.
- **Happened, 17:30 to 18:30:** answer: Confirmed
- **Test:** `test_calendar.py::test_worked_example`, passed

## 2. Two requests for one slot

- **Done:** Four requests waited for one Saturday, two of them for overlapping times. The owner approved the one from 1 to 3 PM.
- **Expected:** It is Confirmed, the one from 2 to 5 PM is Declined: slot taken, and the other two still wait.
- **Happened:** 2 to 5 PM: Declined, slot taken; 1 to 3 PM, approved: Confirmed; 5:29 to 6:29 PM: Pending; 9 AM to noon: Pending
- **Test:** `test_calendar.py::test_pending_requests_do_not_hold_the_slot`, passed

## 3. Random bookings

- **Done:** 100 runs of 100 random requests, mixed with approvals, cancellations and owner blocks. A calendar on paper, which counts minutes, answered each request too.
- **Expected:** Desk and paper always agree, and no minute is blocked twice.
- **Happened, in 100 cases:** requests: 10,000; accepted: 1,829; answers that differ from the paper: 0; minutes blocked twice: 0
- **Test:** `test_calendar.py::test_random_bookings_never_overlap`, passed

## 4. Random loans

- **Done:** 200 runs of up to 200 random steps, with the clock running: whole loans, late and early returns, and changes to the calendar.
- **Expected:** No minute is blocked twice, and every promised period keeps its window.
- **Happened, in 200 cases:** steps: 39,677; steps refused: 23,340; minutes blocked twice: 0; promises without a window: 0
- **Test:** `test_calendar.py::test_random_loans_keep_every_calendar_rule`, passed

## 5. The owner blocks a booked time

- **Done:** The owner added a block beside the Confirmed reservation from 2 to 5 PM, or over a part of it. After a refusal the owner cancelled the reservation and added the same block again.
- **Expected:** A block that only touches the reservation is added. One that covers a minute of it is refused, and added after the cancellation.
- **Happened, 13:00 to 14:00:** answer: B-1 added
- **Happened, 13:00 to 14:01:** answer: R-1 is Confirmed for that time, so the owner cannot block it.; answer after the cancellation: B-1 added
- **Happened, 16:59 to 18:00:** answer: R-1 is Confirmed for that time, so the owner cannot block it.; answer after the cancellation: B-1 added
- **Happened, 17:00 to 18:00:** answer: B-1 added
- **Test:** `test_calendar.py::test_a_block_cannot_override_a_confirmed_reservation`, passed

## 6. The clocks change

- **Done:** The owner opened 11 Saturdays from 9 AM to 6 PM, from January 9 to March 20. The clocks change on March 14.
- **Expected:** All 11 windows are 9 AM to 6 PM in Detroit. In UTC the last one is an hour earlier than the others.
- **Happened:** local hours: 09:00 to 18:00; UTC hours: 13:00 to 22:00 and 14:00 to 23:00
- **Test:** `test_calendar.py::test_weekly_repeat_keeps_the_local_time_when_the_clocks_change`, passed

## 7. Items apart

- **Done:** 100 runs of 300 random commands, mixed for three items. Then each item was given only its own commands again, in a new catalog.
- **Expected:** The records of each item are identical both times.
- **Happened, in 100 cases:** commands: 30,000; items whose records differ: 0
- **Test:** `test_catalog.py::test_items_never_affect_each_other`, passed

## 8. Every command in every situation

- **Done:** Each of the 21 commands was given in each of the 16 situations.
- **Expected:** 64 allowed, 272 refused, and no refusal changes anything.
- **Happened, in 336 cases:** allowed: 64; refused: 272; refusals that changed something: 0
- **Test:** `test_desk.py::test_every_command_in_every_situation`, passed

## 9. The session of the page

- **Done:** The lines that the page shows after > were typed into the real program, started with --demo.
- **Expected:** Every printed line is as on the page, and no line differs.
- **Happened, session-1:** lines typed: 19; lines printed as on the page: 40; lines that differ: 0
- **Test:** `test_session.py::test_the_session_on_the_page`, passed

## 10. At least one hour

- **Done:** A booking of 59 minutes was asked for, and one of an hour, for later and for now.
- **Expected:** 59 minutes are refused, and an hour is accepted.
- **Happened:** 59 minutes, for later and for now: refused; an hour for later: Pending; an hour from now: Confirmed
- **Test:** `test_calendar.py::test_a_booking_lasts_at_least_one_hour`, passed
