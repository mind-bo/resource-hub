# ResourceHub product requirements

Written December 23, 2026. Updated December 28, 2026.

## Overview

ResourceHub is a web app where neighbors lend and borrow equipment. Its central promise: **the same item is never promised to two people at the same time**.

**Problem.** You need a power drill for two hours to put together some furniture. Buying one makes little sense when a neighbor owns one that sits unused. Borrowing is hard to arrange, though, without knowing who has what, when it is free and whether it will come back.

**Solution.** Members list what they own and when it can be out. Others find it, reserve it, collect it in person and bring it back, and both sides can see where things stand at every step.

| Characteristic | Definition |
| --- | --- |
| Type | Peer-to-peer equipment sharing |
| For | Individuals, students, hobbyists and local communities |
| Who owns the equipment | Individual members |
| Ways to borrow | Borrow now, or book for later |
| Handover | In person, both ways |
| Cost | Free community lending |
| Platform | Responsive web app, open to the public |

Typical categories are power tools, camping and outdoor gear, photography, electronic test instruments, gardening, sports, and hobby or maker equipment. The rules are the same for all of them.

### Goals

1. A borrower can go from search to a confirmed reservation without contacting the owner outside the app.
2. An owner always knows who has their item, when it is due and what condition it was in.
3. No item is ever double-booked, however many people are using the product.
4. When something goes wrong, such as a late return, damage or an outage, the product says what happens next.

The product is built through 21 numbered challenges. Completing Challenge 18 delivers everything in this document.

## Users and scope

![Roles and what each one can do](images/prd-roles.png)

*Roles and what each one can do*

A member can never borrow their own equipment. There is no administrator screen; a return that is disputed or unanswered is settled by an operator behind the scenes. Reports of damage are not: the item’s next passed inspection closes them.

### User stories

- As a borrower, I want to see what is free at the time I need it, so I don’t waste a request.
- As a borrower, I want an instant answer when I need something now, so I can go and collect it.
- As an owner, I want to approve future bookings, so I stay in control of my things.
- As an owner, I want to block dates for myself, so lending never gets in my way.
- As an owner, I want each return inspected before the next loan, so damage is traced to the right loan.
- As the next borrower, I want to be warned if the item is late, so I can make other plans.

### In scope

- Accounts, sign-in and profiles
- Equipment listings in many locations, with an availability calendar
- Borrow now, book for later, and owner approval
- Pickup and return confirmation, overdue tracking, inspection and repair
- In-app notifications, email reminders and activity history
- A public demo with sample data

### Out of scope

- Payments, deposits, insurance, penalties and dynamic pricing
- Identity verification and legal dispute resolution
- Delivery, lockers and commercial vendors
- Live chat and recommendations

## Product lifecycle

An item goes round one loop: listed, found, reserved, collected, returned, inspected, and lent again. Repaired items go back through inspection, never straight back to lending.

![Product lifecycle, from sign-up to the next loan](images/prd-lifecycle.png)

*Product lifecycle, from sign-up to the next loan*

### Listing an item

Each physical unit is listed on its own. An owner with three identical drills lists three items.

| Property | Example |
| --- | --- |
| Display code | EQ-1001 |
| Name and category | Cordless power drill, Power tools |
| Owner | Member 101 |
| Area | Ann Arbor, MI |
| Time zone | Eastern Time |
| Description | Cordless drill with carrying case |
| Accessories | Two batteries and a charger |
| Condition notes | Good |
| Availability | Sat, Jan 9, 2027, 9 AM–6 PM |
| Borrow now | On |
| Pickup address | Private until a reservation is confirmed. The borrower sees it until the loan is closed |

Search and listings show only a general area. The exact pickup address appears to a borrower once their reservation is confirmed, and stays visible to them until the loan is closed, so they know where to bring the item back. If the owner changes it in the meantime, that borrower gets a notice.

### Setting availability

Owners can:

- Add dated windows when the item can be out, once or repeating weekly.
- Block dates for personal use.
- Turn borrow now on or off.
- Pause a listing, which stops new requests and leaves confirmed ones alone.
- Send an item to maintenance, or retire it for good.

A borrowing period lasts at least one hour and must fit inside a single window. An owner happy to lend a tent for a weekend therefore publishes one long window, such as Friday 5 PM to Sunday 8 PM.

### Searching

Borrowers filter by name, category, area, pickup and return time, or “available now”. If their time is taken, the item page shows the next free slot. Search may be a few seconds out of date, so availability is always checked again when a reservation is confirmed.

## What the product keeps track of

An item, its reservations and its loans each have their own lifecycle. One item can be on loan today, reserved for tomorrow and free next week, so “available: yes or no” is not enough.

![What the product keeps track of, and how the records relate](images/prd-records.png)

*What the product keeps track of, and how the records relate*

Issues and condition checks always belong to an item, and to a loan when there is one. Damage that the owner reports after the return and before the inspection still belongs to the loan that just ended. Four terms are used throughout this document:

- **On loan:** the item has been handed over and the loan has not been closed.
- **Overdue:** the due time has passed and the borrower has not said the item is back.
- **Available:** the time asked for is inside an open window, outside the owner’s blocks and clear of other reservations.
- **Ready:** the item is in service and has no open loan. An item must be ready to be borrowed now or handed over.

Every significant action is also kept in an activity history, with who did it and when.

Exact fields, allowed state changes and events are in the [domain model](domain-model.md).

## Functional requirements

The last column is the challenge in which each requirement first works. Until Challenge 4 the product runs in a terminal; from then on it runs in a browser.

### Accounts

| ID | Requirement | Challenge |
| --- | --- | --- |
| FR-01 | A visitor can create an account with name, email, password and general area, then sign in and out. | 4 |
| FR-02 | A member can view and edit their profile. | 4 |
| FR-03 | One account can both lend and borrow. | 2 |

### Equipment and availability

| ID | Requirement | Challenge |
| --- | --- | --- |
| FR-04 | An owner can list an item with its name, category, description, accessories, condition, area, private pickup address and time zone. | 1 |
| FR-05 | Each physical unit is listed separately and gets its own code. | 1 |
| FR-06 | An owner can add availability windows, repeat them weekly and block dates. | 1 |
| FR-07 | An owner can turn borrow now on or off for each item. | 2 |
| FR-08 | An owner can edit, pause or retire an item. | 2 |

### Search

| ID | Requirement | Challenge |
| --- | --- | --- |
| FR-09 | A borrower can search by name, category, area, pickup and return time, or “available now”. | 4 |
| FR-10 | An item page shows its calendar and, when a time is taken, the next free slot. | 4 |
| FR-11 | Long lists load page by page, with no repeats or gaps. | 7 |

### Reservations

| ID | Requirement | Challenge |
| --- | --- | --- |
| FR-12 | A borrower can borrow now and is confirmed at once if the slot is free and the item is ready. | 2 |
| FR-13 | A borrower can request a future period, which the owner approves or declines. | 2 |
| FR-14 | A borrower can withdraw a request. Either side can cancel a confirmed reservation before pickup. | 2 |
| FR-15 | Unanswered requests and uncollected reservations expire on their own. | 2 |
| FR-16 | If someone else gets the slot first, the borrower is told and shown the next free time. | 3 |
| FR-17 | Sending the same request twice creates one reservation. | 4 |
| FR-18 | A member can have at most three borrowings open at once, counting confirmed reservations and open loans. | 18 |

### Pickup, return and issues

| ID | Requirement | Challenge |
| --- | --- | --- |
| FR-19 | The borrower gets a single-use pickup code, which the owner enters to confirm the handover. | 2 |
| FR-20 | Condition and accessories are recorded at pickup and at return. | 2 |
| FR-21 | Both sides see who has the item, when it is due and whether it is overdue. | 2 |
| FR-22 | The borrower can say an item is back, and the owner acknowledges or disputes it. If the owner doesn’t answer within 48 hours, an operator settles it. | 2 |
| FR-23 | The owner inspects each return, then releases the item or sends it to maintenance. | 2 |
| FR-24 | The owner can report damage or loss at any time, and the borrower during a loan. The other side can answer, also when the damage is found between the return and the inspection. Both accounts are kept. The next inspection that the item passes closes a report of damage (or its retirement does), and no operator decides about it. | 2 |

### Updates and history

| ID | Requirement | Challenge |
| --- | --- | --- |
| FR-25 | Members get in-app notifications of every change that affects them, and in-app reminders. | 4 |
| FR-26 | Reminders and important updates are also sent by email. | 14 |
| FR-27 | Members can review their past lending and borrowing, and owners can see each item’s history. | 4 |

## Reservations

There are two ways to borrow, and both end in the same confirmed reservation on the same calendar.

|  | Borrow now | Book for later |
| --- | --- | --- |
| Purpose | Needed right away | Planned ahead |
| Owner’s permission | Given in advance by the borrow now setting | Given for each request |
| Starts | Immediately | At the chosen time |
| Ends | Chosen by the borrower | Chosen by the borrower |
| Confirmed | At once, if the slot is free and the item is ready | When the owner approves |
| Approval deadline | None | 24 hours after the request or the start time, whichever comes first |
| Pickup deadline | 30 minutes after the start | 30 minutes after the start |

The three durations (24 hours to approve, 30 minutes to collect, 30 minutes to inspect) are starting values that can be changed without rebuilding the product.

### Time rules

- A reservation blocks the item from its start until its end plus the 30-minute inspection buffer.
- One reservation may start at the exact minute the previous buffer ends.
- The borrowing period must fit inside one availability window. The buffer may run past the end of it.
- Owners enter and see times in the item’s own time zone.

![Worked example: requests against one 2 PM to 5 PM reservation](images/prd-worked-example.png)

*Worked example: requests against one 2 PM to 5 PM reservation*

### Reservation states

![Reservation states · borrow now skips Pending](images/prd-reservation-states.png)

*Reservation states · borrow now skips Pending*

- **Pending requests do not hold the slot.** Several people can ask for the same time. When one is confirmed, the others that overlap it are declined at once, with the reason “slot taken”.
- **Fulfilled still blocks the calendar.** The period stays blocked while the item is out, so nobody can book it.
- **A failed borrow now creates no reservation.** The borrower sees that the slot has gone or the item isn’t ready, plus the next free time.
- **Every ending keeps its reason:** withdrawn, cancelled by owner, cancelled by borrower, item not ready, item unavailable, declined, slot taken, approval timed out, or pickup missed.
- **A missed pickup assigns no blame,** since the product can’t tell who failed to show up.
- **An early return frees the rest of the slot** once the inspection passes.

When an item goes into maintenance, goes missing or is retired, its pending requests are declined as “item unavailable”. Retiring it also cancels its confirmed reservations for the same reason.

## Pickup, loan and return

### Pickup

![Pickup sequence · the dashed step happens in person](images/prd-pickup.png)

*Pickup sequence · the dashed step happens in person*

The owner enters the code; the borrower only shows it. A code works once, between the start time and the pickup deadline, and is replaced after five wrong tries. The handover is recorded completely or not at all, and confirming it twice never starts a second loan.

### Return

1. The borrower brings the item back and can mark it as returned.
2. The owner acknowledges the return, which closes the loan and notifies the borrower.
3. The owner inspects the item and its accessories.
4. The item becomes available again, or goes to maintenance.

### Loan states

![Loan states](images/prd-loan-states.png)

*Loan states*

If the two sides disagree about a return, both accounts are saved and an operator settles it. If the owner doesn’t answer, they are reminded after 24 hours, and after 48 hours it goes to the operator the same way. Once the borrower has said the item is back, the loan no longer shows as overdue.

### Equipment states

![Equipment states](images/prd-equipment-states.png)

*Equipment states*

These states describe the item’s condition, not who has it. An item is Missing when someone reports it lost or its return is disputed. The owner can report a loss while the item is in service, awaiting inspection or in maintenance. If it is on loan, the loan stays open until the item is back with the owner or the loss is confirmed. An item on loan can’t go to maintenance or be retired until it is back.

### When an item is damaged

- **While on loan:** the report is saved as an issue, the next confirmed borrower gets an at-risk warning, and the item takes no new reservations. After it is returned, the inspection decides whether it goes to maintenance.
- **Back, but not inspected yet:** the report belongs to the loan that has just ended, and its borrower can answer. The item’s state does not change.
- **At any other time:** the owner sends it straight to maintenance.
- **In every case,** the damage report closes when the item passes an inspection or is retired.

### When an item comes back late

1. At the due time the loan shows as overdue, and the borrower and owner are reminded.
2. The next confirmed borrower gets an at-risk warning.
3. That borrower can’t collect while the first loan is open or the inspection is outstanding.
4. If the item is still not ready at their pickup deadline, their reservation is **cancelled as “item not ready”**. It does not count as a missed pickup, because the delay was not theirs.

Steps 2 to 4 also apply when an item is damaged, goes into maintenance or is reported missing before a confirmed pickup.

## Business rules

These 18 rules hold at every stage, from the first terminal version to the finished product.

| ID | Rule |
| --- | --- |
| BR-01 | Every physical unit has its own identity. |
| BR-02 | Every unit has exactly one owner. |
| BR-03 | A member can’t borrow their own equipment. |
| BR-04 | For one item, the blocked periods (start to end plus buffer) of Confirmed and Fulfilled reservations never overlap. |
| BR-05 | An item has at most one open loan. |
| BR-06 | A borrowing period lasts at least one hour. It fits inside one availability window and outside owner blocks when it is confirmed. |
| BR-07 | A reservation creates at most one loan. |
| BR-08 | A request can’t be approved after its approval deadline, and a reservation can be collected only between its start and its pickup deadline. A deadline counts from the moment it passes, so an expired reservation never blocks a slot. |
| BR-09 | An overdue item stays the borrower’s responsibility until the return is acknowledged or settled, or the loss is confirmed. |
| BR-10 | An item is borrowed now or handed over only when it is ready: In service with no open loan. Items in Maintenance, Missing or Retired take no new reservations and their pending requests are declined. An open damage report also stops new reservations. |
| BR-11 | Repeating a completed action returns the first result and changes nothing. |
| BR-12 | Once a member has been told “confirmed”, a restart can’t undo it (from Challenge 5 on). |
| BR-13 | Equipment is retired, never deleted. An item with an open loan can’t be retired, and retiring one cancels its future reservations. |
| BR-14 | Search results, notifications and anything else that may be out of date never decide who gets an item. |
| BR-15 | A change to availability can’t override a confirmed reservation. The owner must cancel it first. |
| BR-16 | Times are always shown in the item’s time zone. |
| BR-17 | Every change to a reservation, loan or item appears in the activity history. |
| BR-18 | Only the item’s owner approves, hands over, acknowledges and inspects. Only the borrower withdraws or claims a return. Only an operator settles a disputed or unanswered return. |

## Exceptions

Each row is an acceptance test. It first passes in the challenge shown and keeps passing from then on.

| What happens | What the product does | Rules | Challenge |
| --- | --- | --- | --- |
| Owner approves a request whose slot has gone | Declines it as “slot taken” | BR-04 | 2 |
| Owner never answers a request | Expires the request at the approval deadline | BR-08 | 2 |
| Someone tries to borrow now while the item is overdue or awaiting inspection | Refuses, because the item is not ready | BR-10 | 2 |
| Borrower never collects | Expires the reservation and frees the slot | BR-08 | 2 |
| Owner cancels a confirmed reservation | Tells the borrower and frees the slot, or blocks it if the owner needs the item | BR-15 | 2 |
| Item comes back late | Shows the loan as overdue and warns the next borrower | BR-05, BR-09 | 2 |
| Item is still not ready for the next borrower | Cancels their reservation as “item not ready”, not as a missed pickup | BR-10 | 2 |
| Item is damaged while on loan | Saves an issue, warns the next borrower and takes no new reservations. Sends it to maintenance if it fails the inspection after its return | BR-10 | 2 |
| Fault is found while the item is not on loan | Sends it to maintenance and takes no new reservations | BR-10 | 2 |
| Item is lost | Marks it Missing from whatever state it was in. If on loan, keeps the loan open until the loss is confirmed. Then retires the item | BR-09, BR-10 | 2 |
| A request is pending when the item goes to maintenance, goes missing or is retired | Declines it as “item unavailable” | BR-10, BR-13 | 2 |
| Owner and borrower disagree about a return | Saves both accounts and blocks the item until settled | BR-10 | 2 |
| Owner never answers “it is back” | Reminds the owner after 24 hours and passes it to an operator after 48 | BR-09, BR-18 | 2 |
| Owner tries to delete an item on loan | Refuses | BR-13 | 2 |
| Two people confirm the same slot at once | Accepts one; shows the other “slot taken” and the next free time | BR-04 | 3 |
| Owner blocks a date while someone is booking it | Accepts whichever comes first and refuses the other | BR-06, BR-15 | 3 |
| Pickup is confirmed just as the deadline passes | Either starts the loan or expires the reservation, never both | BR-07, BR-08 | 3 |
| Same request is sent twice | Creates one reservation and gives the same answer both times | BR-11 | 4 |
| The product crashes during a pickup | Records the handover fully or not at all; trying again is safe | BR-07, BR-11, BR-12 | 5 |
| Search shows a slot that has just gone | Refuses it at confirmation | BR-14 | 6 |
| Part of the product stops or is cut off | Carries on without breaking a rule | BR-04, BR-14 | 10 |
| Email is unavailable | Lets borrowing carry on and sends messages later | BR-14 | 14 |

## Screens and notifications

Ten screens cover every requirement. They start simple in Challenge 4 and are polished for the first public release.

| Screen | What members do there |
| --- | --- |
| Explore | Browse nearby items and search by time |
| Item details | See the description, condition, calendar and next free slot |
| Reserve | Borrow now, or choose a period and send a request |
| My borrowing | Follow reservations, open loans and due times |
| My equipment | Add and manage items and availability |
| Incoming requests | Approve or decline |
| Pickup and return | Show or enter the pickup code, hand over, return and inspect |
| Notifications | Read reminders and updates |
| Activity | Review past lending and borrowing |
| Profile | Manage account and general area |

### Notifications

| Event | Who is told |
| --- | --- |
| New request | Owner |
| Request approved, declined or expired | Borrower |
| Borrow now confirmed | Owner and borrower |
| Reservation cancelled | The other side |
| Pickup is coming up, or was missed | Owner and borrower |
| Loan started or return acknowledged | Owner and borrower |
| Return is due soon | Borrower |
| Loan is overdue | Owner and borrower |
| Borrower says the item is back, and again after 24 hours without an answer | Owner |
| Next reservation is at risk, or cancelled as “item not ready” or “item unavailable” | Next borrower |
| Issue reported or settled | Owner, and the borrower of the loan it belongs to |
| Pickup address changed | Borrowers with a confirmed reservation or an open loan |

## Quality requirements

Speed is measured with 100,000 items and 1 million past reservations. The speed and freshness figures are starting targets, to be checked against real measurements in Challenge 8.

| ID | Requirement | Target | Challenge |
| --- | --- | --- | --- |
| QR-01 | Double bookings, in any test | 0 | 3, and again in 10 |
| QR-02 | Confirmed reservations lost after a crash | 0 | 5 |
| QR-03 | Search time, for 95% of searches | Under 300 ms | 6 to 8 |
| QR-04 | Time to confirm a reservation, for 95% of attempts | Under 500 ms | 8 |
| QR-05 | Delay before a change shows in search | Under 5 seconds | 11, 17 |
| QR-06 | Borrowing when email, search or another supporting part is down | Still works | 11, 14, 16 |
| QR-07 | Phone and desktop browsers | Every screen usable | 4 |

### Privacy and safety

- Exact pickup addresses are shown only to a borrower with a confirmed reservation or an open loan.
- Members see and change only the items, reservations and loans they are part of.
- Passwords are never stored in readable form.
- Repeated wrong sign-ins and pickup codes are limited. Wrong sign-ins count per account and per place they come from, so a stranger cannot lock a member out.
- Internal records of problems never contain names, emails or addresses.

## Challenge roadmap

Each challenge adds to the same product, so finishing the roadmap finishes ResourceHub. The “counter” in the original challenge names is an **equipment item** here: the shared thing that many people try to reserve at once.

![Challenge roadmap · 6 phases, 2 releases](images/prd-roadmap.png)

*Challenge roadmap · 6 phases, 2 releases*

Every challenge has the same finish line: its “done when” check passes, and so does every earlier test.

### Phase 0: The rules work

Everything runs in one terminal program and is forgotten when it closes. **Delivers:** FR-03 to FR-08, FR-12 to FR-15, FR-19 to FR-24.

| Challenge | What it is about | What to work on | Done when |
| --- | --- | --- | --- |
| 0. One item, one borrower *(One Counter, One User)* | The life of a single loan | Reservation, loan and equipment states, with deadlines run by a clock that tests can control | Every allowed step passes a test and every other step is refused |
| 1. Many items, one borrower *(Many Counters, One User)* | Telling items apart and fitting loans into a calendar | Item listings, availability windows, owner blocks, the inspection buffer and the overlap check | The worked example passes, and thousands of random bookings never overlap |
| 2. Many users, many items *(Many Users, Many Counters)* | Owners and borrowers dealing with each other | Approvals, competing requests, permissions, cancellations, late returns, damage, loss and disputes | A full borrowing cycle runs, and every exception marked 2 is handled |

### Phase 1: People can use it

Several people use the product at once in a browser, and it remembers what they did. **Delivers:** FR-01, FR-02, FR-09, FR-10, FR-16, FR-17, FR-25, FR-27.

| Challenge | What it is about | What to work on | Done when |
| --- | --- | --- | --- |
| 3. Multiple clients, concurrent access | Many people acting at the same moment | Connect several terminals to one running program, reproduce a double booking, then prevent it | 100 people race for one slot 1,000 times, with exactly one winner each time |
| 4. HTTP | Using the product from a browser | Sign-in, a simple version of all ten screens, in-app notifications, and requests that are safe to repeat | An owner and a borrower complete a loan in two browsers, and sending one request 10 times creates one reservation |
| 5. SQLite | Remembering everything after a restart | Save accounts, items, reservations, loans and history, and expire old requests automatically | The program is stopped in a burst of bookings, and every confirmed one is still there with none half saved |

### Phase 2: Fast and explainable

The product stays quick with a large catalog, and problems can be traced. **Delivers:** FR-11 and the first check of QR-03 and QR-04.

| Challenge | What it is about | What to work on | Done when |
| --- | --- | --- | --- |
| 6. Caching | Quick browsing of popular items | Reuse recent item pages and search results, and refresh them when something changes | Browsing is measurably faster, and an out-of-date result never leads to a wrong booking |
| 7. Pagination | Browsing a large catalog | Load results page by page, keeping their order steady while items are added | With 100,000 items, page 1,000 is about as fast as page 1, with no repeats or gaps |
| 8. Observability | Knowing what happened and how fast | Record each request, measure speed, and compare the results with the quality targets | Any failed request can be explained from its ID alone |

### Phase 3: Public, on many machines

The product no longer depends on one machine, and it opens to the public. **Delivers:** Release 1, QR-01 on several machines, and QR-06 for the cache.

| Challenge | What it is about | What to work on | Done when |
| --- | --- | --- | --- |
| 9. Multiple server instances | What breaks when a second copy runs | Run two copies side by side, each with its own saved data, and reproduce the double booking | A repeatable test confirms the same slot twice. **This failure is expected** and is fixed in Challenge 10 |
| 9.5. Containerization *(tooling detour)* | Running the same way anywhere | Package the product so all its parts start together | One command starts everything on a new machine |
| 10. Central Postgres | One shared record for every copy | Move all data to one shared database that refuses double bookings itself | The Challenge 9 test has one winner with three copies running, even if one is stopped |
| 10.5. Deploy on GKE *(bonus detour)* | Updating the live product without interruption | Deploy, roll out a new version while people are booking, and script a full removal | An update under load loses no confirmed booking |
| 11. Distributed cache (Redis) | Quick browsing shared by every copy | Share recent results between copies and limit excessive requests | All copies show a change within 5 seconds, and with the cache stopped booking still works |

### Phase 4: Handles growth and failures

The product copes with more people, more items and parts that fail. **Delivers:** Release 2, FR-18, FR-26, and the rest of QR-05 and QR-06.

| Challenge | What it is about | What to work on | Done when |
| --- | --- | --- | --- |
| 12. Read replicas | More people browsing at once | Serve browsing and history from a copy of the data, and make sure members always see their own changes | With the copy 5 seconds behind, members still see their new booking right away |
| 13. Sharding | More items than one database should hold | Split the data by item, keeping everything about an item together | Each booking uses one part only, and moving items between parts loses nothing |
| 14. Task queues | Work that can happen a little later | Send emails and reminders, and expire requests, as background jobs that retry | A job stopped halfway is retried with no change made twice, and an email outage doesn’t stop borrowing |
| 15. Event-driven architecture (Kafka) | Parts of the product reacting to what happened | Announce every reservation, loan and item change, and build notifications and history from those events | History rebuilt from the events matches the original, and repeated events do no harm |
| 16. Timeouts and circuit breakers | Staying usable when one part is slow | Set time limits, retry with care, and stop calling a failing part for a while | With email, the cache or search hanging, confirming still meets QR-04 |
| 17. CQRS | Fast search and a complete “My borrowing” page | Keep separate, ready-made views for search, next free slot, “My borrowing”, “My equipment” and “Incoming requests” | A view can be deleted and rebuilt correctly, and changes appear within 5 seconds |
| 18. Workflow orchestration | Following each loan over days | Run deadlines, reminders and late returns as one long process per reservation, and add the three-borrowing limit | The process is stopped at every step, and each reservation still finishes or is cleanly undone |

### Phase 5: Deeper learning

These two challenges explore how machines agree. They add no new requirements, and members see no difference.

| Challenge | What it is about | What to work on | Done when |
| --- | --- | --- | --- |
| 19. Leader election | Making sure only one copy does a job that must not be doubled | Choose one copy to announce events, and replace it if it stops | A paused leader is replaced, and can’t undo the new one’s work when it returns |
| 20. Consensus (Raft walkthrough) | How a group agrees on one history | Build a small three-machine log, kept apart from the product | With the leader stopped or the group split, nothing agreed is lost and a minority can’t decide alone |

## Releases and demo

| Milestone | Challenges | The product is ready when |
| --- | --- | --- |
| M0. Working model | 0–2 | The full borrowing cycle and its everyday exceptions run in a terminal |
| M1. Usable by many | 3–4 | Owners and borrowers use it at the same time from a browser |
| M2. Persistent | 5 | Accounts and transactions survive a crash |
| M3. Measured | 6–8 | Speed is known, and any failure can be explained |
| M4. Distributed | 9–11 | Several copies keep every rule. **Release 1** goes live after Challenge 10 |
| M5. Resilient | 12–18 | Slow or failed parts don’t stop borrowing. **Release 2** meets every requirement here |
| M6. Coordination | 19–20 | Both demonstrations work, as an optional extension |

### Public demo

Each visitor gets a private sandbox with sample data and can switch between fictional owner and borrower accounts. A visitor can list an item, reserve it, approve the request, complete the loan, return it and look at its history. Sandboxes reset on a schedule, use shortened deadlines and send no real email.

Visitors can also trigger controlled situations. Those that would stop the product or overload it are shown as recordings.

| Situation | What the visitor sees | How |
| --- | --- | --- |
| Two borrowers, one slot | One wins; the other is offered the next free time | Live |
| Same request sent repeatedly | One reservation | Live |
| Missed pickup | The slot opens again after a shortened deadline | Live |
| Late return | The next borrower is warned and protected | Live |
| Out-of-date search result | The booking is refused | Live |
| Email outage | Borrowing carries on and messages arrive later | Live, simulated |
| Two copies that don’t share data | The same slot is confirmed twice, then fixed | Recorded |
| Crash during pickup | Nothing lost, nothing duplicated | Recorded |
| Growth and failover | Speed and behavior before and after | Recorded |

### Definition of done

- [ ] Every functional requirement works in the public app
- [ ] Every business rule and exception has an automated test that passes
- [ ] Every quality target is met, or changed with a stated reason
- [ ] Someone new can borrow and return an item in the demo without help

## Open decisions

This document assumes the default until you choose otherwise. None of these blocks Challenge 0.

| Decision | Default | Needed by |
| --- | --- | --- |
| Approval, pickup and inspection times | 24 hours, 30 minutes, 30 minutes | Challenge 1 |
| Shortest borrowing period | One hour | Challenge 0 |
| Time for an owner to confirm a return | 48 hours, with a reminder after 24 | Challenge 2 |
| Who settles a disputed or unanswered return | An operator, with no admin screen | Challenge 2 |
| When reminders go out | 1 hour before pickup and 1 hour before the due time | Challenge 4 |
| Final product name | ResourceHub is a working name | Release 1 |
| Limit on open borrowings per member | None until Challenge 18, then three | Challenge 18 |
