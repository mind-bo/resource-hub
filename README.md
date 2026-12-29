# Challenge 9.5 — Containerization (tooling detour)

**In this branch:** [our program and its tests](solution/) · [what happened when we ran it](results/behavior.md) · [test report, 2,005 tests passed](results/test-report.md) · [how to test it yourself](TESTING.md) · [settings](.env.example)

**Other branches:** Before this: `challenge-09-multiple-servers`. Next: `challenge-10-central-postgres`. The product requirements, domain model, architecture and UI/UX are in `product-foundation`.

Run every command on this page in the folder `solution`.

## Problem

ResourceHub runs on your machine. Now a neighbor wants to run it on hers. She needs Python 3.13 and not 3.11, then the right packages in the right versions, then two terminals with two long commands. If one of these differs, she gets an error that you have never seen, and you say the famous sentence: "it works on my machine".

That sentence is true, and it is the problem. The program depends on things that are not in its folder, and nobody wrote down which. Challenge 9 needed a script to start two copies. Challenge 10 adds a third copy and a database server, and after that no sensible person starts the parts by hand.

In this challenge you write down everything the program needs, in files that a tool can follow. The tool is **Docker**. This is a detour: the product learns nothing new. In particular, **the double booking of Challenge 9 is still there**, now between two containers. Packaging repairs no rule.

## Product

A member sees no difference. Whoever runs the product needs only Docker, and one command:

| Command | What it does |
|---|---|
| `docker compose up --build` | builds the program, starts both copies, and shows what they print. Ctrl+C stops them |
| `docker compose up --build -d --wait` | the same in the background, and comes back when both copies answer |
| `docker compose ps`, `docker compose logs a` | what is running and whether it is healthy, and what copy a printed |
| `docker compose exec a <command>` | runs a command inside copy a |
| `docker compose stop` | stops the programs and keeps everything |
| `docker compose down` | also removes the containers. **The data stays** |
| `docker compose down -v` | also removes the data |

Copy a is at `http://127.0.0.1:8001`, copy b at `http://127.0.0.1:8002`. Both run the demo. `python main.py --demo` works as before for everyone who has Python.

### The strict rules

1. **Nothing on the machine is needed but Docker.** No Python, no packages, no file from another folder.
2. **Data outlives the program.** Stopping, killing or removing a container loses nothing that was confirmed.
3. **No data and no key gets into what we package.** Whoever has the package has everything in it.
4. **Only your own machine can reach the product**, as before.
5. **No rule of the product changes.** The program gets one new option, `--host`, and stops printing a key that you chose yourself.

### What this delivers

The "done when" of this challenge: one command starts everything on a new machine. It delivers no FR, no BR and no exception row. BR-04 stays broken between the two copies until Challenge 10.

## Programming

The thinking order stays the same: **run-time first** (data, process, infrastructure), then **compile-time** (models, libraries).

### Run-time — What's Actually Happening

![Ben's and Cal's browsers run on your machine. Ben sends a POST to borrow EQ-1001 to 127.0.0.1:8001, a published port that leads to port 8000 of container a. Cal sends the same to 127.0.0.1:8002, which leads to port 8000 of container b. Each container runs python /app/main.py with --host 0.0.0.0, not as root, and has a health check. Both were started from one image called resourcehub, which docker compose up --build made. Both are in one network in which a and b are names. Container a keeps demo.db and demo.log in the volume a-data, container b in b-data, both mounted at /data. Each file says that the drill is free, so both people read Confirmed. The double booking of Challenge 9 is still there.](./diagram.png)

Each container stands for a machine. Everything still runs on your own computer, and we did not test separate machines. The inside of a copy is unchanged and shown in Challenge 8.

Four words carry this page. You know the program that is being packaged, so each one can be explained by it.

- An **image** is a folder of files that never changes, plus a note about which command to start. Ours holds a small Linux, Python 3.13, the packages and our code. An image does nothing by itself, just as a program file on a disk does nothing.
- A **container** is a running process that was started from an image and sees only the files of that image. From one image you can start many containers, as you started `main.py` twice in Challenge 9.
- A **volume** is a folder that Docker keeps outside of any container. You **mount** it at a path: what the program writes at `/data` lands there.
- A **published port** is a door from your machine into a container. `127.0.0.1:8001:8000` means: what arrives at port 8001 of this machine goes to port 8000 of the container.

![Left, the folder: Dockerfile, .dockerignore, compose.yaml and requirements.txt are new; database files, logs, .env and the tests stay outside. An arrow "build" leads to the image, a stack of read-only layers: python:3.13-slim with 179 MB, a user that is not root, the packages with 32 MB, and on top our code with 0.6 MB. When the code changes, only the top is made again. Two arrows "start" lead to containers a and b, each one running process with a volume of its own. Below: stop ends the process, down removes the containers and keeps image and volumes, down -v removes the volumes too. A container has its own files, processes and network, and shares the kernel, the clock, the processor and the memory with your machine.](./concept.png)

#### Data

The data has the same shape as in Challenge 9: two files, two truths. What is new is the question **where a file lives**.

A container can write files. They go into a thin layer that belongs to this one container, and when the container is removed, they are gone. That would be fine for a temporary file and a disaster for `demo.db`. A new version of the program always means a new container, so without a volume **every update would delete all reservations**. So everything that must last goes to `/data`, and `/data` is a volume:

| What | Where | Goes away with |
|---|---|---|
| Python, packages, our code | image, read only | `docker image rm` |
| `demo.db`, `demo.log` | volume `a-data` or `b-data` | `docker compose down -v` |
| what the program prints | kept by Docker, `docker compose logs` | the container |
| recent answers, wrong sign-ins | memory of the process | the process |

The log of Challenge 8 is a file next to the database, so it needs no change and lies in the volume too. Docker keeps only the two lines that the program prints at the start.

One small thing changes. The program counts wrong sign-ins for each visitor's address, and in a container every visitor may seem to come from Docker's own address. Then they share one count again. The door of Challenge 10 brings the real address back.

#### Process

`docker compose up --build` does this:

1. It reads `compose.yaml` and finds two services, `a` and `b`, that need the image `resourcehub`.
2. It builds the image by following the `Dockerfile` from top to bottom. Every line that changes files makes one **layer**. A layer whose input has not changed is taken from the last build.
3. It makes a network and the two volumes, if they do not exist yet.
4. It starts one container per service, with the process `python /app/main.py --host 0.0.0.0 --demo`. The program opens its file in `/data`, or makes it, and listens.
5. Every ten seconds Docker runs the **health check** in each container, a small command that asks the program for its first page. If that works, the container is "healthy". `--wait` waits for this.

**A container is not a second computer.** It is a process of your machine that sees less:

| Of its own | Shared with your machine |
|---|---|
| files: only those of the image and the volume | the kernel of the system |
| processes: ours is number 1, and it sees none of your machine's | processor and memory |
| network: its own address, and its own `127.0.0.1` | the clock |
| settings: only those that you pass in | the disk under the volume |

(On Windows and macOS, Docker runs a small Linux for this. "Your machine" is then that Linux.)

**`127.0.0.1` is the trap.** Since Challenge 3 our program listens on `127.0.0.1`, which means "only from this same machine". Inside a container, that is the container. Your browser is outside. We tried it with the old address: the browser gets `Connection reset by peer`, while the health check says "healthy", because it runs *inside*. So the program needs `--host 0.0.0.0`, "from anywhere that can reach this container". Who that is gets decided one step further out, by the published port, and there we write `127.0.0.1` again.

**Stopping is a message.** `docker compose stop` sends the signal SIGTERM to process number 1. uvicorn then takes no new requests, finishes those under way, and ends. After 10 seconds Docker kills whatever is left. A kill loses nothing that was confirmed, as Challenge 5 proved, but a person who is waiting gets no answer. So the signal has to arrive, and that depends on two brackets in the `Dockerfile`, as you will see below.

#### Infrastructure

```
        ┌──────────────────────────────────────────────────────────────────────┐
        │                        Your Machine + OS + Docker                    │
        │                 ┌─ network ───────────────┐                          │
  Ben   │  127.0.0.1      │  ┌───────────────────┐  │      ┌────────────────┐  │
   O  ◄─┼──► :8001 ───────┼─►│ container a :8000 │◄─┼─────►│ volume a-data  │  │
  /|\   │                 │  │ python main.py    │  │ /data│ demo.db, .log  │  │
        │                 │  └───────────────────┘  │      └────────────────┘  │
        │                 │        ▲ both from the image resourcehub          │
  Cal   │                 │        ▼                │                          │
   O  ◄─┼──► :8002 ───────┼─►┌───────────────────┐  │      ┌────────────────┐  │
  /|\   │                 │  │ container b :8000 │◄─┼─────►│ volume b-data  │  │
        │                 │  │ python main.py    │  │ /data│ demo.db, .log  │  │
        │                 │  └───────────────────┘  │      └────────────────┘  │
        │                 └─────────────────────────┘                          │
        └──────────────────────────────────────────────────────────────────────┘
```

Only **infrastructure** grows: an image, two containers, a network, two volumes. **Data** does not grow, and only its place is new. **Process** does not grow. Both programs use port 8000 now, and they do not collide, because each has a network address of its own.

### Compile-Time — How to Implement It

The run-time asks for four things: a list of exact packages, a recipe for the image, a list of what must stay out, and a description of all parts together. That is one file each, and a few changed lines in `main.py`. There is no new model and no new Python library that we call.

#### `requirements.txt`: exact versions

```
# The two we use, and the time zone names
fastapi==0.168.4
uvicorn==0.58.0
tzdata==2026.6
# What those two need, as pip freeze lists it
annotated-doc==0.0.7
...
```

`pip install fastapi` installs whatever is newest today, so two machines built a month apart differ. Install once, run `pip freeze`, and write down what it says, including the packages that came along. Yours may show newer versions, which is fine. What matters is that they are fixed and that the tests passed with them.

**Why `tzdata`?** This is a real case of "works on my machine". The listing form sends the time zone that the browser reports. Some browsers in India report `Asia/Calcutta`, an older name of `Asia/Kolkata`. Python looks for time zones among the files of the system, and `python:3.13-slim` has `America/Detroit` there but not the older names. There the listing would be refused.

On a system that has the older names nobody would ever notice. The package `tzdata` contains all of them, and Python looks there when the system has no answer. Now it no longer matters which system lies below.

#### `Dockerfile`: the recipe

```dockerfile
FROM python:3.13-slim

RUN useradd resourcehub && mkdir /data && chown resourcehub /data

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

USER resourcehub
WORKDIR /data

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --start-interval=1s \
    CMD ["python", "-c", "import urllib.request as web; web.urlopen('http://127.0.0.1:8000/')"]

ENTRYPOINT ["python", "/app/main.py", "--host", "0.0.0.0"]
```

Things worth noticing:

1. **`requirements.txt` is copied before the code.** If a layer changes, all layers after it are made again. The code changes daily and the packages rarely, so the packages come first. After a change in one `.py` file our build took 0.4 seconds, because pip did not run. With a single `COPY . .` above it, every changed comment would install all packages again.
2. **Not root.** Without `USER`, the program would be root inside the container. If somebody finds a hole in it, that is far too much. As `resourcehub` it can write to `/data` and cannot change its own code. A new volume takes over the owner of `/data` from the image, which is why the `chown` stands there.
3. **The working directory is `/data`.** `main.py` saves in the folder in which it is started, so the volume gets `demo.db` with `--demo`, and `resourcehub.db` without. No path had to be configured.
4. **The square brackets in `ENTRYPOINT`.** With them, Docker starts Python itself. Written without them, `ENTRYPOINT python /app/main.py ...`, Docker starts a shell, and the shell starts Python. The signal then goes to the shell, which does not pass it on. We measured both: with brackets a stop takes 0.4 seconds and ends with exit code 0. Without them it takes 10 seconds, and ends with 137, which means killed.
5. **The health check is Python,** because the slim image has no `curl`. It shows that the program answers. It does not show that the database works or that anyone outside can reach it. Docker does nothing by itself when a container is unhealthy. It only says so.

`python:3.13-slim` is a name, and names move: next month it may hold Python 3.13.19. That is a choice made here, because security fixes arrive that way. If you need exactly the same bytes for ever, add the digest: `python:3.13-slim@sha256:...`.

#### `.dockerignore`: what stays out

```
# saved data and logs belong to one machine
**/*.db*
**/*.log*
twice/
# secrets
.env
# not needed to run
...
tests/
```

`COPY . .` takes everything in the folder except what is listed here. Without the first lines, your `demo.db` with its people and password hashes would be in every copy of the image that you give away. Deleting it in a later line of the `Dockerfile` does not help, because the earlier layer still contains it. It must never go in.

#### `compose.yaml`: all parts together

```yaml
name: resourcehub

services:
  a: &copy                                  # remember this block as "copy"
    build: .
    image: resourcehub
    command: ["--demo"]
    environment: ["OPERATOR_KEY"]           # passed on from your shell or .env, if it is set there
    ports: ["127.0.0.1:8001:8000"]          # your machine : container
    volumes: ["a-data:/data"]

  b:
    <<: *copy                               # the same, except for the two lines below
    ports: ["127.0.0.1:8002:8000"]
    volumes: ["b-data:/data"]

volumes:
  a-data:
  b-data:
```

**Compose** is the part of Docker that starts several containers from one file. You write what should exist, and it makes whatever is missing.

1. **`command` is added to `ENTRYPOINT`.** The image knows how to start the program, and this file says in which mode.
2. **`127.0.0.1:` in front of the port matters.** If you write only `8001:8000`, Docker opens the port on all network addresses of your machine, so your whole network can reach a demo whose passwords are on this page.
3. **The service names are addresses.** Inside the network, `http://b:8000` is copy b. Nothing in the product uses this today. In Challenge 10 the copies find their database this way.
4. **Two volumes, on purpose.** Each container stands for a machine with its own disk. If both used one volume, there would be one file and no double booking. But then it would be one machine, as Challenge 9 explained.

#### `main.py`: one option, and one line less

```python
    options.add_argument("--host", default="127.0.0.1", help="who can reach it: 127.0.0.1 is this machine only")
    ...
        operator_key = os.environ.get("OPERATOR_KEY")
        if not operator_key:                    # one that you chose is never printed: Docker keeps what we print
            operator_key = secrets.token_urlsafe(16)
            print(f"The operator's key for settle.py is {operator_key}")
    ...
    uvicorn.run(app, host=given.host, ...)
```

The default stays `127.0.0.1`, so whoever starts the program without Docker is as safe as before.

The operator's key already came from the environment, and that is the right place: the image is the same for everyone, and settings come from outside when it starts. Until now the program printed the key in either case. In a terminal that did little harm. Docker stores what a program prints, so the key would have ended up in a log. For the real product, remove the line `command: ["--demo"]` and put `OPERATOR_KEY=...` into a file called `.env`. Compose reads it, `.dockerignore` keeps it out of the image, and it belongs in `.gitignore` too.

#### `twice.py`: the same race, against copies that already run

`twice.py` started its own two programs from prepared files. With `--at` it takes two addresses instead, and Ana prepares the drills over HTTP. `race` itself is unchanged, because it only ever needed two addresses.

```python
    if given.at:
        rounds = race(*given.at, prepare_running(given.at, given.rounds))
```

`prepare_running` signs in as Ana at both copies, moves the demo clock to Saturday, 2 PM, lists one drill per round, gives it the window from 9 AM to 6 PM, and switches borrow now on.

### Build order

1. Copy `challenge-9-lending-desk` to `challenge-9.5-lending-desk` and run its tests.
2. Add `--host`. Start with `--host 0.0.0.0` and without it, and open the page both times.
3. Write `requirements.txt` from `pip freeze`, and `.dockerignore`.
4. Write the `Dockerfile` without `USER` and `HEALTHCHECK`. Run `docker build -t resourcehub .`, then `docker run --rm -p 127.0.0.1:8001:8000 resourcehub --demo`, and open port 8001. Reserve something, stop it, start it again: everything is gone. That is why there are volumes.
5. Write `compose.yaml` with copy `a` and its volume, and try the same again. Now it stays. Then add `USER`, `HEALTHCHECK` and copy `b`.
6. Add `--at` to `twice.py`, and watch the double booking between two containers.
7. Copy the folder to a new place, delete the image, and start with the one command. Then write the tests.

## Run It

Install Docker (Docker Desktop, or Docker Engine with the Compose plugin; version 28 or newer, because older ones let neighbors in your network reach ports that were opened for 127.0.0.1). Then, in the folder:

```
$ docker compose up --build
...
 Image resourcehub Built
...
 Container resourcehub-a-1 Started
b-1  | Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with demo-password
b-1  | ResourceHub is open on http://0.0.0.0:8000 and saves in demo.db. Ctrl+C closes it.
a-1  | Demo. Sign in as ana@example.com, ben@example.com or cal@example.com with demo-password
a-1  | ResourceHub is open on http://0.0.0.0:8000 and saves in demo.db. Ctrl+C closes it.
```

The program tells you the address as *it* sees it. For you, the copies are at `http://127.0.0.1:8001` and `:8002`. (Signing in at one signs you out at the other, as in Challenge 9. Use a private window for the second.) Press Ctrl+C, and start again in the background:

```
$ docker compose up -d --wait
$ docker compose ps
NAME              IMAGE         COMMAND                  SERVICE   CREATED          STATUS                  PORTS
resourcehub-a-1   resourcehub   "python /app/main.py…"   a         16 seconds ago   Up 1 second (healthy)   127.0.0.1:8001->8000/tcp
resourcehub-b-1   resourcehub   "python /app/main.py…"   b         16 seconds ago   Up 1 second (healthy)   127.0.0.1:8002->8000/tcp
```

**The double booking is still there.** Your machine needs no Python for this, because the script runs inside container a:

```
$ docker compose exec a python /app/twice.py --at http://a:8000 http://b:8000
100 rounds. Confirmed: nobody 0, one 0, both 100
```

**Data and containers.** Remove the containers with `docker compose down`. `docker volume ls` still lists `resourcehub_a-data` and `resourcehub_b-data`. Run `docker compose up -d --wait`, and the 100 drills and their reservations are back. After `docker compose down -v` the list is empty, and the next start makes a new demo. **`-v` is the one dangerous letter on this page.**

**Tools of earlier challenges** work inside the container, where `demo.log` is in the current folder and the program is at its usual address:

```
$ docker compose exec a python /app/explain.py demo.log <request ID>
$ docker compose exec -e OPERATOR_KEY=demo-operator a python /app/settle.py
```

The times that `explain.py` shows are in UTC there, since a container does not know your time zone. The product is not affected, because every item carries its own zone (BR-16).

**What we measured**, on 4 cores, three times each. Your numbers will differ:

| | |
|---|---|
| first start on a "new machine": build, start, both healthy. Downloading `python:3.13-slim` (about 45 MB, once) is not included | 7.0 to 7.1 s, of which pip 3.5 to 3.7 s |
| start again when the image exists, both healthy | 1.9 s |
| build after changing one `.py` file | 0.4 s |
| size of the image on disk | about 220 MB: 179 MB Python image, 32 MB packages, 0.6 MB our code with the page and its font. The rest is the compressed form of our own layers, which Docker keeps as well |

Two containers do not need twice 220 MB. Both use the same read-only layers.

## Done When

What happened when we ran this: [behavior record](results/behavior.md), [test report](results/test-report.md). Where the record says "a wanted failure", the test passes because the product fails.

The PRD's check is: **one command starts everything on a new machine.** We do not have a second machine, so the test makes one as well as it can: it copies the folder to a new place, removes our image, and runs the command with a `PATH` on which there is nothing but `docker`. The Python of your machine cannot help by accident.

| Area | Test |
|---|---|
| One command | from the clean copy, `docker compose up --build -d --wait` ends without an error, Ana can sign in at both copies, and both ports are open on 127.0.0.1 only |
| The known failure | 100 rounds between the two containers: two confirmed in every one. Both files, copied out of the volumes, promise all 100 drills twice, and each file alone promises none twice. Marked as expected, for Challenge 10 to turn round |
| The page | every file under `web/`, asked for at both ports, is the same as in the folder, byte for byte. Both copies give it the same `ETag`, the mark by which a browser asks whether the file it has kept is still the right one |
| Data stays | list an item, kill the container without warning, remove it, start: the item is there. The same after `down`. After `down -v` it is gone |
| A polite stop | send half a request, stop the container, send the other half: the answer is 200, the item is saved, and the exit code is 0. This test fails without the square brackets |
| Not root | the user ID is not 0, and `/app/main.py` cannot be changed |
| Nothing leaks | put a database, a log and an `.env` with a secret into the folder before building: none of it is in the image or in its history. The key does reach the running program |
| The key is not printed | started with `OPERATOR_KEY`, the operator's tool works, and `docker logs` does not show the key |
| Time zones | `America/Detroit`, `Asia/Calcutta` and `US/Eastern` can all be listed |
| Without Docker | `python main.py` still listens on `127.0.0.1` only |

The PRD's exception table has no row for this challenge. **Every earlier test still passes, unchanged.** They run without Docker, as before.

## What's Missing

- **One truth.** Two volumes, two files, and one drill promised twice. Challenge 10 replaces both files with one shared database, which becomes one more service in `compose.yaml`.
- **One address.** People still choose between 8001 and 8002. A common door comes in Challenge 10 as well.
- **Copies that survive a fault.** If copy a stops, its people wait, although b is running. That changes in Challenge 10, when any copy can answer anyone. Nothing here restarts a program that has died. `restart: unless-stopped` would, but first you should see what stops and why.
- **More than one computer.** Compose starts everything on one. The PRD's 9 to 11 speak of several machines, and our containers only stand for them.
- **Backups.** A volume is safe from `down`, and not from a broken disk or from `-v`. The PRD names no challenge for this.

## Notes

- **An image is what you ship, a container is what runs, a volume is what you must not lose.** If you know for every file which of the three it belongs to, you have understood Docker.
- **Containers are meant to be thrown away.** You do not repair or update one. You build a new image and start a new container. This works only because no data lives in it.
- **Write down what you depend on.** The Python version, the packages, the time zone names: each was a silent assumption before, and is now a line in a file.

### Toward the final architecture

| Today | Becomes | In challenge |
|---|---|---|
| Two containers from one image | App copies, several identical, which can all answer everyone | 10 |
| Volumes `a-data` and `b-data` | one volume of the Central Postgres. The copies then keep only their logs | 10 |
| Names `a` and `b` in the network | names by which copies find Postgres, and later Redis | 10, 11 |
| `docker compose up` for one program twice | the same command for copies, door, database and cache | 10, 11 |
