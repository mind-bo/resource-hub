import socket
import threading
from collections.abc import Callable

from console import DeskConsole

LONGEST_LINE = 4096


class DeskServer:
    """Listens for terminals and gives each one a thread and a console of its own."""

    def __init__(self, new_console: Callable[[], DeskConsole], port: int):
        self.new_console = new_console
        self.listener = socket.create_server(("127.0.0.1", port))

    def run(self) -> None:
        while True:
            connection, _ = self.listener.accept()          # waits for the next terminal
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection: socket.socket) -> None:
        """Answer one terminal, line by line, until it says quit or goes away."""
        console = self.new_console()
        try:
            with connection, connection.makefile("rw", encoding="utf-8", errors="replace",
                                                 newline="\n") as stream:
                while (line := stream.readline(LONGEST_LINE)).endswith("\n"):
                    answer = console.answer(line)           # locks are taken and given back in here
                    if answer is None:
                        return
                    stream.write(answer + "\n\n")           # an empty line ends every answer
                    stream.flush()
        except ConnectionError:
            pass                                            # the terminal is gone; nothing to undo
