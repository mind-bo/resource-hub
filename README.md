# ResourceHub demo

The finished product, ready to try, with sample people, items and loans. It is the program of Challenge 19 with starting data around today's date.

## Open it in GitHub Codespaces

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/mind-bo/resource-hub/tree/product-demo?quickstart=1)

Anyone with a GitHub account can do this. Nothing is installed on your computer.

1. Press the button above.
2. On the page that opens, press **Create codespace**. Without the button: choose the branch `product-demo` on GitHub, then press **Code**, **Codespaces**, **Create codespace on product-demo**.
3. Wait. The first start takes several minutes, because everything is downloaded and built. The terminal says "ResourceHub is ready".
4. Open the **PORTS** tab and open port **8000**. Port **8025** is the inbox with the demo's email.

If the demo did not start by itself, run `bash .devcontainer/start.sh` in the terminal.

**Show it to somebody without a codespace:** in the PORTS tab, right-click port 8000, choose **Port Visibility**, then **Public**, and send the address. Anyone with the address can then use the demo while the codespace runs. Set it back to **Private** afterwards.

**Cost and time:** the codespace belongs to the person who opens it and uses their free monthly hours. It stops after 30 minutes without use, and all data stays. Open it again from [github.com/codespaces](https://github.com/codespaces). Delete it there when you no longer need it, because a stopped one still uses storage.

## Or run it on your own computer

You need [Docker Desktop](https://www.docker.com/products/docker-desktop), about 4 GB of free memory, and the ports 8000 and 8025.

Get the files with Git. You can also press **Code**, then **Download ZIP** on this branch, and unpack the file.

```
git clone -b product-demo https://github.com/mind-bo/resource-hub.git
cd resource-hub
```

Start Docker Desktop. Then start the demo from that folder:

- **Windows:** double-click `1 Start.bat`. [READ ME FIRST.txt](READ%20ME%20FIRST.txt) explains the other files.
- **Mac and Linux:** run `bash .devcontainer/start.sh`, then open http://localhost:8000.

## Who to sign in as

The password is `demo-password` for everybody.

| Person | What you see |
|---|---|
| nora@example.com | Lends. A request waits, a tent has to be inspected, a tiller is in maintenance, a drill is on loan |
| leo@example.com | Borrows. A drill until tomorrow, and a request that waits for its owner |
| marcus@example.com | His oscilloscope is overdue, and somebody waits for it |
| helen@example.com | Has to say whether her kayak is back |
| mei@example.com | Disagrees about the return of her sewing machine |
| daniel@example.com | Has a camera that its borrower reported missing |

Also: priya, tomas, grace, owen, samira and ruth, all `@example.com`. To see both sides at once, open the second person in a private window.

These passwords are public. Do not put real names, addresses or passwords into the demo.

## Things to do

| What | Command, in this folder |
|---|---|
| Stop, and keep the data | `docker compose stop` |
| Start again | `bash .devcontainer/start.sh` |
| Return to fresh starting data | `docker compose down --volumes`, then start again |
| List the returns that an operator has to settle | `docker compose exec -e OPERATOR_KEY=demo-operator a python /app/settle.py` |
| Settle one of them | the same command with an item and `back` or `lost` at the end, such as `EQ-1031 back` |
| Remove it completely | `docker compose down --volumes --rmi all` |

The data runs in real time, so after a few days loans are overdue and requests have expired. Return to fresh data before you show it to somebody.

## Settings

The first start copies [.env.example](.env.example) to `.env`. Change `.env` and start again.

| Setting | Meaning |
|---|---|
| `JUMPS` | `on` adds buttons that jump ahead by 10 minutes, an hour or a day |
| `RESEND_API_KEY`, `RESEND_TO` | Real email to your own address through resend.com. Empty: all letters stay in the inbox on port 8025 |

`.env` is in `.gitignore`. Never commit it. In Codespaces you can save the two Resend values as [Codespaces secrets](https://github.com/settings/codespaces) instead.

## Test it

The tests start their own copy from nothing and delete it at the end. They use the same ports **and the same name as the demo, so they delete the demo's data**. They need about 8 minutes, Docker, Python 3.13 and Google Chrome at `/usr/bin/google-chrome` (Linux or WSL).

```
python3.13 -m venv .venv
.venv/bin/pip install pytest httpx playwright
.venv/bin/python -m pytest tests
```

There is no saved test report for the demo. The saved results of the program itself are in the branch `challenge-19-leader-election`.
