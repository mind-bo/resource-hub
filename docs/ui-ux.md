# ResourceHub UI/UX

Updated December 29, 2026. This page describes the screens as they are built in the finished product (Challenge 19), and the rules they follow.

- **Clickable design:** open [design/index.html](design/index.html) in a browser. It has 96 screens and states from the design of December 25, 2026.
- **Style guide:** open [design/styleguide.html](design/styleguide.html) for colors, type, spacing, controls and status labels.
- **What each screen is for:** see "Screens and notifications" in the [product requirements](prd.md#screens-and-notifications).

## Goals

- A borrower goes from search to a confirmed reservation without contact outside the app.
- An owner always knows who has an item, when it is due and what condition it was in.
- No item is ever promised to two people for the same time.
- When something goes wrong, the screen says what happens next.
- A member can tell at a glance which days and hours are free.

Phone use and desktop use have equal weight. The web pages start in Challenge 4. Challenges 0 to 3 and 20 have none.

## Rules that every screen keeps

**Privacy and access**

- The borrower sees the exact pickup address from the confirmed reservation until the loan is closed. Others see only the general area.
- Only the borrower sees the pickup code. The owner types it, and sees how many tries are left.
- A member cannot borrow their own item.

**Time**

- All times are in the item's time zone, and the screen says so. Dates read like "Sat, Jan 9, 2027, 9:00 AM".
- A booking lasts at least one hour.
- The owner has 24 hours to approve, or until the start time if that is sooner. A pending request does not hold the time.
- The pickup deadline is 30 minutes after the start. A 30-minute inspection buffer follows each reservation.
- An owner has 48 hours to answer a return claim.
- A new pickup code replaces the old one after five wrong tries.

**Borrowing and equipment**

- A member can have at most three open borrowings (from Challenge 18 on).
- Equipment is retired, never deleted. An item with an open loan cannot be retired.
- A refusal gives the reason and, when there is one, the next free time.
- For damage, both accounts are saved, and the next inspection that the item passes closes the report. An operator settles only returns.
- After a failed connection, the message shows a request number.

**Layout and look**

- Each screen works at 390 px and 1280 px. Buttons and fields are at least 40 px high.
- White ground. Slate for the header, the main button and taken time. Green for free hours, with a slate border. Yellow for the chosen day.
- Source Sans 3. Light mode only. The target for accessibility is WCAG 2.2 level AA.
- Color is never the only signal.
- Items have no photos. Category, name and code identify an item.

## Decided after the design

Where the clickable design differs from this list, this list is right.

| Question | Decision |
|---|---|
| May the borrower see the address during the loan? | Yes, until the loan is closed |
| A strip of seven days on each search result | From Challenge 17 on |
| Date order | American, as in the PRD |
| Accessibility and dark mode | WCAG 2.2 level AA, light only |
| Wrong pickup code | The owner sees how many tries are left |
| Green of the free hours | Kept, with a thin slate border |
| Very short bookings | At least one hour |
| Disagreement about damage | Nobody decides. Both accounts are kept, and the next passed inspection closes the report |
| Search with a time | Shows only what is free then |

## The screens

### Sign in

Sign in, or create an account.

| Desktop | Phone |
|---|---|
| ![Sign in on a desktop](images/ui/sign-in-desktop.png) | ![Sign in on a phone](images/ui/sign-in-phone.png) |

### Explore

Search by name, category, area and time, or "Available now".

| Desktop | Phone |
|---|---|
| ![Explore on a desktop](images/ui/explore-desktop.png) | ![Explore on a phone](images/ui/explore-phone.png) |

### Item details

Description, condition, calendar and next free time.

| Desktop | Phone |
|---|---|
| ![Item details on a desktop](images/ui/item-desktop.png) | ![Item details on a phone](images/ui/item-phone.png) |

### Reserve

Book for later, or borrow now if the owner allows it.

| Desktop | Phone |
|---|---|
| ![Reserve on a desktop](images/ui/reserve-desktop.png) | ![Reserve on a phone](images/ui/reserve-phone.png) |

### My borrowing

Reservations, open loans, due times and the pickup code.

| Desktop | Phone |
|---|---|
| ![My borrowing on a desktop](images/ui/borrowing-desktop.png) | ![My borrowing on a phone](images/ui/borrowing-phone.png) |

### My equipment

The owner's items and their state.

| Desktop | Phone |
|---|---|
| ![My equipment on a desktop](images/ui/equipment-desktop.png) | ![My equipment on a phone](images/ui/equipment-phone.png) |

### Manage an item

Availability, blocked times, pause, maintenance and retire.

| Desktop | Phone |
|---|---|
| ![Manage an item on a desktop](images/ui/manage-desktop.png) | ![Manage an item on a phone](images/ui/manage-phone.png) |

### List an item

Name, category, accessories, condition, area and private address.

| Desktop | Phone |
|---|---|
| ![List an item on a desktop](images/ui/new-desktop.png) | ![List an item on a phone](images/ui/new-phone.png) |

### Incoming requests

Approve or decline, with the deadline to answer.

| Desktop | Phone |
|---|---|
| ![Incoming requests on a desktop](images/ui/requests-desktop.png) | ![Incoming requests on a phone](images/ui/requests-phone.png) |

### Pickup and return

One next step for each role: code, handover, return, inspection.

| Desktop | Phone |
|---|---|
| ![Pickup and return on a desktop](images/ui/pickup-desktop.png) | ![Pickup and return on a phone](images/ui/pickup-phone.png) |

### Notifications

Updates and reminders, with unread ones marked.

| Desktop | Phone |
|---|---|
| ![Notifications on a desktop](images/ui/notifications-desktop.png) | ![Notifications on a phone](images/ui/notifications-phone.png) |

### Activity

Past lending and borrowing.

| Desktop | Phone |
|---|---|
| ![Activity on a desktop](images/ui/activity-desktop.png) | ![Activity on a phone](images/ui/activity-phone.png) |

### Profile

Name, general area and about you.

| Desktop | Phone |
|---|---|
| ![Profile on a desktop](images/ui/profile-desktop.png) | ![Profile on a phone](images/ui/profile-phone.png) |
