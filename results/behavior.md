# Challenge 2, Many Items, Many People: what was done and what happened

Written by `run.py`. Every value under "Happened" was recorded by the test while it ran.

Code 1e1f5a0b162d. First group begun 2026-12-28 20:39 UTC, last group 2026-12-28 20:39 UTC.
Python 3.13.18, Linux, 4 processors.

## 1. Owner approves a request whose slot has gone

- **Done:** Ben asked for 2 to 5 PM. The owner then blocked 4 to 6 PM and approved the request.
- **Expected:** Declined, slot taken.
- **Happened:** R-1: Declined, slot taken
- **Test:** `test_exceptions.py::test_approving_a_request_whose_slot_has_gone`, passed

## 2. Two people want the same slot

- **Done:** Ben asked for 2 to 5 PM and Cal for 3 to 6 PM. The owner approved Cal's request, R-2.
- **Expected:** R-2 is Confirmed. Ben's request, R-1, is Declined: slot taken.
- **Happened:** R-1: Declined, slot taken; R-2, approved: Confirmed
- **Test:** `test_exceptions.py::test_two_people_want_the_same_slot`, passed

## 3. Owner never answers a request

- **Done:** 24 hours passed without an answer.
- **Expected:** Expired, approval timed out.
- **Happened:** R-1: Expired, approval timed out
- **Test:** `test_exceptions.py::test_the_owner_never_answers_a_request`, passed

## 4. Borrow now while overdue or awaiting inspection

- **Done:** Cal tried to borrow the drill now, first while Ben's loan was overdue, then while the drill was awaiting inspection.
- **Expected:** Both are refused: not ready. Nothing is changed.
- **Happened:** the answer while overdue: EQ-1001 is not ready: it is on loan.; the answer while awaiting inspection: EQ-1001 is not ready: it is Awaiting inspection.
- **Test:** `test_exceptions.py::test_borrow_now_while_overdue_or_awaiting_inspection`, passed

## 5. Borrower never collects

- **Done:** The pickup deadline of Ben's reservation passed. Then Cal borrowed the drill in the same slot.
- **Expected:** Expired, pickup missed, and the slot can be taken by someone else.
- **Happened:** R-1: Expired, pickup missed; R-3, by another member: Confirmed
- **Test:** `test_exceptions.py::test_the_borrower_never_collects`, passed

## 6. Owner cancels a confirmed reservation

- **Done:** The owner tried to block the time of Ben's Confirmed reservation, and then cancelled it. Cal asked for the slot, and then the owner blocked it.
- **Expected:** The block is refused before. After the cancellation, by the owner, the slot can be requested and also blocked.
- **Happened:** the answer to a block before: R-1 is Confirmed for that time, so the owner cannot block it.; R-1: Cancelled, cancelled by owner; R-3, a new request: Pending; the block after: B-1 added
- **Test:** `test_exceptions.py::test_the_owner_cancels_and_frees_or_blocks_the_slot`, passed

## 7. Item comes back late

- **Done:** The clock moved to one minute before the due time, then to the due time. Then the borrower said that the drill is back.
- **Expected:** One minute before: nothing. At the due time: overdue, and the next reservation is at risk, with no record changed. After "it is back" the risk is gone.
- **Happened:** one minute before: overdue no, nothing at risk; at the due time: overdue yes, R-2 at risk: EQ-1001 has not come back on time; after "it is back": overdue no, nothing at risk
- **Test:** `test_exceptions.py::test_an_item_that_comes_back_late`, passed

## 8. Still not ready for the next borrower

- **Done:** The drill was on loan, awaiting inspection, in Maintenance or Missing when the next reservation began. The owner tried to hand it over, and then the pickup deadline passed.
- **Expected:** The handover is refused. At the deadline: Cancelled, item not ready.
- **Happened, on loan:** the answer to a handover: EQ-1001 is not ready: it is on loan.; R-2 at the deadline: Cancelled, item not ready
- **Happened, awaiting inspection:** the answer to a handover: EQ-1001 is not ready: it is Awaiting inspection.; R-2 at the deadline: Cancelled, item not ready
- **Happened, maintenance:** the answer to a handover: EQ-1001 is not ready: it is Maintenance.; R-2 at the deadline: Cancelled, item not ready
- **Happened, missing:** the answer to a handover: EQ-1001 is not ready: it is on loan.; R-2 at the deadline: Cancelled, item not ready
- **Test:** `test_exceptions.py::test_an_item_that_is_still_not_ready_for_the_next_borrower`, passed

## 9. Damaged while on loan

- **Done:** The owner or the borrower reported damage during the loan. Cal asked for the drill, and the owner tried to approve an older request. The drill came back, failed the inspection, was repaired and passed.
- **Expected:** The issue is saved, and the states of item and loan stay. The next borrower is at risk, and the request and the approval are refused. After the failed inspection the drill is in Maintenance, and the issue closes when it passes.
- **Happened, by the owner:** after the report: item In service, loan Active, damage issue open; next borrower: R-2 at risk: EQ-1001 has an open damage report; the answer to a request: EQ-1001 has an open damage report and takes no new reservations.; the answer to an approval: EQ-1001 has an open damage report and takes no new reservations.; after a failed inspection: item Maintenance, damage issue open; after the repair: item In service, damage issue passed inspection
- **Happened, by the borrower:** after the report: item In service, loan Active, damage issue open; next borrower: R-2 at risk: EQ-1001 has an open damage report; the answer to a request: EQ-1001 has an open damage report and takes no new reservations.; the answer to an approval: EQ-1001 has an open damage report and takes no new reservations.; after a failed inspection: item Maintenance, damage issue open; after the repair: item In service, damage issue passed inspection
- **Test:** `test_exceptions.py::test_an_item_damaged_while_on_loan`, passed

## 10. Fault found while not on loan

- **Done:** The owner found a fault while the drill was in the shed, and used maintenance or damage. Cal tried both ways of borrowing.
- **Expected:** The drill is in Maintenance, and both ways are refused.
- **Happened, with maintenance:** item: Maintenance; the answer to a request: EQ-1001 is Maintenance and takes no requests.; the answer to borrow now: EQ-1001 is not ready: it is Maintenance.
- **Happened, with damage:** item: Maintenance; the answer to a request: EQ-1001 is Maintenance and takes no requests.; the answer to borrow now: EQ-1001 is not ready: it is Maintenance.
- **Test:** `test_exceptions.py::test_a_fault_found_while_the_item_is_not_on_loan`, passed

## 11. Item is lost, not on loan

- **Done:** The owner reported the drill missing from each of three states, and then confirmed the loss.
- **Expected:** Missing, then Retired.
- **Happened, from In service:** item before: In service; after the report: Missing; after the owner confirmed: Retired, loss issue closed: the loss was confirmed
- **Happened, from Maintenance:** item before: Maintenance; after the report: Missing; after the owner confirmed: Retired, loss issue closed: the loss was confirmed
- **Happened, from Awaiting inspection:** item before: Awaiting inspection; after the report: Missing; after the owner confirmed: Retired, loss issue closed: the loss was confirmed
- **Test:** `test_exceptions.py::test_a_lost_item_that_was_not_on_loan`, passed

## 12. Item is lost, on loan

- **Done:** The owner or the borrower reported the drill missing during the loan. Then the owner confirmed the loss.
- **Expected:** Missing, and the loan stays open. Then the loan is Lost, the drill is Retired, and the next reservation is Cancelled: item unavailable.
- **Happened, by the owner:** after the report: item Missing, loan Active; after the owner confirmed: item Retired, loan Lost; R-2: Cancelled, item unavailable
- **Happened, by the borrower:** after the report: item Missing, loan Active; after the owner confirmed: item Retired, loan Lost; R-2: Cancelled, item unavailable
- **Test:** `test_exceptions.py::test_a_lost_item_that_was_on_loan`, passed

## 13. Request pending when the item leaves service

- **Done:** A request was Pending when the owner used maintenance, missing or retire.
- **Expected:** Declined, item unavailable.
- **Happened, maintenance:** item: Maintenance; R-1: Declined, item unavailable
- **Happened, missing:** item: Missing; R-1: Declined, item unavailable
- **Happened, retire:** item: Retired; R-1: Declined, item unavailable
- **Test:** `test_exceptions.py::test_a_request_is_pending_when_the_item_leaves_service`, passed

## 14. Owner and borrower disagree about a return

- **Done:** The borrower said the drill is back, and the owner disputed it. Both gave their account. Cal asked for the drill, the owner tried three ways to end the loan, and the operator settled it, once as back and once as lost.
- **Expected:** Both accounts are saved. The request and the owner's three tries are refused. The operator can end it both ways: Returned, or Lost with the drill Retired.
- **Happened, settled as back:** both accounts: owner: The porch is empty, borrower: I left it on the porch; after the dispute: item Missing, loan Disputed; the answer to a request: EQ-1001 is Missing and takes no requests.; the answer to mark_found: L-1 is Disputed, so it cannot be acknowledged as returned.; the answer to confirm_loss: L-1 is Disputed, so it cannot be confirmed as lost.; the answer to acknowledge_return: L-1 is Disputed, so it cannot be acknowledged as returned.; after the operator: item Awaiting inspection, loan Returned
- **Happened, settled as lost:** both accounts: owner: The porch is empty, borrower: I left it on the porch; after the dispute: item Missing, loan Disputed; the answer to a request: EQ-1001 is Missing and takes no requests.; the answer to mark_found: L-1 is Disputed, so it cannot be acknowledged as returned.; the answer to confirm_loss: L-1 is Disputed, so it cannot be confirmed as lost.; the answer to acknowledge_return: L-1 is Disputed, so it cannot be acknowledged as returned.; after the operator: item Retired, loan Lost
- **Test:** `test_exceptions.py::test_owner_and_borrower_disagree_about_a_return`, passed

## 15. Owner never answers "it is back"

- **Done:** The borrower said the drill is back. The clock moved to one minute before 48 hours, then to 48 hours.
- **Expected:** One minute before: still Return claimed. At 48 hours: Disputed, the drill is Missing, and the operator can see the loan.
- **Happened:** one minute before 48 hours: loan Return claimed, item In service; at 48 hours: loan Disputed, item Missing; operator sees the loan: yes
- **Test:** `test_exceptions.py::test_the_owner_never_answers_it_is_back`, passed

## 16. Owner tries to delete an item on loan

- **Done:** The owner tried to retire the drill during a loan.
- **Expected:** Refused, and nothing is changed.
- **Happened:** the answer to retire: EQ-1001 is on loan, so it cannot be retired.
- **Test:** `test_exceptions.py::test_an_item_on_loan_cannot_be_removed`, passed

## 17. Who may do each step

- **Done:** Each of 30 steps was tried by the owner, the borrower, another member and the operator, in a situation in which the step is possible.
- **Expected:** 36 allowed, 84 refused, and no refusal changes anything.
- **Happened, in 120 cases:** allowed: 36; refused: 84; refusals that changed something: 0
- **Test:** `test_people.py::test_who_may_do_each_step`, passed

## 18. Who sees the code and the address

- **Done:** Ben had a Confirmed reservation for Ana's drill. Ana, Ben, Cal and the operator each looked at everything they can print.
- **Expected:** Only Ben sees the pickup code and the exact address.
- **Happened:** sees the code: Ben; sees the address: Ben
- **Test:** `test_console.py::test_only_the_borrower_sees_the_code_and_the_address`, passed

## 19. Five wrong codes

- **Done:** The owner typed a wrong pickup code five times, then the old code, then the new one.
- **Expected:** The fifth wrong code replaces the code, and the count starts again. The old code is refused, and the new one works.
- **Happened:** code before: 4821; tries counted after the fifth: 0; code after: 4823; the old code: That is not the pickup code.; the new code: R-1 is Fulfilled
- **Test:** `test_issues.py::test_the_fifth_wrong_code_replaces_the_code`, passed

## 20. Random steps

- **Done:** 200 runs of 200 random commands on one item, with the clock running.
- **Expected:** Never two open loans, never an impossible pair of states, and never an open dispute without a Disputed loan.
- **Happened, in 200 cases:** steps: 40,000; steps refused: 32,867; steps with two open loans: 0; impossible pairs: 0; disputes without a disputed loan: 0
- **Test:** `test_deadlines.py::test_random_steps_never_break_a_rule`, passed

## 21. The sessions of the page

- **Done:** The lines that the page shows after > were typed into the real program, started with --demo. For the second session, the nine lines that the page says to type first came before them.
- **Expected:** Every printed line is as on the page, and no line differs.
- **Happened, session-1:** lines typed: 29; lines printed as on the page: 61; lines that differ: 0
- **Happened, session-2:** lines typed: 19; lines printed as on the page: 20; lines that differ: 0
- **Test:** `test_session.py::test_the_session_on_the_page`, passed

## 22. At least one hour

- **Done:** A booking of 59 minutes was asked for, and one of an hour, for later and for now.
- **Expected:** 59 minutes are refused, and an hour is accepted.
- **Happened:** 59 minutes, for later and for now: refused; an hour for later: Pending; an hour from now: Confirmed
- **Test:** `test_calendar.py::test_a_booking_lasts_at_least_one_hour`, passed

## 23. Damage found after the return

- **Done:** Ana acknowledged the return and then reported damage, before her inspection. After the inspection she reported damage again.
- **Expected:** The first report belongs to Ben's loan. He reads it and answers once, and nobody else sees it. The second belongs to no loan.
- **Happened:** the first report belongs to: L-1; the borrower's account: It was bent before; how it closed: passed inspection; the second report belongs to: None
- **Test:** `test_issues.py::test_damage_found_after_the_return_belongs_to_the_loan_that_just_ended`, passed
