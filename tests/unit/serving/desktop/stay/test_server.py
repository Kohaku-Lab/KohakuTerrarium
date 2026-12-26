"""``stay/server.py``: when a server without a window goes on, and who opens it."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.gates.launch_token import LaunchGate
from kohakuterrarium.serving.desktop.stay import server
from kohakuterrarium.serving.desktop.stay.record import read_record
from kohakuterrarium.session.run_state import is_left_alone

FIRST = "first-token"


class _Window:
    ended = False

    def has_ended(self):
        return self.ended


class _Life:
    """A server that stays, with what it asks about held by the test."""

    def __init__(self, path, monkeypatch, loop):
        self.gem = True
        self.work = False
        self.window = _Window()
        self.next_window = _Window()
        self.gate = LaunchGate(FIRST)
        self.path = path

        async def at_work(_state):
            if isinstance(self.work, Exception):
                raise self.work
            return self.work

        monkeypatch.setattr(server, "sessions_at_work", at_work)
        monkeypatch.setattr(server, "running_code", lambda: "code")
        monkeypatch.setattr(server, "LOOK_SECONDS", 0.0)
        monkeypatch.setattr(server, "ShellProcess", lambda *_window: self.next_window)
        state = SimpleNamespace(
            launch_gate=self.gate,
            gem_keeper=SimpleNamespace(may_have_any=lambda: self.gem),
            scopes=SimpleNamespace(loop=loop),
        )
        app = SimpleNamespace(state=state)
        self.server = server.StayingServer(app, path, 8001, self.window)

    @property
    def record(self):
        return read_record(self.path)

    def ends(self, **turn):
        return self.server.has_to_end({**self.record, **turn})


@pytest.fixture
def life(tmp_path, monkeypatch):
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever)
    thread.start()
    yield _Life(tmp_path / "server.json", monkeypatch, loop)
    loop.call_soon_threadsafe(loop.stop)
    thread.join()
    loop.close()


def test_without_a_gem_the_server_ends_with_its_window(life):
    life.gem = False
    # As before, work of a session does not keep it.
    life.work = True
    assert not life.ends()
    assert life.ends(status="closed")
    assert not is_left_alone()
    # A window that was killed said nothing.
    life.window.ended = True
    assert life.ends()
    assert is_left_alone()


@pytest.mark.parametrize("crashed", [False, True])
def test_with_a_gem_it_goes_on_and_nobody_gets_in(life, crashed):
    old = life.gate.exchange(FIRST)
    assert life.gate.accepts_cookie(old)
    life.window.ended = crashed
    assert not life.ends(**({} if crashed else {"status": "closed"}))
    assert life.record["status"] == "waiting" and "token" not in life.record
    assert life.record["code"] == "code" and life.record["port"] == 8001
    assert not life.gate.accepts_cookie(old)
    assert life.gate.exchange(FIRST) is None
    assert life.ends(status="shutdown")


def test_every_window_gets_a_token_of_its_own_that_works_once(life):
    tokens = []
    for _ in range(2):
        life.ends(status="closed")
        assert not life.ends(status="joined", window=1, window_process="w")
        assert life.record["status"] == "ready"
        token = life.record["token"]
        assert life.gate.exchange("wrong") is None
        assert life.gate.accepts_cookie(life.gate.exchange(token))
        assert life.gate.exchange(token) is None
        tokens.append(token)
    assert len({FIRST, *tokens}) == 3
    life.next_window.ended = True
    life.gem = False
    assert life.ends()


def test_a_token_nobody_used_is_void_once_its_window_is_gone(life):
    life.ends(status="closed")
    life.ends(status="joined", window=1)
    token = life.record["token"]
    life.next_window.ended = True
    assert not life.ends()
    assert life.record["status"] == "waiting" and "token" not in life.record
    assert life.gate.exchange(token) is None


def test_after_the_last_gem_it_ends_once_no_session_works(life):
    life.ends(status="closed")
    life.gem, life.work = False, True
    assert not life.ends()
    life.work = RuntimeError("the node is silent")
    assert not life.ends()
    life.work = False
    assert life.ends()
    life.server.end()
    assert not life.path.exists()


def test_it_is_not_asked_at_every_look(life, monkeypatch):
    monkeypatch.setattr(server, "LOOK_SECONDS", 60.0)
    life.ends(status="closed")
    assert not life.ends()
    life.gem = False
    assert not life.ends()
