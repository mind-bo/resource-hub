"""Letters to one real inbox, through the web interface of Resend: https://resend.com/docs/api-reference/emails/send-email

python resend.py          sends one letter as a try, and says what became of it"""
import json
import os
import sys
import urllib.error
import urllib.request
from email.message import EmailMessage
from http.client import HTTPException

from breaker import Breaker
from log import note
from main import TEST_BORROWER, TEST_OWNER

ADDRESS = "https://api.resend.com/emails"
SENDER = "ResourceHub <onboarding@resend.dev>"      # Resend's own address for tries. It delivers only to the address of the account
REAL = {TEST_OWNER, TEST_BORROWER}
PATIENCE = 5                # seconds for an answer
REST = 30                   # seconds without a try, after one that failed. The local inbox takes the letters meanwhile


class Resend:
    """The key comes from .env, and is never written anywhere."""

    def __init__(self, key: str, inbox: str, address: str = ADDRESS):
        self.key, self.inbox, self.address = key.strip(), inbox.strip(), address
        self.breaker = Breaker("resend", REST)

    def takes(self, member_email: str) -> bool:
        return bool(self.key and self.inbox) and member_email in REAL

    def deliver(self, letter: EmailMessage) -> bool:
        """Did Resend take it? If not, whatever the reason, the letter goes to the local inbox."""
        if not self.breaker.lets_through():
            return False
        try:
            self.send(f"[to {letter['To']}] {letter['Subject']}", letter.get_content(), f"{letter['Message-ID']} {letter['Date']}")
        except (OSError, HTTPException, ValueError) as error:   # no internet, no answer in time, a no, or signs in the key that no key has
            self.breaker.failed(error)
            note("resend-did-not-take-it", error=type(error).__name__, status=getattr(error, "status", None))
            return False
        self.breaker.worked()
        note("sent-by-resend")
        return True

    def send(self, subject: str, text: str, once: str) -> None:
        """once: a second letter with the same words here is not sent again."""
        body = {"from": SENDER, "to": [self.inbox], "subject": subject, "text": text}
        request = urllib.request.Request(self.address, json.dumps(body).encode(), method="POST", headers={
            "Authorization": f"Bearer {self.key}", "Content-Type": "application/json", "User-Agent": "resourcehub-demo/1.0",
            "Idempotency-Key": once[:256]})
        with urllib.request.urlopen(request, timeout=PATIENCE) as answer:
            answer.read()


def from_environment() -> Resend:
    return Resend(os.environ.get("RESEND_API_KEY", ""), os.environ.get("RESEND_TO", ""))


def main() -> None:
    resend = from_environment()
    if not resend.key:
        sys.exit("There is no key. Open .env, write it behind RESEND_API_KEY= and start the demo again.\nUntil then all letters go to http://localhost:8025")
    if not resend.inbox:
        sys.exit("There is no address behind RESEND_TO= in .env")
    try:
        resend.send("ResourceHub: a try", "This letter came through Resend. So the demo can reach this inbox.\n", os.urandom(16).hex())
    except urllib.error.HTTPError as no:
        try:
            why = json.loads(no.read())["message"]
        except (ValueError, KeyError, TypeError):
            why = no.reason
        sys.exit(f"Resend said no ({no.code}): {why}\nThe letters go to http://localhost:8025 until this is right.")
    except ValueError:
        sys.exit("The key in .env has signs in it that no key has, such as curly quotes. Copy it again from resend.com.\nThe letters go to http://localhost:8025 until this is right.")
    except (OSError, HTTPException) as error:
        sys.exit(f"Resend did not answer ({type(error).__name__}). Is this computer online?\nThe letters go to http://localhost:8025 meanwhile.")
    print(f"Resend took the letter. Look into {resend.inbox}, also into Spam.")


if __name__ == "__main__":
    main()
