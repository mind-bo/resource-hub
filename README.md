# Challenge 4 — HTTP

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 1,880 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md)

**Other branches:** Before this: `challenge-03-concurrent-access`. Next: `challenge-05-sqlite`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

Challenge 3 keeps every rule with a hundred people at once, but nobody would use it. You need Python, a terminal, the file `client.py`, and a page of commands in your head. `client.py Ana` lets anyone be Ana. And when a connection breaks after you typed `borrow`, you cannot tell whether you have the drill.

Neighbors have a browser. So this challenge replaces the terminal with web pages, and that raises three questions the terminal let us avoid. **How does the desk know who is asking? What does a request look like when the program on the other side is a browser? And what happens when the same request arrives twice?**

The desk itself has nothing to learn. Its rules, its locks and its deadlines are the same tomorrow as today. **The desk stays, and only the way in changes.** Keep that sentence in mind, because this challenge has more new parts than any before it, and all of them stand in front of the desk.

## Product

```bash
pip install fastapi uvicorn
python main.py --demo      # then open http://127.0.0.1:8000
```

A visitor creates an account and signs in. From there, everything that was a command is a screen:

| Screen | What you do there | Reads | Serves |
|---|---|---|---|
| Explore | search by name, category, area, time, or "available now"; items in that last list have a "Borrow now" button | `GET /api/items` | FR-09 |
| Item details | description, condition, the calendar; press a day to read what is free on it | `GET /api/items/{code}` | FR-05 |
| Reserve | choose one day or several; the page says at once whether the time is free, and offers the next free time in one press; send a request, or borrow now | the item, `.../free` | FR-10, FR-12, FR-13, FR-16, FR-17 |
| My borrowing | pickup code, where to collect it and bring it back, withdraw, cancel, due times | `GET /api/borrowing` | FR-14, FR-15, FR-19, FR-21 |
| My equipment | your items with the next seven days. Each has a page to manage it: windows, blocks, pause, borrow now, maintenance, retire, and cancel a confirmed reservation. Two forms list an item and edit it | `GET /api/equipment`, the item | FR-04, FR-06, FR-07, FR-08, FR-14 |
| Incoming requests | approve or decline, the most urgent first | `GET /api/requests` | FR-13 |
| Pickup and return | where the loan stands, and the one thing to do next: enter the code, "it is back", acknowledge, dispute, inspect, report. In a dispute, both accounts | the item, `.../activity` | FR-19 to FR-24 |
| Notifications | read what happened to you, and reminders | `GET /api/notifications` | FR-25 |
| Activity | past loans and reservations; the history of one item | `GET /api/activity`, `.../activity` | FR-27 |
| Profile | name, area, a text about you; sign out | `GET /api/me` | FR-01, FR-02 |

The address in the browser names the screen: `#/item/EQ-1001`, `#/reserve/EQ-1001`, `#/pickup/EQ-1001`. The three pages behind My equipment are `#/manage/EQ-1001`, `#/new` and `#/edit/EQ-1001`. A link can also say what was chosen before: `#/reserve/EQ-1001/2027-01-09` opens that day, and `#/reserve/EQ-1001/now` begins with Borrow now.

One account lends and borrows (FR-03), so everybody has all ten. The sign-in form is not a screen of its own in the PRD. It appears in place of any screen until you are signed in.

![Three browsers with the real pages. Ana, on a desktop, sees two Pending requests under Incoming requests, from Ben and from Cal, each with the time until which she can answer, and with Approve and Decline. Ben, on a phone, sees under My borrowing that R-1 is Confirmed, with the pickup code 4821, the time by which to collect the drill, and the address. Cal, on a phone, chose 4:00 to 5:00 PM on the Saturday and reads "That time is not free", that the next free time is 5:30 PM to 6:30 PM, and a button that fills in that time.](./screens.png)

What happened to the old parts:

| In Challenge 3 | Now |
|---|---|
| `client.py` and the line protocol | gone; the browser is the client, and HTTP is the protocol |
| `as Ben` | sign in with an email and a password |
| `*` news lines | notifications, kept per member |
| `wait 24h` | buttons in a yellow bar, only with `--demo`; still one clock for everybody |
| `as operator`, `settle` | `python settle.py`, see below |
| `race.py` | unchanged; it never used the terminal |
| Ana, Ben and Cal | only with `--demo`: `ana@example.com` and so on, password `demo-password`. Without it, the program starts with no members and no items |

**The operator** has no screen, because the PRD has no administrator screen. But disputes must end. The smallest honest way is a tool for the person who runs the program: `settle.py` lists disputed returns with both accounts, and settles one. It proves who it is with a key that `main.py` prints at the start, or takes from `OPERATOR_KEY`. In the demo it is `demo-operator`. The operator is still not a member.

### The strict rules

**The same request counts once (FR-17, BR-11).** Every request that changes an item carries a **request key**, a random text that names one intention. The first result is kept with the item. If the key comes again, the first answer is given again, word for word, and nothing changes.

| Case | What happens |
|---|---|
| Same key, same request | the first answer, also if R-1 has moved on since |
| Same key, different request | refused: `That request key already belongs to a different request.` |
| Same key, another member | a different key: keys count per member, or Cal could read Ben's pickup code by sending Ben's key |
| The first answer was a refusal | the same refusal again, even if the slot is free by now |
| New key | a new request, decided afresh |

The fourth row is a choice, because BR-11 speaks of "a completed action". We say that an action is completed when the desk has decided, yes or no. The domain model points the same way ("a repeated request always gets the same answer"), and there is a practical reason: a wrong pickup code is a refusal that counts. Without this rule, one wrong code repeated by a bad connection would use up all five tries. Requests refused *before* they reach the desk, such as an unreadable time, decided nothing and are not kept.

**Who you are comes from signing in, never from the request (BR-18).** A body that contains `"borrower": "M-102"` is refused as not understood, so nobody can wonder whether it was believed.

**Wrong sign-ins are limited.** After five for one email from one place (the address that the visitor's computer comes from), every sign-in with that email from there is refused for 15 minutes, also with the right password: `Too many wrong sign-ins. Try again in 15 minutes.` The PRD asks for a limit; the numbers are ours. Why also the place? If only the email counted, a stranger could type five wrong passwords for Ana every 15 minutes, and she could never sign in. Now the stranger is refused, and Ana is not. A header called `X-Forwarded-For` can also say where a visitor comes from, and uvicorn would believe it. Anybody can write it, so `main.py` turns that off with `proxy_headers=False`. A wrong email and a wrong password get the same sentence, so guessing here does not show who has an account. Creating an account still does, because an email can be used only once.

**Times are shown and typed in the item's time zone (BR-16)**, not the browser's. Ben may be in Tokyo when he books: 2 PM is 2 PM beside the drill.

**A search never decides (BR-14).** It opens each item in turn, so its result may be out of date when you read it. Reserving asks the desk again. "Available now" means available and ready: free from now until the return time you typed, or for the next hour if you typed none. A search with a time shows only items that are open to requests. Items in your own area come first. The hour and the order are choices made here.

### What this delivers

FR-01, FR-02, FR-09, FR-10, FR-17, FR-25, FR-27, QR-07 (every screen usable on phone and desktop) and all of BR-11. With it comes milestone **M1**: owners and borrowers use the product at the same time from a browser.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben's browser on a phone, Ana's browser on a desktop and the operator's settle.py each send HTTP requests to 127.0.0.1 port 8000. Inside the ResourceHub process, uvicorn and FastAPI read each request and give it to a free thread from a pool. Ben's thread posts a reservation for EQ-1001 and answers 200, R-1 Pending. Ana's thread approves it and answers 200, Confirmed. The operator's thread tries to settle EQ-1002 and answers 409, there is no loan yet. The Catalog with one desk and one lock per item is carried over; each desk now also keeps first results by member and request key. Members gained an email, a password hash and a lock. New are the Sessions, the Notifications, and the folder web with index.html, app.js, parts.js, calendar.js, style.css and a font.](./diagram.png)

#### Data

In Challenge 3 we invented a protocol: one line in, some lines out, then an empty line. **HTTP** is the same idea, agreed on by everyone. A client sends one request, the server sends one answer. Both are text with a fixed shape. This is what Ben's browser sends when he presses "Send request" (shortened):

```
POST /api/items/EQ-1001/reservations HTTP/1.1          method and path
Host: 127.0.0.1:8000                                   headers: facts about the request
Cookie: session=HGgPncTHw7o98M4vlR475r7k0IXJLJjJ5CvlQMgP7TE
Idempotency-Key: 7f3a5c1e-0b52-4a0e-9c57-2f6f1f0d9a44
Content-Type: application/json
                                                       an empty line, then the body
{"kind": "Book for later", "start": "2027-01-09T14:00", "end": "2027-01-09T17:00"}
```

And the answer:

```
HTTP/1.1 200 OK                                        status code
content-type: application/json

{"id": "R-1", "state": "Pending", "start": "2027-01-09T14:00:00-05:00", ...}
```

- The **method** says what kind of request it is. `GET` only looks, so a browser may repeat it freely. `POST`, `PATCH` and `DELETE` change something.
- The **path** names the thing. The item code still comes second, as in every command since Challenge 1.
- **Headers** carry what is not part of the content: the cookie says who, the key says which intention. `Idempotency-Key` is the web's usual name for our request key. **Idempotent** means that doing it twice is the same as doing it once.
- The **body** is **JSON**, a way to write values as text that both Python and the browser read.

The **status code** is a number for programs. Our mapping is fixed by the kind of refusal:

| Code | Means here | Example |
|---|---|---|
| 200, 204 | done; 204 has no body | `R-1` is Pending |
| 401 | we do not know who you are | `Sign in first.` |
| 403 | we know, and it is not yours to do | `Only the owner of EQ-1001 can approve a request.` |
| 404 | no such thing, or none that you may know about | `You have no reservation R-1 on EQ-1001.` |
| 409 | the request is fine, and does not fit how things stand now | `The slot is taken for part of that time. ...` |
| 422 | the request itself makes no sense | `start: Input should be a valid datetime ...` |
| 429 | too many tries | `Too many wrong sign-ins. ...` |

**Why does a refusal still carry its sentence?** Because 409 covers dozens of reasons. The number lets `app.js` tell "no" from "broken"; the sentence, written by the desk since Challenge 0, tells Cal what to do next. So a refusal is always `{"refused": "..."}`, plus `next_free` with two times when the calendar knows one.

This is the whole API. Every line marked K needs a request key.

| Request | Body or query | Does |
|---|---|---|
| `POST /api/members` | name, email, password, general_area | create an account |
| `POST /api/session`, `DELETE /api/session` | email, password | sign in, sign out |
| `GET /api/me`, `PATCH /api/me` | name, general_area, profile | see and edit the profile |
| `GET /api/items` | ?name, category, area, start, end, available_now | search |
| `GET /api/items/{code}` | | the item as you may see it |
| `GET /api/items/{code}/free` | ?end, start (without it: from now) | is it free, and the next free time |
| `GET /api/items/{code}/activity` | | its history, as far as you are part of it |
| `POST /api/items` K, `PATCH /api/items/{code}` K | the listing | list, edit |
| `POST .../{code}/windows` K, `.../blocks` K | start, end, (weeks) | open or block a period |
| `DELETE .../{code}/calendar/{W-1}` K | | remove a window or block |
| `POST .../{code}/reservations` K | kind, start, end | request, or borrow now (no start) |
| `POST .../reservations/{R-1}/{step}` K | | `approve`, `decline`, `withdraw`, `cancel` |
| `POST .../reservations/{R-1}/handover` K | code, condition, without | hand over |
| `POST .../{code}/steps/{step}` K | | `claim`, `acknowledge`, `pause`, `resume`, `borrow-now-on`, `borrow-now-off`, `maintenance`, `repaired`, `found`, `confirm-loss`, `retire` |
| `POST .../{code}/inspection` K | passed, condition, without | inspect |
| `POST .../{code}/reports/{kind}` K | account | `damage`, `missing`, `dispute` |
| `POST .../{code}/issues/{I-1}/account` K | account | give your side |
| `GET /api/borrowing`, `/equipment`, `/requests`, `/activity` | | one per screen, over all items |
| `GET /api/notifications`, `POST /api/notifications/read` | up_to | read, and mark as read |
| `GET /api/disputes`, `POST .../{code}/settlement` K | came_back | operator only |
| `GET /api/demo`, `POST /api/demo/wait` | minutes | only with `--demo` |

Times go in without a zone (`2027-01-09T14:00`), because that is what a person typed on the item's clock. They come out with the item's offset (`2027-01-09T14:00:00-05:00`).

#### Process

Now follow Ben's one press all the way.

1. **Click.** The page reads the form and makes a request key.
2. **Browser.** It sends the request above and adds the cookie by itself.
3. **Server.** The server reads the request, checks that the body has the right fields and types, and gives it to a free thread.
4. **Session.** The cookie is looked up: this is M-102, Ben. That ID is the `actor` the desk has wanted since Challenge 2.
5. **Lock.** `with catalog.desk("EQ-1001")` takes the drill's lock, reads the clock and applies deadlines. This is Challenge 3, unchanged.
6. **Key.** Has Ben used this key on this item? If so, jump to 9 with the kept answer.
7. **Desk.** `request_later("M-102", start, end)` decides, as it did in Challenge 2.
8. **Keep.** The answer is made as JSON text and stored under Ben's key. Ana's notification is written.
9. **Give the lock back, then send.** Never wait for a network with a lock held.
10. **Screen.** The page reads `R-1` and `Pending` and draws My borrowing.

Steps 5 and 7 are old. Everything else is the way in.

![A time line with three columns: Ben's browser, a route running in one thread, and the desk of EQ-1001. The browser makes key 7f3a and posts the request. The route finds Ben from the cookie. In one hold of the item's lock, the desk reads the clock, finds that 7f3a is not known, decides that R-1 is Pending, keeps the key with the answer, and writes Ana's notification. The answer is lost on its way back. The browser does not know whether it was done, and sends the same request with the same key. In a second hold of the lock, the desk finds the key and gives the first answer without deciding anything. The browser gets R-1 Pending and forgets the key. Two requests, one reservation.](./concept.png)

**Why the key is needed at all.** A lost answer looks exactly like a lost request. The browser cannot tell "it never arrived" from "it was done and you did not hear". Sending again could make two reservations. A Pending request holds nothing, so ten copies of Ben's request would all be accepted. Not sending again could leave Ben without one. With a key, sending again is always safe, so the page just does it.

**Who makes the key, and when.** The page does, once per *intention*, not per click. If the server made it, it would be in the answer, and the answer is what got lost. A double click is one intention, so both clicks send one key. When an answer arrives, yes or no, the intention is over. Pressing again after that is a new one.

**Why check the key inside the lock.** Two copies may arrive at the same moment. "Is this key known?" followed by "remember it" is check and change again, with the same gap as in Challenge 3. Inside the lock, the second copy waits, and then finds the key.

**Requests that belong to no item.** Listing makes the item, so no item can hold its key yet. The catalog keeps it, under the lock of the list. The rest is safe without a key: editing a profile or marking as read gives the same result twice, and a second sign-up meets its own email (`There is already an account with that email. Sign in instead.`). That answer differs from the first, and signing in is the right next step after either.

**Threads.** Python web servers run two kinds of functions. An `async def` route runs in the one thread that serves all connections. If it waited for a lock, the whole server would wait with it. A plain `def` route is given to a **thread pool**, a fixed set of threads (40 by default) that take turns with requests. We write only `def` routes. Two requests really are inside the code at once, and Challenge 3's locks do the same job. If all 40 are busy, the next request waits.

**Notifications belong to a member, not to an item.** Writing "Ben asks for your drill" touches Ana's list while the drill's lock is held. That sounds like two locks at once, which Challenge 3 forbids. But the rule is about two *item* locks. The list has a small lock of its own, like the clock: held for a moment, and nothing else is ever taken with it. So no deadlock is possible. The sentence is made in full at that moment, so reading notifications opens no item. That is what ends Challenge 3's habit of visiting every item for news.

Who is told follows the PRD's Notifications table and the domain model's Events table: a request tells the owner, an approval the borrower, a started loan both, a cancellation the other side.

**Reminders** are different, because nothing happened: a time was reached. There are five:

| Reminder | When | Who |
|---|---|---|
| Pickup is near | 1 hour before the start (requests for later only) | both |
| Return is due soon | 1 hour before the due time | borrower |
| Loan is overdue | at the due time | both |
| Return not answered | 24 hours after "it is back" | owner |
| Reservation at risk | when the item may not be ready in time | next borrower |

Each is sent once per record, and only while it is still true. **But who notices the time?** Like deadlines, reminders are found by whoever opens the item next. If nobody looks at the drill between 1 and 2:30 PM, Ben gets no reminder, and that is exactly the borrower who needed one. In use this is less bad than it sounds, since every visit to Explore opens every item. It is still a gap. A late *deadline* never changes an answer, a late *reminder* is useless. Challenge 5 adds a sweep that opens the items on its own.

#### Infrastructure

Still one machine and one process. The clients are now browsers, and the server also hands out the web pages they run.

```
                 ┌──────────────────────────────────────────────────────────┐
                 │                    Your Machine + OS                     │
   Ana           │  ┌─────────────┐          ┌───────────────────────────┐  │
    O  ◄───────► │  │ browser     │◄──┐      │ ResourceHub process       │  │
   /|\           │  │ app.js      │   │      │ (python main.py)          │  │
   Ben           │  └─────────────┘   │ HTTP │                           │  │
    O  ◄───────► │  ┌─────────────┐   ├─────►│ uvicorn: the port         │  │
   /|\           │  │ browser     │◄──┤:8000 │ FastAPI: routes, threads  │  │
                 │  │ app.js      │   │      │ Catalog, desks, locks     │  │
   Operator      │  └─────────────┘   │      │ web/: the pages           │  │
    O  ◄───────► │  ┌─────────────┐   │      └─────────────▲─────────────┘  │
   /|\           │  │ settle.py   │◄──┘                    │ time           │
                 │  └─────────────┘                 OS system clock         │
                 └──────────────────────────────────────────────────────────┘
```

This challenge grows all three: **data** (accounts, sessions, keys, notifications, HTTP), **process** (a thread per request, not per person) and **infrastructure** (a browser, and a web server). The part that decides grows in none of them.

### Compile-Time — How to Implement It

The run-time asks these things of the code:

1. Turn an HTTP request into a call on the right desk, and the result into JSON.
2. Know who is asking.
3. Give a repeated request its first answer.
4. Tell the right people, once.
5. Draw the screens, and show what people wrote without trusting it.

#### What changes in `LendingDesk`

Very little, and no rule. It keeps three more things with the item, `first_results`, `told` and `reminded`. `is_available` becomes a public question, and `TimeRules` gains the two reminder times. Some refusals say which kind they are: `NotAllowed`, `NotFound` and `NotUnderstood` are kinds of `Refused`, so all earlier code still catches them. And there is one new method:

```python
    def once(self, actor: str, key: str, asked: str, act: Callable[[], Any]) -> Any:
        """Run act and keep its answer. If this member used this key before, give that answer again."""
        first = self.first_results.get((actor, key))
        if first is None:
            first = self.first_results[actor, key] = FirstResult(asked, act())
        elif first.asked != asked:
            raise NotUnderstood("That request key already belongs to a different request.")
        return first.answer
```

`asked` is the method, the path and the body as one text. It is there to notice a key used for something else. If `act` fails with an unexpected error, nothing is kept, so a program error does not become a first result.

#### The library: `api.py`

**FastAPI** matches a path to a function, reads the body into the type you name, and refuses what does not fit. **uvicorn** is the server that holds the port and speaks HTTP. A route is short:

```python
    @app.post("/api/items/{code}/reservations")
    def reserve(change: MemberChange, code: str, body: NewReservation) -> Response:
        def act(desk: LendingDesk) -> Reservation:
            start, end = read_period(desk, body.start, body.end)
            if body.kind is ReservationKind.BORROW_NOW:
                return desk.borrow_now(change.who, end)
            return desk.request_later(change.who, start, end)
        return decide(change, code, body, act)
```

Every change to an item goes through `decide`. It is steps 5 to 9 of the walk:

```python
    def decide(change: Change, code: str, body: Body | None, act: Callable[[LendingDesk], Any]) -> Response:
        """One change to one item. The key, the decision and its answer share one hold of the lock."""
        asked = f"{change.what} {body.model_dump_json() if body else ''}"

        def answer() -> Answer:
            try:
                result = act(desk)
            except Refused as refusal:
                return refused(refusal, desk)               # no is an answer too, so it is kept as well
            if isinstance(result, Reservation):
                return Answer(200, json.dumps(show.reservation(desk, result, change.who)))
            return Answer(200, json.dumps(show.details(desk, change.who)))

        with catalog.desk(code) as desk:
            first = desk.once(change.who, change.key, asked, answer)
        return first.response()
```

Things worth noticing:

1. **`change.who` is filled in by a dependency**, a function that FastAPI runs before the route. It reads the cookie and asks `Sessions`. A route cannot forget to check, because without it there is no `who` to pass on.
2. **The answer is text before the lock is given back.** A dictionary could still change while it waits to be sent.
3. **`Body` forbids unknown fields** (`extra="forbid"`). That is what refuses `"borrower": "M-102"`.
4. **`read_period` puts the item's zone on the typed times.** Same `to_utc` as before.

FastAPI's own errors are turned into the same `{"refused": ...}` shape, so the page knows one kind of "no". Bodies over 64 KB are refused unread (`max_body_size`). FastAPI also writes a page at `/docs` that lists the API and lets you try it.

#### The library: `Views`

The console's rules about who sees what now live here, and return plain values instead of lines. `details(desk, who)` gives the calendar to everyone, records only if `desk.sees(who, ...)`, and the pickup code only to the borrower of a Confirmed reservation. That borrower also gets the pickup address, and keeps it until the loan is closed, because the drill has to go back there. The owner reads how many wrong codes were tried (`wrong_tries`), so that Ana knows how many are left. A stranger's calendar row says `"what": "taken", "id": null`. The browser never receives what it should hide, since anyone can read what a browser received.

#### The model and library: `Member`, `Members`

`Member` gains `email`, `password` and `profile`. The password field never holds the password:

```python
def hash_password(password: str, salt: bytes) -> str:
    """Slow on purpose: about 0.2 seconds and 16 MB of memory for one guess."""
    hashed = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)
    return f"{salt.hex()}:{hashed.hex()}"
```

A **hash** goes one way: from the password you get the text, from the text you do not get the password. To check a sign-in, hash what was typed and compare. The **salt** is random and different per member. Without it, two members with the same password would have the same text, and one prepared list would break everybody. **scrypt** is slow and needs memory, so whoever steals the list can try few guesses per second.

Members can now change while the program runs, so `Members` gets a lock. Hashing happens outside it, or one sign-in would stop all others for 0.2 seconds. That opens the old gap once more: forty guesses sent at once could all pass "fewer than five wrong tries" before one is counted. So a try is counted *before* the password is checked, and the count is removed on success.

#### The library: `Sessions`

After sign-in the server makes a random token of 43 characters, notes "this token is M-102, for 14 days", and sends it as a **cookie**, a value the browser stores and returns with every request to this site:

```
set-cookie: session=HGgPncTH...; HttpOnly; Max-Age=1209600; Path=/; SameSite=lax
```

The cookie holds no name and no ID, only something nobody can guess. The server does the knowing, so signing out can really end a session. `HttpOnly` hides the cookie from scripts on the page. The product will be public later; from then on the cookie also needs `Secure`, which allows it over encrypted connections only.

**A request from another site.** The browser adds the cookie by itself. So a page on another site could make Ana's browser send "retire my drill", with Ana's cookie on it. `SameSite=lax` tells the browser not to add the cookie to such requests. Another program on your own machine counts as the same site, though, so we also look at `Origin`, the header in which the browser names the page that sent the request:

```python
def from_our_pages(request: Request) -> None:
    """A browser names the site that a request comes from. Refuse changes asked for by another one."""
    origin = request.headers.get("origin")
    if request.method != "GET" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise NotAllowed("This request comes from another site.")
```

This is safe only because no `GET` changes anything a member asked for.

#### The library: `Notifier`, and `Notifications`

The desk already writes an activity entry for every change (BR-17). So nobody has to add "and tell Ana" to twenty methods. The `Notifier` reads the entries it has not read yet, and looks each up in one table:

```python
NOTICES = [
    ("R", "requested", "Reservation requested", OWNER, "{borrower} asks for {item}, {period}."),
    ("R", "approved", "Reservation confirmed", BORROWER,
     "Confirmed: {item}, {period}. The pickup code is under My borrowing."),
    ...
```

It is called in one place, the door that everybody uses:

```python
        with lock:
            desk.apply_deadlines()
            try:
                yield desk
            finally:
                self.tell(desk)             # still inside the lock, also after a refusal
```

`desk.told` counts the entries already told, so nothing is told twice. `desk.reminded` holds the reminders already sent. An entry that matches no row tells nobody, as with a changed window. A changed pickup address does tell somebody: whoever has a Confirmed reservation or an open loan, because that person will go there. The notification never contains the pickup code or address. `Notification` has the fields of the domain model, plus the finished sentence (`text`), which is an addition here. "Mark all as read" sends the newest ID on the screen, so one that arrived a second ago stays unread.

#### The frontend: `web/`

Five files and one font, no build step and no framework:

| File | Holds |
|---|---|
| `index.html` | an almost empty page: the navigation, one place for messages, one for the screen |
| `style.css` | the looks: colors, sizes, and what changes on a phone |
| `parts.js` | small pieces that every screen uses: `el` makes an element, `chip` shows a state, `field` makes a labeled field, `show` writes a time |
| `calendar.js` | the calendar of one item |
| `app.js` | the way to the server, the forms, and one function for each screen |
| `fonts/` | Source Sans 3, one file of 170 KB, with its license |

The font is served from here too, so no other company learns who visits. `api.py` sends every file with `Cache-Control: no-cache`. The browser may keep a file, but asks each time whether it is still the newest, so nobody runs an old page against a new server.

The address after `#` names the screen, so the Back button works. The page decides nothing. **What the state of a record forbids is not offered:** an item on loan has no "Retire item", and a sentence says why. **What only the time forbids stays:** Ana can press "Hand over" one minute too early, because her page may be older than she thinks. The desk answers both.

The part that matters most is the one that sends a change:

```js
const unanswered = new Map();       // what was asked -> its request key, until an answer arrives

async function change(method, path, body) {
  const asked = JSON.stringify([method, path, body]);
  const key = unanswered.get(asked) ?? crypto.randomUUID();
  unanswered.set(asked, key);
  for (let wait = 500; ; wait *= 2) {
    try {
      const answer = await call(method, path, body, key);
      unanswered.delete(asked);                 // yes: this intention is finished
      return answer;
    } catch (problem) {
      if (problem instanceof Refusal) unanswered.delete(asked);         // no is an answer too
      if (problem instanceof Refusal || wait > 2000) throw problem;
      await new Promise(done => setTimeout(done, wait));                // no answer: same key again
    }
  }
}
```

The same request without an answer *is* the same intention, so the map finds the key again: on a double click, on a retry, and when Ben presses again after the page gave up. If he changes the time first, it is a different request and gets a new key. A status of 500 or more counts as no answer too, because it says that something broke, and not what was decided.

The calendar shows the difference between drawing and deciding. The server sends periods: a window, a block of the owner, a reservation with its 30 minutes for the inspection. `dayParts` cuts them into the parts of one day:

```js
// What one day holds: [{ what, from, to }] in minutes, in order and without overlap. Free time that is over is left out.
export function dayParts(rows, day, now) {
  const next = plus(day, 1), today = [];
  for (const { what, start, end } of rows) {
    const from = what === "open" && wall(start) < now ? now : wall(start), to = wall(end);
    if (from < to && from.slice(0, 10) < next && to > day + "T00:00")
      today.push({ what, from: from < day ? 0 : minutes(from), to: to.slice(0, 10) > day ? 1440 : minutes(to) });
  }
  const cuts = [...new Set(today.flatMap(part => [part.from, part.to]))].sort((a, b) => a - b), parts = [];
  cuts.slice(1).forEach((to, n) => {
    const what = today.filter(part => part.from <= cuts[n] && to <= part.to)
      .map(part => part.what).sort((a, b) => RANK[b] - RANK[a])[0];
    const last = parts.at(-1);
    if (what && last?.what === what && last.to === cuts[n]) last.to = to;
    else if (what) parts.push({ what, from: cuts[n], to });
  });
  return parts;
}
```

Where two periods overlap, the stronger one wins (`RANK`): taken before owner's block, and that before open. So a window from 9 AM to 6 PM with a reservation from 2 to 5 PM reads: free 9:00 AM to 2:00 PM, taken 2:00 PM to 5:30 PM, free 5:30 PM to 6:00 PM. `dayParts` knows nothing about shortest and longest loans or who may borrow. Before Cal sends anything, Reserve asks `.../free`, and even that is only information. The desk decides when the request arrives.

Two small functions keep times honest. `wall(time)` takes the first 16 characters, the clock beside the item, and `show(time)` writes them as words. The browser's own zone never takes part.

**What people write is shown as text.** Ana may name her drill `<img src=x onerror=...>`. If the page put that into its HTML, the browser would run it for everyone who looks, signed in as they are. So every element is made by `el` in `parts.js`, which gives it text, and nothing ever assigns `innerHTML`. A second wall stands in `index.html`: a Content-Security-Policy line tells the browser to use scripts, styles and fonts from this server only. It also blocks a `style` attribute in the HTML. The bars of the calendar need widths that no stylesheet can know, so `calendar.js` sets `piece.style.width` from a script, which the policy allows.

### Build order

1. Copy `challenge-3-lending-desk` to `challenge-4-lending-desk` and run its tests. Delete `client.py`, `server.py` and later `console.py`; keep its time functions in `text.py`.
2. Add `Members` with accounts and `Sessions`. Test both without HTTP.
3. Write `Views` and the `GET` routes, with sign-in. Read an item with a browser at `/docs`.
4. Add `once`, `decide` and the routes that change things. Send one request ten times.
5. Add `Notifications` and the `Notifier`, and hook it into `Catalog.desk`. Test every row of the table against a desk, then the reminders with the clock.
6. Build `parts.js` first, then `calendar.js`, and try `dayParts` with a few periods. Then build `app.js` in the order of one loan: sign-in, My equipment, Explore, Item, Reserve, Incoming requests, My borrowing, Pickup and return. Then the other two.
7. Add `settle.py`, `--demo` and the demo bar.
8. Write the browser tests under Done When.

## Run It

```bash
cd solution
python main.py --demo
```

```
Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with demo-password
ResourceHub is open on http://127.0.0.1:8000. Ctrl+C closes it, and everything is forgotten.
```

Open the address twice: as Ana in a normal window, as Ben in a private one. (Two tabs of one window share a cookie, so they are one person.)

| Who | Does this | Reads |
|---|---|---|
| Ana | My equipment, Manage, "Add an availability window": Jan 9, 2027, 9 AM to 6 PM, Add window | `Added. The window is open.` |
| Ben | Explore, the drill, Reserve. January 9, 2 PM to 5 PM | `Free for this whole time.` |
| Ben | Send request | `Request sent. R-1 is Pending. Ana has until Sat, Jan 9, 2027, 10:00 AM to answer. The time is not held until then.` |
| Ana | Incoming requests, Approve | `Approved. R-1 is Confirmed. Ben has it from Sat, Jan 9, 2027, 2:00 PM to 5:00 PM.` |
| Ben | reload My borrowing | the code `4821` and the address |
| Ana | the yellow bar: +1 day, four times +1 hour | `It is Sat, Jan 9, 2027, 2:00 PM` |
| Ana | My equipment, Manage, Pickup and return: `4821`, "Good", Hand over | `Handed over. Ben has it now. EQ-1001 is On loan.` |
| Ben | Pickup and return, It is back | `Ana is asked to confirm it. EQ-1001 is On loan.` |
| Ana | reload, Acknowledge the return | `Return acknowledged. EQ-1001 is Awaiting inspection. Inspect it before it can be lent again.` |
| Ana | Condition "Clean", Pass: release it | `Passed. EQ-1001 is In service and ready.` |

Then the second half of the challenge. `repeat.py` (about 45 lines, standard library) signs in as Ben and sends one request ten times, in three ways. Restart the demo first, then run `python repeat.py` in another terminal:

```
one key, one after another    10 answers, 1 reservation: R-1
one key, at the same moment   10 answers, 1 reservation: R-2
a new key every time          10 answers, 10 reservations: R-3, R-4, R-5, R-6, R-7, R-8, R-9, R-10, R-11, R-12
```

The third line is what a nervous finger would do without keys. And if Ana had answered "It is not back", the operator would see this:

```
$ export OPERATOR_KEY=demo-operator
$ python settle.py
EQ-1001 Cordless power drill: L-1 is Disputed.
  Ana (owner): The porch was empty
  Ben (borrower): I left it on the porch
$ python settle.py EQ-1001 back
Settled. EQ-1001 is Awaiting inspection.
```

## Done When

The PRD's check is: **an owner and a borrower complete a loan in two browsers, and sending one request 10 times creates one reservation.**

For the first half, use **Playwright** (`pip install playwright`, then `playwright install chromium`), a library that drives a real browser from Python. Each person gets a browser context, which has its own cookies.

| Test | Expects |
|---|---|
| Ana on a desktop and Ben on a phone screen go through a whole loan, through the pages only (the test itself moves the clock) | the loan ends as Returned; Ben's browser is set to Tokyo and still reads 2 PM; no script errors |
| One request 10 times, one after another, and 10 times at once (20 rounds, eager switching from Challenge 3) | one reservation, and ten equal answers |
| The same without a shared key | ten reservations; this shows that the test can fail |
| `borrow` 10 times at once; a handover twice | one reservation, one pickup code; one loan |
| The network drops the first two answers | the page asks again by itself, three times one key, one reservation |
| A form submitted 10 times in a row by the page | one reservation |

The PRD's exception rows:

| PRD exception | Test |
|---|---|
| Same request is sent twice (marked 4) | the rows above, with the same answer both times |
| Owner never answers "it is back" (marked 2; the reminder was left for now) | after 24 hours Ana has one reminder, after 48 hours the return is Disputed |

And the rest:

| Area | Test |
|---|---|
| Keys | a refusal is repeated after the slot became free; one wrong code sent 10 times counts once; a changed body is refused; Cal gets nothing with Ben's key; listing 10 times at once lists one item |
| Accounts | the stored password is unreadable; 40 wrong sign-ins at once are five tries; a stranger who uses up the five tries does not lock Ana out; a cookie copied before signing out is worthless after; two sign-ups with one email at once make one account; nobody can take the name of the operator or of the product, which the history shows for whoever is no member |
| Access | every route except signing up, in and out, and the demo's, answers 401 without a session; a request from another origin answers 403; the code reaches only Ben, and only while R-1 is Confirmed; the address reaches Ben until the loan is closed, and Cal never; only Ana reads how many wrong codes were tried |
| Notifications | every kind of activity entry either has a row in the table or is on a list of those that tell nobody; the five reminders come once each, at the right minute; a new pickup address is told to the borrower who needs it, and to nobody else; none comes if nobody opens the item |
| Search | each filter; "available now"; a result that has gone out of date is refused by the desk (BR-14) |
| Screens | all ten and the three pages behind My equipment, 390 and 1280 pixels wide: nothing sticks out, every button and field is at least 40 pixels high; text stands out from its ground by at least 4.5 to 1, borders of fields by 3 to 1; an item named `<img ...>` appears as those characters; the policy blocks nothing of ours |
| Calendar | what a day holds, in ten cases, and its bar; another month, across the change of clocks; a booking over several days with the keyboard only |
| Pickup and return | in twelve states, Ana and Ben are each offered what is possible, and nothing that is always refused; Enter in a field decides nothing in the inspection |
| Questions and focus | before "Retire item" the page asks; the keyboard stays inside the question, and Escape changes nothing; a new screen begins at its heading |
| Load | 100 borrow requests at once through HTTP: one 200, 99 times 409 (QR-01); 20 clients with 100 random requests each: no error, no broken rule |

**Every earlier test still passes.** Those of the console and the line protocol went away with them, and what they checked is now checked through HTTP: who sees what, the next free time, input that makes no sense.

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md).

## What's Missing

- **Memory after closing.** Ctrl+C now loses accounts too. Saving is Challenge 5.
- **Reminders on time.** They wait until someone opens the item. Challenge 5 adds a background sweep.
- **A reload forgets unanswered keys.** They live in the page. After a reload, look at My borrowing before you ask again.
- **Fast search.** Every search opens every item in turn, one lock after another. Fine for a hundred, not for 100,000. Challenges 6 and 7 begin on that, and 17 gives search a view of its own.
- **Which request failed, and why.** A 500 leaves only a line in the terminal. Challenge 8.
- **Limits on the number of requests.** Only sign-ins and pickup codes are limited, and somebody with many addresses gets five tries from each of them. General limits come in Challenge 11.
- **Email.** Nobody checks that an address is real, and a forgotten password stays forgotten. Sending email starts in Challenge 14. The PRD does not mention resetting a password or closing an account.
- **More than one machine.** The server listens on `127.0.0.1` only, without encryption. The product goes public after Challenge 10.

## Notes

- **A good core does not know who is calling.** The desk went from a keyboard to a socket to a browser, and its rules did not notice. If a new way in makes you change a rule, the rule was in the wrong place.
- **No answer is not the same as no.** Over a network there are three results: yes, no, and silence. Every program that sends requests must decide what to do with silence. "Ask again, with the same key" works from here to the last challenge, where queues and shards repeat requests all the time.
- **The browser belongs to the visitor.** Anyone can change `app.js` in their own browser, or send requests without it. So the page makes things pleasant and the server makes them true. Never send what someone may not see, and never believe who they say they are.
- **Count first, check after.** The key, the sign-in tries and the booking are one lesson in three places: whatever limits something must be claimed before the slow part, not after.
- **The activity list turned out to be a list of events.** The notifier reads it in order, remembers how far it got, and never touches the desk's rules. Challenge 15 does exactly this with other machinery.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| `web/` | Web app: the same screens with the same look; later challenges add only what they need | stays |
| `settle.py` and its key | Operator, still without a screen | stays |
| `decide` and the routes that change things | Booking commands, in several identical app copies | 9, 10 |
| The `GET` routes over every desk | Read queries, from a shared cache, read replicas and ready-made read views | 11, 12, 17 |
| `first_results`, kept with the item | rows in the item's shard, saved in the same transaction as the change | 5, 10, 13 |
| `Members`, `Sessions` | Member data; the count of open borrowings joins it | 5, 18 |
| `Notifications` | Notifications, kept and never rebuilt | 5 |
| `Notifier` reading the activity list | Event consumers reading the event log | 15 |
| Reminders found when an item is opened | a sweep, then background jobs, then the reservation workflow | 5, 14, 18 |
