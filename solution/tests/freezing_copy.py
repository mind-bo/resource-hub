"""python freezing_copy.py ...: the program, with one difference. As soon as there is a file "now" beside its log, it freezes in the middle
of the questions that load a desk: it has the lock, some questions are on their way, and it has not said that these are all."""
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import database
import main

real = database.Counting.execute


def execute(self, question, *given, **options):
    answer = real(self, question, *given, **options)
    if "FROM reservations WHERE item_id" in str(question) and Path("now").exists():
        os.kill(os.getpid(), signal.SIGSTOP)
    return answer


database.Counting.execute = execute
main.main()
