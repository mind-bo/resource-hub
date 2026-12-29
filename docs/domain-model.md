# ResourceHub domain model

Updated December 28, 2026.

This is the exact vocabulary, records and rules behind the [product requirements](prd.md). It says what the product must know and do, not how it is stored or built.

## The model at a glance

![Domain model · 0..n means none or many, 0..1 means none or one](images/domain-model-overview.png)

*Domain model · 0..n means none or many, 0..1 means none or one*

The large box matters most for later design. An item’s availability, reservations and loans affect each other, so two changes to the same item are never decided at the same time. Changes to different items don’t affect each other.

There is one exception: the limit of three open borrowings per member (FR-18) counts across items, so it needs its own check. The product keeps one count of open borrowings per member. A place is claimed before a reservation is confirmed, and given back if confirming fails, the reservation ends without a loan, or the loan closes.

## Shared words

Use these words the same way in the product, the code and conversations.

| Term | Meaning |
| --- | --- |
| Member | A person with an account. The same member can be an owner and a borrower |
| Owner | The member an item belongs to |
| Borrower | The member who made a reservation |
| Operator | A person outside the loan who settles disputed or unanswered returns |
| Item | One physical unit of equipment |
| Window | A period when the owner allows the item to be out |
| Owner block | A period the owner keeps for themselves |
| Inspection buffer | The 30 minutes after a reservation ends, kept for the inspection |
| Blocked period | A Confirmed or Fulfilled reservation’s start until its end plus the buffer |
| Available | The time asked for is inside one window, outside owner blocks and clear of other blocked periods |
| Ready | The item is In service and has no open loan |
| Open to requests | The item is In service or Awaiting inspection, not paused, and has no open damage report |
| Open loan | A loan that is Active, Return claimed or Disputed |
| Open borrowing | A Confirmed reservation or an open loan. Once collected, a reservation and its loan count as one |
| Overdue | The loan is Active and its due time has passed |
| At risk | A confirmed reservation whose item may not be ready in time |

Available is about time, and ready is about the item. Borrow now needs both, plus an item that is open to requests. A request for later needs the item to be available and open to requests.

## Records

Every record has its own ID that never changes.

Every request to change something carries a request key. The key and the first result are kept with the item, so a repeated request always gets the same answer (BR-11).

### Member

| Field | Values and notes |
| --- | --- |
| Name, email | Email is unique and used to sign in |
| Password | Never stored in readable form |
| General area | Shown to others |
| Profile | Free text |
| Account status | Active or closed |

### Item

| Field | Values and notes |
| --- | --- |
| Display code | Unique, such as EQ-1001 |
| Owner | One member, never changes |
| Name, category, description | Category comes from a fixed list |
| Accessories | List of parts that go with the item |
| Condition notes | Current condition in words |
| General area | Shown in search |
| Pickup address | Private until a reservation is confirmed. The borrower sees it until the loan is closed |
| Time zone | Used for all of the item’s times |
| State | In service, Awaiting inspection, Maintenance, Missing or Retired |
| Paused | Yes or no |
| Borrow now | On or off |

### Availability period

| Field | Values and notes |
| --- | --- |
| Item | The item it applies to |
| Kind | Window or owner block |
| Start, end | End is after start. A weekly repeat creates one period per week |

### Reservation

| Field | Values and notes |
| --- | --- |
| Item, borrower | The borrower is never the item’s owner |
| Kind | Borrow now or book for later |
| Start, end | Chosen by the borrower, at least one hour apart (BR-06). Borrow now starts immediately |
| Blocked until | End plus the inspection buffer, or earlier once an early return passes inspection |
| Approval deadline | Book for later only: 24 hours after the request or the start, whichever is first |
| Pickup deadline | 30 minutes after the start |
| Pickup code | Single use, created on confirmation |
| Wrong code tries | Counted for the current code. At five the code is replaced and the count starts again |
| State | Pending, Confirmed, Fulfilled, Declined, Cancelled or Expired |
| Reason it ended | Withdrawn, cancelled by owner, cancelled by borrower, item not ready, item unavailable, declined, slot taken, approval timed out or pickup missed |

### Loan

| Field | Values and notes |
| --- | --- |
| Reservation | The one reservation that started it. Gives the borrower |
| Item | The reserved item, always the same as the reservation’s. An item has at most one open loan (BR-05) |
| Picked up at | When the handover was confirmed |
| Due at | The reservation’s end |
| Return claimed at | When the borrower said the item is back, if they did |
| Closed at | When the return was acknowledged or settled, or the loss confirmed |
| State | Active, Return claimed, Disputed, Returned or Lost |

### Condition check

| Field | Values and notes |
| --- | --- |
| Item, loan | The loan is empty for a check after a repair |
| When | At pickup, at return, or after a repair or recovery |
| Accessories, notes | What was present and what was noticed |
| Result | Passed or failed. A check at pickup only records the condition |

### Issue

| Field | Values and notes |
| --- | --- |
| Item, loan | The loan is empty if the item was not on loan. Damage found after a return and before its inspection belongs to the loan that just ended |
| Type | Damage, loss or dispute |
| Accounts | What the owner said and what the borrower said. Each side writes its own once, and cannot change it |
| Status | Open or settled |
| Outcome | How it ended, and who settled it |

A damage issue closes when the item next passes an inspection or is retired. No operator decides about damage. A loss closes when the item is found or the loss is confirmed. A dispute closes when the operator settles it.

### Notification and activity entry

| Record | Fields |
| --- | --- |
| Notification | Who it is for, type, the record it is about, when it was sent, read or unread |
| Activity entry | Who acted (a member, an operator or the product), what they did, to which record, and when |

Notifications are kept for good and are not rebuilt from events. They include reminders, which are not events, and they remember what has been read.

## How the records move together

![One loan across the records, step by step](images/domain-model-one-loan.png)

*One loan across the records, step by step*

Handover, return and inspection each change more than one record. Those changes happen together or not at all.

Only some combinations of item state and loan state are possible. Anything else is an error the product must never reach:

| Item state | No open loan | Active | Return claimed | Disputed |
| --- | --- | --- | --- | --- |
| In service | Yes (ready) | Yes | Yes | No |
| Awaiting inspection | Yes | No | No | No |
| Maintenance | Yes | No | No | No |
| Missing | Yes | Yes | Yes | Yes |
| Retired | Yes | No | No | No |

## State changes

These tables list every allowed change, matching the state diagrams in the product requirements. Any change not listed is refused. “Product” means it happens on its own.

A deadline takes effect the moment it passes, even if the product records the change a little later. A reservation past its deadline can’t be approved or collected, and no longer blocks its slot.

### Reservation

| From | Action | Who | Allowed when | To |
| --- | --- | --- | --- | --- |
| New | Request for later | Borrower | Not the owner; item is open to requests; time is available | Pending |
| New | Borrow now | Borrower | As above, and borrow now is on, the item is ready and the member is under the limit | Confirmed |
| Pending | Approve | Owner | Before the approval deadline; item is in service or awaiting inspection with no open damage report; time is still available; member is under the limit | Confirmed |
| Pending | Approve | Owner | The time is no longer available | Declined: slot taken |
| Pending | Decline | Owner | Always | Declined: declined |
| Pending | Another reservation is confirmed | Product | The two blocked periods would overlap | Declined: slot taken |
| Pending | Item leaves service | Product | Item goes to Maintenance, Missing or Retired | Declined: item unavailable |
| Pending | Withdraw | Borrower | Always | Cancelled: withdrawn |
| Pending | Approval deadline passes | Product | Always | Expired: approval timed out |
| Confirmed | Hand over | Owner | Correct code; between the start and the pickup deadline; item is ready | Fulfilled |
| Confirmed | Cancel | Owner or borrower | Before the handover | Cancelled: by owner or by borrower |
| Confirmed | Item is retired | Product | Always | Cancelled: item unavailable |
| Confirmed | Pickup deadline passes | Product | Item is ready | Expired: pickup missed |
| Confirmed | Pickup deadline passes | Product | Item is not ready | Cancelled: item not ready |

### Loan

| From | Action | Who | Allowed when | To |
| --- | --- | --- | --- | --- |
| New | Hand over | Owner | Same as the reservation’s handover | Active |
| Active | Acknowledge the return | Owner | Always | Returned |
| Active | Say it is back | Borrower | Always | Return claimed |
| Active | Confirm the loss | Owner | Item is Missing | Lost |
| Return claimed | Acknowledge the return | Owner | Always | Returned |
| Return claimed | Disagree | Owner | Always | Disputed |
| Return claimed | 48 hours pass | Product | Owner has not answered | Disputed |
| Disputed | Settle: it came back | Operator | Always | Returned |
| Disputed | Settle: it did not | Operator | Always | Lost |

A disputed loan stays open until the operator can say which of the two happened.

### Item

| From | Action | Who | Allowed when | To |
| --- | --- | --- | --- | --- |
| New | List | Owner | Always | In service |
| In service | Loan is returned | Product | Loan becomes Returned | Awaiting inspection |
| In service | Send to maintenance | Owner | No open loan | Maintenance |
| In service | Report missing | Owner, or the borrower during a loan | Always | Missing |
| In service | Return is disputed | Product | Loan becomes Disputed | Missing |
| In service | Retire | Owner | No open loan | Retired |
| Awaiting inspection | Pass | Owner | Always | In service |
| Awaiting inspection | Fail | Owner | Always | Maintenance |
| Awaiting inspection | Report missing | Owner | Always | Missing |
| Maintenance | Mark as repaired | Owner | Always | Awaiting inspection |
| Maintenance | Beyond repair | Owner | Always | Retired |
| Maintenance | Report missing | Owner | Always | Missing |
| Missing | Found | Owner, or the operator for a dispute | Item is back with the owner. Closes any open loan as Returned | Awaiting inspection |
| Missing | Confirm the loss | Owner, or the operator for a dispute | No open loan, or the loan is Active or Disputed, which closes it as Lost | Retired |

Reporting damage during a loan opens an issue but does not change the item’s state. The inspection after the return decides that.

## Events

An event is a fact that has already happened. Each one adds an activity entry, and most tell someone.

| Event | When | Who is told |
| --- | --- | --- |
| Item listed, edited, paused or retired | Owner changes the item, or it is retired as lost or beyond repair | Borrowers whose reservation is cancelled. After a new pickup address, the borrowers with a confirmed reservation or an open loan |
| Availability changed | Owner changes windows or blocks | Nobody |
| Reservation requested | Pending is created | Owner |
| Reservation confirmed | Approved, or borrowed now | Borrower, and the owner for borrow now |
| Reservation declined | Declined for any reason | Borrower |
| Reservation cancelled | Cancelled for any reason | The other side; the borrower if the product cancelled it |
| Reservation expired | A deadline passes | Borrower, and the owner for a missed pickup |
| Loan started | Handover is confirmed | Owner and borrower |
| Return claimed | Borrower says it is back | Owner |
| Return disputed | Owner disagrees or doesn’t answer | Owner and borrower |
| Loan returned | Return is acknowledged or settled | Owner and borrower |
| Loan lost | Loss is confirmed | Owner and borrower |
| Item inspected | Check passes or fails | Nobody |
| Item sent to maintenance | Owner sends it without an inspection | Nobody |
| Item repaired | Owner marks it as repaired | Nobody |
| Item reported missing | Owner or borrower reports it | Nobody. The issue it opens tells them |
| Item found | The item is back with the owner | Nobody. Settling the issue tells them |
| Issue reported or settled | Issue opens or closes | Owner, and the borrower of the loan it belongs to |

Reminders are not events, because nothing has changed. They appear in the app as notifications and also go by email. They are sent when a time is reached: pickup is near, return is due soon, a loan is overdue, a return has gone 24 hours without an answer, or the next reservation is at risk.

## Where each rule lives

All 18 business rules have a home in the model.

| Kept by | Rules |
| --- | --- |
| Item | BR-01, BR-02, BR-10, BR-13, BR-16 |
| Availability period | BR-06, BR-15 |
| Reservation | BR-03, BR-04, BR-08 |
| Loan | BR-05, BR-07, BR-09 |
| Every action | BR-11, BR-12, BR-14, BR-17, BR-18 |
