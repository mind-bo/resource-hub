# ResourceHub

ResourceHub is a web app where neighbors lend and borrow equipment. Its central promise: **the same item is never promised to two people at the same time.**

This branch has the documents that everything else is built from. It has no program.

| Document | Read | PDF |
|---|---|---|
| Product requirements | [prd.md](docs/prd.md) | [prd.pdf](docs/prd.pdf) |
| Domain model | [domain-model.md](docs/domain-model.md) | [domain-model.pdf](docs/domain-model.pdf) |
| Architecture | [architecture.html](docs/architecture.html), open it in a browser | [architecture.pdf](docs/architecture.pdf) |
| UI/UX | [ui-ux.md](docs/ui-ux.md), with a [clickable design](docs/design/index.html) and a [style guide](docs/design/styleguide.html) | [ui-ux.pdf](docs/ui-ux.pdf) |

GitHub shows `.html` files as code. Download the branch and open them on your computer.

Read them in this order: product requirements, domain model, architecture, UI/UX.

## All branches

The product is built in 22 steps, called challenges. Each has a branch of its own with its writeup, our program, the tests and the saved results. They were solved in this order, and each program goes on from the one before, except Challenge 20, which stands alone.

| Branch | What it adds |
|---|---|
| **`product-foundation`** (this one) | Product requirements, domain model, architecture, UI/UX |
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
| `challenge-writeups` | All writeups without our programs, to build your own |
| `product-demo` | The finished product with sample data, for GitHub Codespaces or your own computer |
