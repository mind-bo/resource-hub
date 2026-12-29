# Challenge 0, One Item, One Borrower: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 5e4f45624851. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. Every command in every situation

- **Done:** Each of the 21 commands was given in each of the 16 situations.
- **Expected:** 61 allowed, 275 refused, and no refusal changes anything.
- **Happened, in 336 cases:** allowed: 61; refused: 275; refusals that changed something: 0
- **Test:** `test_desk.py::test_every_command_in_every_situation`, passed

## 2. Every step of a reservation

- **Done:** Each of the 29 actions was tried in each of the 6 states.
- **Expected:** 12 allowed, 162 refused.
- **Happened, in 174 cases:** allowed: 12; refused: 162
- **Test:** `test_models.py::test_reservation`, passed

## 3. Every step of a loan

- **Done:** Each of the 6 actions was tried in each of the 5 states.
- **Expected:** 7 allowed, 23 refused.
- **Happened, in 30 cases:** allowed: 7; refused: 23
- **Test:** `test_models.py::test_loan`, passed

## 4. Every step of an item

- **Done:** Each of the 8 actions was tried in each of the 5 states.
- **Expected:** 12 allowed, 28 refused.
- **Happened, in 40 cases:** allowed: 12; refused: 28
- **Test:** `test_models.py::test_item`, passed

## 5. Item and loan together

- **Done:** Every allowed command was followed from a new desk, and each of the 20 pairs of item state and loan state was looked for.
- **Expected:** 10 pairs are reached: those marked Yes in the table, and no other.
- **Happened, in 20 cases:** pairs reached: 10
- **Test:** `test_desk.py::test_only_possible_combinations_are_reached`, passed

## 6. Nobody approves

- **Done:** The drill was requested. The clock moved to one minute before the approval deadline, then to the deadline, and the owner approved.
- **Expected:** Pending, then Expired, and the approval is refused: approval timed out.
- **Happened:** one minute before: Pending; at the deadline: Expired; answer to approve: R-1 is Expired (approval timed out), so it cannot be approved.
- **Test:** `test_deadlines.py::test_approval_times_out_at_the_deadline`, passed

## 7. Nobody collects

- **Done:** The request was approved. The clock moved to the pickup deadline, then the owner entered the right code.
- **Expected:** The handover is refused, and the reason noted is: pickup missed.
- **Happened:** answer to the code: R-1 is Expired (pickup missed), so it cannot be handed over.; reason noted: pickup missed
- **Test:** `test_deadlines.py::test_pickup_missed_when_the_item_is_ready`, passed

## 8. No answer for 48 hours

- **Done:** The borrower said the drill is back. The clock moved to one minute before 48 hours, then to 48 hours.
- **Expected:** Return claimed, then Disputed, and the item is Missing.
- **Happened:** one minute before: loan Return claimed, item In service; at 48 hours: loan Disputed, item Missing
- **Test:** `test_deadlines.py::test_no_answer_for_48_hours_disputes_the_return`, passed

## 9. Random steps

- **Done:** 200 runs of 200 random commands, with random waits between them.
- **Expected:** Never two open loans, and never an impossible pair of item and loan.
- **Happened, in 200 cases:** steps: 40,000; steps refused: 39,174; steps with two open loans: 0; impossible pairs: 0
- **Test:** `test_deadlines.py::test_random_steps_never_break_a_rule`, passed

## 10. The sessions of the page

- **Done:** The lines that the page shows after > were typed into the real program, started with --demo.
- **Expected:** Every printed line is as on the page, and no line differs.
- **Happened, session-1:** lines typed: 14; lines printed as on the page: 30; lines that differ: 0
- **Happened, session-2:** lines typed: 8; lines printed as on the page: 13; lines that differ: 0
- **Test:** `test_session.py::test_the_session_on_the_page`, passed

## 11. At least one hour

- **Done:** A booking of 59 minutes was asked for, and one of an hour, for later and for now.
- **Expected:** 59 minutes are refused and leave nothing behind. An hour is accepted.
- **Happened, 59-False:** refused: A booking lasts at least one hour., A booking lasts at least one hour.
- **Happened, 60-True:** Book for later: Pending; Borrow now: Confirmed
- **Test:** `test_desk.py::test_a_booking_lasts_at_least_one_hour`, passed
