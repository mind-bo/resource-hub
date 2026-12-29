"""Opens every item now and then, so that deadlines and reminders do not wait for a visitor."""
import threading

from catalog import Catalog

EVERY = 10      # seconds


def start_sweep(catalog: Catalog, every: float = EVERY) -> threading.Event:
    """Sweep at once, and then every few seconds, until the returned event is set."""
    stopped = threading.Event()

    def run() -> None:
        while True:
            catalog.apply_deadlines()
            if stopped.wait(every):
                return

    threading.Thread(target=run, name="sweep", daemon=True).start()
    return stopped
