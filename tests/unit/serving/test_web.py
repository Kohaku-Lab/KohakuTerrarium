"""The web server: when it ends, which port it takes and what it says about itself."""

import asyncio
import json
import os
import socket
from pathlib import Path
from types import SimpleNamespace

import pytest

import kohakuterrarium.serving.web as web_mod
from kohakuterrarium.api import account_mode
from kohakuterrarium.api import started
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.first_admin import COMMAND, MissingAdmin
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.serving.web import find_free_port


class _Switch:
    """Use from other devices, noting that the server closed it."""

    def __init__(self, is_open=False):
        self.is_open = is_open
        self.closed = False

    async def reopen(self):
        """Nothing was open before."""

    async def shut_down(self):
        self.closed = True


async def test_a_server_that_ends_closes_the_way_in_for_other_devices(monkeypatch):
    # Without accounts nothing looks at the account database.
    monkeypatch.setattr(account_mode, "watch_accounts", None)
    app = create_app()
    app.state.remote_access = _Switch()
    async with app.router.lifespan_context(app):
        assert not app.state.remote_access.closed
    assert app.state.remote_access.closed


@pytest.mark.parametrize(
    "outside, who, managed, stops",
    [
        (False, "gem_keeper", False, True),
        (True, "gem_keeper", False, False),
        (False, "gem_keeper", True, False),
        (False, "symbiont_keeper", True, False),
    ],
)
def test_an_unused_server_stays_while_other_devices_or_a_manager_may_need_it(
    monkeypatch, outside, who, managed, stops
):
    """Devices arrive at a port of their own, and who manages KT goes on in it."""
    nobody = SimpleNamespace(has_any=lambda: False)
    keepers = {"gem_keeper": nobody, "symbiont_keeper": nobody}
    keepers[who] = SimpleNamespace(has_any=lambda: managed)
    state = SimpleNamespace(remote_access=_Switch(outside), **keepers)
    app = SimpleNamespace(state=state)
    server = SimpleNamespace(should_exit=False)
    looks = []

    def sleep(_seconds):
        looks.append(1)
        if len(looks) == 5:
            server.should_exit = "looked long enough"

    listing = SimpleNamespace(status_code=200, json=list)
    monkeypatch.setattr(web_mod.httpx, "get", lambda *_args, **_kwargs: listing)
    monkeypatch.setattr(web_mod.time, "sleep", sleep)
    web_mod._exit_when_idle(server, web_mod._Activity(app), "http://x", 0)
    assert (server.should_exit is True) == stops


def _app(**settings) -> SimpleNamespace:
    state = SimpleNamespace(auth_config=AuthConfig(**settings), unread_settings=[])
    state.missing_admin = MissingAdmin(state)
    return SimpleNamespace(state=state)


def _serve_nothing(monkeypatch, state=None) -> list[str]:
    """Replace uvicorn's start and loop; returns ``state``'s text when it started."""
    seen = []

    async def startup(self, sockets=None):
        if state is not None:
            seen.append(state.read_text(encoding="utf-8"))
        self.started = True

    monkeypatch.setattr(web_mod.uvicorn.Server, "startup", startup)
    monkeypatch.setattr(
        web_mod.uvicorn.Server, "run", lambda self: asyncio.run(self.startup())
    )
    return seen


def test_a_server_that_cannot_start_exits_with_an_error(monkeypatch, tmp_path):
    app = _app()
    monkeypatch.setattr(web_mod, "create_app", lambda **_kwargs: app)
    monkeypatch.setattr(web_mod.uvicorn.Server, "run", lambda self: None)
    state = tmp_path / "web.json"
    state.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        web_mod.run_web_server(port=8001, dev=True, state_path=str(state))
    assert stopped.value.code == 3
    assert state.read_text(encoding="utf-8") == "{}"


def test_who_starts_a_server_in_a_terminal_hears_its_address_once_it_answers(
    monkeypatch, capsys, caplog
):
    """And nothing of a browser that goes away, which asyncio calls an error."""
    app = _app()
    for name in ("configure_utf8_stdio", "set_level", "enable_stderr_logging"):
        monkeypatch.setattr(web_mod, name, lambda *_args, **_kwargs: None)
    monkeypatch.setattr(web_mod, "_resolve_config_dirs", lambda: ([], []))
    monkeypatch.setattr(web_mod, "create_app", lambda **_kwargs: app)
    monkeypatch.setattr(web_mod, "find_free_port", lambda **_kwargs: 8123)
    monkeypatch.setattr(web_mod, "WEB_DIST_DIR", Path(__file__).parent)
    heard = []
    person = SimpleNamespace(
        listening=lambda url, notes: heard.append((url, notes)),
        ending=lambda: None,
    )
    _serve_nothing(monkeypatch)
    web_mod.run_web_server(host="0.0.0.0", terminal=person)
    [(url, notes)] = heard
    assert url == "http://127.0.0.1:8123" and any("no login" in one for one in notes)
    assert capsys.readouterr().out == ""
    loop = asyncio.new_event_loop()
    lost = "Exception in callback _ProactorBasePipeTransport._call_connection_lost()"
    for error in (ConnectionResetError(), RuntimeError()):
        loop.call_exception_handler({"message": lost, "exception": error})
    loop.close()
    said = [one for one in caplog.records if one.name == "asyncio" and one.exc_info]
    levels = {(one.exc_info[0], one.levelname) for one in said}
    assert levels == {(ConnectionResetError, "INFO"), (RuntimeError, "ERROR")}


@pytest.mark.xdist_group("ports")
class TestFindFreePort:
    @pytest.mark.skipif(os.name != "posix", reason="POSIX TCP address reuse")
    def test_restart_reuses_closed_listener_but_not_live_listener(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            host, port = listener.getsockname()
            with pytest.raises(RuntimeError, match="No free port"):
                find_free_port(start=port, host=host, max_tries=1)
            with socket.create_connection((host, port), timeout=2) as client:
                conn, _ = listener.accept()
                conn.close()
                assert client.recv(1) == b""

        assert find_free_port(start=port, host=host, max_tries=1) == port
        with socket.create_server((host, port)) as restarted:
            assert restarted.getsockname() == (host, port)

    @pytest.mark.skipif(os.name != "posix", reason="POSIX TCP address reuse")
    @pytest.mark.parametrize("host", ["127.0.0.1", "0.0.0.0"])
    def test_wildcard_and_loopback_listeners_conflict(self, host):
        other = "0.0.0.0" if host == "127.0.0.1" else "127.0.0.1"
        with socket.create_server((other, 0)) as listener:
            with pytest.raises(RuntimeError, match="No free port"):
                find_free_port(start=listener.getsockname()[1], host=host, max_tries=1)


class TestAddressLines:
    @pytest.mark.parametrize(
        ("host", "url", "reaches_out"),
        [
            ("127.0.0.1", "http://127.0.0.1:8001", False),
            ("localhost", "http://localhost:8001", False),
            ("::1", "http://[::1]:8001", False),
            ("192.168.1.5", "http://192.168.1.5:8001", True),
            ("0.0.0.0", "http://127.0.0.1:8001", True),
            ("", "http://127.0.0.1:8001", True),
            ("::", "http://[::1]:8001", True),
        ],
    )
    def test_the_address_can_be_opened_and_the_risk_is_named(
        self, monkeypatch, host, url, reaches_out
    ):
        monkeypatch.setattr(started, "lan_address", lambda: "192.168.1.5")
        everywhere = host in ("0.0.0.0", "", "::")
        for app, warned in ((_app(), reaches_out), (_app(host_token="t"), False)):
            first, *notes = web_mod.server_address_lines(app, host, 8001)
            assert first == url and len(notes) == everywhere + warned + (
                not reaches_out
            )
            # Whoever reads that only this computer gets in learns how to open it.
            assert reaches_out or "--host 0.0.0.0" in notes[0]
            assert not everywhere or notes[0].endswith("http://192.168.1.5:8001")
            assert not warned or any("no login" in one for one in notes)
        monkeypatch.setattr(started, "lan_address", lambda: None)
        assert len(web_mod.server_address_lines(app, host, 8001)) == 2 - reaches_out

    @pytest.mark.parametrize(
        ("settings", "warned"),
        [
            ({}, True),
            ({"multi_user": "optional"}, True),
            ({"multi_user": "required"}, False),
            ({"host_token": "t"}, False),
        ],
    )
    def test_the_server_prints_and_publishes_them(
        self, monkeypatch, tmp_path, capsys, settings, warned
    ):
        app = _app(**settings)
        for name in ("configure_utf8_stdio", "set_level", "enable_stderr_logging"):
            monkeypatch.setattr(web_mod, name, lambda *_args, **_kwargs: None)
        monkeypatch.setattr(web_mod, "_resolve_config_dirs", lambda: ([], []))
        monkeypatch.setattr(web_mod, "create_app", lambda **_kwargs: app)
        monkeypatch.setattr(web_mod, "find_free_port", lambda **_kwargs: 8123)
        state = tmp_path / "web.json"
        state.write_text("{}", encoding="utf-8")
        before = _serve_nothing(monkeypatch, state)
        web_mod.run_web_server(host="0.0.0.0", dev=True, state_path=str(state))
        out = capsys.readouterr().out
        saved = json.loads(state.read_text(encoding="utf-8"))
        assert "http://127.0.0.1:8123" in out and "0.0.0.0" not in out
        assert before == ["{}"], "published before the server took connections"
        assert saved["url"] == "http://127.0.0.1:8123" and saved["bound"] is True
        assert ("no login" in out) is warned
        # The state file is what ``kt serve status`` shows as long as the server runs.
        missing = "multi_user" in settings
        assert (COMMAND in out, COMMAND in "".join(saved["notes"])) == (missing,) * 2
        ensure_migrated()
        with connection() as conn:
            create_user(conn, "root", "x", role="admin", bcrypt_rounds=4)
        app.state.missing_admin.look()
        notes = json.loads(state.read_text(encoding="utf-8"))["notes"]
        assert notes == [note for note in saved["notes"] if COMMAND not in note]
        assert any("no login" in note for note in saved["notes"]) is warned
