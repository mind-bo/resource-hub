"""Opens every item now and then, so that deadlines and reminders do not wait for a visitor."""
import threading

from catalog import Catalog
from log import Log, tracing

EVERY = 10      # seconds


def start_sweep(catalog: Catalog, every: float = EVERY, log: Log | None = None) -> threading.Event:
    """Sweep at once, and then every few seconds, until the returned event is set."""
    stopped = threading.Event()

    def run() -> None:
        while True:
            with tracing(log):              # each round has an ID of its own, like a request
                catalog.apply_deadlines()
            if stopped.wait(every):
                return

    threading.Thread(target=run, name="sweep", daemon=True).start()
    return stopped
