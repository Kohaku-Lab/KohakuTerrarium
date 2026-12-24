"""Unit tests for :mod:`kohakuterrarium.api.app` factory."""

import logging
import threading

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api import app as app_mod
from kohakuterrarium.api import deps
from kohakuterrarium.api.machines.joining import parse_bind
from kohakuterrarium.serving import loop_watchdog

# ── parse_bind ───────────────────────────────────────────────


class TestParseBind:
    def test_host_port(self):
        host, port = parse_bind("127.0.0.1:8100")
        assert host == "127.0.0.1"
        assert port == 8100

    def test_ipv6_form(self):
        host, port = parse_bind("[::1]:8200")
        # rpartition splits on last ":", so host preserves brackets.
        assert port == 8200
        assert "::1" in host

    def test_missing_colon_raises(self):
        with pytest.raises(ValueError, match="invalid lab bind"):
            parse_bind("no-colon")


# ── create_app ─────────────────────────────────────────────────


class TestCreateApp:
    def test_standalone_basic_boot(self, iter_api_routes):
        # Only assert the factory builds something with the expected
        # state. Skip TestClient because lifespan attaches a real
        # engine and uses asyncio resources.
        app = app_mod.create_app(lab_mode="standalone")
        assert app.state.lab_mode == "standalone"
        assert app.state.lab_bind == "127.0.0.1:8100"
        assert app.state.lab_token == ""
        # Routers wired. ``iter_api_routes`` flattens FastAPI's lazy
        # ``_IncludedRouter`` wrappers (see conftest) so the effective
        # served paths are visible.
        paths = {path for path, _ in iter_api_routes(app)}
        assert any(p.startswith("/api/catalog/") for p in paths)
        assert any(p.startswith("/api/sessions/") for p in paths)
        assert any(p.startswith("/api/persistence/") for p in paths)

    def test_with_creatures_dirs(self, tmp_path):
        from pathlib import Path

        from kohakuterrarium.api.routes.catalog import (
            terrariums_scan as catalog_terrariums_scan,
        )
        from kohakuterrarium.api.routes.catalog.creatures import (
            scan as catalog_creatures_scan,
        )

        try:
            app_mod.create_app(
                creatures_dirs=[str(tmp_path)],
                terrariums_dirs=[str(tmp_path)],
            )
            # The factory wires the supplied dirs into the catalog scan
            # routers (resolved to absolute paths) — observe that side
            # effect, not just "app exists".
            assert catalog_creatures_scan._creatures_dirs == [Path(tmp_path).resolve()]
            assert catalog_terrariums_scan._terrariums_dirs == [
                Path(tmp_path).resolve()
            ]
        finally:
            catalog_creatures_scan.set_creatures_dirs([])
            catalog_terrariums_scan.set_terrariums_dirs([])

    def test_with_static_dir_missing(self, tmp_path):
        # static_dir provided but path doesn't exist as dir → skipped
        app = app_mod.create_app(static_dir=tmp_path / "does-not-exist")
        # No SPA fallback route registered.
        paths = [r.path for r in app.routes if hasattr(r, "path")]
        assert not any("full_path" in p for p in paths)

    def test_with_static_dir_present(self, tmp_path):
        (tmp_path / "index.html").write_text("<html></html>")
        app = app_mod.create_app(static_dir=tmp_path)
        # SPA fallback route present.
        path_strs = [str(r.path) for r in app.routes if hasattr(r, "path")]
        assert any("full_path" in p for p in path_strs)

    def test_with_static_dir_with_assets(self, tmp_path):
        (tmp_path / "index.html").write_text("<html></html>")
        assets = tmp_path / "assets"
        assets.mkdir()
        (assets / "a.js").write_text("//js")
        app = app_mod.create_app(static_dir=tmp_path)
        # Mounted /assets route.
        # The static mount registers as a Mount, look for it.
        mounts = [r for r in app.routes if hasattr(r, "name") and r.name == "assets"]
        assert mounts

    def test_spa_fallback_serves_real_files_and_index(self, tmp_path):

        # The SPA catch-all serves real on-disk files verbatim, and
        # routes everything else to index.html for client-side routing.
        (tmp_path / "index.html").write_text("<html>SPA-ROOT</html>")
        (tmp_path / "favicon.ico").write_text("ICON-BYTES")
        app = app_mod.create_app(static_dir=tmp_path)
        with TestClient(app) as client:
            # A real file on disk → served as-is.
            r1 = client.get("/favicon.ico")
            assert r1.status_code == 200
            assert r1.text == "ICON-BYTES"
            # An unknown client-side route → index.html (Vue Router).
            r2 = client.get("/dashboard/sessions/abc")
            assert r2.status_code == 200
            assert "SPA-ROOT" in r2.text
            # A path that escapes the static root is NOT served as a
            # file — it falls through to index.html.
            r3 = client.get("/../etc/passwd")
            assert r3.status_code == 200
            assert "SPA-ROOT" in r3.text
            # The API does not answer with a page, whatever the method.
            for method in ("GET", "POST"):
                r4 = client.request(method, "/api/not-in-this-version")
                assert r4.status_code == 404
                assert r4.headers["X-KT-Unknown-Route"]

    def test_lab_host_mode_attrs(self):
        app = app_mod.create_app(
            lab_mode="lab-host",
            lab_bind="127.0.0.1:0",
            lab_token="secret",
        )
        assert app.state.lab_mode == "lab-host"
        assert app.state.lab_bind == "127.0.0.1:0"
        assert app.state.lab_token == "secret"


# ── lifespan: standalone + lab-host boot/teardown ──────────────


class TestLifespan:
    def test_standalone_lifespan_boots_and_tears_down(self):

        # Entering the TestClient context runs the lifespan startup;
        # exiting runs teardown. A standalone app must survive both.
        app = app_mod.create_app(lab_mode="standalone")
        with TestClient(app) as client:
            # The runtime-graph route is mounted and reachable, proving
            # the app booted past lifespan startup.
            r = client.get("/api/runtime/graph")
            # 404 or 405 is fine — the point is the server is up, not a
            # WS upgrade on a GET. We only assert it didn't 500.
            assert r.status_code != 500

    def test_a_request_that_blocks_the_loop_is_named_in_the_log(self, monkeypatch):
        """A running app watches its own loop, and stops when it shuts down."""
        monkeypatch.setenv("KT_LOOP_STALL_MS", "30")
        monkeypatch.setenv("KT_LOOP_STALL_LOG_SECONDS", "0")
        stacks = []
        named = threading.Event()

        class Handler(logging.Handler):
            def emit(self, record):
                stacks.append(getattr(record, "loop_stack", ""))
                if "block_the_loop" in stacks[-1]:
                    named.set()

        app = app_mod.create_app(static_dir=None)

        @app.get("/api/block")
        async def block_the_loop():
            return {"named": named.wait(20)}

        handler = Handler()
        loop_watchdog.logger.addHandler(handler)
        try:
            with TestClient(app) as client:
                assert client.get("/api/block").json() == {"named": True}, stacks
                assert "kt-watchdog" in {t.name for t in threading.enumerate()}
        finally:
            loop_watchdog.logger.removeHandler(handler)
        for thread in threading.enumerate():
            if thread.name == "kt-watchdog":
                thread.join(20)
        assert "kt-watchdog" not in {t.name for t in threading.enumerate()}

    @pytest.mark.parametrize("lab_mode", ["standalone", "lab-host"])
    def test_every_server_has_a_node_and_the_door_is_open_for_a_lab_host(
        self, lab_mode
    ):
        app = app_mod.create_app(
            lab_mode=lab_mode, lab_bind="127.0.0.1:0", lab_token="secret"
        )
        with TestClient(app) as client:
            node = deps.shared_node()
            assert client.get("/readyz").json()["mode"] == lab_mode
            assert client.get("/api/sessions/active").json() == []
            door = getattr(app.state, "lab_door", None)
            assert (door is not None and door.is_open) == (lab_mode == "lab-host")
        assert door is None or not door.is_open
        # The next start of an app in this process gets a node of its own.
        assert deps.shared_node() is not node
        deps.set_service(None)
