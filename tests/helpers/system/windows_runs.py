"""What a test run on Windows needs: free TCP ports, servers that go on listening, and
timeouts that say so.

Windows builds the socket pair of every event loop over TCP. A closed pair keeps
one of the machine's 16,000 temporary ports for two minutes, and once they are
gone the next loop waits for ever. Also, a test over its time limit ends its whole
process there, which pytest-xdist reports as a crashed worker without a reason.
"""

import hashlib
import shutil
import socket
import struct
import sys
import tempfile
import threading
import traceback
from pathlib import Path

import pytest
import pytest_timeout

from kohakuterrarium.utils.network.listening import keep_listening

from tests.helpers.system.standstill import waiting_tasks

_RUNNER = ("_pytest", "pluggy", "xdist", "execnet", "pytest_timeout")
_FOLDER = "kt_timeout_folder"
_socketpair = socket.socketpair


def install(config: pytest.Config) -> None:
    """Prepare this test process; does nothing on other systems."""
    if sys.platform != "win32":
        return
    if socket.socketpair is not _pair_without_wait:
        socket.socketpair = _pair_without_wait
    # The servers of the tests are not all of KT.
    keep_listening()
    worker = getattr(config, "workerinput", None)
    if worker is None:
        config.pluginmanager.register(_Controller(), "kt-timeouts")
    elif worker.get(_FOLDER):
        _record_timeouts(Path(worker[_FOLDER]))


def _pair_without_wait(*args, **kwargs):
    """``socket.socketpair`` whose ends give their ports back when closed."""
    pair = _socketpair(*args, **kwargs)
    for end in pair:
        end.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
    return pair


def _record_timeouts(folder: Path) -> None:
    """Leave a note for the controller before a timeout ends this worker."""
    end_process = pytest_timeout.timeout_timer

    def note_and_end(item, settings):
        try:
            _note(folder, item.nodeid).write_text(
                f"Timed out after {settings.timeout:g} s: {item.nodeid}\n{_stacks()}"
                f"{waiting_tasks()}\n",
                encoding="utf-8",
            )
        finally:
            end_process(item, settings)

    pytest_timeout.timeout_timer = note_and_end


def _note(folder: Path, nodeid: str) -> Path:
    return folder / hashlib.sha256(nodeid.encode()).hexdigest()[:32]


def _stacks() -> str:
    """Where every other thread is, the test's own first, without the test runner."""
    names = {thread.ident: thread.name for thread in threading.enumerate()}
    main = threading.main_thread().ident
    frames = sys._current_frames()
    frames.pop(threading.get_ident(), None)
    parts = []
    for ident in sorted(frames, key=lambda ident: ident != main):
        stack = [
            entry
            for entry in traceback.extract_stack(frames[ident])
            if not any(name in Path(entry.filename).parts for name in _RUNNER)
            and Path(entry.filename).stem not in _RUNNER
        ]
        if stack:
            listed = "".join(traceback.format_list(stack))
            parts.append(f"\nThread {names.get(ident, ident)}:\n{listed}")
    return "".join(parts)


class _Controller:
    """The xdist controller's side: tells a timeout from a crash."""

    def __init__(self) -> None:
        self._folder = Path(tempfile.mkdtemp(prefix="kt-test-timeouts-"))

    @pytest.hookimpl(optionalhook=True)
    def pytest_configure_node(self, node) -> None:
        node.workerinput[_FOLDER] = str(self._folder)

    @pytest.hookimpl(optionalhook=True)
    def pytest_handlecrashitem(self, crashitem, report, sched) -> None:
        note = _note(self._folder, crashitem)
        if note.exists():
            report.longrepr = note.read_text(encoding="utf-8")

    def pytest_unconfigure(self) -> None:
        shutil.rmtree(self._folder, ignore_errors=True)
