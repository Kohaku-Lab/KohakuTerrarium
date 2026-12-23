"""Behavior tests for read-only Grok subscription credential discovery."""

import asyncio
import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.grok import auth as grok_auth
from kohakuterrarium.llm.grok.auth import (
    GROK_CLI_BASE_URL,
    GROK_CLI_SOURCE,
    OPENCODE_SOURCE,
    GrokTokens,
)
from kohakuterrarium.llm.profiles import login_consent


class TestGrokTokens:
    @pytest.fixture(autouse=True)
    def consented(self):
        login_consent.allow(login_consent.GROK_CLI)
        login_consent.allow(login_consent.OPENCODE)

    @staticmethod
    def _write_cli_auth(grok_home, token, expires_at):
        (grok_home / "auth.json").write_text(
            json.dumps(
                {
                    "issuer/client": {
                        "key": token,
                        "expires_at": datetime.fromtimestamp(expires_at, timezone.utc)
                        .isoformat()
                        .replace("+00:00", "Z"),
                    }
                }
            ),
            encoding="utf-8",
        )

    def test_grok_cli_is_preferred_and_secret_repr_is_redacted(
        self, tmp_path, monkeypatch
    ):
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        (grok_home / "auth.json").write_text(
            json.dumps(
                {
                    "issuer/client": {
                        "key": "grok-secret-canary",
                        "refresh_token": "must-not-be-read",
                        "expires_at": time.time() + 3600,
                    }
                }
            ),
            encoding="utf-8",
        )
        (grok_home / ".metadata_version").write_text("1.0.5\n", encoding="utf-8")
        opencode = tmp_path / "opencode.json"
        opencode.write_text(
            json.dumps(
                {
                    "xai": {
                        "type": "oauth",
                        "access": "opencode-secret-canary",
                        "refresh": "must-not-be-read",
                        "expires": int((time.time() + 3600) * 1000),
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))
        monkeypatch.setattr(grok_auth, "_grok_cli_executable", lambda: None)

        monkeypatch.setattr(grok_auth, "_grok_cli_executable", lambda: None)
        candidates = GrokTokens.load_candidates()

        assert [item.source for item in candidates] == [
            GROK_CLI_SOURCE,
            OPENCODE_SOURCE,
        ]
        assert candidates[0].extra_headers == {
            "X-XAI-Token-Auth": "xai-grok-cli",
            "x-authenticateresponse": "authenticate-response",
            "x-grok-client-identifier": "grok-shell",
            "x-grok-client-mode": "interactive",
            "x-grok-client-version": "1.0.5",
        }
        assert candidates[0].base_url == GROK_CLI_BASE_URL
        assert candidates[0].media_base_url == "https://api.x.ai/v1"
        assert "grok-secret-canary" not in repr(candidates[0])
        assert "must-not-be-read" not in repr(candidates)

    def test_invalid_grok_cli_version_is_not_used_as_a_header(
        self, tmp_path, monkeypatch
    ):
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        (grok_home / "auth.json").write_text(
            json.dumps({"key": "usable"}), encoding="utf-8"
        )
        (grok_home / ".metadata_version").write_text(
            "1.0.5\r\nx-injected: yes", encoding="utf-8"
        )
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "missing"))
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable", lambda: None
        )

        candidates = GrokTokens.load_candidates()

        assert len(candidates) == 1
        assert "x-grok-client-version" not in candidates[0].extra_headers

    def test_cli_binary_version_is_used_when_metadata_is_missing(
        self, tmp_path, monkeypatch
    ):
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        (grok_home / "auth.json").write_text(
            json.dumps({"key": "usable"}), encoding="utf-8"
        )
        executable = grok_home / "bin" / "grok.exe"
        executable.parent.mkdir()
        executable.write_bytes(b"test executable placeholder")
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "missing"))
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable",
            lambda: str(executable),
        )
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth.subprocess.run",
            lambda *args, **kwargs: SimpleNamespace(
                returncode=0,
                stdout="grok 1.0.13 (5e9a58528b76)\n",
                stderr="",
            ),
        )

        candidates = GrokTokens.load_candidates()

        assert candidates[0].extra_headers["x-grok-client-version"] == "1.0.13"

    def test_bundled_windows_cli_is_discovered(self, tmp_path, monkeypatch):
        grok_home = tmp_path / "grok"
        executable = grok_home / "bin" / "grok.exe"
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b"test executable placeholder")
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr(grok_auth.shutil, "which", lambda name: None)
        monkeypatch.setattr(grok_auth.os, "access", lambda path, mode: True)

        assert grok_auth._grok_cli_executable() == str(executable)

    def test_failed_binary_version_probe_is_cached(self, tmp_path, monkeypatch):
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        (grok_home / "auth.json").write_text(
            json.dumps({"key": "usable"}), encoding="utf-8"
        )
        (grok_home / ".metadata_version").write_text("1.0.5\n", encoding="utf-8")
        executable = grok_home / "bin" / "grok.exe"
        executable.parent.mkdir()
        executable.write_bytes(b"test executable placeholder")
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "missing"))
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable",
            lambda: str(executable),
        )
        calls = []

        def failed_version(*args, **kwargs):
            calls.append(args)
            return SimpleNamespace(returncode=1, stdout="grok 9.9.9\n", stderr="")

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth.subprocess.run", failed_version
        )

        first = GrokTokens.load_candidates()
        second = GrokTokens.load_candidates()

        assert first[0].extra_headers["x-grok-client-version"] == "1.0.5"
        assert second[0].extra_headers["x-grok-client-version"] == "1.0.5"
        assert len(calls) == 1

    def test_expired_and_malformed_sources_are_skipped(self, tmp_path, monkeypatch):
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        (grok_home / "auth.json").write_text("{bad", encoding="utf-8")
        opencode = tmp_path / "opencode.json"
        opencode.write_text(
            json.dumps(
                {
                    "xai": {
                        "type": "oauth",
                        "access": "expired",
                        "expires": int((time.time() - 60) * 1000),
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))

        assert GrokTokens.load_candidates() == []
        assert GrokTokens.available() is False

    def test_missing_grok_cli_falls_back_to_opencode(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GROK_HOME", str(tmp_path / "missing"))
        opencode = tmp_path / "opencode.json"
        opencode.write_text(
            json.dumps(
                {
                    "xai": {
                        "type": "oauth",
                        "access": "usable",
                        "expires": int((time.time() + 3600) * 1000),
                    }
                }
            ),
            encoding="utf-8",
        )
        before = opencode.read_bytes()
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))

        candidates = GrokTokens.load_candidates()

        assert [item.source for item in candidates] == [OPENCODE_SOURCE]
        assert opencode.read_bytes() == before

    def test_non_xai_opencode_entry_is_ignored(self, tmp_path, monkeypatch):
        monkeypatch.setenv("GROK_HOME", str(tmp_path / "missing"))
        opencode = tmp_path / "opencode.json"
        opencode.write_text(
            json.dumps({"openai": {"type": "oauth", "access": "other"}}),
            encoding="utf-8",
        )
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))

        assert GrokTokens.load_candidates() == []

    def test_iso_expiry_is_parsed_and_expired_cli_login_can_bootstrap(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "expired", now - 60)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "missing"))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable",
            lambda: "/test/grok",
        )

        assert GrokTokens.load_candidates() == []
        bootstrap = GrokTokens.load_bootstrap_candidates()
        assert len(bootstrap) == 1
        assert bootstrap[0].expires_at == now - 60
        assert GrokTokens.available() is True

    def test_valid_opencode_does_not_hide_expired_refreshable_cli(
        self, tmp_path, monkeypatch
    ):
        """Billing discovery must still see a refreshable CLI beside OpenCode."""
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "cli-expired-canary", now - 60)
        opencode = tmp_path / "opencode.json"
        opencode.write_text(
            json.dumps(
                {
                    "xai": {
                        "type": "oauth",
                        "access": "opencode-valid-canary",
                        "expires": int((now + 3600) * 1000),
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable",
            lambda: "/test/grok",
        )

        valid = GrokTokens.load_candidates()
        discovered = GrokTokens.load_bootstrap_candidates()

        assert [item.source for item in valid] == [OPENCODE_SOURCE]
        assert [item.source for item in discovered] == [OPENCODE_SOURCE]
        cli = GrokTokens.load_cli_candidate()
        assert cli.source == GROK_CLI_SOURCE
        assert cli.expires_at == now - 60
        assert "cli-expired-canary" not in repr(discovered)
        assert "opencode-valid-canary" not in repr(discovered)

    @pytest.mark.asyncio
    async def test_refreshes_cli_token_inside_thirty_minute_window(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "old", now + 29 * 60)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "missing"))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        calls = []

        async def fake_models():
            calls.append("models")
            self._write_cli_auth(grok_home, "new", now + 6 * 3600)
            return False  # The auth-file result, not CLI output/status, is trusted.

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._run_grok_models", fake_models
        )

        refreshed = await GrokTokens.ensure_fresh_cli()

        assert refreshed is not None
        assert refreshed.access_token == "new"
        assert calls == ["models"]

    @pytest.mark.asyncio
    async def test_does_not_refresh_cli_token_outside_thirty_minute_window(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "current", now + 31 * 60)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)

        async def unexpected_models():
            pytest.fail("Grok CLI should not run before the 30-minute window")

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._run_grok_models", unexpected_models
        )

        token = await GrokTokens.ensure_fresh_cli()

        assert token is not None
        assert token.access_token == "current"

    @pytest.mark.asyncio
    async def test_concurrent_refreshes_share_one_cli_process(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "old", now + 60)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        calls = []

        async def fake_models():
            calls.append("models")
            await asyncio.sleep(0)
            self._write_cli_auth(grok_home, "new", now + 6 * 3600)
            return True

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._run_grok_models", fake_models
        )

        results = await asyncio.gather(
            GrokTokens.ensure_fresh_cli(), GrokTokens.ensure_fresh_cli()
        )

        assert [item.access_token for item in results if item is not None] == [
            "new",
            "new",
        ]
        assert calls == ["models"]

    @pytest.mark.asyncio
    async def test_a_stale_read_finishing_after_the_refresh_does_not_rerun_it(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "old", now + 60)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        refreshed = threading.Event()
        real_load = grok_auth._load_grok_cli_token
        loads = []

        def load_second_read_late():
            token = real_load()
            loads.append(token.access_token if token else None)
            # A second read that saw the old token returns only once the first
            # refresh has fully finished and left the in-flight registry.
            if len(loads) == 2 and loads[1] == "old":
                assert refreshed.wait(10)
                deadline = time.monotonic() + 10
                while grok_auth._refresh_tasks and time.monotonic() < deadline:
                    time.sleep(0.01)
            return token

        calls = []

        async def fake_models():
            calls.append("models")
            self._write_cli_auth(grok_home, "new", now + 6 * 3600)
            refreshed.set()
            return True

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._load_grok_cli_token", load_second_read_late
        )
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._run_grok_models", fake_models
        )
        try:
            results = await asyncio.wait_for(
                asyncio.gather(
                    GrokTokens.ensure_fresh_cli(), GrokTokens.ensure_fresh_cli()
                ),
                30,
            )
        finally:
            refreshed.set()

        assert [item.access_token for item in results] == ["new", "new"]
        assert calls == ["models"]

    @pytest.mark.asyncio
    async def test_forced_refresh_rejects_an_unchanged_access_token(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "same", now + 6 * 3600)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)

        async def unchanged_models():
            return True

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._run_grok_models", unchanged_models
        )

        assert await GrokTokens.ensure_fresh_cli(force=True) is None

    @pytest.mark.asyncio
    async def test_cli_load_and_version_probe_stay_off_the_event_loop(
        self, tmp_path, monkeypatch
    ):
        """Filesystem and version subprocess work must not block the loop."""
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "current", now + 31 * 60)
        executable = grok_home / "bin" / "grok.exe"
        executable.parent.mkdir()
        executable.write_bytes(b"test executable placeholder")
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable",
            lambda: str(executable),
        )
        grok_auth._grok_version_cache.clear()

        loop_thread = threading.get_ident()
        read_threads = []
        probe_threads = []
        real_load = grok_auth._load_grok_cli_token

        def record_load():
            read_threads.append(threading.get_ident())
            return real_load()

        def probe_version(*args, **kwargs):
            probe_threads.append(threading.get_ident())
            return SimpleNamespace(returncode=0, stdout="grok 1.2.3\n", stderr="")

        monkeypatch.setattr(grok_auth.subprocess, "run", probe_version)
        monkeypatch.setattr(grok_auth, "_load_grok_cli_token", record_load)

        try:
            token = await GrokTokens.ensure_fresh_cli()
        finally:
            grok_auth._grok_version_cache.clear()

        assert token is not None
        assert token.access_token == "current"
        assert token.extra_headers["x-grok-client-version"] == "1.2.3"
        assert len(read_threads) == 1
        assert probe_threads
        assert loop_thread not in read_threads + probe_threads

    @pytest.mark.asyncio
    async def test_refresh_reread_stays_off_the_event_loop(self, tmp_path, monkeypatch):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "old", now + 60)
        executable = grok_home / "bin" / "grok.exe"
        executable.parent.mkdir()
        executable.write_bytes(b"test executable placeholder")
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)
        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._grok_cli_executable",
            lambda: str(executable),
        )
        grok_auth._grok_version_cache.clear()

        async def fake_models():
            self._write_cli_auth(grok_home, "new", now + 6 * 3600)
            return True

        loop_thread = threading.get_ident()
        read_threads = []
        probe_threads = []
        real_load = grok_auth._load_grok_cli_token

        def record_load():
            read_threads.append(threading.get_ident())
            return real_load()

        def probe_version(*args, **kwargs):
            probe_threads.append(threading.get_ident())
            return SimpleNamespace(returncode=0, stdout="grok 1.2.3\n", stderr="")

        monkeypatch.setattr(
            "kohakuterrarium.llm.grok.auth._run_grok_models", fake_models
        )
        monkeypatch.setattr(grok_auth.subprocess, "run", probe_version)
        monkeypatch.setattr(grok_auth, "_load_grok_cli_token", record_load)

        try:
            refreshed = await GrokTokens.ensure_fresh_cli()
        finally:
            grok_auth._grok_version_cache.clear()

        assert refreshed is not None
        assert refreshed.access_token == "new"
        assert refreshed.extra_headers["x-grok-client-version"] == "1.2.3"
        assert len(read_threads) == 2
        assert probe_threads
        assert loop_thread not in read_threads + probe_threads

    @pytest.mark.asyncio
    async def test_refresh_failure_is_redacted_auth_unavailable(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        self._write_cli_auth(grok_home, "secret-access-canary", now + 60)
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setattr("kohakuterrarium.llm.grok.auth.time.time", lambda: now)

        async def boom():
            raise RuntimeError("secret-access-canary leaked from cli")

        monkeypatch.setattr("kohakuterrarium.llm.grok.auth._run_grok_models", boom)

        with pytest.raises(grok_auth.GrokAuthError) as exc:
            await GrokTokens.ensure_fresh_cli()

        assert exc.value.kind == "unavailable"
        assert "secret-access-canary" not in str(exc.value)
        assert "leaked" not in str(exc.value)
