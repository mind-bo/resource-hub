"""Stands for api.resend.com in the tests, with encryption. What it answers depends on the key and on the address, as the real one does."""
import json
import ssl
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

got, answered = [], {}


class Fake(BaseHTTPRequestHandler):
    def answer(self, status, body):
        text = json.dumps(body).encode()
        self.send_response(status), self.send_header("Content-Length", str(len(text))), self.end_headers(), self.wfile.write(text)

    def do_GET(self):
        self.answer(200, got)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        once = self.headers.get("Idempotency-Key")
        if not self.headers.get("User-Agent"):
            return self.answer(403, {"message": "error code: 1010"})
        if self.headers["Authorization"] != "Bearer re_the_right_key":
            return self.answer(401, {"name": "validation_error", "message": "API key is invalid"})
        if body["from"] != "ResourceHub <onboarding@resend.dev>" or body["to"] != ["owner-of-the-account@example.org"]:
            return self.answer(403, {"name": "validation_error", "message": "You can only send testing emails to your own email address."})
        if once in answered:
            return self.answer(*((200, {"id": "1"}) if answered[once] == body else (409, {"message": "Same key, other letter"})))
        answered[once] = body
        got.append(body | {"once": once})
        self.answer(200, {"id": "1"})

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(("0.0.0.0", 443), Fake)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(sys.argv[1], sys.argv[2])
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
