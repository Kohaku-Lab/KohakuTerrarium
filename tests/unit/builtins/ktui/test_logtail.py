"""What would print over the UI goes to the Logs tab for as long as ktui runs."""

import logging
import subprocess
import sys
import threading
import weakref

from kohakuterrarium.builtins.ktui.logtail import LogTail


def _in_a_thread(act) -> bool:
    """Whether ``act`` ends in a thread of its own."""
    thread = threading.Thread(target=act, daemon=True)
    thread.start()
    thread.join(5)
    return not thread.is_alive()


def test_lines_of_every_thread_are_taken_until_the_end_and_nobody_waits():
    """A handler that keeps its lock after a line stops the next thread that logs, a server
    that sets logging up, and the end of the program."""
    log = logging.getLogger("kohakuterrarium.probe")
    before = sys.stdout, sys.stderr
    tail = LogTail()
    tail.capture()
    try:
        for name in ("first", "second"):
            assert _in_a_thread(lambda: log.warning("from the %s thread", name))
            assert _in_a_thread(lambda: logging.shutdown([weakref.ref(tail)]))
        print("a stray print")
        # a program that a plugin starts writes to the error output it inherits
        said = "import os; os.write(2, '中文 from a child\\n'.encode())"
        subprocess.run([sys.executable, "-c", said], stdout=subprocess.PIPE, check=True)
        for _ in range(100):
            if len(tail.snapshot(10)) == 4:
                break
            threading.Event().wait(0.02)
    finally:
        # a lock left behind would also stop the end of the test run
        tail.createLock()
        tail.give_back()
    print("after the end")
    log.warning("after the end")

    lines = [line.split(" ", 1)[1] for line in tail.snapshot(10)]
    assert lines == [
        "W probe: from the first thread",
        "W probe: from the second thread",
        "a stray print",
        "中文 from a child",
    ]
    assert (sys.stdout, sys.stderr) == before
