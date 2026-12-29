# ResourceHub: the challenges, for your own solution

ResourceHub is a web app where neighbors lend and borrow equipment. Its central promise: **the same item is never promised to two people at the same time.**

This branch has all 22 writeups and no programs. Build the product in your own style, and use our solution as a reference.

## How to work with it

1. Read the [product requirements](docs/prd.md) and the [domain model](docs/domain-model.md).
2. Make a branch of your own from this one.
3. Open a challenge and read "Problem" and "Product". Then try to build it. Use any language you like.
4. Compare with "Programming", where the writeup explains our way in Python. It contains parts of our code.
5. Check your program with the list under "Done When".
6. For the whole program, its tests and the saved results, look at the branch in the last column.

Put your programs into folders beside `challenges`, such as `challenge-0-lending-desk`. The writeups use these names for your own folders: "Copy `challenge-3-lending-desk` to `challenge-4-lending-desk`" means that you go on with your last program.

Do the challenges in order. Each one builds on the one before, except Challenge 20, which stands alone.

| Challenge | Writeup | Our solution is in the branch |
|---|---|---|
| 0 | [One Item, One Borrower](challenges/challenge-0/README.md) | `challenge-00-one-item-one-borrower` |
| 1 | [Many Items, One Borrower](challenges/challenge-1/README.md) | `challenge-01-many-items-one-borrower` |
| 2 | [Many Items, Many People](challenges/challenge-2/README.md) | `challenge-02-many-items-many-people` |
| 3 | [Multiple Clients, Concurrent Access](challenges/challenge-3/README.md) | `challenge-03-concurrent-access` |
| 4 | [HTTP](challenges/challenge-4/README.md) | `challenge-04-http` |
| 5 | [SQLite](challenges/challenge-5/README.md) | `challenge-05-sqlite` |
| 6 | [Caching](challenges/challenge-6/README.md) | `challenge-06-caching` |
| 7 | [Pagination](challenges/challenge-7/README.md) | `challenge-07-pagination` |
| 8 | [Observability](challenges/challenge-8/README.md) | `challenge-08-observability` |
| 9 | [Multiple Server Instances](challenges/challenge-9/README.md) | `challenge-09-multiple-servers` |
| 9.5 | [Containerization](challenges/challenge-9.5/README.md) | `challenge-09-5-containerization` |
| 10 | [Central Postgres](challenges/challenge-10/README.md) | `challenge-10-central-postgres` |
| 11 | [Distributed Cache (Redis)](challenges/challenge-11/README.md) | `challenge-11-redis-cache` |
| 12 | [Read Replicas](challenges/challenge-12/README.md) | `challenge-12-read-replicas` |
| 13 | [Sharding](challenges/challenge-13/README.md) | `challenge-13-sharding` |
| 14 | [Task Queues](challenges/challenge-14/README.md) | `challenge-14-task-queues` |
| 15 | [Event-Driven Architecture (Kafka)](challenges/challenge-15/README.md) | `challenge-15-kafka-events` |
| 16 | [Timeouts and Circuit Breakers](challenges/challenge-16/README.md) | `challenge-16-timeouts-circuit-breakers` |
| 17 | [CQRS](challenges/challenge-17/README.md) | `challenge-17-cqrs` |
| 18 | [Workflow Orchestration](challenges/challenge-18/README.md) | `challenge-18-workflow-orchestration` |
| 19 | [Leader Election](challenges/challenge-19/README.md) | `challenge-19-leader-election` |
| 20 | [Consensus](challenges/challenge-20/README.md) | `challenge-20-raft-consensus` |

The diagrams are `.png` pictures. The `.excalidraw` files beside them can be edited at [excalidraw.com](https://excalidraw.com).

## Documents

| Document | Read | PDF |
|---|---|---|
| Product requirements | [prd.md](docs/prd.md) | [prd.pdf](docs/prd.pdf) |
| Domain model | [domain-model.md](docs/domain-model.md) | [domain-model.pdf](docs/domain-model.pdf) |
| Architecture | [architecture.html](docs/architecture.html), open it in a browser | [architecture.pdf](docs/architecture.pdf) |
| UI/UX | [ui-ux.md](docs/ui-ux.md), with a [clickable design](docs/design/index.html) and a [style guide](docs/design/styleguide.html) | [ui-ux.pdf](docs/ui-ux.pdf) |

GitHub shows `.html` files as code. Download the branch and open them on your computer.

## All branches

| Branch | What it adds |
|---|---|
| `product-foundation` | Product requirements, domain model, architecture, UI/UX |
| `challenge-00-one-item-one-borrower` | Challenge 0: One Item, One Borrower |
| `challenge-01-many-items-one-borrower` | Challenge 1: Many Items, One Borrower |
| `challenge-02-many-items-many-people` | Challenge 2: Many Items, Many People |
| `challenge-03-concurrent-access` | Challenge 3: Multiple Clients, Concurrent Access |
| `challenge-04-http` | Challenge 4: HTTP |
| `challenge-05-sqlite` | Challenge 5: SQLite |
| `challenge-06-caching` | Challenge 6: Caching |
| `challenge-07-pagination` | Challenge 7: Pagination |
| `challenge-08-observability` | Challenge 8: Observability |
| `challenge-09-multiple-servers` | Challenge 9: Multiple Server Instances |
| `challenge-09-5-containerization` | Challenge 9.5: Containerization |
| `challenge-10-central-postgres` | Challenge 10: Central Postgres |
| `challenge-11-redis-cache` | Challenge 11: Distributed Cache (Redis) |
| `challenge-12-read-replicas` | Challenge 12: Read Replicas |
| `challenge-13-sharding` | Challenge 13: Sharding |
| `challenge-14-task-queues` | Challenge 14: Task Queues |
| `challenge-15-kafka-events` | Challenge 15: Event-Driven Architecture (Kafka) |
| `challenge-16-timeouts-circuit-breakers` | Challenge 16: Timeouts and Circuit Breakers |
| `challenge-17-cqrs` | Challenge 17: CQRS |
| `challenge-18-workflow-orchestration` | Challenge 18: Workflow Orchestration |
| `challenge-19-leader-election` | Challenge 19: Leader Election |
| `challenge-20-raft-consensus` | Challenge 20: Consensus |
| **`challenge-writeups`** (this one) | All writeups without our programs, to build your own |
| `product-demo` | The finished product with sample data, for GitHub Codespaces or your own computer |
