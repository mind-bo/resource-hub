"""A small mail server that can also be bad. In the product this is Mailpit, see test_container.py."""
import socketserver
import threading
from contextlib import contextmanager
from email import message_from_bytes, policy


class Postbox(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self, port=0):
        self.letters, self.mood, self.refused, self.calls = [], "well", set(), 0
        self.over = threading.Event()
        super().__init__(("127.0.0.1", port), Call)
        self.address = f"127.0.0.1:{self.server_address[1]}"

    def handle_error(self, request, client_address):
        pass                        # a worker was killed in the middle of its letter

    def ids(self) -> list[str]:
        return [letter["Message-ID"] for letter in self.letters]


class Call(socketserver.StreamRequestHandler):
    def handle(self):
        """Moods: well, hangs, busy (451 to everything), deaf (takes the letter and never says so)."""
        box, to = self.server, ""
        box.calls += 1
        if box.mood == "hangs":
            return box.over.wait(60)
        self.say("220 here")
        while line := self.rfile.readline().decode():
            word = line.split()[0].upper() if line.strip() else ""
            if word == "QUIT":
                return self.say("221 bye")
            if word == "RCPT":
                to = line[line.index("<") + 1:line.index(">")]
            if box.mood == "busy":
                self.say("451 later")
            elif word == "RCPT" and to in box.refused:
                self.say("550 nobody here")
            elif word == "DATA":
                self.say("354 go on")
                text = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    if not part:
                        return
                    text += part
                box.letters.append(message_from_bytes(text, policy=policy.default))
                if box.mood == "deaf":
                    return box.over.wait(60)
                self.say("250 have it")
            else:
                self.say("250 fine")

    def say(self, words):
        self.wfile.write(f"{words}\r\n".encode())


@contextmanager
def postbox(port=0):
    with Postbox(port) as box:
        threading.Thread(target=box.serve_forever, args=[0.02], daemon=True).start()
        try:
            yield box
        finally:
            box.over.set()
            box.shutdown()
