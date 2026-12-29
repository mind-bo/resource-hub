# Testing Challenge 18: Workflow Orchestration

We tested this program, and the results are saved. You do not have to run anything again to read them.

- [results/behavior.md](results/behavior.md): what was done, what was expected and what happened.
- [results/test-report.md](results/test-report.md): every test with its result and time. 2,348 tests, all passed, one of them at the second try.
- `results/raw/`: the output of pytest, and `run.json` with the fingerprint of the code that was tested.

## Set up once

You need Python 3.13 on Linux or in WSL on Windows. You also need Docker, and it must be running. The browser tests also need Google Chrome at `/usr/bin/google-chrome`.

In the top folder of this branch:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r testing/requirements.txt
```

## Run all tests

```bash
python testing/run.py 18
```

This takes about 1½ hours on a computer with 4 processors. It tests a copy of `solution` and writes new reports to `my-results`. The saved results stay as they are. A test that fails is tried a second time, and the report says so.

## Run a part, or test your own program

```bash
cd solution
python -m pytest tests/test_accounts.py
```

```bash
python testing/run.py 18 --code path/to/your/program --results path/to/your/results
```

Our tests call the functions of our program by name. They fit your own program only if it has the same files and functions.

## Before you run tests with Docker

- Stop a product of any challenge that is running: `docker compose down` in its `solution` folder. The products and their tests share names and ports (8000, 8025 and 5432 to 5434).
- The first run downloads the images.
- The tests with containers remove their containers and data at the end. Data that you made in the same product goes with them.
