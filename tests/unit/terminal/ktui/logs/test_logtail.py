"""What would print over the UI goes to the Logs tab for as long as ktui runs."""

import logging
import subprocess
import sys
import threading
import weakref

from kohakuterrarium.cli import leaving
from kohakuterrarium.terminal.ktui.logs.logtail import LOG_LINES, LogTail


def _in_a_thread(act) -> bool:
    """Whether ``act`` ends in a thread of its own."""
    thread = threading.Thread(target=act, daemon=True)
    thread.start()
    thread.join(30)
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
        log.warning("Token usage", extra={"total": 7, "note": "two\nlines"})
        print("a stray print")
        # a program that a plugin starts writes to the error output it inherits
        said = "import os; os.write(2, '中文 from a child\\n'.encode())"
        subprocess.run([sys.executable, "-c", said], stdout=subprocess.PIPE, check=True)
    finally:
        # a lock left behind would also stop the end of the test run
        tail.createLock()
        tail.give_back()
    print("after the end")
    log.warning("after the end")

    lines = [line.split(" ", 1)[-1] for line in tail.snapshot(10)]
    assert lines == [
        "W probe: from the first thread",
        "W probe: from the second thread",
        "W probe: Token usage [total=7, note=two",
        "lines]",
        "a stray print",
        "中文 from a child",
    ]
    assert (sys.stdout, sys.stderr) == before


async def test_what_programs_say_while_kt_ends_is_in_its_log(monkeypatch):
    kept = []
    monkeypatch.setattr(
        leaving.logger, "info", lambda _text, **found: kept.append(found["line"])
    )
    count = 3000
    said = f"import os\nfor i in range({count}): os.write(2, b'last %d\\n' % i)"
    async with leaving.Leaving() as end:
        end.begin()
        logging.getLogger("kohakuterrarium.probe").warning("in the log file already")
        subprocess.run([sys.executable, "-c", said], stdout=subprocess.PIPE, check=True)
    assert kept == [f"[err] last {i}" for i in range(count - LOG_LINES, count)]
