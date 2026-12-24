"""Unit tests for :mod:`kohakuterrarium.serving.web`.

Only the testable helper functions are covered here. The ``run_web_server``
path drives uvicorn and is platform-dependent, so it falls under the
"final end-user UI" exception in the coverage policy.
"""

import asyncio
import json
import os
import socket
from types import SimpleNamespace

import pytest

import kohakuterrarium.serving.web as web_mod
from kohakuterrarium.api import lifespan
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.api.auth.first_admin import COMMAND, MissingAdmin
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.serving.web import (
    _publish_actual_port,
    _resolve_config_dirs,
    find_free_port,
)


class _Switch:
    """Use from other devices, noting that the server closed it."""

    def __init__(self, is_open=False):
        self.is_open = is_open
        self.closed = False

    async def reopen(self):
        """Nothing was open before."""

    async def shut_down(self):
        self.closed = True


# ── startup trace ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_api_lifespan_records_ready_boundary(monkeypatch):
    milestones = []
    # Without accounts nothing looks at the account database.
    monkeypatch.setattr(lifespan, "watch_accounts", None)
    monkeypatch.delenv("KT_STARTUP_SURFACE", raising=False)
    monkeypatch.setattr(
        lifespan,
        "mark_startup",
        lambda event, **fields: milestones.append((event, fields)),
    )
    app = create_app()
    app.state.remote_access = _Switch()
    async with app.router.lifespan_context(app):
        assert milestones == [("api_lifespan_ready", {"surface": "web"})]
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


def test_web_server_records_ready_boundary(monkeypatch):
    milestones = []
    app = _app()
    monkeypatch.setattr(web_mod, "configure_utf8_stdio", lambda **_kwargs: None)
    monkeypatch.setattr(web_mod, "set_level", lambda _level: None)
    monkeypatch.setattr(web_mod, "enable_stderr_logging", lambda _level: None)
    monkeypatch.setattr(web_mod, "_resolve_config_dirs", lambda: (["c"], ["t"]))
    monkeypatch.setattr(web_mod, "create_app", lambda **_kwargs: app)
    monkeypatch.setattr(web_mod, "find_free_port", lambda **_kwargs: 8123)
    _serve_nothing(monkeypatch)
    monkeypatch.setattr(
        web_mod,
        "mark_startup",
        lambda event, **fields: milestones.append((event, fields)),
        raising=False,
    )

    web_mod.run_web_server(port=8001, dev=True, log_level="ERROR")

    assert milestones == [
        (
            "web_config_dirs_resolved",
            {"surface": "web", "creatures": 1, "terrariums": 1},
        ),
        ("web_app_created", {"surface": "web"}),
        ("web_server_run", {"surface": "web", "host": "127.0.0.1", "port": 8123}),
    ]


# ── find_free_port ──────────────────────────────────────────────


@pytest.mark.xdist_group("ports")
class TestFindFreePort:
    def test_returns_a_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            start = probe.getsockname()[1]
        port = find_free_port(start=start, max_tries=10)
        assert start <= port <= start + 9
        # Verify it's actually free (we can re-bind it).
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", port))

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

    def test_raises_when_no_port_free(self, monkeypatch):
        # Force every bind to fail.
        original_socket = socket.socket

        class _BlockedSocket(original_socket):
            def bind(self, addr):
                raise OSError("nope")

        monkeypatch.setattr(socket, "socket", _BlockedSocket)
        with pytest.raises(RuntimeError, match="No free port"):
            find_free_port(start=12345, max_tries=3)


# ── _publish_actual_port ────────────────────────────────────────


class TestPublishActualPort:
    def test_no_state_path_no_op(self):
        # No-op — should not raise.
        _publish_actual_port(None, "127.0.0.1", 8001)

    def test_missing_file_no_op(self, tmp_path):
        # File path provided but doesn't exist → no-op.
        _publish_actual_port(str(tmp_path / "absent.json"), "127.0.0.1", 8001)

    def test_updates_existing_state(self, tmp_path):
        state = tmp_path / "state.json"
        state.write_text(json.dumps({"pid": 123, "bound": False}))
        _publish_actual_port(str(state), "127.0.0.1", 8042)
        data = json.loads(state.read_text())
        assert data["port"] == 8042
        assert data["url"] == "http://127.0.0.1:8042"
        assert data["bound"] is True
        # Existing keys preserved.
        assert data["pid"] == 123

    def test_non_dict_content_skipped(self, tmp_path):
        state = tmp_path / "state.json"
        state.write_text("[1, 2, 3]")  # list not dict
        # Should not crash.
        _publish_actual_port(str(state), "127.0.0.1", 9000)

    def test_unreadable_file_no_crash(self, tmp_path):
        state = tmp_path / "state.json"
        state.write_text("not-json{")
        # Should not raise — defensive except.
        _publish_actual_port(str(state), "127.0.0.1", 9000)


# ── _resolve_config_dirs ────────────────────────────────────────


class TestResolveConfigDirs:
    def test_env_var_creatures(self, tmp_path, monkeypatch):
        c1 = tmp_path / "c1"
        c1.mkdir()
        c2 = tmp_path / "c2"
        c2.mkdir()
        monkeypatch.setenv("KT_CREATURES_DIRS", f"{c1},{c2}")
        monkeypatch.delenv("KT_TERRARIUMS_DIRS", raising=False)
        creatures, _ = _resolve_config_dirs()
        assert str(c1) in creatures
        assert str(c2) in creatures

    def test_env_var_terrariums(self, tmp_path, monkeypatch):
        t1 = tmp_path / "t1"
        t1.mkdir()
        monkeypatch.delenv("KT_CREATURES_DIRS", raising=False)
        monkeypatch.setenv("KT_TERRARIUMS_DIRS", str(t1))
        _, terrariums = _resolve_config_dirs()
        assert str(t1) in terrariums

    def test_no_env_vars(self, monkeypatch):
        monkeypatch.delenv("KT_CREATURES_DIRS", raising=False)
        monkeypatch.delenv("KT_TERRARIUMS_DIRS", raising=False)
        creatures, terrariums = _resolve_config_dirs()
        # Returns lists (possibly with packages + project dirs).
        assert isinstance(creatures, list)
        assert isinstance(terrariums, list)


class TestAddressLines:
    @pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
    def test_a_local_server_needs_no_notes(self, host):
        (url,) = web_mod._address_lines(host, 8001, False)
        assert url.startswith("http://") and url.endswith(":8001")

    @pytest.mark.parametrize("host", ["0.0.0.0", "", "::"])
    def test_every_interface_names_usable_addresses_and_the_risk(
        self, monkeypatch, host
    ):
        monkeypatch.setattr(web_mod, "_lan_address", lambda: "192.168.1.5")
        url, lan, warning = web_mod._address_lines(host, 8001, False)
        assert url in ("http://127.0.0.1:8001", "http://[::1]:8001")
        assert lan.endswith("http://192.168.1.5:8001")
        assert "no login" in warning
        assert len(web_mod._address_lines(host, 8001, True)) == 2

    def test_one_network_address_warns_too(self, monkeypatch):
        monkeypatch.setattr(web_mod, "_lan_address", lambda: None)
        url, warning = web_mod._address_lines("192.168.1.5", 8001, False)
        assert url == "http://192.168.1.5:8001" and "no login" in warning
        assert len(web_mod._address_lines("0.0.0.0", 8001, True)) == 1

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
