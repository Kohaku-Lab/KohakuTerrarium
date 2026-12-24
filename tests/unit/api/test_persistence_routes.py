"""Unit tests for :mod:`kohakuterrarium.api.routes.persistence.*`."""

import threading
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.persistence import saved as saved_mod
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import refresh as refresh_mod
from kohakuterrarium.studio.persistence.session_index.reconcile import (
    ReconcileReport,
)
from kohakuterrarium.utils.file.look import file_key


def _app(*routers) -> FastAPI:
    app = FastAPI()
    for r in routers:
        app.include_router(r, prefix="/saved")
    return app


# ── saved ────────────────────────────────────────────────────────


class TestPersistenceSaved:
    def test_disk_usage(self, monkeypatch):
        monkeypatch.setattr(saved_mod, "disk_usage", lambda _dir: {"total_bytes": 1024})
        client = TestClient(_app(saved_mod.router))
        resp = client.get("/saved/disk-usage")
        assert resp.status_code == 200
        assert resp.json() == {"total_bytes": 1024}

    def test_stats(self, monkeypatch):
        # Route now delegates to ``_stats_via_index`` which reads the
        # sidecar — stub it so the route plumbing is exercised in
        # isolation from KohakuVault.
        monkeypatch.setattr(saved_mod, "_stats_via_index", lambda _dir: {"count": 5})
        client = TestClient(_app(saved_mod.router))
        resp = client.get("/saved/stats")
        assert resp.status_code == 200
        assert resp.json()["count"] == 5

    def test_list_sessions_basic(self, monkeypatch):
        # Route delegates to ``_list_via_index`` which hits the
        # SessionIndex sidecar — stub it directly so we exercise the
        # route plumbing (executor offload + param marshalling)
        # without spinning up KohakuVault for every test.
        captured = {}

        def fake(**kw):
            captured.update(kw)
            return {
                "sessions": [{"name": "a"}, {"name": "b"}, {"name": "c"}],
                "total": 3,
                "offset": kw["offset"],
                "limit": kw["limit"],
            }

        monkeypatch.setattr(saved_mod, "_list_via_index", fake)
        client = TestClient(_app(saved_mod.router))
        resp = client.get("/saved")
        body = resp.json()
        assert body["total"] == 3
        assert body["limit"] == 20
        # Defaults — sort key, ordering, no refresh.
        assert captured["sort"] == "last_active"
        assert captured["order"] == "desc"
        assert captured["refresh"] is False

    def test_list_sessions_pagination(self, monkeypatch):
        def fake(**kw):
            offset, limit = kw["offset"], kw["limit"]
            assert offset == 2 and limit == 3
            return {
                "sessions": [{"name": f"s{i}"} for i in range(2, 5)],
                "total": 10,
                "offset": offset,
                "limit": limit,
            }

        monkeypatch.setattr(saved_mod, "_list_via_index", fake)
        client = TestClient(_app(saved_mod.router))
        resp = client.get("/saved?limit=3&offset=2")
        body = resp.json()
        assert len(body["sessions"]) == 3
        assert body["sessions"][0]["name"] == "s2"

    def test_list_sessions_search_forwards_query(self, monkeypatch):
        # The route should forward ``search`` verbatim; semantic
        # matching is the SessionIndex's job (covered by its own
        # unit tests).  This test pins the wire forwarding only.
        captured = {}

        def fake(**kw):
            captured.update(kw)
            return {"sessions": [], "total": 0, "offset": 0, "limit": 20}

        monkeypatch.setattr(saved_mod, "_list_via_index", fake)
        client = TestClient(_app(saved_mod.router))
        resp = client.get("/saved?search=alice")
        assert resp.status_code == 200
        assert captured["search"] == "alice"

    def test_list_sessions_facets_forwarded(self, monkeypatch):
        # New query params (``status``, ``config_type``, ``node_id``,
        # ``sort``, ``order``, ``full_rescan``) must reach the index
        # layer untouched.
        captured = {}

        def fake(**kw):
            captured.update(kw)
            return {"sessions": [], "total": 0, "offset": 0, "limit": 20}

        monkeypatch.setattr(saved_mod, "_list_via_index", fake)
        client = TestClient(_app(saved_mod.router))
        resp = client.get(
            "/saved?status=running&config_type=terrarium&node_id=worker-1"
            "&sort=name&order=asc&full_rescan=true"
        )
        assert resp.status_code == 200
        assert captured["status"] == "running"
        assert captured["config_type"] == "terrarium"
        assert captured["node_id"] == "worker-1"
        assert captured["sort"] == "name"
        assert captured["order"] == "asc"
        assert captured["full_rescan"] is True

    def test_list_sessions_refresh(self, monkeypatch):
        # ``refresh=true`` must propagate to the index layer; the
        # SessionIndex unit tests verify it triggers reconcile.
        captured = {}

        def fake(**kw):
            captured.update(kw)
            return {"sessions": [], "total": 0, "offset": 0, "limit": 20}

        monkeypatch.setattr(saved_mod, "_list_via_index", fake)
        client = TestClient(_app(saved_mod.router))
        resp = client.get("/saved?refresh=true")
        assert resp.status_code == 200
        assert captured["refresh"] is True
        assert captured["full_rescan"] is False

    @pytest.mark.parametrize("asked", [False, True])
    def test_delete_success(self, monkeypatch, tmp_path, asked):
        """Its pictures and other files go only when the request says so."""
        client, picture = self._saved_with_picture(monkeypatch, tmp_path)
        about = client.get("/saved/foo/deletion")
        assert about.json() == {
            "files": 3,
            "bytes": 11,
            "shown_elsewhere": False,
            "pearls": 2,
            "desks": 0,
            "node": "",
            "node_away": False,
        }
        resp = client.delete("/saved/foo" + ("?artifacts=true" if asked else ""))
        assert resp.status_code == 200
        body = resp.json()
        assert "foo.kohakutr" in body["files"]
        assert body["artifacts"] == ("deleted" if asked else "kept")
        assert (body["node"], body["node_waits"]) == ("", False)
        assert picture.exists() is (not asked)

    def _saved_with_picture(self, monkeypatch, tmp_path):
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
        store = SessionStore(str(tmp_path / "foo.kohakutr"))
        store.init_meta("foo", "agent", "/p", "/w", ["ann"])
        picture = store.write_artifact("generated_images/a.png", b"png")
        for kind in ("doc", "code"):
            store.write_artifact(f"pearls/{kind}s/a.txt", b"text")
            pearl = new_version(
                f"p-{kind}", kind, "A", f"pearls/{kind}s/a.txt", media_type="text/plain"
            )
            store.append_event("ann", "pearl_version", pearl, turn_index=1)
        store.close()
        return TestClient(_app(saved_mod.router)), picture

    def test_delete_missing(self, monkeypatch, tmp_path):
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
        client = TestClient(_app(saved_mod.router))
        assert client.delete("/saved/ghost").status_code == 404
        assert client.get("/saved/ghost/deletion").status_code == 404

    @pytest.mark.parametrize(
        ("error", "status"),
        [
            (HTTPException(404, "not allowed"), 404),
            (PermissionError("in use"), 409),
            (RuntimeError("io error"), 500),
        ],
    )
    def test_delete_error(self, monkeypatch, error, status):
        async def boom(*_args, **_options):
            raise error

        monkeypatch.setattr(saved_mod, "delete_team", boom)
        client = TestClient(_app(saved_mod.router))
        assert client.delete("/saved/foo").status_code == status


class TestReconcileSingleFlight:
    """``refresh=true`` bursts collapse onto one directory scan."""

    class _FakePage:
        def to_dict(self):
            return {"sessions": [], "total": 0}

    class _FakeIndex:
        folders = ()

        def list(self, **kw):
            return TestReconcileSingleFlight._FakePage()

        def location_counts(self):
            return {}

    def _install(self, monkeypatch, tmp_path, calls, block=None):
        """Point the module at a fake index/dir and a recording reconcile."""
        self._folder = tmp_path
        monkeypatch.setattr(
            saved_mod,
            "get_session_index_default",
            lambda d: TestReconcileSingleFlight._FakeIndex(),
        )

        def fake_reconcile(index, session_dir, full=False, running=()):
            calls.append({"full": full})
            if block is not None:
                block.wait(timeout=5)
            return SimpleNamespace(went_on=[])

        monkeypatch.setattr(refresh_mod, "reconcile", fake_reconcile)
        # Fresh per-directory state (tmp_path is unique per test anyway).
        refresh_mod._RECONCILE_LOCKS.clear()
        refresh_mod._RECONCILE_STARTED.clear()

    def _call(self, **params):
        kw = dict(
            search="",
            sort="last_active",
            order="desc",
            status=None,
            config_type=None,
            node_id=None,
            limit=20,
            offset=0,
            refresh=False,
            full_rescan=False,
            listed=[(self._folder, None)],
        )
        kw.update(params)
        return saved_mod._list_via_index(**kw)

    def test_concurrent_refresh_burst_costs_at_most_two_scans(
        self, monkeypatch, tmp_path
    ):
        calls = []
        release = threading.Event()
        self._install(monkeypatch, tmp_path, calls, block=release)

        def refresh_once():
            self._call(refresh=True)

        first = threading.Thread(target=refresh_once)
        first.start()
        # Wait until the first caller is inside the (blocked) reconcile.
        deadline = 5.0
        while not calls and deadline > 0:
            time.sleep(0.01)
            deadline -= 0.01
        assert calls, "first refresh never reached reconcile"

        # Both later callers queue on the per-directory lock while the
        # first scan is still running. Best-effort pause — gives them
        # time to reach the lock before the release so the skip path is
        # exercised; an arrival that lands after the release runs its
        # own scan instead, which the assertion below still tolerates
        # only while a scan started after it — hence the bounded count.
        others = [threading.Thread(target=refresh_once) for _ in range(2)]
        for t in others:
            t.start()
        time.sleep(0.2)
        release.set()
        first.join(timeout=5)
        for t in others:
            t.join(timeout=5)

        assert (
            len(calls) == 2
        ), "burst must cost at most one trailing scan beyond the in-flight one"

    def test_refresh_after_a_completed_scan_rescans(self, monkeypatch, tmp_path):
        calls = []
        self._install(monkeypatch, tmp_path, calls)

        self._call(refresh=True)
        assert len(calls) == 1

        # Regression pin (CI, test_session_persistence_and_resume_workflow):
        # a fork lands between two refreshes milliseconds apart. An
        # explicit refresh that arrives when NO scan is running must
        # scan — skipping it silently serves a pre-fork index.
        self._call(refresh=True)
        assert len(calls) == 2
        self._call(refresh=True)
        assert len(calls) == 3

    def test_full_rescan_queued_behind_a_scan_never_skips(self, monkeypatch, tmp_path):
        calls = []
        release = threading.Event()
        self._install(monkeypatch, tmp_path, calls, block=release)

        first = threading.Thread(target=lambda: self._call(refresh=True))
        first.start()
        deadline = 5.0
        while not calls and deadline > 0:
            time.sleep(0.01)
            deadline -= 0.01
        assert calls, "first refresh never reached reconcile"

        # Explicit reread-everything intent never dedupes, even though a
        # scan for the same directory is in flight right now.
        full = threading.Thread(
            target=lambda: self._call(refresh=True, full_rescan=True)
        )
        full.start()
        time.sleep(0.2)
        assert len(calls) == 1, "the rescan did not wait for the running scan"
        release.set()
        first.join(timeout=5)
        full.join(timeout=5)

        assert len(calls) == 2
        assert calls[1]["full"] is True

    def test_no_refresh_never_reconciles(self, monkeypatch, tmp_path):
        calls = []
        self._install(monkeypatch, tmp_path, calls)
        self._call()
        self._call(search="alice")
        assert calls == []

    def test_aborted_scans_do_not_entitle_queued_waiters_to_skip(
        self, monkeypatch, tmp_path
    ):
        calls = []
        self._install(monkeypatch, tmp_path, calls)
        # First two scans block then report aborted (directory-walk
        # failure); any later scan succeeds.
        gates = [threading.Event(), threading.Event()]

        def aborting_twice(index, session_dir, full=False, running=()):
            calls.append({"full": full})
            n = len(calls)
            if n <= 2:
                gates[n - 1].wait(timeout=5)
                return ReconcileReport(
                    read=0, deleted=0, total=0, elapsed_ms=0.0, aborted=True
                )
            return ReconcileReport(read=0, deleted=0, total=0, elapsed_ms=0.0)

        monkeypatch.setattr(refresh_mod, "reconcile", aborting_twice)

        def refresh_once():
            self._call(refresh=True)

        first = threading.Thread(target=refresh_once)
        first.start()
        deadline = 5.0
        while not calls and deadline > 0:
            time.sleep(0.01)
            deadline -= 0.01
        assert calls, "first refresh never reached reconcile"

        # Two waiters queue while the first (aborting) scan runs.
        waiters = [threading.Thread(target=refresh_once) for _ in range(2)]
        for t in waiters:
            t.start()
        time.sleep(0.2)
        gates[0].set()
        deadline = 5.0
        while len(calls) < 2 and deadline > 0:
            time.sleep(0.01)
            deadline -= 0.01
        assert len(calls) == 2, "waiter never started its trailing scan"
        gates[1].set()
        first.join(timeout=5)
        for t in waiters:
            t.join(timeout=5)

        # Copilot-review scenario: an aborted scan leaves the index
        # untouched, so its start must not let the second waiter skip.
        # With the rollback both waiters attempt their own scan (3
        # calls); without it the second waiter skips on the aborted
        # start (2 calls) and is served a stale index.
        assert (
            len(calls) == 3
        ), "an aborted scan must not count as freshness for queued waiters"

    def test_raised_scan_rolls_back_its_start_count(self, monkeypatch, tmp_path):
        calls = []
        self._install(monkeypatch, tmp_path, calls)

        def raising_once(index, session_dir, full=False, running=()):
            calls.append({"full": full})
            if len(calls) == 1:
                raise RuntimeError("sqlite exploded")
            return ReconcileReport(read=0, deleted=0, total=0, elapsed_ms=0.0)

        monkeypatch.setattr(refresh_mod, "reconcile", raising_once)

        with pytest.raises(RuntimeError):
            self._call(refresh=True)

        key = file_key(tmp_path)
        assert (
            refresh_mod._RECONCILE_STARTED.get(key, 0) == 0
        ), "a scan that raised must roll back its start count"

        # The next refresh still scans (it was not entitled to a skip).
        self._call(refresh=True)
        assert len(calls) == 2
