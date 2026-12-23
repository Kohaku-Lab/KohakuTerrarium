"""``stay/window.py``: a window finds, leaves and ends servers of other windows."""

import os
import subprocess
import sys
import threading
import time

import pytest

from kohakuterrarium.serving.desktop.stay import window
from kohakuterrarium.serving.desktop.stay.record import (
    new_record,
    read_record,
    write_record,
)
from kohakuterrarium.utils.process_identity import identity


@pytest.fixture(autouse=True)
def _folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("KT_TEST_LLM_SCRIPT", raising=False)
    monkeypatch.setattr(window, "running_code", lambda: "new")
    monkeypatch.setattr(window, "ANSWER_SECONDS", 5.0)


class _Server:
    """A process with a record, whose turns this test takes."""

    def __init__(self, *, answers=True, **fields):
        self.process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(120)"]
        )
        self.path = new_record()
        self.seen = []
        about = {
            "pid": self.process.pid,
            "process": identity(self.process.pid),
            "port": 8005,
            "code": "new",
            "scripted": False,
            "status": "waiting",
        }
        self.about = {**about, **fields}
        write_record(self.path, self.about)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._live)
        if answers:
            self._thread.start()

    def _live(self):
        while not self._stop.wait(0.01):
            record = read_record(self.path)
            match record.get("status"):
                case "joined":
                    self.seen.append(record)
                    ready = {"status": "ready", "token": "t"}
                    write_record(self.path, {**self.about, **ready})
                case "closed":
                    write_record(self.path, {**self.about, "status": "waiting"})
                case "shutdown":
                    self.seen.append(record)
                    self.process.kill()
                    return

    def close(self):
        self._stop.set()
        if self._thread.ident:
            self._thread.join()
        self.process.kill()
        self.process.wait()


@pytest.fixture
def start():
    servers = []

    def make(**fields):
        servers.append(_Server(**fields))
        return servers[-1]

    yield make
    for server in servers:
        server.close()


def test_a_window_joins_the_waiting_server_and_leaves_it_again(start):
    assert window.join_server() is None
    waiting = start()
    process, path, answer = window.join_server()
    assert path == waiting.path and process.pid == waiting.process.pid
    assert (answer["port"], answer["token"]) == (8005, "t")
    (joined,) = waiting.seen
    assert joined["window"] == os.getpid()
    assert joined["window_process"] == identity(os.getpid())
    # The token stays in no file once the window has it.
    assert "token" not in read_record(path)
    # A second window does not take it away.
    assert window.join_server() is None
    assert window.quit_waiting() == (0, 1)
    assert window.leave_server(process, path, 5.0)
    assert process.poll() is None
    assert window.quit_waiting() == (1, 0)
    assert process.wait(5) == 0 and not path.exists()


def test_a_server_of_another_kt_ends_first(start):
    old = start(code="old")
    assert window.join_server() is None
    assert old.process.wait(10) is not None and not old.path.exists()


@pytest.mark.parametrize("scripted", [False, True])
def test_real_and_scripted_models_never_meet(start, monkeypatch, scripted):
    other = start(scripted=not scripted)
    if scripted:
        monkeypatch.setenv("KT_TEST_LLM_SCRIPT", "script.json")
    assert window.join_server() is None
    assert window.quit_waiting() == (0, 1)
    assert other.process.poll() is None and other.seen == []


def test_a_program_that_took_the_process_id_is_left_alone(start):
    stranger = start(answers=False, process="another program")
    assert window.join_server() is None
    assert window.quit_waiting() == (0, 0)
    assert not stranger.path.exists()
    window.FoundServer(stranger.about).terminate()
    window.FoundServer(stranger.about).kill()
    time.sleep(0.2)
    assert stranger.process.poll() is None


def test_a_server_that_does_not_answer_is_not_joined_but_can_be_ended(
    start, monkeypatch
):
    monkeypatch.setattr(window, "ANSWER_SECONDS", 0.2)
    monkeypatch.setattr(window, "END_SECONDS", 2.0)
    silent = start(answers=False)
    assert window.join_server() is None
    assert silent.process.poll() is None
    server = window.FoundServer(silent.about)
    assert not window.leave_server(server, silent.path, 0.2)
    assert window.end_server(silent.path, silent.about)
    assert silent.process.wait(5) is not None


def test_only_a_server_that_was_ready_is_left(start):
    starting = start(answers=False)
    starting.path.unlink()
    server = window.FoundServer(starting.about)
    began = time.monotonic()
    assert not window.leave_server(server, starting.path, 5.0)
    assert time.monotonic() - began < 1.0 and not starting.path.exists()
