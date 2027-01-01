"""Integration test for the ``kohakuterrarium.api`` package.

This is the canonical *usage example* of ``api/``: a real
:func:`create_app` FastAPI app, a real
:class:`LocalTerrariumService` over a real :class:`Terrarium`
installed via :func:`api.deps.set_service`, driven through
``fastapi.testclient.TestClient`` over both HTTP and WebSocket.

The only seam is the LLM — both ``create_llm_provider`` bind points
(``bootstrap.llm`` and ``bootstrap.agent_init``) are monkeypatched to
a deterministic :class:`ScriptedLLM`. Everything else (engine,
session stores, persistence on disk, topology mutation, the WS attach
loop) runs for real.

Each ``TestApiIntegration`` method drives one COMPLETE workflow end to
end — mirroring the REST+WS call sequences the Vue frontend
(``src/kohakuterrarium-frontend/src/platform/api/api.js``) actually makes:

* :meth:`test_creature_session_lifecycle_workflow` — create a creature
  session, see it in the active list, stream a chat turn over the WS,
  flip per-creature settings (model / plugin / scratchpad / modules /
  native-tool-options), exercise the catalog / identity / metrics /
  attach surfaces a real client opens alongside the session, run the
  per-creature control + chat-branch routes, then delete it.
* :meth:`test_session_persistence_and_resume_workflow` — run a turn so
  the ``.kohakutr`` file fills, list saved sessions, walk the full
  persistence-viewer surface (tree / summary / turns / events / diff /
  export / history / memory search / fork), stop the live session,
  resume from disk, delete it.
* :meth:`test_terrarium_hotplug_and_runtime_graph_workflow` — hot-plug
  a second creature into a session, declare + wire + send to a shared
  channel, drive the output-wiring CRUD, snapshot the runtime graph
  over HTTP and over four WS streams (graph / observer / logs / files),
  prove the lab-only ``/api/nodes`` surface 404s in standalone mode.
"""

import asyncio
import base64
import json
import os
import re
import shutil
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

import kohakuterrarium
import kohakuterrarium.api.routes.persistence.resume.preflight_metadata as _preflight_metadata
import kohakuterrarium.api.routes.persistence.resume.cluster as _resume_cluster
from kohakuterrarium import tool
from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import get_service_legacy, set_service
from kohakuterrarium.core.incoming import listening
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.candidate import read_metadata_candidate
from kohakuterrarium.session.occupancy.gate import GATE, acquire_legacy, try_fast
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.api.routes.catalog import _deps as _catalog_deps
from kohakuterrarium.api.ws import changes as ws_changes
from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.core.incoming.pointing import POINTING_MIME
from kohakuterrarium.core.agent import model as _agent_model
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers.terrarium.file_mutations import unlink_enrolled
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.session.search.models.embedding import NullEmbedder
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.studio.attach.workspace import names as file_names
from kohakuterrarium.studio.catalog.packages import packages as _catalog_packages_ops
from kohakuterrarium.studio.sessions.search import build as _search_build
from kohakuterrarium.studio.sessions.search import search as _memory_search
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.terrarium.creature.host import apply_creature_name
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.testing.mcp_http import bearer_mcp_server
from kohakuterrarium.utils.logging import current_log_path, get_logger
from tests.helpers.system.fake_drives import FakeDrives
from tests.helpers.packages.git_tree import Tree
from tests.helpers.packages.kt_biome import find_kt_biome_source
from tests.helpers.packages.pet_archive import pet_archive
from tests.helpers.sessions.resume_metadata_contention import (
    resume_with_metadata_contention,
)
from tests.helpers.waiting import wait_until_sync
from tests.helpers.sessions.shared_paths import with_paths

pytestmark = pytest.mark.timeout(60)

# Deterministic assistant replies. The ScriptedLLM matches the *next*
# unused entry per call; a plain creature turn = one LLM call.
_REPLY_ONE = "Hello from the scripted creature."
_REPLY_TWO = "Second scripted creature reply."
_REPLY_TWO_ENTRY = ScriptEntry(_REPLY_TWO)

_CREATURE_CONFIG = """\
name: alice
system_prompt: "You are a deterministic integration-test creature."
input:
  type: none
output:
  type: stdout
"""


class SlowToHear(BaseOutputModule):
    """An output that takes the end of a turn only once it is let go on."""

    def __init__(self) -> None:
        super().__init__()
        self.hears, self.goes_on = threading.Event(), threading.Event()

    async def write(self, content: str) -> None:
        pass

    async def on_processing_end(self) -> None:
        self.hears.set()
        await asyncio.to_thread(self.goes_on.wait, 10)


# ── fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def scripted_llm(monkeypatch: pytest.MonkeyPatch) -> ScriptedLLM:
    """Replace the live LLM provider at every bind point.

    ``bootstrap.llm.create_llm_provider`` is the canonical creature
    factory; ``bootstrap.agent_init`` imports it by name, so a second
    patch is required or the agent init path would reach a real
    provider. ``core.agent_model.switch_model`` reaches the live
    backend through a THIRD function — ``create_llm_from_profile_name``
    — so it is patched too: without it a model switch swaps the
    scripted provider out for a real one and every subsequent chat
    bypasses the seam (the B-fat2-api-1 limitation, now closed).

    One shared :class:`ScriptedLLM` backs every creature so the test
    can still assert on ``call_count``. The reply list is generous:
    each fat workflow drives many turns (HTTP chat / WS chat /
    regenerate / edit / rewind). ScriptedLLM matches the next unused
    entry per call; ``_REPLY_ONE`` is first so the opening turn of
    every workflow is deterministic.
    """
    llm = ScriptedLLM([_REPLY_ONE] + [_REPLY_TWO] * 60)

    def _fake_create(config, selector=None):
        return llm

    def _fake_from_profile_name(name):
        return llm

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init, "create_llm_provider", _fake_create)
    monkeypatch.setattr(
        _agent_model, "create_llm_from_profile_name", _fake_from_profile_name
    )
    return llm


@pytest.fixture
def creature_dir(tmp_path: Path) -> Path:
    """Write a minimal but real on-disk creature config directory."""
    cdir = tmp_path / "alice"
    cdir.mkdir()
    (cdir / "config.yaml").write_text(_CREATURE_CONFIG, encoding="utf-8")
    return cdir


@pytest.fixture
def client(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scripted_llm: ScriptedLLM,
) -> Iterator[TestClient]:
    """A TestClient over a real ``create_app()`` with a real service.

    ``KT_SESSION_DIR`` is redirected at ``tmp_path`` so persistence
    (saved-session list / resume / on-disk history) reads and writes
    the same isolated directory the engine saves into.

    The identity LLM stores resolve their path fresh through
    ``utils/config_dir.py::config_dir()`` on every read and write, and
    ``tests/conftest.py::_default_isolated_config_dir`` pins
    ``KT_CONFIG_DIR`` at a per-test tmp dir — so identity *writes*
    (backends / profiles / default-model) are exercised for real here
    without touching the operator's ``~/.kohakuterrarium``.
    """
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))

    # Reset the process-wide catalog workspace before AND after so a
    # workspace opened mid-test never leaks into a sibling test.
    _catalog_deps.set_workspace(None)

    engine = Terrarium(session_dir=str(session_dir))
    service = LocalTerrariumService(engine)
    set_service(service)

    app = create_app()
    # ``with TestClient`` runs the lifespan — startup attaches the
    # runtime-graph prompt, shutdown drives ``engine.shutdown()``.
    with TestClient(app) as test_client:
        yield test_client

    set_service(None)
    _catalog_deps.set_workspace(None)


@pytest.fixture
def workspace_dir(tmp_path: Path, creature_dir: Path) -> Path:
    """A real on-disk Studio workspace root.

    ``LocalWorkspace.open`` expects a directory it can manage; the
    catalog routes (creatures / modules / schema / manifest /
    validate / skills) all operate relative to it.  The creature
    config dir is nested inside so workspace creature discovery has
    something to find.
    """
    root = tmp_path / "workspace"
    root.mkdir()
    return root


def _addressed_turn(ws, message: str, target: str) -> tuple[str, set[str]]:
    """Send one input to ``target``; return the reply and the frames' sources."""
    ws.send_json({"type": "input", "content": message, "target": target})
    text, sources = "", set()
    while True:
        frame = ws.receive_json()
        if frame.get("type") == "error":
            raise AssertionError(f"WS chat error frame: {frame!r}")
        if frame.get("source"):
            sources.add(frame["source"])
        if frame.get("type") == "text":
            text += frame["content"]
        elif frame.get("type") == "idle":
            return text, sources


def _stream_turn(ws, message: str) -> str:
    """Send one user input over an attached IO WebSocket and collect
    the streamed assistant text up to the post-turn ``idle`` frame."""
    ws.send_json({"type": "input", "content": message})
    chunks: list[str] = []
    while True:
        frame = ws.receive_json()
        if frame.get("type") == "text":
            chunks.append(frame["content"])
        elif frame.get("type") == "idle":
            break
        elif frame.get("type") == "error":
            raise AssertionError(f"WS chat error frame: {frame!r}")
    return "".join(chunks)


# ── workflows ─────────────────────────────────────────────────────────


class TestApiIntegration:
    """Fat end-to-end workflows over the real HTTP + WS API surface."""

    def test_creature_session_lifecycle_workflow(
        self,
        client: TestClient,
        creature_dir: Path,
        workspace_dir: Path,
        scripted_llm: ScriptedLLM,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """Create → list → WS chat → settings round-trip → catalog /
        identity / metrics / attach surfaces → per-creature control →
        chat branches → history → delete.

        Mirrors ``agentAPI.create`` → ``sessionAPI.listActive`` → the
        ``/ws/sessions/.../chat`` attach → ``terrariumAPI`` settings
        calls → the catalog + settings panes the macro shell opens
        alongside a live creature → ``terrariumAPI.getHistory``.

        Also drives the Studio authoring surface a real client opens in
        a side panel — workspace open / creature + module scaffolding /
        schema / manifest sync / validate / skills / package browser —
        and the full identity write round-trip (backends / profiles /
        api-keys / MCP registry / default-model) the Settings page
        commits.
        """
        # ── boot-time read-only surfaces the frontend hits before any
        #    session exists: studio meta + catalog + identity. ─────────
        resp = client.get("/api/studio/meta/health")
        assert resp.status_code == 200
        assert resp.json() == {"ok": True}

        resp = client.get("/api/studio/meta/version")
        assert resp.status_code == 200
        version = resp.json()
        assert version["mode"] == "standalone"
        assert version["node_count"] == 1

        # A page of another version learns that a part is missing here, and
        # tells it from a thing of its own that was not found.
        resp = client.post("/api/a-part-of-another-version", json={})
        assert resp.status_code == 404
        assert resp.headers["X-KT-Unknown-Route"] == kohakuterrarium.__version__
        with pytest.raises(WebSocketDenialResponse) as refused:
            with client.websocket_connect("/ws/a-part-of-another-version"):
                pass
        assert refused.value.headers["X-KT-Unknown-Route"]
        resp = client.get("/api/sessions/active/never-there")
        assert resp.status_code == 404
        assert "X-KT-Unknown-Route" not in resp.headers

        # Catalog: server-info, commands, builtin models, registry.
        resp = client.get("/api/configs/server-info")
        assert resp.status_code == 200
        assert resp.json()["cwd"] == os.getcwd()
        assert resp.json()["last_workdir"] == ""

        resp = client.get("/api/catalog/commands")
        assert resp.status_code == 200
        command_names = {c["name"] for c in resp.json()}
        # The built-in slash commands the user_command catalog ships.
        assert {"help", "status", "clear"}.issubset(command_names)

        resp = client.get("/api/catalog/builtins/tools")
        assert resp.status_code == 200
        tool_names = {t["name"] for t in resp.json()}
        assert "bash" in tool_names and "read" in tool_names

        resp = client.get("/api/catalog/builtins/subagents")
        assert resp.status_code == 200
        assert len(resp.json()) > 0

        # Built-in tool doc — present for a real tool, 404 for nonsense.
        resp = client.get("/api/catalog/builtins/tools/bash/doc")
        assert resp.status_code == 200
        assert resp.json()["name"] == "bash"
        resp = client.get("/api/catalog/builtins/tools/not_a_real_tool/doc")
        assert resp.status_code == 404

        resp = client.get("/api/catalog/packages")
        assert resp.status_code == 200
        # Every entry is a well-formed package record (vacuously true
        # for an empty catalog — the installed set is environment state).
        assert all(isinstance(p, dict) and "name" in p for p in resp.json())

        # ── Folder picker: roots, then down into a folder and back up,
        #    while a drive that does not answer holds up nobody else. ──
        resp = client.get("/api/files/browse")
        assert resp.status_code == 200
        home, *drives = [r["path"] for r in resp.json()["roots"]]
        assert home == str(Path.home()) and creature_dir.anchor in drives
        with (
            ThreadPoolExecutor(max_workers=1) as other_client,
            FakeDrives("CD", stuck="X") as drives,
        ):
            stuck = other_client.submit(
                client.get, "/api/files/browse", params={"path": "X:/"}
            )
            wait_until_sync(lambda: "X" in drives.looks, what="a look at X:")
            resp = client.get("/api/files/browse")
            _home, *found = [r["path"][0] for r in resp.json()["roots"]]
            assert found == ["C", "D", "X"]
            folder = client.get(
                "/api/files/browse", params={"path": str(creature_dir.parent)}
            ).json()
            assert creature_dir.name in {d["name"] for d in folder["directories"]}
            assert [r["path"][0] for r in folder["roots"][1:]] == ["C", "D", "X"]
            assert client.get("/api/studio/meta/health").json() == {"ok": True}
            assert drives.still_stuck and not stuck.done()
            drives.release()
            assert stuck.result(timeout=30).status_code == 404
        resp = client.get("/api/files/browse", params={"path": folder["parent"]})
        assert resp.status_code == 200
        assert folder["current"]["path"] in {
            d["path"] for d in resp.json()["directories"]
        }

        # ── Registry round-trip with a docs-shorthand package ─────────
        # ``registryAPI.install`` → ``listLocal`` → ``configAPI
        # .listCreatures`` → ``listFiles`` → ``uninstall``.  The package
        # manifest declares its creature as ``- name: shorty`` (the
        # shorthand from docs/en/guides/packages.md) — the registry list
        # used to 500 on it (``entry["path"]`` KeyError/TypeError) and
        # the configs scan silently hid it.  PACKAGES_DIR is pinned to
        # tmp so the step never touches the developer's real installs.
        from kohakuterrarium.packages import locations as _pkg_locations
        from kohakuterrarium.studio.catalog.packages import scan as _packages_scan

        monkeypatch.setattr(_pkg_locations, "PACKAGES_DIR", tmp_path / "pkgs")
        _packages_scan.invalidate_scan_caches()
        pkg_src = tmp_path / "shorthand-pkg"
        (pkg_src / "creatures" / "shorty").mkdir(parents=True)
        (pkg_src / "kohaku.yaml").write_text(
            "name: shorthand-pkg\nversion: 1.0.0\n" "creatures:\n  - name: shorty\n",
            encoding="utf-8",
        )
        (pkg_src / "creatures" / "shorty" / "config.yaml").write_text(
            "name: shorty\ndescription: shorthand creature\n" "system_prompt: probe\n",
            encoding="utf-8",
        )
        resp = client.post(
            "/api/registry/install", json={"url": str(pkg_src), "name": None}
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "installed",
            "name": "shorthand-pkg",
            "complete": True,
            "notes": [],
        }

        resp = client.get("/api/registry")
        assert resp.status_code == 200
        registry_rows = {e["name"]: e for e in resp.json()}
        assert registry_rows["shorty"]["type"] == "creature"
        assert registry_rows["shorty"]["source"] == "shorthand-pkg"

        resp = client.get("/api/configs/creatures")
        assert resp.status_code == 200
        shorty_rows = [e for e in resp.json() if e["name"] == "shorty"]
        assert shorty_rows and shorty_rows[0]["path"].startswith("@shorthand-pkg/")

        resp = client.get("/api/registry/shorthand-pkg/files")
        assert resp.status_code == 200
        file_paths = {f["path"] for f in resp.json()}
        assert "kohaku.yaml" in file_paths

        # ── Prefix-named sibling package ─────────────────────────────
        # ``.../shorthand-pkg`` is a string prefix of this sibling's
        # path; both refs below must round-trip through the resolver.
        ext_src = tmp_path / "shorthand-pkg-extended"
        (ext_src / "creatures" / "shorty-plus").mkdir(parents=True)
        (ext_src / "kohaku.yaml").write_text(
            "name: shorthand-pkg-extended\nversion: 1.0.0\n"
            "creatures:\n  - name: shorty-plus\n    description: sibling creature\n"
            "    description_i18n: {zh-TW: 兄弟, de: Geschwister}\n",
            encoding="utf-8",
        )
        (ext_src / "creatures" / "shorty-plus" / "config.yaml").write_text(
            "name: shorty-plus\nsystem_prompt: probe\n",
            encoding="utf-8",
        )
        resp = client.post(
            "/api/registry/install", json={"url": str(ext_src), "name": None}
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "shorthand-pkg-extended"

        resp = client.get("/api/configs/creatures")
        assert resp.status_code == 200
        sibling_refs = {e["name"]: e["path"] for e in resp.json()}
        # What a creature is for is said in its config or in the manifest.
        for listed in (resp.json(), client.get("/api/registry").json()):
            purposes = {e["name"]: e["description"] for e in listed}
            assert purposes["shorty"] == "shorthand creature"
            [plus] = [e for e in listed if e["name"] == "shorty-plus"]
            assert plus["description_i18n"] == {"zh-TW": "兄弟", "de": "Geschwister"}
            assert purposes["shorty-plus"] == "sibling creature"
        assert sibling_refs["shorty"] == "@shorthand-pkg/creatures/shorty"
        assert (
            sibling_refs["shorty-plus"]
            == "@shorthand-pkg-extended/creatures/shorty-plus"
        )
        assert resolve_package_path(sibling_refs["shorty-plus"]).is_dir()

        resp = client.post(
            "/api/registry/uninstall", json={"name": "shorthand-pkg-extended"}
        )
        assert resp.status_code == 200

        resp = client.post("/api/registry/uninstall", json={"name": "shorthand-pkg"})
        assert resp.status_code == 200
        resp = client.get("/api/registry")
        assert resp.status_code == 200
        assert all(e["source"] != "shorthand-pkg" for e in resp.json())
        _packages_scan.invalidate_scan_caches()

        # Catalog without an open workspace → catalog/creatures requires
        # one and 409s; the workspace-optional listers still answer.
        resp = client.get("/api/catalog/creatures")
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "no_workspace"
        resp = client.get("/api/catalog/builtins/plugins")
        assert resp.status_code == 200  # workspace-optional → empty list ok

        # Templates list is static; render a known one, 404 an unknown.
        resp = client.get("/api/studio/templates")
        assert resp.status_code == 200
        template_ids = {t["id"] for t in resp.json()}
        assert "tool-minimal" in template_ids
        resp = client.post(
            "/api/studio/templates/render", json={"id": "no-such-template"}
        )
        assert resp.status_code == 404

        # Module-source validation — pure syntax check, no workspace.
        resp = client.post(
            "/api/studio/validate/module",
            json={"kind": "tools", "source": "def x(:\n"},
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is False
        resp = client.post(
            "/api/studio/validate/module",
            json={"kind": "bogus_kind", "source": "x = 1"},
        )
        assert resp.status_code == 400

        # ── Studio authoring surface — the editor panel a real client
        #    opens beside a live session.  Open a real workspace, then
        #    drive creature + module scaffolding through to manifest
        #    sync, schema introspection, doc sidecars and validation. ──
        # Before opening: workspace-bound routes 409.
        resp = client.get("/api/studio/workspace")
        assert resp.status_code == 409
        # Opening a path that doesn't exist → documented 400.
        resp = client.post(
            "/api/studio/workspace/open",
            json={"path": str(workspace_dir / "does-not-exist")},
        )
        assert resp.status_code == 400
        # Open the real workspace root.
        resp = client.post(
            "/api/studio/workspace/open", json={"path": str(workspace_dir)}
        )
        assert resp.status_code == 200
        resp = client.get("/api/studio/workspace")
        assert resp.status_code == 200
        summary = resp.json()
        assert summary["ref_prefix"] is None and summary["is_project"] is False
        # What Studio opens by itself comes too late to replace it.
        late = client.post(
            "/api/studio/workspace/open", json={"path": "@", "unless_open": True}
        )
        assert late.status_code == 200 and late.json() == summary
        assert client.get("/api/studio/workspace").json() == summary
        # An ordinary folder belongs to no package.
        assert summary["package"] is None
        assert summary["terrariums"] == []

        # Creatures: empty, then scaffold one, then it lists + loads.
        resp = client.get("/api/studio/creatures")
        assert resp.status_code == 200
        assert resp.json() == []
        resp = client.post("/api/studio/creatures", json={"name": "wsbot"})
        assert resp.status_code == 201
        assert resp.json()["name"] == "wsbot"
        resp = client.get("/api/studio/creatures")
        assert resp.status_code == 200
        assert [c["name"] for c in resp.json()] == ["wsbot"]
        resp = client.get("/api/studio/creatures/wsbot")
        assert resp.status_code == 200
        assert resp.json()["name"] == "wsbot"
        # Re-scaffolding the same name → 409; loading a ghost → 404.
        resp = client.post("/api/studio/creatures", json={"name": "wsbot"})
        assert resp.status_code == 409
        resp = client.get("/api/studio/creatures/ghost-creature")
        assert resp.status_code == 404
        # A config broken by hand says where it is wrong, on load and on save.
        broken = workspace_dir / "creatures" / "broken"
        broken.mkdir()
        (broken / "config.yaml").write_text("name: x\ntools: [read,\n", "utf-8")
        for resp in (
            client.get("/api/studio/creatures/broken"),
            client.put("/api/studio/creatures/broken", json={"config": {}}),
        ):
            assert resp.status_code == 400
            assert "line 3" in resp.json()["detail"]["message"]
            assert "第 3 行" in resp.json()["said"]["zh-TW"]
        resp = client.get("/api/studio/creatures")
        said = {row["name"]: row.get("said") for row in resp.json()}
        assert said["wsbot"] is None and "第 3 行" in said["broken"]["zh-TW"]
        # So does a session that is to start from it.
        for config, wrong in (("tools: 5\n", "`tools`"), ("tools: [read,\n", "YAML")):
            (broken / "config.yaml").write_text(config, "utf-8")
            resp = client.post(
                "/api/sessions/active/creature", json={"config_path": str(broken)}
            )
            assert resp.status_code == 400
            answer = resp.json()
            assert str(broken) in answer["detail"] and wrong in answer["detail"]
            assert set(answer["said"]) == {"zh-TW", "zh-CN", "ja", "ko", "de"}
            assert all(str(broken) in said for said in answer["said"].values())
        # A save made from files that somebody changed since is not written over them.
        at = "/api/studio/creatures/wsbot"
        own = workspace_dir / "creatures" / "wsbot"
        for file, theirs in (
            ("config.yaml", "name: wsbot\ntools: [read, write]\n"),
            ("prompts/system.md", "Theirs.\n"),
        ):
            seen = client.get(at).json()["state"]
            (own / file).write_text(theirs, "utf-8")
            mine = {
                "config": {"name": "wsbot", "tools": ["read"]},
                "prompts": {"prompts/system.md": "Mine."},
            }
            resp = client.put(at, json={**mine, "seen": seen})
            assert resp.status_code == 409
            assert resp.json()["detail"]["code"] == "changed_meanwhile"
            assert (own / file).read_text("utf-8") == theirs
        read = client.get(at).json()
        saved = client.put(at, json={**mine, "seen": read["state"]})
        assert saved.status_code == 200 and saved.json()["config"]["tools"] == ["read"]
        assert saved.json()["state"] == client.get(at).json()["state"] != read["state"]
        # Prompt-file round-trip: write then read back the exact bytes.
        resp = client.put(
            "/api/studio/creatures/wsbot/prompts/system.md",
            json={"content": "workspace bot prompt"},
        )
        assert resp.status_code == 200
        resp = client.get("/api/studio/creatures/wsbot/prompts/system.md")
        assert resp.status_code == 200
        assert resp.json()["content"] == "workspace bot prompt"
        resp = client.get("/api/studio/creatures/wsbot/prompts/missing.md")
        assert resp.status_code == 404

        # Modules: scaffold a tool, load it, save it, sync to manifest.
        resp = client.get("/api/studio/modules/tools")
        assert resp.status_code == 200
        assert resp.json() == []
        resp = client.get("/api/studio/modules/not-a-kind")
        assert resp.status_code == 400
        resp = client.post("/api/studio/modules/tools", json={"name": "wstool"})
        assert resp.status_code == 201
        assert resp.json()["name"] == "wstool"
        resp = client.get("/api/studio/modules/tools")
        assert resp.status_code == 200
        assert [m["name"] for m in resp.json()] == ["wstool"]
        resp = client.get("/api/studio/modules/tools/wstool")
        assert resp.status_code == 200
        loaded_module = resp.json()
        resp = client.put(
            "/api/studio/modules/tools/wstool",
            json={
                "mode": loaded_module["mode"],
                "form": loaded_module["form"],
                "execute_body": loaded_module["execute_body"],
                "raw_source": loaded_module["raw_source"],
            },
        )
        assert resp.status_code == 200
        # Loading a module that was never scaffolded → 404.
        resp = client.get("/api/studio/modules/tools/never_made")
        assert resp.status_code == 404
        # Module doc sidecar: missing first, then written + read back.
        resp = client.get("/api/studio/modules/tools/wstool/doc")
        assert resp.status_code == 200
        assert resp.json()["exists"] is False
        resp = client.put(
            "/api/studio/modules/tools/wstool/doc",
            json={"content": "# wstool docs"},
        )
        assert resp.status_code == 200
        assert resp.json()["exists"] is True
        resp = client.get("/api/studio/modules/tools/wstool/doc")
        assert resp.status_code == 200
        assert resp.json()["content"] == "# wstool docs"
        # Manifest sync — appends the module to kohaku.yaml; unknown
        # kind 400s, missing module 404s.
        resp = client.post(
            "/api/studio/workspace/manifest/sync",
            json={"kind": "tools", "name": "wstool"},
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is True
        resp = client.post(
            "/api/studio/workspace/manifest/sync",
            json={"kind": "bogus", "name": "wstool"},
        )
        assert resp.status_code == 400
        resp = client.post(
            "/api/studio/workspace/manifest/sync",
            json={"kind": "tools", "name": "no_such_module"},
        )
        assert resp.status_code == 404

        # Module schema introspection — builtin tools schema is a pure
        # param list; a custom entry with no module path warns.
        resp = client.post(
            "/api/studio/module_schema",
            json={"kind": "tools", "type": "builtin"},
        )
        assert resp.status_code == 200
        assert isinstance(resp.json()["params"], list)
        resp = client.post(
            "/api/studio/module_schema",
            json={"kind": "tools", "type": "custom"},
        )
        assert resp.status_code == 200
        warnings = resp.json()["warnings"]
        assert any(w["code"] == "missing_module" for w in warnings)

        # Creature-config validation — a clean config passes, a bad one
        # surfaces a typed schema error.
        resp = client.post(
            "/api/studio/validate/creature",
            json={
                "config": {
                    "name": "ok",
                    "system_prompt": "hi",
                    "subagents": [
                        "explore",
                        {"name": "critic", "temperature": 0.2},
                    ],
                }
            },
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is True
        (unused,) = resp.json()["warnings"]
        assert unused["field"] == "subagents[1]"
        assert "`temperature`" in unused["message"]
        resp = client.post(
            "/api/studio/validate/creature",
            json={"config": {"name": 123}},
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is False

        # Skills discovery — walks the workspace cwd; toggling a ghost
        # skill 404s.
        resp = client.get("/api/studio/skills")
        assert resp.status_code == 200
        # Each discovered skill is a well-formed named record.
        assert all(isinstance(s, dict) and "name" in s for s in resp.json())
        resp = client.post("/api/studio/skills/no-such-skill/toggle")
        assert resp.status_code == 404

        # Package browser — the packages dir honours ``KT_CONFIG_DIR``
        # (per-test isolation), so the catalog starts empty; install the
        # repo-shipped ``kt-biome`` editable into the isolated dir first
        # so its summary + extension lists resolve.  An uninstalled name
        # 404s regardless.
        biome_src = find_kt_biome_source()
        if biome_src is not None:
            _catalog_packages_ops.install_package_op(str(biome_src), editable=True)
            resp = client.get("/api/studio/packages")
            assert resp.status_code == 200
            package_names = {p["name"] for p in resp.json()}
            assert "kt-biome" in package_names
            resp = client.get("/api/studio/packages/kt-biome")
            assert resp.status_code == 200
            biome = resp.json()
            assert biome["name"] == "kt-biome"
            assert biome["tools"] >= 1
            resp = client.get("/api/studio/packages/kt-biome/creatures")
            assert resp.status_code == 200
            assert any(c["name"] == "general" for c in resp.json())
            resp = client.get("/api/studio/packages/kt-biome/tools")
            assert resp.status_code == 200
            # kt-biome ships tools (``biome["tools"] >= 1`` above) — the
            # per-package tool list surfaces them as named records.
            assert resp.json() and all("name" in t for t in resp.json())
            resp = client.get("/api/studio/packages/kt-biome/plugins")
            assert resp.status_code == 200
            resp = client.get("/api/studio/packages/kt-biome/triggers")
            assert resp.status_code == 200
            resp = client.get("/api/studio/packages/kt-biome/io")
            assert resp.status_code == 200
            resp = client.get("/api/studio/packages/kt-biome/skills")
            assert resp.status_code == 200
            resp = client.get("/api/studio/packages/kt-biome/modules/tools")
            assert resp.status_code == 200
        resp = client.get("/api/studio/packages/no-such-package")
        assert resp.status_code == 404
        resp = client.get("/api/studio/packages/no-such-package/creatures")
        assert resp.status_code == 404
        resp = client.get("/api/studio/packages/no-such-package/tools")
        assert resp.status_code == 404

        # Catalog builtins doc — a real subagent has a doc; nonsense 404s.
        resp = client.get("/api/catalog/builtins/subagents")
        assert resp.status_code == 200
        a_subagent = resp.json()[0]["name"]
        resp = client.get(f"/api/catalog/builtins/subagents/{a_subagent}/doc")
        assert resp.status_code == 200
        assert resp.json()["name"] == a_subagent
        resp = client.get("/api/catalog/builtins/subagents/not_a_subagent/doc")
        assert resp.status_code == 404

        # With a workspace open, ``catalog/creatures`` answers (it 409'd
        # earlier). The scaffolded ``wsbot`` is discoverable.
        resp = client.get("/api/catalog/creatures")
        assert resp.status_code == 200
        assert any(c["name"] == "wsbot" for c in resp.json())

        # Close the workspace; the bound routes 409 again.
        resp = client.post("/api/studio/workspace/close")
        assert resp.status_code == 204
        resp = client.get("/api/studio/workspace")
        assert resp.status_code == 409

        # Identity surfaces the Settings page reads on open.
        resp = client.get("/api/settings/backends")
        assert resp.status_code == 200
        assert "backends" in resp.json()
        resp = client.get("/api/settings/profiles")
        assert resp.status_code == 200
        assert "profiles" in resp.json()
        resp = client.get("/api/settings/keys")
        assert resp.status_code == 200
        assert "providers" in resp.json()
        resp = client.get("/api/settings/native-tools")
        assert resp.status_code == 200
        assert "tools" in resp.json()
        resp = client.get("/api/settings/default-model")
        assert resp.status_code == 200
        assert "default_model" in resp.json()
        resp = client.get("/api/settings/models")
        assert resp.status_code == 200
        resp = client.get("/api/settings/codex-status")
        assert resp.status_code == 200

        # Identity write path: deleting a backend that does not exist
        # is a documented 404, not a silent success.
        resp = client.delete("/api/settings/backends/does-not-exist")
        assert resp.status_code == 404
        # Deleting a profile / api-key / MCP server that does not exist
        # likewise 404s.
        resp = client.delete("/api/settings/profiles/ghost-provider/ghost-name")
        assert resp.status_code == 404
        resp = client.delete("/api/settings/keys/definitely-not-a-provider")
        assert resp.status_code == 404
        resp = client.delete("/api/settings/mcp/definitely-not-a-server")
        assert resp.status_code == 404
        # Creating a profile against a provider that does not exist is a
        # documented 404 — the lookup fails before the YAML write.
        resp = client.post(
            "/api/settings/profiles",
            json={"name": "x", "model": "m", "provider": "no-such-provider-xyz"},
        )
        assert resp.status_code == 404

        # Repair duplicate provider keys through the raw editor. Inventory
        # and default selection must surface the error without changing the file.
        raw_profiles = "/api/settings/config-files/llm_profiles/content"
        first = "presets:\n  openai:\n    manual-a: {model: a}\n"
        second = "    manual-b: {model: b}\n"
        uploaded = client.put(
            raw_profiles, json={"content": first + "  openai:\n" + second}
        )
        assert uploaded.status_code == 200
        choose_b = {"name": "openai/manual-b"}
        for response in (
            client.get("/api/configs/models"),
            client.post("/api/settings/default-model", json=choose_b),
        ):
            assert response.status_code == 400
            assert (
                response.json()["detail"]
                == "Duplicate mapping key in llm_profiles.yaml on line 4."
            )
        assert client.get(raw_profiles).json()["sha256"] == uploaded.json()["sha256"]

        assert (
            client.put(raw_profiles, json={"content": first + second}).status_code
            == 200
        )
        assert (
            client.post("/api/settings/default-model", json=choose_b).status_code == 200
        )
        inventory = client.get("/api/configs/models")
        assert inventory.status_code == 200
        assert {
            row["name"]: (row["model"], row["is_default"])
            for row in inventory.json()
            if row["source"] == "user"
        } == {"manual-a": ("a", False), "manual-b": ("b", True)}

        # Identity write round-trip the Settings → Models pane commits:
        # register a backend, add a profile under it, then click a row to
        # make it the default.
        resp = client.post(
            "/api/settings/backends",
            json={
                "name": "acme",
                "backend_type": "openai",
                "base_url": "https://acme.example/v1",
            },
        )
        assert resp.status_code == 200
        resp = client.post(
            "/api/settings/profiles",
            json={"name": "acme-fast", "model": "acme-model-1", "provider": "acme"},
        )
        assert resp.status_code == 200
        # The pane sends the row it clicked; a bare name is upgraded to the
        # canonical provider-qualified identifier before it is persisted.
        resp = client.post("/api/settings/default-model", json={"name": "acme-fast"})
        assert resp.status_code == 200
        assert resp.json() == {"status": "set", "default_model": "acme/acme-fast"}
        resp = client.get("/api/settings/default-model")
        assert resp.json()["default_model"] == "acme/acme-fast"
        # The catalog the Models pane renders marks exactly that row.
        resp = client.get("/api/settings/models")
        assert resp.status_code == 200
        assert [(m["provider"], m["name"]) for m in resp.json() if m["is_default"]] == [
            ("acme", "acme-fast")
        ]

        # A default with an option of the model is still that model. Of a built-in model
        # the user changed only what differs is kept: what a KT update changes
        # elsewhere still arrives, and without the differences it is itself again.
        def opus():
            rows = client.get("/api/configs/models").json()
            [row] = [r for r in rows if r["is_default"]]
            assert (row["provider"], row["name"]) == ("anthropic", "claude-opus-4.8")
            return row

        chosen = {"name": "anthropic/claude-opus-4.8@reasoning=high"}
        client.post("/api/settings/default-model", json=chosen)
        shipped = opus()
        assert (shipped["source"], shipped["built_in"]) == ("preset", True)
        client.post("/api/settings/profiles", json={**shipped, "max_context": 123_456})
        assert opus() == {**shipped, "source": "user", "max_context": 123_456}
        update = {
            **get_all_presets()[("anthropic", "claude-opus-4.8")],
            "model": "claude-opus-4-8-new",
            "max_context": 777_777,
        }
        with pytest.MonkeyPatch.context() as newer:
            newer.setitem(get_all_presets(), ("anthropic", "claude-opus-4.8"), update)
            now = opus()
            assert (now["model"], now["max_context"]) == (
                "claude-opus-4-8-new",
                123_456,
            )
            client.delete("/api/settings/profiles/anthropic/claude-opus-4.8")
            assert (opus()["source"], opus()["max_context"]) == ("preset", 777_777)
        assert opus() == shipped
        chosen = {"name": "acme/acme-fast"}
        client.post("/api/settings/default-model", json=chosen)
        # The model for compactions is chosen the same way; none is the creature's own.
        for name, kept in (("acme-fast", "acme/acme-fast"), ("", "")):
            resp = client.post("/api/settings/compact-model", json={"name": name})
            assert resp.json() == {"status": "set", "compact_model": kept}
            resp = client.get("/api/settings/compact-model")
            assert resp.json() == {"compact_model": kept}
        # A bare name carried by several built-in providers is rejected
        # rather than silently bound to whichever provider sorts first.
        resp = client.post(
            "/api/settings/default-model", json={"name": "claude-opus-4.8"}
        )
        assert resp.status_code == 400
        assert "exists under multiple providers" in resp.json()["detail"]
        resp = client.post(
            "/api/settings/default-model", json={"name": "no-such-preset"}
        )
        assert resp.status_code == 404
        # Neither rejection disturbed the stored default.
        resp = client.get("/api/settings/default-model")
        assert resp.json()["default_model"] == "acme/acme-fast"

        # MCP registry read round-trips.
        resp = client.get("/api/settings/mcp")
        assert resp.status_code == 200
        assert "servers" in resp.json()

        # The Settings > MCP flow against a real token-protected
        # streamable-HTTP server: add with ``${VAR}`` in the header, Test,
        # switch transports through the edit dialog's PATCH, Test again.
        mcp_token = "it-api-s3cret"
        monkeypatch.setenv("KT_IT_API_MCP_TOKEN", mcp_token)
        with bearer_mcp_server(mcp_token) as mcp_base:
            mcp_url = f"{mcp_base}/mcp"
            resp = client.post(
                "/api/settings/mcp",
                json={
                    "name": "sandbox",
                    "transport": "streamable_http",
                    "url": mcp_url,
                    "headers": {"Authorization": "Bearer ${KT_IT_API_MCP_TOKEN}"},
                },
            )
            assert resp.status_code == 200, resp.text
            listed = client.get("/api/settings/mcp")
            assert mcp_token not in listed.text
            sandbox = next(
                s for s in listed.json()["servers"] if s["name"] == "sandbox"
            )
            assert sandbox["headers"] == {
                "Authorization": "Bearer ${KT_IT_API_MCP_TOKEN}"
            }
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            assert probe["ok"] is True, probe
            assert probe["tool_count"] == 1

            resp = client.patch("/api/settings/mcp/sandbox", json={"transport": "sse"})
            assert resp.status_code == 200, resp.text
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            # The server speaks the other protocol, which is tried too.
            assert probe["ok"] is True, probe
            assert probe["tool_count"] == 1
            # A second window saves what it made from the row before that change.
            late = {"url": "http://late/mcp", "based_on": sandbox}
            resp = client.patch("/api/settings/mcp/sandbox", json=late)
            assert resp.status_code == 409
            rows = client.get("/api/settings/mcp").json()["servers"]
            [now] = [row for row in rows if row["name"] == "sandbox"]
            assert (now["url"], now["transport"]) == (sandbox["url"], "sse")
            again = {"transport": "sse", "based_on": now}
            resp = client.patch("/api/settings/mcp/sandbox", json=again)
            assert resp.status_code == 200, resp.text
            assert "based_on" not in client.get("/api/settings/mcp").text
            resp = client.patch(
                "/api/settings/mcp/sandbox",
                json={
                    "transport": "streamable_http",
                    "headers": {"Authorization": "Bearer wrong"},
                },
            )
            assert resp.status_code == 200, resp.text
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            assert probe["error"].endswith(
                f"\nMCP server sandbox: HTTP 401 Unauthorized from {mcp_url}; "
                "check the headers/token"
            )
            assert probe["elapsed_ms"] < 5000

            resp = client.patch(
                "/api/settings/mcp/sandbox",
                json={"headers": {"Authorization": "Bearer ${KT_IT_API_MCP_UNSET}"}},
            )
            monkeypatch.delenv("KT_IT_API_MCP_UNSET", raising=False)
            probe = client.post("/api/settings/mcp/sandbox/test").json()
            assert probe["error"] == (
                "environment variable KT_IT_API_MCP_UNSET is not set "
                "(used in headers of server sandbox)"
            )
            resp = client.patch(
                "/api/settings/mcp/sandbox", json={"transport": "websocket"}
            )
            assert resp.status_code == 422
            resp = client.delete("/api/settings/mcp/sandbox")
            assert resp.status_code == 200

        # Drive settings endpoints (Phase H). Local target (no ``node``) resolves
        # against the host's own config home + engine.
        resp = client.get("/api/settings/drives")
        assert resp.status_code == 200
        assert resp.json()["runtime"]["enabled"] is True
        drive_revision = client.get("/api/settings/drives/config").json()["revision"]

        # Validation is a distinct typed step: a bad mapping 400s, a good one oks.
        resp = client.post(
            "/api/settings/drives/validate",
            json={"settings": {"runtime": {"enabled": "not-a-bool"}}},
        )
        assert resp.status_code == 400
        good = {
            "schema_version": 1,
            "runtime": {"enabled": True},
            "registrations": {"generic": {"enabled": True, "options": {}}},
        }
        resp = client.post("/api/settings/drives/validate", json={"settings": good})
        assert resp.status_code == 200 and resp.json()["ok"] is True

        # Save persists validated config (admin gate is a no-op in standalone).
        resp = client.put(
            "/api/settings/drives",
            json={"settings": good, "expected_revision": drive_revision},
        )
        assert resp.status_code == 200
        saved_rev = resp.json()["revision"]
        assert saved_rev
        resp = client.get("/api/settings/drives/config")
        assert resp.status_code == 200
        assert resp.json()["settings"]["runtime"]["enabled"] is True
        assert resp.json()["revision"] == saved_rev

        # Saving remains distinct from applying.
        resp = client.post("/api/settings/drives/apply")
        assert resp.status_code == 200
        assert resp.json()["result"] == "restart_required"
        resp = client.get("/api/settings/drives/runtime-status")
        assert resp.status_code == 200
        assert "enabled" in resp.json()

        # Process metrics snapshot — no sessions yet, so the gauges
        # report zero running creatures.
        resp = client.get("/api/metrics/snapshot")
        assert resp.status_code == 200
        snapshot = resp.json()
        assert snapshot["gauges"]["sessions_open"] == 0
        assert snapshot["gauges"]["creatures_running"] == 0

        # 1. POST create a creature session (frontend: agentAPI.create).
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        created = resp.json()
        assert created["status"] == "running"
        session_id = created["session_id"]
        creature_id = created["agent_id"]
        assert session_id and creature_id

        # Creating from a path that does not exist is a documented 400.
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir / "nope")},
        )
        assert resp.status_code == 400

        # 2. GET it appears in the canonical active-session list.
        resp = client.get("/api/sessions/active")
        assert resp.status_code == 200
        active = resp.json()
        assert [s["session_id"] for s in active] == [session_id]

        # And the unified getter resolves it by creature_id too.
        resp = client.get(f"/api/sessions/active/{creature_id}")
        assert resp.status_code == 200
        assert resp.json()["session_id"] == session_id

        # Legacy ``/agents`` shims still serve the historical shape — a
        # solo session shows up in the legacy agent list and the
        # legacy per-id accessor resolves it.
        resp = client.get("/api/sessions/active/agents")
        assert resp.status_code == 200
        legacy_agents = resp.json()
        assert [a["agent_id"] for a in legacy_agents] == [creature_id]
        resp = client.get(f"/api/sessions/active/agents/{creature_id}")
        assert resp.status_code == 200
        assert resp.json()["graph_id"] == session_id
        # A solo session is NOT a terrarium → legacy terrarium list empty.
        resp = client.get("/api/sessions/active/terrariums")
        assert resp.status_code == 200
        assert resp.json() == []
        # Unknown id on the unified + legacy getters → 404.
        assert client.get("/api/sessions/active/ghost-id").status_code == 404
        assert client.get("/api/sessions/active/ghost-id/away").status_code == 404
        assert client.get("/api/sessions/active/agents/ghost-id").status_code == 404

        # Metrics now reports one running solo creature.
        resp = client.get("/api/metrics/snapshot")
        assert resp.status_code == 200
        assert resp.json()["gauges"]["creatures_running"] == 1

        # Attach-policy hints — the Inspector Overview "IO bindings"
        # line. A live creature + session both report a policy list;
        # an unknown id 404s (the frontend silently omits the line).
        resp = client.get(f"/api/attach/policies/{creature_id}")
        assert resp.status_code == 200
        assert isinstance(resp.json()["policies"], list)
        resp = client.get(f"/api/attach/session_policies/{session_id}")
        assert resp.status_code == 200
        assert isinstance(resp.json()["policies"], list)
        assert client.get("/api/attach/policies/ghost-id").status_code == 404
        assert client.get("/api/attach/session_policies/ghost-id").status_code == 404

        # 3. Open the IO WebSocket and stream one real turn. The
        #    scripted reply must stream back over the socket.
        ws_url = f"/ws/sessions/{session_id}/creatures/{creature_id}/chat"
        with client.websocket_connect(ws_url) as ws:
            info = ws.receive_json()
            assert info["activity_type"] == "session_info"
            assert info["agent_name"] == "alice"
            ws.send_json(
                {
                    "type": "input",
                    "content": "hello creature",
                    "event_id": "m1b-initial",
                }
            )
            frames = []
            while True:
                frame = ws.receive_json()
                frames.append(frame)
                if frame.get("type") == "idle":
                    break
            assert any(
                frame.get("type") == "user_input"
                and frame.get("pending_id") == "m1b-initial"
                for frame in frames
            )
            reply = "".join(
                frame.get("content", "")
                for frame in frames
                if frame.get("type") == "text"
            )
        assert reply == _REPLY_ONE
        assert scripted_llm.call_count == 1

        # 3b. The HTTP chat-mutation surface the frontend falls back to
        #     when the WS is down — a second turn, then regenerate /
        #     edit / rewind against it. The chat surface is exercised
        #     first, then the per-creature settings pane below; the
        #     scripted seam now also covers ``switch_model`` (see the
        #     ``scripted_llm`` fixture), so a turn after the model
        #     switch stays deterministic too.
        base = f"/api/sessions/{session_id}/creatures/{creature_id}"
        resp = client.post(f"{base}/chat", json={"message": "a second http turn"})
        assert resp.status_code == 200
        assert resp.json() == {"response": _REPLY_TWO}
        assert scripted_llm.call_count == 2
        # History now carries both turns — the WS turn and this one —
        # with the streamed scripted replies. The default read is a
        # bounded page whose raw events include the user_message /
        # assistant pairs of both turns.
        resp = client.get(f"{base}/history")
        assert resp.status_code == 200
        page = resp.json()
        events = page.get("events", [])
        user_msgs = [e for e in events if e.get("type") == "user_message"]
        assert len(user_msgs) == 2
        joined = " ".join(
            str(e.get("content", "")) if isinstance(e.get("content"), str) else ""
            for e in events
        )
        assert "hello creature" in joined
        assert "a second http turn" in joined
        assert _REPLY_ONE in joined
        # Regenerate the conversation tail — fires another LLM call.
        # Response now carries the agent's freshly-opened
        # ``(turn_index, branch_id)`` so the frontend's branch
        # navigator can promote without waiting for the post-turn
        # resync. The exact ids come from the agent's state, but the
        # The blocking endpoint reports truthful completion.
        resp = client.post(f"{base}/regenerate", json={})
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "completed"
        assert isinstance(body["turn_index"], int) and body["turn_index"] >= 1
        assert isinstance(body["branch_id"], int) and body["branch_id"] >= 1

        # Pearls: the creature makes two versions of one picture, the client
        # sees each arrive, lists them, reads one and brings the first back.
        live = get_service_legacy().engine.get_creature(creature_id)

        async def make_picture(body: bytes) -> None:
            rel = f"canvas_images/{body.decode()}/chart.png"
            live.agent.session_store.write_artifact(rel, body)
            await publish_version(
                live.agent,
                new_version("i_1", "image", "chart.png", rel, media_type="image/png"),
            )

        nothing = {"recorded": True, "pearls": [], "deleted": {}, "returnable": {}}
        assert client.get(f"{base}/pearls").json() == nothing
        whole = f"{base.rsplit('/creatures/', 1)[0]}/pearls"
        (listed,) = client.get(whole).json()["creatures"].values()
        assert listed == nothing
        # What happens right after the connection opened reaches the viewer.
        with client.websocket_connect(ws_url) as viewer:
            for picture in (b"first", b"second"):
                client.portal.call(make_picture, picture)
                frame = viewer.receive_json()
                while frame.get("type") != "pearl_version":
                    frame = viewer.receive_json()
                assert frame["pearl_id"] == "i_1" and frame["title"] == "chart.png"
        (pearl,) = client.get(f"{base}/pearls").json()["pearls"]
        assert [v["number"] for v in pearl["versions"]] == [1, 2]
        first_url = f"{base}/pearls/i_1/versions/{pearl['versions'][0]['version_id']}"
        resp = client.get(f"{first_url}/content")
        assert resp.content == b"first"
        assert resp.headers["content-type"] == "image/png"
        assert "immutable" in resp.headers["cache-control"]
        assert client.get(first_url).json()["kind"] == "image"
        (listed,) = client.get(whole).json()["creatures"].values()
        assert listed["pearls"] == [pearl]
        assert client.get("/api/sessions/nowhere/pearls").status_code == 404
        (pearl,) = client.post(f"{first_url}/restore").json()["pearls"]
        newest = pearl["versions"][-1]
        assert newest["number"] == 3 and newest["made_by"] == "user"
        assert newest["change"] == {"kind": "restored", "number": 1}
        newest_url = f"{base}/pearls/i_1/versions/{newest['version_id']}"
        assert client.get(f"{newest_url}/content").content == b"first"
        assert client.post(f"{newest_url}/restore").status_code == 409
        missing = f"{base}/pearls/i_1/versions/v_none"
        assert client.get(missing).status_code == 404
        assert client.get(f"{missing}/content").status_code == 404
        bad_view = client.get(f"{base}/pearls", params={"branch_view": "[1]"})
        assert bad_view.status_code == 400

        # The user keeps a text as a pearl and changes it; a change that starts
        # from an older version than the newest is refused and changes nothing.
        note = {"kind": "doc", "title": "Plan", "content": "# Plan"}
        kept = client.post(f"{base}/pearls", json=note).json()
        plan_url = f"{base}/pearls/{kept['pearl_id']}/versions"
        (plan,) = [p for p in kept["pearls"] if p["pearl_id"] == kept["pearl_id"]]
        change = {
            "based_on": plan["versions"][0]["version_id"],
            "content": "# Our plan",
        }
        saved = client.post(plan_url, json=change).json()["pearls"][-1]
        assert [v["made_by"] for v in saved["versions"]] == ["user", "user"]
        assert client.post(plan_url, json=change).status_code == 409
        newest = f"{plan_url}/{saved['versions'][-1]['version_id']}"
        assert client.get(newest).json()["text"] == "# Our plan"
        assert client.get(f"{newest}/content").text == "# Our plan"
        for refused in ({**note, "content": ""}, {"kind": "image", "artifact": "../x"}):
            assert client.post(f"{base}/pearls", json=refused).status_code == 400

        # A page the user keeps fails in the browser.
        page = {"kind": "page", "title": "Map", "content": "<script>map()</script>"}
        kept_page = client.post(f"{base}/pearls", json=page).json()
        (shown,) = kept_page["pearls"][-1]["versions"]
        page_url = f"{base}/pearls/{kept_page['pearl_id']}/versions"
        failed = {"errors": [{"message": "map is not defined", "line": 1}]}
        errors_url = f"{page_url}/{shown['version_id']}/errors"
        for _ in range(2):
            assert client.post(errors_url, json=failed).json() == {"told": True}

        # The creature reads of all that with the next message, and only once.
        # The second message points at a line of the plan.
        place = {"lines": [1, 1], "text": "# Our plan"}
        points = {"pearl_id": kept["pearl_id"], "title": "Plan", "kind": "doc"}
        points |= {"version": 2, "place": place}
        pointing = {
            "name": "Plan · line 1",
            "mime": POINTING_MIME,
            "content": json.dumps(points),
        }
        then = [
            {"type": "text", "text": "and then"},
            {"type": "file", "file": pointing},
        ]
        for text in ({"message": "what now"}, {"content": then}):
            said = client.post(f"{base}/chat", json=text)
            assert said.status_code == 200, said.text
        read = [str(m) for m in live.agent.llm.last_messages if m["role"] == "user"]
        assert "[canvas] The user changed image i_1" in read[-2]
        assert "version 1 -> version 2 (+1 -1 lines)" in read[-2]
        assert "+# Our plan" in read[-2] and "what now" in read[-2]
        assert read[-2].count("line 1: map is not defined") == 1
        assert "map is not defined" not in read[-1]
        assert "The user changed" not in read[-1] and "and then" in read[-1]
        assert f"points at one place in doc {kept['pearl_id']}" in read[-1]
        assert "lines: 1\\ntext: # Our plan" in read[-1]
        said = client.get(f"{base}/history").json()["events"]
        sent = [e for e in said if e.get("type") == "user_message"][-1]["content"]
        assert pointing.items() <= sent[1]["file"].items()

        # Edit the first user message in place and re-run from there.
        # A stopped creature is started by the edit, as by a message.
        assert client.post(f"{base}/stop").status_code == 200
        resp = client.post(
            f"{base}/messages/0/edit",
            json={"content": "edited first turn", "user_position": 0},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "completed"
        # The new branch of turn one never saw the picture; the old one still has it.
        assert client.get(f"{base}/pearls").json()["pearls"] == []
        old_branch = {"branch_view": json.dumps({"1": 1, "2": body["branch_id"]})}
        listed = client.get(f"{base}/pearls", params=old_branch).json()["pearls"]
        assert [len(p["versions"]) for p in listed] == [3, 2, 1]
        # Editing a target that isn't a user message conflicts with the
        # selected conversation branch.
        resp = client.post(
            f"{base}/messages/999/edit",
            json={"content": "x", "user_position": 999},
        )
        assert resp.status_code == 409
        parts = [
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/png;base64,YQ==",
                    "vendor": "retained",
                },
                "meta": {"source_name": "original.png", "custom": "kept"},
            },
            {"type": "text", "text": "", "vendor": {"state": "empty"}},
            {
                "type": "file",
                "file": {
                    "name": "duplicate.txt",
                    "content": "FILE-A",
                    "mime": "text/plain",
                    "is_inline": True,
                },
            },
            {
                "type": "file",
                "file": {
                    "name": "duplicate.txt",
                    "content": "FILE-B",
                    "mime": "text/plain",
                    "is_inline": True,
                },
            },
        ]
        # Two clients on one session: the second sees what the first sent,
        # and the first is not shown its own message twice.
        with (
            client.websocket_connect(ws_url) as sender,
            client.websocket_connect(ws_url) as watcher,
        ):
            viewing = {"path": "cart.py", "lines": [2, 2], "text": "total = 0"}
            said = {"content": "from the first client", "viewing": viewing}
            sender.send_json({"type": "input", "listening": True, **said})
            sent_frames, seen_frames = [], []
            for ws_end, frames, last in (
                (sender, sent_frames, "idle"),
                (watcher, seen_frames, "processing_end"),
            ):
                while not frames or frames[-1].get("type") != last:
                    frames.append(ws_end.receive_json())
            (echo,) = [f for f in sent_frames if f.get("type") == "user_input"]
            (shared,) = [f for f in seen_frames if f.get("type") == "user_input"]
            assert shared["content"] == echo["content"] == "from the first client"
            assert shared["pending_id"] == echo["pending_id"]
            assert shared["turn_index"] >= 1
            # The open file is news once; no client shows what the model read of it.
            sender.send_json({"type": "input", **said})
            while sender.receive_json().get("type") != "idle":
                pass
            read = [str(m) for m in live.agent.llm.last_messages if m["role"] == "user"]
            assert "has cart.py open and has marked line 2" in read[-2]
            assert "total = 0" in read[-2] and "cart.py" not in read[-1]
            # So is that the user hears the answer to what they spoke, and to that alone.
            assert listening.TEXT in read[-2] and listening.TEXT not in read[-1]
            assert "cart.py" not in str(sent_frames)
            # Somebody who hears of the end after the page takes long: a history that is
            # read meanwhile, and one read later, say what the last frame said.
            slow = SlowToHear()
            live.agent.output_router.add_secondary(slow)
            sender.send_json({"type": "input", "content": "and once more"})
            for _ in range(2):
                while (ended := watcher.receive_json()).get("type") != "processing_end":
                    pass
            assert slow.hears.wait(30)
            try:
                during = client.get(f"{base}/history").json()
            finally:
                slow.goes_on.set()
            assert (ended["processing"], during["is_processing"]) == (False, False)
            assert during["work_at"] == ended["work_at"]
            while sender.receive_json().get("type") != "idle":
                pass
            live.agent.output_router.remove_secondary(slow)
            after = client.get(f"{base}/history").json()
            assert after["work_at"] == ended["work_at"]
            # A picture is a file of the session for everyone who sees the message.
            shot = "data:image/png;base64,c2hvdA=="
            picture = {"type": "image_url", "image_url": {"url": shot}}
            sender.send_json({"type": "input", "content": [picture]})
            while sender.receive_json().get("type") != "idle":
                pass
            assert shot in str(live.agent.llm.last_messages)
            events = client.get(f"{base}/history").json()["events"]
            asked = [e for e in events if e["type"] == "user_message"][-1]
            address = asked["content"][0]["image_url"]["url"]
            assert client.get(address).content == b"shot"
            assert "c2hvdA" not in str(events)

            # The first asks to see the graph. Both windows hear of it, the frame names
            # the page that wrote, and the creature reads what that page answers.
            show = [("adjust_view", {"change": "tab", "to": "graph"})]
            ask = "show me the graph here"
            scripted_llm.script += [
                ScriptEntry(match=ask, calls=show),
                _REPLY_TWO_ENTRY,
            ]
            for ws_end in (sender, watcher):
                ws_end.send_json({"type": "client_hello", "renderers": {"kt.view": 2}})
            can = {"tab": ["chat", "graph"], "panel": ["none", "usage"]}
            window = {"page": "p_first", "message": 1, "can": can}
            sender.send_json(
                {"type": "input", "content": ask, "viewing": {"window": window}}
            )

            def view_frame(ws_end, kind="widget"):
                while True:
                    frame = ws_end.receive_json()
                    renderer = (frame.get("payload") or {}).get("renderer")
                    if frame.get("type") == kind and (
                        kind != "widget" or renderer == "kt.view"
                    ):
                        return frame

            asked, heard = view_frame(sender), view_frame(watcher)
            assert asked["event_id"] == heard["event_id"]
            wanted = {"op": "set", "change": "tab", "to": "graph"}
            assert asked["payload"]["spec"] == {
                "page": "p_first",
                "message": 1,
                **wanted,
            }
            shows = {"tab": "graph", "panel": "none"}
            answer = {"outcome": "changed", "shows": shows, "can": can}
            sender.send_json(
                {
                    "type": "widget_msg",
                    "event_id": asked["event_id"],
                    "name": "view",
                    "data": answer,
                }
            )
            assert view_frame(watcher, "widget_close")["event_id"] == asked["event_id"]
            while sender.receive_json().get("type") != "idle":
                pass
            sent = live.agent.llm.last_messages
            (told,) = [str(m) for m in sent if "adjust_view can change" in str(m)]
            assert ask in told and "tab: chat, graph; panel: none, usage" in told
            assert "Done: tab is graph." in str(sent[-1])
            assert "tab graph, panel none" in str(sent[-1])

        original_events = client.get(f"{base}/history").json()["events"]
        with client.websocket_connect(ws_url) as ws:
            ws.receive_json()
            edited = client.post(
                f"{base}/messages/0/edit",
                json={"content": parts, "user_position": 0, "request_id": "m1b-edit"},
            )
            assert edited.status_code == 200, edited.text
            body = edited.json()
            assert body["request_id"] == "m1b-edit"
            assert body["execution_error"] is None
            edit_frames = []
            while True:
                frame = ws.receive_json()
                edit_frames.append(frame)
                if frame.get("type") == "processing_end":
                    break
            [shown] = [
                frame["content"]
                for frame in edit_frames
                if frame.get("type") == "user_input"
                and frame.get("request_id") == "m1b-edit"
            ]
            address = shown[0]["image_url"]["url"]
            assert client.get(address).content == b"a"
            kept = {**parts[0]["image_url"], "url": address}
            assert shown[:2] == [{**parts[0], "image_url": kept}, parts[1]]
            files = [part["file"] for part in shown[2:]]
            assert [client.get(one["path"]).content for one in files] == [
                b"FILE-A",
                b"FILE-B",
            ]
            assert {one["name"] for one in files} == {"duplicate.txt"}
        after_edit = client.get(f"{base}/history").json()["events"]
        assert after_edit[: len(original_events)] == original_events
        edited_root = next(
            event
            for event in after_edit
            if event.get("type") == "user_message"
            and event.get("request_id") == "m1b-edit"
        )
        assert edited_root["content"] == shown
        prepared = next(
            message["content"]
            for message in reversed(scripted_llm.call_log[-1])
            if message["role"] == "user"
        )
        # No window is open any more, and with it goes what only a window can show.
        gone, *prepared = prepared
        assert "`adjust_view`" in gone["text"]
        place = prepared[0]["text"].removeprefix(
            "Attached picture: original.png\nPath: "
        )
        assert Path(place).read_bytes() == b"a"
        assert prepared[1:3] == parts[:2]
        attachment_paths = [
            Path(part["text"].split("Path: ", 1)[1])
            for part in prepared[3:]
            if part.get("type") == "text" and part["text"].startswith("Attached file:")
        ]
        assert len(attachment_paths) == 2, prepared
        file_a, file_b = attachment_paths
        assert file_a != file_b
        assert file_a.read_bytes() == b"FILE-A"
        assert file_b.read_bytes() == b"FILE-B"
        rerun = client.post(
            f"{base}/regenerate",
            json={
                "target": {
                    key: edited_root[key]
                    for key in ("event_id", "turn_index", "branch_id")
                },
                "request_id": "m1b-rerun",
            },
        )
        assert rerun.status_code == 200, rerun.text
        assert rerun.json()["request_id"] == "m1b-rerun"
        assert rerun.json()["execution_error"] is None
        rerun_events = client.get(f"{base}/history").json()["events"]
        assert (
            next(
                event
                for event in rerun_events
                if event.get("type") == "user_message"
                and event.get("request_id") == "m1b-rerun"
            )["content"]
            == shown
        )

        transport_requests = []

        async def reject_request(request):
            transport_requests.append(request)
            raise AssertionError("Missing media must fail before HTTP transport")

        async def missing_media_edit_provider():
            agent = get_service_legacy().engine.get_creature(creature_id).agent
            with real_llm_providers():
                provider = OpenAIProvider(api_key="test", model="test")
            previous_client = provider._client
            provider._client = previous_client.with_options(
                http_client=httpx.AsyncClient(
                    transport=httpx.MockTransport(reject_request)
                )
            )
            await previous_client.close()
            agent.controller.llm = provider
            return provider

        provider = client.portal.call(missing_media_edit_provider)
        try:
            missing = [
                {
                    "type": "image_url",
                    "image_url": {"url": (tmp_path / "missing.png").as_uri()},
                }
            ]
            failed = client.post(
                f"{base}/messages/0/edit",
                json={
                    "content": missing,
                    "user_position": 0,
                    "request_id": "m1b-missing",
                },
            )
            assert failed.status_code == 200, failed.text
            assert failed.json()["status"] == "completed"
            assert (
                "Required local media is unavailable"
                in failed.json()["execution_error"]
            )
            assert failed.json()["request_id"] == "m1b-missing"
            assert transport_requests == []
            anonymous = client.post(
                f"{base}/messages/0/edit", json={"content": missing, "user_position": 0}
            )
            assert anonymous.status_code == 200, anonymous.text
            assert anonymous.json()["request_id"] != "m1b-missing"
            assert (
                "Required local media is unavailable"
                in anonymous.json()["execution_error"]
            )
            failed_page = client.get(f"{base}/history").json()
            assert failed_page["is_processing"] is False
            assert failed_page["events"][: len(rerun_events)] == rerun_events
            assert (
                next(
                    event
                    for event in failed_page["events"]
                    if event.get("type") == "user_message"
                    and event.get("request_id") == "m1b-missing"
                )["content"]
                == missing
            )
        finally:

            async def restore_provider():
                get_service_legacy().engine.get_creature(
                    creature_id
                ).agent.controller.llm = scripted_llm
                await provider.close()

            client.portal.call(restore_provider)

        # Rewind the conversation to message index 1 (keeps the system
        # message at index 0 intact).
        resp = client.post(f"{base}/messages/1/rewind")
        assert resp.status_code == 200
        assert resp.json() == {"status": "rewound"}
        # The system prompt survives a rewind to a non-zero index.
        resp = client.get(f"{base}/system-prompt")
        assert resp.status_code == 200
        assert "integration-test creature" in str(resp.json())
        # Regression guard for B-fat2-api-2 (FIXED): rewinding to message
        # index 0 must NOT drop the leading system message. The rewind
        # clamps past leading system message(s) (see
        # ``core.conversation.Conversation.truncate_from``), so a rewind
        # to a fresh conversation still carries the configured system
        # prompt. Before the fix ``get_system_prompt`` returned an empty
        # ``{"text": ""}`` here.
        resp = client.post(f"{base}/messages/0/rewind")
        assert resp.status_code == 200
        resp = client.get(f"{base}/system-prompt")
        assert resp.status_code == 200
        assert "integration-test creature" in str(resp.json())

        # 4. Per-creature settings round-trip — change, then read back.
        # 4a. Model switch (frontend: terrariumAPI.switchCreatureModel).
        #     ``switch_model`` validates against the real preset table,
        #     so the target must be a genuine profile selector.
        #     An open page is told what the new model gets of a file.
        with client.websocket_connect(ws_url) as ws:
            assert ws.receive_json()["activity_type"] == "session_info"
            resp = client.post(
                f"/api/sessions/{session_id}/creatures/{creature_id}/model",
                json={"model": "openai/gpt-5.4-nano"},
            )
            frames = iter(ws.receive_json, None)
            told = next(f for f in frames if f.get("activity_type") == "session_info")
        assert told["llm_name"] == "openai/gpt-5.4-nano"
        assert told["given"]["pictures"] is True
        assert resp.status_code == 200
        assert resp.json() == {"status": "switched", "model": "openai/gpt-5.4-nano"}
        # Read-back: the active-session getter reflects the switch via
        # the creature's canonical ``llm_name`` identifier.
        resp = client.get(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert resp.json()["creatures"][0]["llm_name"] == "openai/gpt-5.4-nano"
        # A chat turn AFTER the model switch still runs: ``switch_model``
        # rebinds the provider via ``create_llm_from_profile_name``,
        # which the ``scripted_llm`` fixture also seams — so the switched
        # creature stays deterministic and produces a real reply.
        calls_before_switch_turn = scripted_llm.call_count
        resp = client.post(f"{base}/chat", json={"message": "post-switch turn"})
        assert resp.status_code == 200
        assert resp.json() == {"response": _REPLY_TWO}
        assert scripted_llm.call_count == calls_before_switch_turn + 1
        # Switching to a bogus model is a documented 400.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/model",
            json={"model": "not/a/real/model"},
        )
        assert resp.status_code == 400
        # Model switch on an unknown creature → 404.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/ghost/model",
            json={"model": "openai/gpt-5.4-nano"},
        )
        assert resp.status_code == 404

        # 4b. Scratchpad patch (frontend: terrariumAPI.patchScratchpad).
        resp = client.patch(
            f"/api/sessions/{session_id}/creatures/{creature_id}/scratchpad",
            json={"updates": {"focus": "integration testing"}},
        )
        assert resp.status_code == 200
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/scratchpad"
        )
        assert resp.status_code == 200
        assert resp.json().get("focus") == "integration testing"
        # Scratchpad on an unknown creature → 404.
        resp = client.get(f"/api/sessions/{session_id}/creatures/ghost/scratchpad")
        assert resp.status_code == 404

        # 4c. The rest of the per-creature state pane — triggers / env /
        #     system prompt / working dir / native-tool options. The
        #     creature config declares no triggers, so the list is
        #     empty; env + system prompt are always populated. (``base``
        #     was defined at step 3b above.)
        resp = client.get(f"{base}/triggers")
        assert resp.status_code == 200
        assert resp.json() == []
        #     The user has it told something at set times, changes that and ends it.
        check = {"every_minutes": 30, "prompt": "Read your rules again."}
        resp = client.post(f"{base}/triggers", json=check)
        assert resp.status_code == 200, resp.text
        at = f"{base}/triggers/{resp.json()['id']}"
        daily = {"daily_at": "09:00", "days": ["thu", "mon"], "prompt": "Look."}
        assert client.put(at, json=daily).status_code == 200
        (row,) = client.get(f"{base}/triggers").json()
        assert row["time"] == {"daily_at": "09:00", "days": ["mon", "thu"]}
        assert row["prompt"] == "Look." and row["next_at"] > time.time()
        for wrong in ({}, {"every_minutes": 0}, {"hourly_at": 5, "daily_at": "9:00"}):
            resp = client.post(f"{base}/triggers", json={"prompt": "Look.", **wrong})
            assert resp.status_code == 400
        said = client.post(
            f"{base}/command", json={"command": "triggers", "args": "every 2h Rest."}
        )
        assert said.status_code == 200, said.text
        rows = client.get(f"{base}/triggers").json()
        assert [one["time"] for one in rows][1:] == [{"every_minutes": 120}]
        client.post(f"{base}/command", json={"command": "triggers", "args": "remove 2"})
        assert client.delete(at).status_code == 200
        assert client.delete(at).status_code == 404
        assert client.get(f"{base}/triggers").json() == []
        resp = client.get(f"{base}/env")
        assert resp.status_code == 200
        # ``/env`` reports the creature's real working dir + redacted env.
        assert resp.json()["pwd"] and "env" in resp.json()
        # NOTE: ``system-prompt`` was already exercised in step 3b
        # (the populated read, and the post-rewind-to-0 read that
        # confirms the prompt survives — B-fat2-api-2) — not re-asserted
        # here.

        resp = client.get(f"{base}/working-dir")
        assert resp.status_code == 200
        original_pwd = resp.json()["pwd"]
        assert original_pwd
        # Set the working dir to a real directory and read it back.
        resp = client.put(f"{base}/working-dir", json={"path": str(creature_dir)})
        assert resp.status_code == 200
        assert resp.json()["status"] == "saved"
        resp = client.get(f"{base}/working-dir")
        assert resp.status_code == 200
        assert Path(resp.json()["pwd"]) == creature_dir.resolve()

        # The session follows its only creature: who joins later starts there.
        session = client.get(f"/api/sessions/active/{session_id}").json()
        assert Path(session["pwd"]) == creature_dir.resolve()

        # Files named in chat: read from the working directory or by their whole
        # path, and never run as a page of this origin.
        (creature_dir / "notes").mkdir()
        (creature_dir / "notes/a b.html").write_text("<script>1</script>", "utf-8")
        (creature_dir / "notes/logo.svg").write_text("<svg/>", "utf-8")
        (tmp_path / "outside.txt").write_text("OUTSIDE", "utf-8")
        scope = {"session": session_id, "creature": creature_id}

        def read_scoped(path, route="read", **params):
            return client.get(
                f"/api/files/{route}", params={"path": path, **scope, **params}
            )

        resp = read_scoped("notes/a b.html")
        assert resp.status_code == 200
        assert resp.json()["content"] == "<script>1</script>"
        assert resp.json()["language"] == "html"
        resp = read_scoped("notes/a b.html", "raw")
        assert resp.headers["content-type"].startswith("text/plain")
        assert resp.headers["x-content-type-options"] == "nosniff"
        resp = read_scoped("notes/logo.svg", "raw")
        assert resp.headers["content-type"].startswith("image/svg+xml")
        assert "sandbox" in resp.headers["content-security-policy"]
        for route in ("read", "raw"):
            for elsewhere in ("../outside.txt", str(tmp_path / "outside.txt")):
                assert "OUTSIDE" in read_scoped(elsewhere, route).text
            for bad, status, code in (
                ("//evil.example/share/x", 403, "outside"),
                ("file:///etc/passwd", 400, "invalid"),
                ("notes/none.md", 404, "missing"),
            ):
                resp = read_scoped(bad, route)
                assert (resp.status_code, resp.json()["code"]) == (status, code), bad
                assert "OUTSIDE" not in resp.text
            resp = read_scoped("notes/a b.html", route, creature="ghost")
            assert (resp.status_code, resp.json()["code"]) == (404, "not_running")
            # Half a scope is an error, not an unscoped read.
            for half in ({"session": session_id}, {"creature": creature_id}):
                resp = client.get(
                    f"/api/files/{route}",
                    params={"path": str(tmp_path / "outside.txt"), **half},
                )
                assert resp.status_code == 400
        # The unscoped raw route sandboxes documents too.
        resp = client.get(
            "/api/files/raw", params={"path": str(creature_dir / "notes/a b.html")}
        )
        assert "sandbox" in resp.headers["content-security-policy"]

        # Found by a part of the name: its beginning first, then the path, never
        # an ignored one. A file made since the last search is found too.
        (creature_dir / "notes/data").mkdir()
        (creature_dir / "notes/data/x.txt").write_text("", "utf-8")
        (creature_dir / "notes/my-notes.md").write_text("", "utf-8")
        (creature_dir / "notes.txt").write_text("", "utf-8")
        (creature_dir / ".gitignore").write_text("*.svg\n", "utf-8")

        def find(query):
            sent = {"root": str(creature_dir), "query": query}
            found = client.get("/api/files/find", params=sent).json()["children"]
            assert all(Path(one["path"]).is_file() for one in found)
            return [one["name"] for one in found]

        assert find("NOTES") == [
            "notes.txt",
            "notes/my-notes.md",
            "notes/a b.html",
            "notes/data/x.txt",
        ]
        assert find("logo") == []
        with monkeypatch.context() as patched:
            patched.setattr(file_names, "_NEW_FILE_SECONDS", -1.0)
            (creature_dir / "notes/late.md").write_text("", "utf-8")
            assert find("data\\x") == ["notes/data/x.txt"]
            assert find("late") == ["notes/late.md"]
        resp = client.get("/api/files/find", params={"root": str(tmp_path / "no")})
        assert resp.status_code == 404

        # Setting the working dir to a path that does not exist is a
        # documented 400; an unknown creature 404s on both verbs.
        resp = client.put(
            f"{base}/working-dir", json={"path": str(creature_dir / "nope")}
        )
        assert resp.status_code == 400
        resp = client.get(f"/api/sessions/{session_id}/creatures/ghost/working-dir")
        assert resp.status_code == 404
        resp = client.put(
            f"/api/sessions/{session_id}/creatures/ghost/working-dir",
            json={"path": str(creature_dir)},
        )
        assert resp.status_code == 404
        # --- what changed where the creature works, read-only ------------
        project = Tree(tmp_path / "project")
        project.commit(**{"src/a.py": "one\ntwo\n"})
        resp = client.put(f"{base}/working-dir", json={"path": str(project.root)})
        assert resp.status_code == 200
        assert client.get(f"{base}/changes").json()["files"] == []
        project.write("src/a.py", "one\n2\n")
        project.write("src/new.py", "x\n")
        changes = client.get(f"{base}/changes").json()
        assert changes["base"]["branch"] == "main"
        assert {(r["path"], r["status"]) for r in changes["files"]} == {
            ("src/a.py", "modified"),
            ("src/new.py", "added"),
        }
        diff = client.get(f"{base}/diff", params={"path": "src/a.py"}).json()
        assert [
            (x["kind"], x["old"], x["new"], x["text"])
            for x in diff["hunks"][0]["lines"]
        ] == [
            ("context", 1, 1, "one"),
            ("removed", 2, None, "two"),
            ("added", None, 2, "2"),
        ]
        for query in ({"path": "../x"}, {"path": "a", "root": str(tmp_path)}):
            assert client.get(f"{base}/diff", params=query).status_code == 400
        ghost = f"/api/sessions/{session_id}/creatures/ghost"
        assert client.get(f"{ghost}/changes").status_code == 404
        resp = client.put(f"{base}/working-dir", json={"path": str(creature_dir)})
        assert resp.status_code == 200
        # env / triggers / system-prompt on an unknown creature → 404.
        # env / triggers / system-prompt on an unknown creature → 404.
        assert (
            client.get(f"/api/sessions/{session_id}/creatures/ghost/env").status_code
            == 404
        )
        assert (
            client.get(
                f"/api/sessions/{session_id}/creatures/ghost/triggers"
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/sessions/{session_id}/creatures/ghost/system-prompt"
            ).status_code
            == 404
        )

        resp = client.get(f"{base}/native-tool-options")
        assert resp.status_code == 200
        # No native-tool backend is configured for this creature, so the
        # inventory of provider-native tools is empty.
        assert resp.json()["tools"] == []
        # A no-op set (empty values) is accepted and echoed back; a set
        # carrying an unknown option key is rejected with a 400.
        resp = client.put(
            f"{base}/native-tool-options",
            json={"tool": "web_search", "values": {}},
        )
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "saved",
            "tool": "web_search",
            "values": {},
        }
        resp = client.put(
            f"{base}/native-tool-options",
            json={"tool": "web_search", "values": {"bogus_option": 1}},
        )
        assert resp.status_code == 400
        # An unknown creature 404s on both verbs.
        resp = client.put(
            f"/api/sessions/{session_id}/creatures/ghost/native-tool-options",
            json={"tool": "web_search", "values": {}},
        )
        assert resp.status_code == 404
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/ghost/native-tool-options"
        )
        assert resp.status_code == 404

        # 4d. Per-creature modules + plugins panes.
        resp = client.get(f"{base}/modules")
        assert resp.status_code == 200
        modules = resp.json()["modules"]
        # The creature ships the built-in cross-cutting plugins
        # (sandbox / budget / permgate / compact.auto) as configurable
        # modules — all disabled by default.
        module_names = {m["name"] for m in modules}
        assert {"sandbox", "budget"}.issubset(module_names)
        compact_auto = next(m for m in modules if m["name"] == "compact.auto")
        assert compact_auto["description"]
        resp = client.get(f"/api/sessions/{session_id}/creatures/ghost/modules")
        assert resp.status_code == 404

        # Module-options round-trip on the real ``sandbox`` plugin —
        # read defaults, write a new backend value, read it back.
        resp = client.get(f"{base}/modules/plugin/sandbox/options")
        assert resp.status_code == 200
        assert resp.json()["options"]["backend"] == "auto"
        resp = client.put(
            f"{base}/modules/plugin/sandbox/options",
            json={"values": {"backend": "audit"}},
        )
        assert resp.status_code == 200
        assert resp.json()["options"]["backend"] == "audit"
        resp = client.get(f"{base}/modules/plugin/sandbox/options")
        assert resp.status_code == 200
        assert resp.json()["options"]["backend"] == "audit"
        # Options for a module that isn't on the creature → 404.
        resp = client.get(f"{base}/modules/plugin/no_such_plugin/options")
        assert resp.status_code == 404
        resp = client.put(
            f"{base}/modules/plugin/no_such_plugin/options",
            json={"values": {}},
        )
        assert resp.status_code == 404

        # Toggle the real ``sandbox`` plugin off→on→off through the
        # unified module-toggle route; the modules list reflects it.
        resp = client.post(f"{base}/modules/plugin/sandbox/toggle")
        assert resp.status_code == 200
        resp = client.get(f"{base}/modules")
        sandbox_entry = next(
            m for m in resp.json()["modules"] if m["name"] == "sandbox"
        )
        assert sandbox_entry["enabled"] is True
        resp = client.post(f"{base}/modules/plugin/sandbox/toggle")
        assert resp.status_code == 200
        resp = client.get(f"{base}/modules")
        sandbox_entry = next(
            m for m in resp.json()["modules"] if m["name"] == "sandbox"
        )
        assert sandbox_entry["enabled"] is False
        # Two windows that ask for the same state do not undo each other.
        for wanted in (True, True, False, False):
            resp = client.post(
                f"{base}/modules/plugin/sandbox/toggle", json={"enabled": wanted}
            )
            assert resp.json()["enabled"] is wanted
            rows = client.get(f"{base}/modules").json()["modules"]
            [entry] = [m for m in rows if m["name"] == "sandbox"]
            assert entry["enabled"] is wanted

        resp = client.get(f"{base}/plugins")
        assert resp.status_code == 200
        # The creature carries the builtin ``sandbox`` plugin (toggled
        # through ``/modules`` just above) — it shows in the plugin list.
        assert any(p["name"] == "sandbox" for p in resp.json())
        # Toggling a module that isn't on the creature → 400: the
        # creature resolves, but the module name doesn't (ValueError
        # in ``service.toggle_module`` → documented 400).
        resp = client.post(f"{base}/modules/tools/no_such_tool/toggle")
        assert resp.status_code == 400
        # Toggling a module on an unknown creature → 404.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/ghost/modules/plugin/sandbox/toggle"
        )
        assert resp.status_code == 404
        # Toggling a plugin that isn't loaded → 404.
        resp = client.post(f"{base}/plugins/no_such_plugin/toggle")
        assert resp.status_code == 404

        # 4e. Per-creature control surface — jobs list (empty after a
        #     direct turn), interrupt (idempotent), cancel of a missing
        #     job → 404.
        resp = client.get(f"{base}/jobs")
        assert resp.status_code == 200
        # No tool / sub-agent jobs remain after a completed direct turn.
        assert resp.json() == []
        for body in (None, {"send_now": True}):
            resp = client.post(f"{base}/interrupt", json=body)
            assert resp.status_code == 200
            assert resp.json() == {"status": "interrupted"}
        resp = client.post(f"{base}/tasks/no-such-job/stop")
        assert resp.status_code == 404
        resp = client.post(f"{base}/promote/no-such-job")
        assert resp.status_code == 200
        assert resp.json() == {"status": "not_found"}

        # 4f. Slash-command execution, answered in the language of the page.
        for body, label in (
            ({"command": "status", "args": ""}, "Messages"),
            ({"command": "status", "args": "", "language": "zh-TW"}, "訊息"),
        ):
            resp = client.post(f"{base}/command", json=body)
            assert resp.status_code == 200
            assert label in resp.json()["output"]
        inventory = client.get(f"{base}/command-inventory").json()["commands"]
        status = next(entry for entry in inventory if entry["name"] == "status")
        assert status["description_i18n"]["ja"] != status["description"]

        # Every chat-mutation + control route 404s on an unknown
        # creature — the resolver can't find it, so every verb 404s.
        ghost = f"/api/sessions/{session_id}/creatures/ghost"
        assert client.post(f"{ghost}/chat", json={"message": "x"}).status_code == 404
        assert client.post(f"{ghost}/regenerate", json={}).status_code == 404
        assert (
            client.post(
                f"{ghost}/messages/0/edit", json={"content": "x", "user_position": 0}
            ).status_code
            == 404
        )
        assert client.post(f"{ghost}/messages/0/rewind").status_code == 404
        assert client.get(f"{ghost}/history").status_code == 404
        assert client.get(f"{ghost}/branches").status_code == 404
        assert client.post(f"{ghost}/interrupt").status_code == 404
        assert client.get(f"{ghost}/jobs").status_code == 404
        assert client.post(f"{ghost}/tasks/j/stop").status_code == 404
        assert client.post(f"{ghost}/promote/j").status_code == 404
        assert (
            client.post(
                f"{ghost}/command", json={"command": "status", "args": ""}
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"{ghost}/scratchpad", json={"updates": {"k": "v"}}
            ).status_code
            == 404
        )

        # 5. GET history — still reachable after the chat mutations.
        #    The rewind-to-0 in step 3b truncated the live conversation
        #    back to just the system prompt; the only user turn since is
        #    the single "post-switch turn" chat driven in step 4a. (The
        #    full pre-rewind transcript was asserted in step 3b.) The
        #    default read is a bounded page of raw events.
        # The snapshot stream is the bounded, replay-consistent view (the
        # raw-events default stream keeps pre-rewind branch history by
        # design — the dashboard replays branches client-side).
        resp = client.get(f"{base}/history", params={"stream": "snapshot"})
        assert resp.status_code == 200
        post_rewind_users = [
            m for m in resp.json().get("messages", []) if m.get("role") == "user"
        ]
        assert [m.get("content") for m in post_rewind_users] == ["post-switch turn"]

        # Branches view — after regenerate + edit opened new branches,
        # the branch state route answers cleanly.
        resp = client.get(f"{base}/branches")
        assert resp.status_code == 200

        # 5b. Rename the creature through the per-session rename route
        #     (mounted under ``/api/sessions/active``).
        odd = "alice #1/2 50%?"
        resp = client.post(
            f"/api/sessions/active/{session_id}/creatures/{creature_id}/rename",
            json={"name": odd},
        )
        assert resp.status_code == 200
        # The active session now reflects the new display name.
        resp = client.get(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert resp.json()["creatures"][0]["name"] == odd
        # Any sign may be in a name: its chat and its routes are found by it.
        by_name = f"creatures/{quote(odd, safe='')}"
        with client.websocket_connect(
            f"/ws/sessions/{session_id}/{by_name}/chat"
        ) as ws:
            assert ws.receive_json()["type"] != "error"
        resp = client.get(f"/api/sessions/{session_id}/{by_name}/history")
        assert resp.status_code == 200 and resp.json()["events"]
        # A name that leads out of a folder is never one.
        resp = client.get(f"/api/sessions/{quote('../x', safe='')}/history")
        assert resp.headers["X-KT-Unknown-Route"]
        resp = client.get(f"/api/sessions/{quote('..' + chr(0xFDD0) + 'x')}/history")
        assert resp.status_code == 404 and "../x" not in resp.text
        # Renaming an unknown creature → 404.
        resp = client.post(
            f"/api/sessions/active/{session_id}/creatures/ghost/rename",
            json={"name": "x"},
        )
        assert resp.status_code == 404

        # The user gives the running session a name; its creature keeps its own.
        named = client.put(
            f"/api/sessions/{session_id}/title", json={"title": " Front  desk "}
        )
        assert named.json() == {"title": "Front desk"}
        shown = client.get(f"/api/sessions/active/{session_id}").json()
        assert (shown["name"], shown["creatures"][0]["name"]) == (
            "Front desk",
            odd,
        )

        # 5c. The canonical + legacy creation aliases the frontend still
        #     calls. ``/creature`` is the new canonical solo-session
        #     route; ``/agents/{id}/rename`` + ``DELETE /agents/{id}``
        #     are the legacy shims a bookmarked client hits.
        resp = client.post(
            "/api/sessions/active/creature",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        alias_body = resp.json()
        assert alias_body["status"] == "running"
        alias_sid = alias_body["session_id"]
        alias_cid = alias_body["creatures"][0]["creature_id"]
        # ``/creature`` from a bad path → documented 400.
        resp = client.post(
            "/api/sessions/active/creature",
            json={"config_path": str(creature_dir / "nope")},
        )
        assert resp.status_code == 400
        # ``/terrarium`` from a bad recipe path → 400.
        resp = client.post(
            "/api/sessions/active/terrarium",
            json={"config_path": str(creature_dir / "nope")},
        )
        assert resp.status_code == 400
        # Legacy ``/terrariums`` create alias from a bad path → 400 too.
        resp = client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(creature_dir / "nope")},
        )
        assert resp.status_code == 400
        # Legacy per-creature rename shim.
        resp = client.post(
            f"/api/sessions/active/agents/{alias_cid}/rename",
            json={"name": "alias-renamed"},
        )
        assert resp.status_code == 200
        resp = client.get(f"/api/sessions/active/agents/{alias_cid}")
        assert resp.status_code == 200
        assert resp.json()["name"] == "alias-renamed"
        # Renaming an unknown creature through the legacy shim → 404.
        resp = client.post(
            "/api/sessions/active/agents/ghost-id/rename", json={"name": "x"}
        )
        assert resp.status_code == 404
        # Renaming an unknown session through the legacy terrarium shim → 404.
        resp = client.post(
            "/api/sessions/active/terrariums/ghost-sid/rename", json={"name": "x"}
        )
        assert resp.status_code == 404
        # Legacy ``DELETE /agents/{id}`` stops the solo session.
        resp = client.delete(f"/api/sessions/active/agents/{alias_cid}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "stopped", "waiting": []}
        assert alias_sid not in {
            s["session_id"] for s in client.get("/api/sessions/active").json()
        }
        # Deleting it again through the legacy shim → 404.
        resp = client.delete(f"/api/sessions/active/agents/{alias_cid}")
        assert resp.status_code == 404
        # Legacy ``DELETE /terrariums/{id}`` on an unknown id → 404.
        resp = client.delete("/api/sessions/active/terrariums/ghost-sid")
        assert resp.status_code == 404

        # 5d. UI owner RPC against a live plugin: the built-in budget
        #     panel's ``useOwner()`` path (state → push on a turn → scope).
        bud_dir = tmp_path / "bud"
        bud_dir.mkdir()
        (bud_dir / "config.yaml").write_text(
            _CREATURE_CONFIG.replace("name: alice", "name: bud")
            + "plugins:\n  - name: budget\n    options:\n"
            + "      turn_budget: {soft: 5, hard: 10}\n",
            encoding="utf-8",
        )
        resp = client.post(
            "/api/sessions/active/agents", json={"config_path": str(bud_dir)}
        )
        assert resp.status_code == 200
        bud_sid = resp.json()["session_id"]
        bud_cid = resp.json()["agent_id"]
        bud_ref = {
            "owner": "plugin:budget",
            "session_id": bud_sid,
            "creature_id": "bud",
        }
        resp = client.post("/api/extensions/owner/state", json=bud_ref)
        assert resp.status_code == 200
        bud_state = resp.json()["state"]
        assert bud_state["configured"] is True
        assert bud_state["axes"]["turn"]["used"] == 0
        assert bud_state["axes"]["turn"]["hard"] == 10
        # Negative: alice has no budget plugin; bud is not in alice's session.
        resp = client.post(
            "/api/extensions/owner/state",
            json={**bud_ref, "session_id": session_id, "creature_id": creature_id},
        )
        assert resp.json()["detail"]["error"] == "owner_not_loaded"
        resp = client.post(
            "/api/extensions/owner/call",
            json={**bud_ref, "session_id": session_id, "action": "x"},
        )
        assert resp.status_code == 404
        # The budget plugin accepts no UI actions.
        resp = client.post(
            "/api/extensions/owner/call", json={**bud_ref, "action": "reset"}
        )
        assert resp.status_code == 400
        with client.websocket_connect("/ws/extensions/owner") as owner_ws:
            owner_ws.send_json({"op": "subscribe", "id": "b", **bud_ref})
            assert owner_ws.receive_json()["type"] == "subscribed"
            bud_url = f"/ws/sessions/{bud_sid}/creatures/{bud_cid}/chat"
            with client.websocket_connect(bud_url) as bud_ws:
                assert bud_ws.receive_json()["activity_type"] == "session_info"
                _stream_turn(bud_ws, "count this turn")
            push = owner_ws.receive_json()
            assert push["event"] == "state"
            assert push["data"]["axes"]["turn"]["used"] == 1
        resp = client.delete(f"/api/sessions/active/{bud_sid}")
        assert resp.status_code == 200
        resp = client.post("/api/extensions/owner/state", json=bud_ref)
        assert resp.status_code == 404

        # 6. DELETE the session — it leaves the active list.
        resp = client.delete(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "stopped", "waiting": []}
        assert client.get("/api/sessions/active").json() == []
        # Deleting it again → 404.
        resp = client.delete(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 404

        pet_source = Path(__file__).parents[3] / "examples/packages/virtual_pet"
        _catalog_packages_ops.install_package_op(str(pet_source), editable=True)
        pet_listing = next(
            p
            for p in client.get("/api/extensions/ui").json()["packages"]
            if p["package"] == "virtual-pet"
        )
        assert pet_listing["desktop_pet"] is True
        assert pet_listing["contributes"][0]["overlay"]["surface"] == "window"
        ref = {"owner": "package:virtual-pet"}
        assert (
            client.post("/api/extensions/owner/state", json=ref).json()["state"]["pets"]
            == []
        )
        with (
            client.websocket_connect("/ws/extensions/owner") as settings_ws,
            client.websocket_connect("/ws/extensions/owner") as overlay_ws,
        ):
            for socket in (settings_ws, overlay_ws):
                socket.send_json({"op": "subscribe", "id": "pets", **ref})
                assert socket.receive_json()["type"] == "subscribed"
            imported = client.post(
                "/api/extensions/owner/call",
                json={
                    **ref,
                    "action": "import",
                    "args": {"archive": base64.b64encode(pet_archive()).decode()},
                },
            )
            assert imported.status_code == 200
            key = imported.json()["result"]["selected"]
            actions = {"running-right": 8, "running-left": 8, "waving": 4, "jumping": 5}
            assert imported.json()["result"]["pets"][0]["interactions"] == actions
            assert imported.json()["result"]["pets"][0]["gaze"] == {"directions": 16}
            for socket in (settings_ws, overlay_ws):
                published = socket.receive_json()["data"]
                assert published["selected"] == key
                assert published["pets"][0]["interactions"] == actions
                assert published["pets"][0]["gaze"] == {"directions": 16}
            duplicate = client.post(
                "/api/extensions/owner/call",
                json={
                    **ref,
                    "action": "import",
                    "args": {"archive": base64.b64encode(pet_archive()).decode()},
                },
            )
            assert duplicate.json()["result"] == imported.json()["result"]
            sprite = client.post(
                "/api/extensions/owner/call",
                json={**ref, "action": "sprite", "args": {"key": key}},
            )
            assert sprite.status_code == 200 and sprite.json()["result"].startswith(
                "data:image/png;base64,"
            )
            assert (
                client.post(
                    "/api/extensions/owner/call",
                    json={**ref, "action": "remove", "args": {"key": key}},
                ).status_code
                == 200
            )
            for socket in (settings_ws, overlay_ws):
                assert socket.receive_json()["data"]["pets"] == []
        assert (
            client.post("/api/extensions/owner/state", json=ref).json()["state"][
                "selected"
            ]
            is None
        )
        assert _catalog_packages_ops.uninstall_package_op("virtual-pet") is True

    def test_session_persistence_and_resume_workflow(
        self,
        client: TestClient,
        creature_dir: Path,
        scripted_llm: ScriptedLLM,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        """Run a turn → saved-session list → persistence viewer (tree /
        summary / turns / events / export / history / memory search /
        fork) → stop → resume → delete — then the same persistence loop
        for a RECIPE terrarium session (spawn → turn → stop → saved
        meta → on-disk delete → resume without ghost stores).

        Mirrors the ``sessionAPI`` saved-session surface plus the
        Session Viewer's read-only endpoints: ``list`` / ``getHistory``
        / ``getTree`` / ``getSummary`` / ``getTurns`` / ``getEvents`` /
        ``export`` / ``searchSession`` / ``fork`` / ``resume`` /
        ``delete``.
        """
        # Create + run a turn so the .kohakutr session store fills.
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        created = resp.json()
        session_id = created["session_id"]
        creature_id = created["agent_id"]

        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/chat",
            json={"message": "persist this turn"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"response": _REPLY_ONE}

        # A second turn so the viewer has more than one turn to page.
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{creature_id}/chat",
            json={"message": "second turn please"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"response": _REPLY_TWO}

        # Saved-session list (frontend: sessionAPI.list with refresh).
        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        listing = resp.json()
        assert listing["total"] == 1
        saved_name = listing["sessions"][0]["name"]
        assert "alice" in listing["sessions"][0]["agents"]

        assert session_id != saved_name
        monkeypatch.setattr(
            _memory_search, "create_embedder", lambda cfg: NullEmbedder()
        )
        for mode in ("fts", "auto"):
            resp = client.get(
                f"/api/sessions/{session_id}/search",
                params={"q": "persist", "mode": mode},
            )
            assert resp.status_code == 200, resp.text
            assert any(
                "persist this turn" in result["content"]
                for result in resp.json()["results"]
            )

        # Saved-session aggregates — disk usage + stats both read the
        # same cached index the rail loads.
        resp = client.get("/api/sessions/disk-usage")
        assert resp.status_code == 200
        assert resp.json()["count"] >= 1
        resp = client.get("/api/sessions/stats")
        assert resp.status_code == 200
        assert resp.json()["count"] == 1

        # Search with pagination + a non-matching query.
        resp = client.get("/api/sessions", params={"search": "alice", "limit": 5})
        assert resp.status_code == 200
        assert resp.json()["total"] == 1
        resp = client.get("/api/sessions", params={"search": "zzz-no-match-zzz"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 0
        # Pagination offset past the end → still 200, empty page, the
        # total unchanged (the index has exactly one saved session).
        resp = client.get("/api/sessions", params={"limit": 5, "offset": 50})
        assert resp.status_code == 200
        paged = resp.json()
        assert paged["total"] == 1
        assert paged["sessions"] == []
        assert paged["offset"] == 50
        # The same router is also mounted under the per-concern
        # ``/api/persistence/saved`` prefix — identical payload.
        resp = client.get("/api/persistence/saved")
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

        # While the session is still live, its per-creature HTTP
        # history is a bounded page (default) and still carries both
        # turns. Unbounded ``paged=false`` is rejected. The ``ch:``
        # channel-history branch of the same route answers for a
        # (here empty) channel.
        resp = client.get(f"/api/sessions/{session_id}/creatures/{creature_id}/history")
        assert resp.status_code == 200
        live_blob = str(resp.json())
        assert "persist this turn" in live_blob
        assert "second turn please" in live_blob
        assert (
            client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history",
                params={"paged": "false"},
            ).status_code
            == 400
        )
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/ch:no-such-channel/history"
        )
        assert resp.status_code == 200

        # On-disk history index + per-target history read.
        resp = client.get(f"/api/sessions/{saved_name}/history")
        assert resp.status_code == 200
        targets = resp.json()
        assert "alice" in targets.get("targets", [])

        resp = client.get(f"/api/sessions/{saved_name}/history/alice")
        assert resp.status_code == 200
        disk_history = resp.json()
        disk_blob = str(disk_history)
        assert "persist this turn" in disk_blob
        assert _REPLY_ONE in disk_blob

        # History for a missing session → 404; the index + per-target
        # routes are also reachable under the ``/api/persistence/history``
        # prefix with the identical payload.
        assert client.get("/api/sessions/no-such-session/history").status_code == 404
        assert (
            client.get("/api/persistence/history/no-such-session/history").status_code
            == 404
        )
        resp = client.get(f"/api/persistence/history/{saved_name}/history")
        assert resp.status_code == 200
        assert "alice" in resp.json().get("targets", [])
        resp = client.get(f"/api/persistence/history/{saved_name}/history/alice")
        assert resp.status_code == 200
        assert "persist this turn" in str(resp.json())

        # ── History paging (bounded, cursor-driven pages) ─────────────
        # Omitted ``paged`` and explicit ``paged=true`` both return a
        # bounded page. Live event pages carry raw event records with a
        # physical ``_history_key`` and NEVER embed the conversation
        # snapshot (no snapshot giant on an event page). Cursors are
        # opaque exclusive record tokens; ``history_id`` is the
        # session-and-target scoped history identity.
        resp = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/history",
            params={"paged": "true", "limit": 3, "stream": "events"},
        )
        assert resp.status_code == 200
        live_page = resp.json()
        live_hp = live_page["history_page"]
        assert live_hp["version"] == 1
        assert live_hp["stream"] == "events"
        assert live_hp["history_id"] and len(live_hp["history_id"]) == 16
        assert isinstance(live_hp["has_older"], bool)
        assert isinstance(live_hp["has_newer"], bool)
        assert live_hp["reset_required"] is False
        assert live_hp["before"] and live_hp["after"]
        assert live_page["messages"] == []
        assert live_page["events"] and isinstance(live_page["events"], list)
        assert live_page["is_processing"] is False
        assert live_page["live_job_ids"] == []
        live_keys = [e["_history_key"] for e in live_page["events"]]
        assert all(k.startswith("events:") for k in live_keys)
        shared = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/history",
            params={"limit": 3, "stream": "events", "shared_paths": "true"},
        ).json()
        assert with_paths(shared)["events"] == live_page["events"]
        assert with_paths(shared)["history_page"] == live_hp

        # ``before`` walks to the next OLDER page; ``after`` walks back to
        # the next NEWER page. Together they prove bounded pages stitch into
        # a contiguous history without holes or duplicates.
        older = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/history",
            params={
                "paged": "true",
                "limit": 3,
                "stream": "events",
                "before": live_hp["before"],
                "history_id": live_hp["history_id"],
            },
        ).json()
        assert older["history_page"]["history_id"] == live_hp["history_id"]
        assert older["history_page"]["has_newer"] is True
        older_keys = [e["_history_key"] for e in older["events"]]
        assert older_keys and older_keys != live_keys
        assert set(older_keys).isdisjoint(set(live_keys))

        back = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/history",
            params={
                "paged": "true",
                "limit": 3,
                "stream": "events",
                "after": older["history_page"]["after"],
                "history_id": older["history_page"]["history_id"],
            },
        ).json()
        assert [e["_history_key"] for e in back["events"]] == live_keys
        assert back["history_page"]["history_id"] == live_hp["history_id"]

        # A stale / cross-session ``history_id`` forces a reset signal rather
        # than a wrong payload — the client must discard the cached page.
        stale = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/history",
            params={
                "paged": "true",
                "limit": 3,
                "stream": "events",
                "before": live_hp["before"],
                "history_id": "0000000000000000",
            },
        ).json()
        assert stale["history_page"]["reset_required"] is True
        assert stale["events"] == []

        # Malformed / wrong-target cursors are rejected as 400, never merged.
        assert (
            client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history",
                params={
                    "paged": "true",
                    "limit": 3,
                    "stream": "events",
                    "after": "not-a-cursor",
                },
            ).status_code
            == 400
        )

        # Saved (on-disk) paging reuses the same bounded pager over the
        # persisted store, with the same envelope + cursor semantics. The
        # saved event page also omits the conversation snapshot.
        resp = client.get(
            f"/api/sessions/{saved_name}/history/alice",
            params={"paged": "true", "limit": 3, "stream": "events"},
        )
        assert resp.status_code == 200
        saved_page = resp.json()
        assert saved_page["target"] == "alice"
        saved_hp = saved_page["history_page"]
        assert saved_hp["version"] == 1
        assert saved_hp["stream"] == "events"
        assert saved_hp["history_id"] and len(saved_hp["history_id"]) == 16
        assert saved_page["messages"] == []
        assert saved_page["events"]
        shared = client.get(
            f"/api/sessions/{saved_name}/history/alice",
            params={"limit": 3, "stream": "events", "shared_paths": "true"},
        ).json()
        assert with_paths(shared) == saved_page
        saved_keys = [e["_history_key"] for e in saved_page["events"]]
        assert all(k.startswith("events:") for k in saved_keys)
        saved_older = client.get(
            f"/api/sessions/{saved_name}/history/alice",
            params={
                "paged": "true",
                "limit": 3,
                "stream": "events",
                "before": saved_hp["before"],
                "history_id": saved_hp["history_id"],
            },
        ).json()
        assert saved_older["history_page"]["history_id"] == saved_hp["history_id"]
        assert saved_older["events"] and saved_older["events"] != saved_page["events"]

        # ── History detail (full raw record behind a page) ────────────
        # The opaque ref token addresses one physical record; the detail
        # endpoint returns the complete raw record with the identical
        # ``_history_key`` carried on the paged item. ``history_page.after``
        # is an opaque record cursor for the page's newest event.
        live_detail = client.get(
            f"/api/sessions/{session_id}/creatures/{creature_id}/history/detail",
            params={
                "stream": "events",
                "ref": live_hp["after"],
                "history_id": live_hp["history_id"],
            },
        )
        assert live_detail.status_code == 200
        live_body = live_detail.json()
        assert live_body["record"]["_history_key"] == live_keys[-1]
        assert live_body["history_page"]["version"] == 1
        assert live_body["history_page"]["stream"] == "events"
        assert live_body["history_page"]["history_id"] == live_hp["history_id"]

        saved_detail = client.get(
            f"/api/sessions/{saved_name}/history/alice/detail",
            params={
                "stream": "events",
                "ref": saved_hp["after"],
                "history_id": saved_hp["history_id"],
            },
        )
        assert saved_detail.status_code == 200
        assert saved_detail.json()["record"]["_history_key"] == saved_keys[-1]
        assert saved_detail.json()["history_page"]["stream"] == "events"

        # Detail validation: malformed refs are 400 and a changed/foreign
        # history identity is 409 (stale) — never a silently wrong record.
        assert (
            client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history/detail",
                params={
                    "stream": "events",
                    "ref": "not-a-cursor",
                    "history_id": live_hp["history_id"],
                },
            ).status_code
            == 400
        )
        assert (
            client.get(
                f"/api/sessions/{session_id}/creatures/{creature_id}/history/detail",
                params={
                    "stream": "events",
                    "ref": live_hp["after"],
                    "history_id": "0000000000000000",
                },
            ).status_code
            == 409
        )
        assert (
            client.get(
                f"/api/sessions/{saved_name}/history/alice/detail",
                params={
                    "stream": "events",
                    "ref": "not-a-cursor",
                    "history_id": saved_hp["history_id"],
                },
            ).status_code
            == 400
        )

        # Artifacts route — the session has no artifacts directory, so
        # any file path 404s (the path-resolution guard rejects it
        # before a FileResponse is built).
        resp = client.get(f"/api/sessions/{saved_name}/artifacts/nope.png")
        assert resp.status_code == 404

        # ── Session Viewer read-only surface (V1+V6 waves) ────────────
        resp = client.get(f"/api/sessions/{saved_name}/tree")
        assert resp.status_code == 200
        assert "alice" in str(resp.json())

        resp = client.get(f"/api/sessions/{saved_name}/summary")
        assert resp.status_code == 200
        summary = resp.json()
        # The summary names the saved creature and carries a totals block.
        assert "alice" in summary["agents"]
        assert "tool_calls" in summary["totals"]
        resp = client.get(
            f"/api/sessions/{saved_name}/summary", params={"only": "subagents"}
        )
        beside = ("subagents", "side_conversations")
        assert resp.json()["totals"] == {n: summary["totals"][n] for n in beside}
        # Summary scoped to a specific agent still reports that agent.
        resp = client.get(
            f"/api/sessions/{saved_name}/summary", params={"agent": "alice"}
        )
        assert resp.status_code == 200
        assert "alice" in resp.json()["agents"]

        resp = client.get(
            f"/api/sessions/{saved_name}/turns", params={"agent": "alice"}
        )
        assert resp.status_code == 200
        turns_payload = resp.json()
        # Two chat turns were recorded; the turns index reports both.
        assert turns_payload["total"] == 2
        assert turns_payload["agent"] == "alice"
        assert [t["turn_index"] for t in turns_payload["turns"]] == [1, 2]
        # Range-scoped turns — only the second turn falls in [2, 2].
        resp = client.get(
            f"/api/sessions/{saved_name}/turns",
            params={"agent": "alice", "from_turn": 2, "to_turn": 2},
        )
        assert resp.status_code == 200
        assert [t["turn_index"] for t in resp.json()["turns"]] == [2]
        # Aggregate view collapses the per-turn rows; still 200.
        resp = client.get(
            f"/api/sessions/{saved_name}/turns",
            params={"agent": "alice", "aggregate": "true"},
        )
        assert resp.status_code == 200

        resp = client.get(
            f"/api/sessions/{saved_name}/events", params={"agent": "alice"}
        )
        assert resp.status_code == 200
        # Two real chat turns were recorded — the event log is non-empty
        # and ``count`` matches the returned event list length.
        events_payload = resp.json()
        assert events_payload["count"] == len(events_payload["events"]) >= 1
        # Events filtered to turn 1 + an explicit limit — the filter is
        # applied: every returned event belongs to turn 1.
        resp = client.get(
            f"/api/sessions/{saved_name}/events",
            params={"agent": "alice", "turn_index": 1, "limit": 10},
        )
        assert resp.status_code == 200
        assert resp.json()["filters"]["turn_index"] == 1
        assert all(e.get("turn_index") == 1 for e in resp.json()["events"])

        # Export — markdown transcript streams back as an attachment.
        resp = client.get(f"/api/sessions/{saved_name}/export", params={"format": "md"})
        assert resp.status_code == 200
        assert "persist this turn" in resp.text
        assert "attachment" in resp.headers.get("content-disposition", "")
        # JSONL export carries the same turn content, different mime.
        resp = client.get(
            f"/api/sessions/{saved_name}/export", params={"format": "jsonl"}
        )
        assert resp.status_code == 200
        assert "persist this turn" in resp.text

        # Diff against a missing other session → 404; a self-diff is a
        # valid request and — diffing a session against itself — reports
        # the two sides identical with no divergence.
        resp = client.get(f"/api/sessions/{saved_name}/diff", params={"other": "nope"})
        assert resp.status_code == 404
        resp = client.get(
            f"/api/sessions/{saved_name}/diff", params={"other": saved_name}
        )
        assert resp.status_code == 200
        diff_payload = resp.json()
        assert diff_payload["identical"] is True
        assert diff_payload["a_only"] == [] and diff_payload["b_only"] == []

        # Viewer nouns for a missing session → 404.
        assert client.get("/api/sessions/nope/tree").status_code == 404
        assert client.get("/api/sessions/nope/summary").status_code == 404
        assert client.get("/api/sessions/nope/turns").status_code == 404
        assert client.get("/api/sessions/nope/events").status_code == 404
        assert (
            client.get("/api/sessions/nope/export", params={"format": "md"}).status_code
            == 404
        )
        # The viewer router is also mounted under ``/api/persistence/viewer``.
        resp = client.get(f"/api/persistence/viewer/{saved_name}/tree")
        assert resp.status_code == 200
        assert "alice" in str(resp.json())

        # Rebuild through the real worker/WebSocket before searching the saved
        # session. Only the external embedding model is replaced.
        monkeypatch.setattr(
            _search_build, "create_embedder", lambda cfg: NullEmbedder()
        )
        ack = client.post(f"/api/sessions/{saved_name}/search/build", json={})
        assert ack.status_code == 200
        build_frames = []
        with client.websocket_connect(ack.json()["websocket"]) as socket:
            while True:
                frame = socket.receive_json()
                build_frames.append(frame)
                if "status" in frame:
                    break
        assert build_frames[-1]["status"] == "ok", build_frames[-1]
        # Only how far it is now is told: a short build may be past its first phase.
        phases = ["scan", "embed", "write"]
        told = [(phases.index(f["phase"]), f["percent"]) for f in build_frames[:-1]]
        assert told == sorted(told) and told[-1][1] == 100

        # Memory search over the saved session — FTS finds the turn we
        # wrote ("persist this turn"); ``count`` matches the result list.
        resp = client.get(
            f"/api/sessions/{saved_name}/search",
            params={"q": "persist", "mode": "fts"},
        )
        assert resp.status_code == 200
        search_payload = resp.json()
        assert search_payload["count"] == len(search_payload["results"]) >= 1
        # Explicit ``semantic`` with NO embedding model keeps the legacy
        # graceful contract: 200 with FTS-fallback hits, never a 500.
        # The frontend's Find tab / StatePanel offer "semantic" before
        # any index exists (regression caught by the old-vs-new probe:
        # the strict post-E4 ``HistoryIndex.search`` raised ValueError
        # and the route surfaced it as a 500).  ``create_embedder`` is
        # pinned to the NullEmbedder so the assertion doesn't depend on
        # whether this machine can build a real model.
        monkeypatch.setattr(
            _memory_search, "create_embedder", lambda cfg: NullEmbedder()
        )
        resp = client.get(
            f"/api/sessions/{saved_name}/search",
            params={"q": "persist", "mode": "semantic"},
        )
        assert resp.status_code == 200
        semantic_payload = resp.json()
        assert semantic_payload["mode"] == "semantic"
        assert semantic_payload["count"] == len(semantic_payload["results"]) >= 1
        # Unknown mode: same legacy contract — FTS answer, not an error.
        resp = client.get(
            f"/api/sessions/{saved_name}/search",
            params={"q": "persist", "mode": "bogus-mode"},
        )
        assert resp.status_code == 200
        assert resp.json()["count"] >= 1
        resp = client.get("/api/sessions/no-such-session/search", params={"q": "x"})
        assert resp.status_code == 404

        # A long session nobody searched yet: a page that does not wait gets what is
        # read so far and how far that is, has the rest read, and then finds all.
        long_store = SessionStore(tmp_path / "sessions" / "long-one.kohakutr")
        long_store.init_meta("long-one", "agent", "/cfg", str(tmp_path), ["alice"])
        for number in range(700):
            said = {0: "the first lantern", 699: "the last lantern"}.get(number, "calm")
            long_store.append_event("alice", "user_input", {"content": said})
        long_store.close(update_status=False)
        early = {"q": "lantern", "mode": "auto", "wait": 0}
        found = client.get("/api/sessions/long-one/search", params=early).json()
        assert [hit["content"] for hit in found["results"]] == ["the first lantern"]
        assert 0 < found["reading"]["done"] < found["reading"]["total"] == 700
        prepare = "/api/sessions/long-one/search/prepare"
        assert client.post(prepare, params={"wait": 20}).json() == {}
        found = client.get("/api/sessions/long-one/search", params=early).json()
        assert found["count"] == 2 and "reading" not in found
        assert client.post("/api/sessions/no-such/search/prepare").status_code == 404
        assert client.delete("/api/sessions/long-one").status_code == 200

        # Fork the saved session at event 1 into a new .kohakutr.
        resp = client.post(f"/api/sessions/{saved_name}/fork", json={"at_event_id": 1})
        assert resp.status_code == 201
        fork_body = resp.json()
        assert fork_body["fork_point"] == 1
        assert fork_body["session_id"]
        # Fork of a missing session → 404.
        resp = client.post(
            "/api/sessions/no-such-session/fork", json={"at_event_id": 1}
        )
        assert resp.status_code == 404
        # The forked file shows up in the saved listing on rebuild.
        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 2

        # Stop the live session first — on Windows the SQLite handle
        # must be released before resume re-opens the same file.
        resp = client.delete(f"/api/sessions/active/{session_id}")
        assert resp.status_code == 200
        assert client.get("/api/sessions/active").json() == []

        # Resume from disk (frontend: sessionAPI.resume). The URL slot
        # carries the saved file stem; the response's ``session_name``
        # is the creature's display name ("alice"), not the stem.
        target_path = resolve_session_path_in(saved_name, tmp_path / "sessions")
        target_meta = read_session_meta(target_path)
        alias_path = tmp_path / "sessions" / "retired-source.kohakutr"
        alias = SessionStore(alias_path)
        alias.init_meta(
            "retired-source", "agent", "/cfg", str(tmp_path / "missing"), ["alice"]
        )
        alias.append_event(
            "alice", "user_message", {"content": "historic source only"}, turn_index=1
        )
        alias.meta["resume_successor"] = {
            "kind": "merge",
            "state": "ready",
            "agents": ["alice"],
            "targets": [
                {
                    "path": str(target_path),
                    "conversation_id": target_meta["conversation_id"],
                }
            ],
        }
        alias.close(update_status=False)
        preflight = client.post("/api/sessions/retired-source/resume/preflight")
        assert preflight.status_code == 200
        assert preflight.json()["ready"] is True
        classifications, candidates = [], []

        def copied_classification(path):
            classifications.append(Path(path))
            return read_session_meta(path)

        def observed_candidate(path, *, eligible=False):
            assert eligible
            outcome = read_metadata_candidate(path, eligible=eligible)
            candidates.append(outcome.reason)
            return outcome

        with monkeypatch.context() as controlled:
            controlled.setattr(
                _resume_cluster, "read_session_meta", copied_classification
            )
            controlled.setattr(
                _preflight_metadata, "read_metadata_candidate", observed_candidate
            )
            optimized = client.post("/api/sessions/retired-source/resume/preflight")
            assert optimized.status_code == 200
            assert optimized.json() == preflight.json()
            assert len(classifications) == 2
            assert candidates and set(candidates) == {"ok"}
            assert not GATE.snapshot(target_path).registered
            candidates.clear()
            reservation = acquire_legacy(target_path, "controlled_preflight_fallback")
            try:
                fallback = client.post("/api/sessions/retired-source/resume/preflight")
                assert fallback.json() == preflight.json()
                assert candidates and set(candidates) == {"legacy_enrolled"}
            finally:
                reservation.finish(source_released=True)
        resp = resume_with_metadata_contention(
            client, target_path, "/api/sessions/retired-source/resume", monkeypatch
        )
        assert resp.status_code == 200
        resumed = resp.json()
        assert resumed["type"] == "agent"
        assert resumed["session_name"] == "alice"
        resumed_id = resumed["instance_id"]
        repeated = client.post(f"/api/sessions/{saved_name}/resume")
        assert repeated.status_code == 200
        assert repeated.json()["instance_id"] == resumed_id
        resp = client.get(
            f"/api/sessions/{resumed_id}/search",
            params={"q": "persist", "mode": "fts"},
        )
        assert resp.status_code == 200, resp.text
        assert any(
            "persist this turn" in result["content"]
            for result in resp.json()["results"]
        )
        historical = client.get("/api/sessions/retired-source/history/alice")
        assert historical.status_code == 200
        assert "historic source only" in str(historical.json())
        assert "second turn please" not in str(historical.json())
        assert client.delete("/api/sessions/retired-source").status_code == 200

        assert client.delete(f"/api/sessions/active/{resumed_id}").status_code == 200
        image_url = (tmp_path / "missing-photo.png").as_uri()
        saved_store = SessionStore(target_path, writer_lock=True)
        try:
            saved_store.append_event(
                "alice",
                "user_message",
                {"content": [{"type": "image_url", "image_url": {"url": image_url}}]},
                turn_index=3,
                branch_id=1,
                parent_branch_path=[(1, 1), (2, 1)],
            )
            saved_store.append_event(
                "alice", "processing_end", {}, turn_index=3, branch_id=1
            )
        finally:
            saved_store.close(update_status=False)
        resume_url = f"/api/sessions/{saved_name}/resume"
        blocked = client.post(resume_url)
        assert blocked.status_code == 409, blocked.text
        issue = blocked.json()["detail"]
        assert issue["code"] == "missing_resume_images"
        assert issue["total"] == issue["files"] == issue["repairable"] == 1
        assert issue["examples"][0]["url"] == image_url
        assert client.get("/api/sessions/active").json() == []
        accepted = client.post(
            resume_url, json={"image_repair_confirmation": issue["confirmation"]}
        )
        assert accepted.status_code == 200, accepted.text
        resumed_id = accepted.json()["instance_id"]

        # Resuming a session that does not exist on disk → 404.
        resp = client.post("/api/sessions/no-such-session/resume")
        assert resp.status_code == 404

        # The resumed session is live again in the active list.
        resp = client.get("/api/sessions/active")
        assert resp.status_code == 200
        assert [s["session_id"] for s in resp.json()] == [resumed_id]

        # Stop it, then DELETE the saved file off disk.
        resp = client.delete(f"/api/sessions/active/{resumed_id}")
        assert resp.status_code == 200

        resp = client.delete(f"/api/sessions/{saved_name}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"
        # A window that still shows it reaches nothing: not the fork, whose name
        # begins with this one.
        again = client.put(f"/api/sessions/{saved_name}/title", json={"title": "x"})
        assert again.status_code == 404
        assert client.delete(f"/api/sessions/{saved_name}").status_code == 404
        # Deleting a name that never existed → 404.
        resp = client.delete("/api/sessions/definitely-not-a-session-xyz")
        assert resp.status_code == 404
        # Gone from the saved-session listing after a forced rebuild
        # (the fork file remains).
        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

        # ── Recipe-terrarium persistence loop ─────────────────────────
        # The same save → stop → delete → resume arc for a session
        # spawned from a terrarium RECIPE (frontend: terrariumAPI.create
        # with name=).  The engine runs with autosession
        # (``Terrarium(session_dir=...)``), which makes this segment pin
        # two regressions the redesign introduced:
        #   * the Studio store and an engine-autosession store opening
        #     TWO live handles on the same ``<gid>.kohakutr`` — the
        #     leaked handle locked the file on Windows, so the saved
        #     delete after stop 409'd with WinError 32;
        #   * terrarium resume letting ``apply_recipe`` mint a fresh
        #     ``<new_gid>.kohakutr`` ghost (empty, status=running) that
        #     the saved-store attach immediately orphaned.
        recipe_dir = tmp_path / "persist-team"
        recipe_dir.mkdir()
        (recipe_dir / "terrarium.yaml").write_text(
            """\
terrarium:
  name: persist-team
  channels:
    link: {description: shared link}
  creatures:
    - name: rex
      system_prompt: "You are rex."
      tool_format: bracket
      input: {type: none}
      output: {type: stdout}
      channels: {listen: [link], can_send: [link]}
    - name: sam
      system_prompt: "You are sam."
      tool_format: bracket
      input: {type: none}
      output: {type: stdout}
      channels: {listen: [link]}
""",
            encoding="utf-8",
        )
        session_dir = tmp_path / "sessions"

        resp = client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(recipe_dir), "name": "Persist Team"},
        )
        assert resp.status_code == 200
        terra_id = resp.json()["terrarium_id"]

        # A turn on one creature so the store carries real events.
        resp = client.post(
            f"/api/sessions/{terra_id}/creatures/rex/chat",
            json={"message": "remember this terrarium turn"},
        )
        assert resp.status_code == 200
        assert resp.json()["response"]

        # Exactly ONE graph-named store file backs the terrarium
        # session (graph stores are ``graph_*.kohakutr``; any leftover
        # files from the solo segment above use the creature naming
        # scheme and are not counted here).
        assert [f.name for f in session_dir.glob("graph_*.kohakutr")] == [
            f"{terra_id}.kohakutr"
        ]

        # Stop, then verify the saved listing carries the terrarium
        # session with resumable meta.
        resp = client.delete(f"/api/sessions/active/{terra_id}")
        assert resp.status_code == 200
        resp = client.get("/api/sessions", params={"refresh": "true"})
        assert resp.status_code == 200
        saved_by_name = {s["name"]: s for s in resp.json()["sessions"]}
        assert terra_id in saved_by_name
        assert saved_by_name[terra_id]["config_type"] == "terrarium"
        assert {"rex", "sam"} <= set(saved_by_name[terra_id]["agents"])
        # Saved events are readable per creature DISPLAY name.
        resp = client.get(f"/api/sessions/{terra_id}/events", params={"agent": "rex"})
        assert resp.status_code == 200
        assert resp.json()["count"] >= 1
        assert "remember this terrarium turn" in str(resp.json()["events"])

        # The saved file is deletable right after stop — a leaked
        # second store handle makes this 409 on Windows (WinError 32).
        resp = client.delete(f"/api/sessions/{terra_id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"
        assert not (session_dir / f"{terra_id}.kohakutr").exists()

        # Spawn → stop → resume: the resumed graph must reuse the SAVED
        # store — no ghost ``<new_gid>.kohakutr`` may appear.
        resp = client.post(
            "/api/sessions/active/terrariums",
            json={"config_path": str(recipe_dir), "name": "Persist Team B"},
        )
        assert resp.status_code == 200
        terra_b = resp.json()["terrarium_id"]
        resp = client.delete(f"/api/sessions/active/{terra_b}")
        assert resp.status_code == 200
        files_before = sorted(f.name for f in session_dir.glob("*.kohakutr"))

        resp = client.post(f"/api/sessions/{terra_b}/resume")
        assert resp.status_code == 200
        resumed_terra = resp.json()
        assert resumed_terra["type"] == "terrarium"
        live_id = resumed_terra["instance_id"]
        # Live again, with both recipe creatures...
        resp = client.get(f"/api/sessions/active/{live_id}")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.json()["creatures"]} == {"rex", "sam"}
        # ...and the session dir is unchanged: no orphaned autosession
        # store was minted during the resume rebuild.
        assert sorted(f.name for f in session_dir.glob("*.kohakutr")) == files_before

        # Recipe members have their names as ids. After sam becomes "max" and
        # rex takes "sam", a conversation with "sam" is one with rex.
        for member, shown in (("sam", "max"), ("rex", "sam")):
            renamed = client.post(
                f"/api/sessions/active/{live_id}/creatures/{member}/rename",
                json={"name": shown},
            )
            assert renamed.status_code == 200, renamed.text
        reply = client.post(
            f"/api/sessions/{live_id}/creatures/sam/chat",
            json={"message": "for the one called sam"},
        )
        assert reply.status_code == 200, reply.text
        chat_url = f"/ws/sessions/{live_id}/creatures/sam/chat"
        with client.websocket_connect(chat_url) as ws:
            for text, target in (("sam again", "sam"), ("and max", "max")):
                assert _addressed_turn(ws, text, target)[0] == _REPLY_TWO
        for target, heard in (
            ("sam", ["for the one called sam", "sam again"]),
            ("max", ["and max"]),
        ):
            page = client.get(
                f"/api/sessions/{live_id}/creatures/{target}/history",
                params={"stream": "snapshot"},
            )
            texts = [
                m["content"] for m in page.json()["messages"] if m["role"] == "user"
            ]
            assert texts == heard
        edges = client.post(
            f"/api/sessions/wiring/{live_id}/creatures/rex/outputs", json={"to": "sam"}
        )
        assert edges.status_code == 200, edges.text
        listed = client.get(
            f"/api/sessions/wiring/{live_id}/creatures/rex/outputs"
        ).json()
        assert "sam" in str(listed)

        # Tear down: stop the resumed instance, then delete the saved session
        # as an upgrade leaves it: a bare file plus a used ``.v3`` archive.
        resp = client.delete(f"/api/sessions/active/{live_id}")
        assert resp.status_code == 200
        bare = session_dir / f"{terra_b}.kohakutr"
        upgraded = session_dir / f"{terra_b}.kohakutr.v3"
        shutil.copyfile(bare, upgraded)
        SessionStore(upgraded, writer_lock=True).close(update_status=False)
        assert (session_dir / f"{terra_b}.kohakutr.v3.lock").exists()
        resp = client.delete(f"/api/sessions/{terra_b}")
        assert resp.status_code == 200, resp.text
        assert not bare.exists() and not upgraded.exists()
        assert client.delete(f"/api/sessions/{terra_b}").status_code == 404

        # ── Renames change what is shown, never what is recorded ──────
        def start_alice() -> tuple[str, str]:
            started = client.post(
                "/api/sessions/active/agents", json={"config_path": str(creature_dir)}
            )
            assert started.status_code == 200
            return started.json()["session_id"], started.json()["agent_id"]

        def rename(sid: str, cid: str, name: str) -> None:
            url = f"/api/sessions/active/{sid}/creatures/{cid}/rename"
            assert client.post(url, json={"name": name}).status_code == 200

        def asked(sid: str, target: str) -> list[str]:
            page = client.get(
                f"/api/sessions/{sid}/creatures/{target}/history",
                params={"stream": "snapshot"},
            )
            assert page.status_code == 200, page.text
            return [
                m["content"] for m in page.json()["messages"] if m["role"] == "user"
            ]

        def say(sid: str, target: str, text: str) -> None:
            url = f"/api/sessions/{sid}/creatures/{target}/chat"
            reply = client.post(url, json={"message": text})
            assert reply.status_code == 200, reply.text
            assert reply.json() == {"response": _REPLY_TWO}

        def stop_and_resume(sid: str, saved: str) -> tuple[str, str, str]:
            assert client.delete(f"/api/sessions/active/{sid}").status_code == 200
            back = client.post(f"/api/sessions/{saved}/resume")
            assert back.status_code == 200, back.text
            live = back.json()["instance_id"]
            shown = client.get(f"/api/sessions/active/{live}").json()["creatures"]
            return live, shown[0]["creature_id"], shown[0]["name"]

        sid, cid = start_alice()
        said = ["before the rename", "to the old name", "to the new name"]
        with client.websocket_connect(f"/ws/sessions/{sid}/creatures/alice/chat") as ws:
            assert _addressed_turn(ws, said[0], "alice") == (_REPLY_TWO, {"alice"})
            rename(sid, cid, "scout")
            # A tab that has not heard of the rename keeps its conversation;
            # one that has gets every frame under the new name.
            assert _addressed_turn(ws, said[1], "alice") == (_REPLY_TWO, {"alice"})
            assert _addressed_turn(ws, said[2], "scout") == (_REPLY_TWO, {"scout"})
        rename(sid, cid, "ranger")
        said.append("reconnected by a former name")
        with client.websocket_connect(f"/ws/sessions/{sid}/creatures/scout/chat") as ws:
            assert _addressed_turn(ws, said[-1], "scout") == (_REPLY_TWO, {"scout"})
        for target in ("ranger", "alice", cid):
            said.append(f"over http to {target}")
            say(sid, target, said[-1])
        assert asked(sid, "ranger") == said
        for target in ("ranger", "alice"):
            for verb in ("stop", "start"):
                url = f"/api/sessions/{sid}/creatures/{target}/{verb}"
                assert client.post(url).status_code == 200
            said.append(f"restarted as {target}")
            say(sid, target, said[-1])
        assert asked(sid, "ranger") == said
        for round_no in range(2):
            sid, cid, shown_name = stop_and_resume(sid, cid)
            assert shown_name == "ranger"
            assert asked(sid, "ranger") == said
            said.append(f"after cold resume {round_no}")
            say(sid, "ranger", said[-1])
        found = client.get(
            f"/api/sessions/{sid}/search", params={"q": "rename", "mode": "fts"}
        )
        assert any(said[0] in hit["content"] for hit in found.json()["results"])
        # Back to the first name: still one history.
        rename(sid, cid, "alice")
        said.append("called alice again")
        say(sid, "alice", said[-1])
        sid, cid, shown_name = stop_and_resume(sid, cid)
        assert (shown_name, asked(sid, "alice")) == ("alice", said)
        assert client.delete(f"/api/sessions/active/{sid}").status_code == 200

        # A session saved by a release that moved the records along with the
        # name: its history lies under two names and opens as one.
        sid, cid = start_alice()
        engine = get_service_legacy().engine
        split = ["recorded as alice", "recorded as gamma", "still gamma"]
        say(sid, cid, split[0])
        apply_creature_name(engine.get_creature(cid), "gamma")
        for text in split[1:]:
            say(sid, cid, text)
        assert client.delete(f"/api/sessions/active/{sid}").status_code == 200
        viewer = client.get(f"/api/sessions/{cid}/history")
        assert viewer.json()["targets"] == ["alice"]
        on_disk = str(client.get(f"/api/sessions/{cid}/history/alice").json())
        assert all(text in on_disk for text in split)
        for round_no in range(2):
            back = client.post(f"/api/sessions/{cid}/resume")
            assert back.status_code == 200, back.text
            sid = back.json()["instance_id"]
            assert asked(sid, "gamma") == split
            split.append(f"after joining {round_no}")
            say(sid, "gamma", split[-1])
            assert client.delete(f"/api/sessions/active/{sid}").status_code == 200

        quarantined_path = session_dir / "quarantined.kohakutr"
        quarantined = SessionStore(quarantined_path)
        try:
            quarantined.init_meta("quarantined", "agent", "", str(tmp_path), ["alice"])
        finally:
            quarantined.close(update_status=False)
        reservation = try_fast(quarantined_path, eligible=True)
        assert reservation.lease is not None
        reservation.lease.finish(source_released=False)
        for _ in range(2):
            resp = client.post("/api/sessions/quarantined/resume/preflight")
            assert resp.status_code == 503
            assert (
                resp.json()["detail"]["code"] == "session_metadata_resource_unavailable"
            )
            assert "ready" not in resp.json()
            assert GATE.snapshot(quarantined_path).new_uncertain
        assert client.post("/api/sessions/absent/resume/preflight").status_code == 404

    def test_terrarium_hotplug_and_runtime_graph_workflow(
        self,
        client: TestClient,
        creature_dir: Path,
        scripted_llm: ScriptedLLM,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Hot-plug a creature → declare + wire + send to a shared
        channel → output-wiring CRUD → runtime-graph snapshot over HTTP
        and over five WS streams (graph / changes / observer / logs / files) →
        lab-only ``/api/nodes`` 404s in standalone mode.

        Mirrors the graph editor's data layer: ``runtimeGraphAPI`` plus
        the ``/ws/runtime/graph`` stream, the macro shell's hot-plug +
        channel-send + wiring calls, and the inspector's log / file /
        observer streams.
        """
        # Lab-only node routes 404 in standalone mode — fail loud, not
        # silent. Checked before any session so the 404 is unambiguous.
        assert client.get("/api/nodes").status_code == 404
        assert client.get("/api/nodes/_host/status").status_code == 404

        # Start a one-creature session.
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        session_id = resp.json()["session_id"]
        alice_id = resp.json()["agent_id"]

        # Hot-plug a second creature into the SAME session.
        resp = client.post(
            f"/api/sessions/active/{session_id}/creatures",
            json={"name": "bob", "config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        bob_id = resp.json()["creature_id"]
        assert resp.json()["status"] == "running"

        # Hot-plug into a session that does not exist → 404.
        resp = client.post(
            "/api/sessions/active/no-such-session/creatures",
            json={"name": "ghost", "config_path": str(creature_dir)},
        )
        assert resp.status_code == 404

        # The session now reports two creatures.
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert resp.status_code == 200
        names = {c["name"] for c in resp.json()}
        assert names == {"alice", "bob"}
        # Listing creatures of an unknown session → 404.
        resp = client.get("/api/sessions/active/no-such-session/creatures")
        assert resp.status_code == 404

        # Two creatures → the session now shows up in the legacy
        # terrarium list and the legacy terrarium accessor resolves it.
        resp = client.get("/api/sessions/active/terrariums")
        assert resp.status_code == 200
        assert [t["terrarium_id"] for t in resp.json()] == [session_id]
        resp = client.get(f"/api/sessions/active/terrariums/{session_id}")
        assert resp.status_code == 200
        assert resp.json()["terrarium_id"] == session_id
        assert set(resp.json()["creatures"]) == {"alice", "bob"}
        # And it is NOT in the legacy solo-agent list anymore.
        resp = client.get("/api/sessions/active/agents")
        assert resp.status_code == 200
        assert resp.json() == []

        async def start_owned_jobs():
            gates = {name: asyncio.Event() for name in ("alice", "bob")}

            @tool
            async def ownership_gate(owner: str) -> str:
                """Wait until the owning creature's job is released."""
                await gates[owner].wait()
                return owner

            engine = get_service_legacy().engine
            tasks = {}
            jobs = {}
            for name, creature_id in (("alice", alice_id), ("bob", bob_id)):
                agent = engine.get_creature(creature_id).agent
                agent.add_tool(ownership_gate)
                jobs[name] = await agent.executor.submit(
                    "ownership_gate", {"owner": name}
                )
                tasks[name] = agent.executor._tasks[jobs[name]]
            return gates, tasks, jobs

        gates, tasks, jobs = client.portal.call(start_owned_jobs)

        async def release_owned_job(name):
            gates[name].set()
            await tasks[name]

        try:
            for order in (("alice", "bob"), ("bob", "alice")):
                for target in order:
                    response = client.get(
                        f"/api/sessions/{session_id}/creatures/{target}/history"
                    )
                    assert response.status_code == 200, response.text
                    assert response.json()["live_job_ids"] == [jobs[target]]
                saved = client.get(f"/api/sessions/{session_id}/history/alice")
                assert saved.status_code == 200, saved.text
                assert set(saved.json()["live_job_ids"]) == set(jobs.values())
            client.portal.call(release_owned_job, "bob")
            for target in ("bob", "alice"):
                response = client.get(
                    f"/api/sessions/{session_id}/creatures/{target}/history"
                )
                assert response.json()["live_job_ids"] == (
                    [jobs["alice"]] if target == "alice" else []
                )
            client.portal.call(release_owned_job, "alice")
            for target in ("alice", "bob"):
                response = client.get(
                    f"/api/sessions/{session_id}/creatures/{target}/history"
                )
                assert response.json()["live_job_ids"] == []
        finally:
            for name in ("alice", "bob"):
                client.portal.call(release_owned_job, name)

        # Declare a shared channel and send a message to it.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels",
            json={"name": "team", "description": "shared chat"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "created"

        # Re-declaring the same channel name → 400 (documented).
        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels",
            json={"name": "team", "description": "dup"},
        )
        assert resp.status_code == 400

        # List channels — the new one is present.
        resp = client.get(f"/api/sessions/topology/{session_id}/channels")
        assert resp.status_code == 200
        assert any(c["name"] == "team" for c in resp.json())

        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels/team/send",
            json={"content": "hello team", "sender": "human"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "sent"
        # Sent again under the same id, because the answer was lost.
        for _ in range(2):
            resp = client.post(
                f"/api/sessions/topology/{session_id}/channels/team/send",
                json={"content": "said once", "message_id": "msg_once"},
            )
            assert resp.json()["message_id"] == "msg_once"
        said = client.get(
            f"/api/sessions/{session_id}/creatures/ch:team/history"
        ).json()
        assert [m["content"] for m in said["messages"]].count("said once") == 1

        # What someone who follows the channel asks of it.
        room = f"/api/sessions/rooms/{session_id}/team"
        state = client.get("/api/sessions/rooms").json()[session_id]["team"]
        assert (state["last"]["text"], state["decisions"]) == ("said once", 0)
        assert client.post(f"{room}/read", json={}).status_code == 200
        assert client.put(f"{room}/decisions/msg_once").json() == {"decided": True}
        [mark] = client.get(f"{room}/decisions").json()["messages"]
        found = client.get(f"{room}/find", params={"q": "once"}).json()
        assert [mark["message_id"]] == [m["message_id"] for m in found["messages"]]
        client.delete(f"{room}/decisions/msg_once")
        assert client.get(f"{room}/decisions").json()["messages"] == []
        assert client.put(f"{room}/decisions/msg_none").status_code == 404
        assert client.post(f"{room}/stop").json() == {"stopped": False}

        # Sending to a channel that does not exist → 400.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/channels/ghost/send",
            json={"content": "x", "sender": "human"},
        )
        assert resp.status_code == 400

        # The channel + its message are observable on the channel read.
        resp = client.get(f"/api/sessions/topology/{session_id}/channels/team")
        assert resp.status_code == 200
        channel_info = resp.json()
        assert channel_info["name"] == "team"
        # Reading an unknown channel → 404.
        resp = client.get(f"/api/sessions/topology/{session_id}/channels/ghost")
        assert resp.status_code == 404

        # Wire alice as a listener + bob as a sender on the channel.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/creatures/{alice_id}/wire",
            json={"channel": "team", "direction": "listen"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "wired"}
        resp = client.post(
            f"/api/sessions/topology/{session_id}/creatures/{bob_id}/wire",
            json={"channel": "team", "direction": "send"},
        )
        assert resp.status_code == 200
        # Wiring onto a non-existent channel → 400.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/creatures/{alice_id}/wire",
            json={"channel": "ghost", "direction": "listen"},
        )
        assert resp.status_code == 400
        # Unwire alice again.
        resp = client.request(
            "DELETE",
            f"/api/sessions/topology/{session_id}/creatures/{alice_id}/wire",
            json={"channel": "team", "direction": "listen"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"status": "unwired"}

        # Merging a session with itself is a no-op (merged == False).
        resp = client.post(f"/api/sessions/topology/{session_id}/merge/{session_id}")
        assert resp.status_code == 200
        assert resp.json() == {"session_id": session_id, "merged": False}
        # Merging with an unknown session → 404.
        resp = client.post(f"/api/sessions/topology/{session_id}/merge/no-such-session")
        assert resp.status_code == 404

        # Connect resolves identities in the URL session before mutation.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/connect",
            json={"sender": alice_id, "receiver": "ghost-creature"},
        )
        assert resp.status_code == 404
        resp = client.post(
            f"/api/sessions/topology/{session_id}/disconnect",
            json={"sender": alice_id, "receiver": "ghost-creature"},
        )
        assert resp.status_code == 404
        # Channel-info read on an unknown session → 404; channel list
        # on an unknown session → 404.
        resp = client.get(f"/api/sessions/topology/no-such-session/channels/team")
        assert resp.status_code == 404
        resp = client.get("/api/sessions/topology/no-such-session/channels")
        assert resp.status_code == 404
        # Wiring a creature on an unknown channel through the per-
        # creature unwire verb → 400.
        resp = client.request(
            "DELETE",
            f"/api/sessions/topology/{session_id}/creatures/{alice_id}/wire",
            json={"channel": "ghost-channel", "direction": "listen"},
        )
        assert resp.status_code == 400

        # ── Output-wiring CRUD (frontend: wiringAPI) ──────────────────
        wbase = f"/api/sessions/wiring/{session_id}/creatures/{alice_id}"
        # Initially no direct output edges.
        resp = client.get(f"{wbase}/outputs")
        assert resp.status_code == 200
        assert resp.json() == {"outputs": []}
        # Wire alice → bob as a direct output edge.
        resp = client.post(f"{wbase}/outputs", json={"to": "bob", "with_content": True})
        assert resp.status_code == 200
        assert resp.json()["status"] == "wired"
        edge_id = resp.json()["edge_id"]
        assert edge_id
        # The edge is now listed.
        resp = client.get(f"{wbase}/outputs")
        assert resp.status_code == 200
        outputs = resp.json()["outputs"]
        assert any(e.get("to") == bob_id for e in outputs)
        # sinks endpoint reports the empty secondary-sink list.
        resp = client.get(f"{wbase}/sinks")
        assert resp.status_code == 200
        assert resp.json() == {"sinks": []}
        # sinks / unwire-sink on an unknown creature → 404; detaching a
        # sink that was never wired → "not_found" (idempotent, 200).
        resp = client.get(f"/api/sessions/wiring/{session_id}/creatures/ghost/sinks")
        assert resp.status_code == 404
        resp = client.request("DELETE", f"{wbase}/sinks/no-such-sink")
        assert resp.status_code == 200
        assert resp.json() == {"status": "not_found"}
        resp = client.request(
            "DELETE",
            f"/api/sessions/wiring/{session_id}/creatures/ghost/sinks/x",
        )
        assert resp.status_code == 404
        # Wiring an output edge on an unknown creature → 404.
        resp = client.post(
            f"/api/sessions/wiring/{session_id}/creatures/ghost/outputs",
            json={"to": "bob"},
        )
        assert resp.status_code == 404
        resp = client.request(
            "DELETE",
            f"/api/sessions/wiring/{session_id}/creatures/ghost/outputs/e",
        )
        assert resp.status_code == 404

        # Runtime-graph snapshot WHILE the alice→bob output edge is
        # still wired — the snapshot's ``output_edges`` carries it,
        # resolved to bob's creature id (exercises the snapshot's
        # output-edge + target-resolution path).
        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        wired_graph = next(
            g for g in resp.json()["graphs"] if g["graph_id"] == session_id
        )
        edge = next(e for e in wired_graph["output_edges"] if e.get("to") == bob_id)
        assert edge["from"] == alice_id
        assert edge["to_creature_id"] == bob_id
        assert edge["graph_id"] == session_id

        # Detach the edge.
        resp = client.request("DELETE", f"{wbase}/outputs/{edge_id}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "unwired"}
        # Detaching it again → "not_found" (idempotent, still 200).
        resp = client.request("DELETE", f"{wbase}/outputs/{edge_id}")
        assert resp.status_code == 200
        assert resp.json() == {"status": "not_found"}
        # Output-wiring ops on an unknown creature → 404.
        resp = client.get(f"/api/sessions/wiring/{session_id}/creatures/ghost/outputs")
        assert resp.status_code == 404

        # Runtime-graph snapshot over HTTP (frontend: runtimeGraphAPI).
        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        snapshot = resp.json()
        graphs = {g["graph_id"]: g for g in snapshot["graphs"]}
        assert session_id in graphs
        graph = graphs[session_id]
        graph_creatures = {c["name"] for c in graph["creatures"]}
        assert graph_creatures == {"alice", "bob"}
        graph_channels = {c["name"] for c in graph["channels"]}
        assert "team" in graph_channels

        models_before = {c["creature_id"]: c["llm_name"] for c in graph["creatures"]}
        resp = client.post(
            f"/api/sessions/{session_id}/creatures/{bob_id}/model",
            json={"model": "openai/gpt-5.4-nano"},
        )
        assert resp.status_code == 200, resp.text
        canonical_model = resp.json()["model"]
        assert canonical_model == "openai/gpt-5.4-nano"
        assert models_before[bob_id] != canonical_model
        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        switched_graph = next(
            g for g in resp.json()["graphs"] if g["graph_id"] == session_id
        )
        models_after = {
            c["creature_id"]: c["llm_name"] for c in switched_graph["creatures"]
        }
        assert models_after[bob_id] == canonical_model
        assert models_after[alice_id] == models_before[alice_id]

        # Metrics now reports a multi-creature graph as a terrarium.
        resp = client.get("/api/metrics/snapshot")
        assert resp.status_code == 200
        gauges = resp.json()["gauges"]
        assert gauges["terrariums_running"] == 1
        assert gauges["agents_running"] == 2

        # Runtime-graph WebSocket: a fresh client gets a ``subscribed``
        # frame then a ``snapshot`` frame carrying the same topology;
        # then a live channel send is streamed to it as a flat
        # ``channel_message`` event (exercises the WS channel-observer
        # callback + threadsafe enqueue path).
        with client.websocket_connect("/ws/runtime/graph") as ws:
            subscribed = ws.receive_json()
            assert subscribed["type"] == "subscribed"
            snap_frame = ws.receive_json()
            assert snap_frame["type"] == "snapshot"
            ws_graphs = {g["graph_id"]: g for g in snap_frame["snapshot"]["graphs"]}
            assert session_id in ws_graphs
            assert {c["name"] for c in ws_graphs[session_id]["creatures"]} == {
                "alice",
                "bob",
            }
            # Drive a channel send and read frames until the flat
            # ``channel_message`` event for it arrives (topology events
            # from earlier mutations may be queued ahead of it).
            resp = client.post(
                f"/api/sessions/topology/{session_id}/channels/team/send",
                json={"content": "graph ws message", "sender": "human"},
            )
            assert resp.status_code == 200
            for _ in range(20):
                frame = ws.receive_json()
                if frame["type"] == "channel_message":
                    assert frame["channel"] == "team"
                    assert frame["content"] == "graph ws message"
                    assert frame["graph_id"] == session_id
                    break
            else:
                raise AssertionError("no channel_message frame on /ws/runtime/graph")

        # Change WS: a page watching its lists hears that a rename touched
        # them, then finds the new name on the normal routes.
        monkeypatch.setattr(ws_changes, "BEAT_SECONDS", 0.2)
        monkeypatch.setattr(ws_changes, "SETTLE_SECONDS", 30.0)
        kinds = ["active_sessions", "open_sessions", f"session:{session_id}"]
        kinds.append("saved_sessions")
        with client.websocket_connect("/ws/changes") as ws:
            ws.send_json({"watch": kinds})
            frame = ws.receive_json()
            assert (frame["type"], frame["kinds"]) == ("watching", kinds)
            stamps = frame["stamps"]
            resp = client.post(
                f"/api/sessions/active/terrariums/{session_id}/rename",
                json={"name": "renamed team"},
            )
            assert resp.status_code == 200, resp.text
            heard: set[str] = set()
            while heard != set(kinds):
                frame = ws.receive_json()
                assert frame["type"] == "changed"
                assert "renamed team" not in str(frame)
                heard |= set(frame["kinds"])
                assert all(stamps[k] != new for k, new in frame["stamps"].items())
                stamps |= frame["stamps"]
        # Back after a gap in which nothing happened, it need not read them again.
        with client.websocket_connect("/ws/changes") as ws:
            ws.send_json({"watch": kinds})
            assert ws.receive_json()["stamps"] == stamps
        assert "renamed team" in client.get("/api/sessions/active").text

        # Channel-observer WS: subscribing to a real session opens the
        # stream; a bogus session id gets an explicit error frame.
        with client.websocket_connect(f"/ws/sessions/{session_id}/observer") as ws:
            # Send one message after the subscription is live so the
            # observer has a frame to deliver.
            resp = client.post(
                f"/api/sessions/topology/{session_id}/channels/team/send",
                json={"content": "observed message", "sender": "human"},
            )
            assert resp.status_code == 200
            frame = ws.receive_json()
            assert frame["type"] == "channel_message"
            assert frame["channel"] == "team"
            assert frame["content"] == "observed message"
        with client.websocket_connect("/ws/sessions/no-such-session/observer") as ws:
            frame = ws.receive_json()
            assert frame["type"] == "error"
            assert "not found" in frame["content"]

        # Log-tail WS: this process's own log file, new lines included.
        with client.websocket_connect("/ws/logs") as ws:
            frame = ws.receive_json()
            assert frame["type"] == "meta"
            assert frame["path"] == str(current_log_path())
            get_logger("kohakuterrarium.log_tail").warning("a line for the page")
            while "a line for the page" not in ws.receive_json()["text"]:
                pass

        # A zero-backlog daemon stream closes without replaying historical logs.
        with client.websocket_connect("/ws/daemon/logs?follow=false&lines=0") as ws:
            assert ws.receive_json() == {"status": "closed", "reason": "follow=false"}

        # File-watch WS: a live creature with a working dir streams a
        # ``ready`` frame; an unknown agent gets an ``error`` frame.
        with client.websocket_connect(f"/ws/files/{alice_id}") as ws:
            frame = ws.receive_json()
            assert frame["type"] == "ready"
        with client.websocket_connect("/ws/files/ghost-agent") as ws:
            frame = ws.receive_json()
            assert frame["type"] == "error"
            assert "not found" in frame["text"]

        # Remove the hot-plugged creature by its display name (every other
        # creature route accepts name or id); the session shrinks back.
        resp = client.delete(f"/api/sessions/active/{session_id}/creatures/bob")
        assert resp.status_code == 200
        assert resp.json() == {"status": "removed", "waiting": [], "copies": []}
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.json()} == {"alice"}
        # Removing it again → 404.
        resp = client.delete(f"/api/sessions/active/{session_id}/creatures/{bob_id}")
        assert resp.status_code == 404

        # ── Add dialog sources: inline config; user-added = privileged + running ──
        add_url = f"/api/sessions/active/{session_id}/creatures"
        assert client.post(add_url, json={"name": "x"}).status_code == 422
        both = {"name": "x", "config_path": str(creature_dir), "config_yaml": "a: 1"}
        assert client.post(add_url, json=both).status_code == 422
        resp = client.post(add_url, json={"name": "x", "config_yaml": "a: [1"})
        assert resp.status_code == 400
        assert "YAML" in resp.json()["detail"]
        resp = client.post(add_url, json={"name": "x", "config_yaml": "- a\n- b"})
        assert resp.status_code == 400
        assert "mapping" in resp.json()["detail"]
        # A page that watches the session hears of the newcomer long before the next look.
        monkeypatch.setattr(ws_changes, "BEAT_SECONDS", 3600.0)
        with client.websocket_connect("/ws/changes") as ws:
            ws.send_json({"watch": [f"session:{session_id}"]})
            assert ws.receive_json()["type"] == "watching"
            resp = client.post(
                add_url,
                json={
                    "name": "dora",
                    "config_yaml": (
                        'system_prompt: "You are dora."\n'
                        "input: {type: none}\noutput: {type: stdout}\n"
                    ),
                },
            )
            assert resp.status_code == 200
            assert ws.receive_json()["kinds"] == [f"session:{session_id}"]
        assert resp.json()["status"] == "running"
        # The dialog wires channels after the add, through the topology route.
        resp = client.post(
            f"/api/sessions/topology/{session_id}/creatures/dora/wire",
            json={"channel": "team", "direction": "listen"},
        )
        assert resp.status_code == 200, resp.text
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        dora = next(c for c in resp.json() if c["name"] == "dora")
        assert dora["is_privileged"] is True
        assert dora["running"] is True
        assert "team" in dora["listen_channels"]
        # Body channels are wired for real: a known one subscribes, an unknown one rejects the add.
        resp = client.post(
            add_url,
            json={
                "name": "eve",
                "config_yaml": 'system_prompt: "You are eve."\ninput: {type: none}\n',
                "listen_channels": ["no-such-channel"],
            },
        )
        assert resp.status_code == 400
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert "eve" not in {c["name"] for c in resp.json()}
        assert "dora" in {c["name"] for c in resp.json()}

        # ── Merge a terrarium recipe into the running session ──────────
        merge_dir = creature_dir.parent / "merge-team"
        merge_dir.mkdir()
        (merge_dir / "terrarium.yaml").write_text(
            """\
terrarium:
  name: merge-team
  channels:
    link: {description: merged link}
  creatures:
    - name: rex
      system_prompt: "You are rex."
      input: {type: none}
      output: {type: stdout}
      channels: {listen: [link], can_send: [link]}
    - name: sam
      system_prompt: "You are sam."
      input: {type: none}
      output: {type: stdout}
      channels: {listen: [link]}
""",
            encoding="utf-8",
        )
        recipes_url = f"/api/sessions/active/{session_id}/recipes"
        client.post("/api/setup/approvals", json={"choice": "ask"})
        merge = {"config_path": str(merge_dir), "watched": True}
        resp = client.post(recipes_url, json=merge)
        assert resp.status_code == 200
        assert len(resp.json()["creature_ids"]) == 2
        # Whoever adds them on the page is asked before they change a file.
        for name in resp.json()["creature_ids"]:
            plugins = client.get(f"/api/sessions/{session_id}/creatures/{name}/plugins")
            assert "permgate" in {p["name"] for p in plugins.json() if p["enabled"]}
        merged_names = {"alice", "dora", "rex", "sam"}
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert {c["name"] for c in resp.json()} == merged_names
        resp = client.get(f"/api/sessions/topology/{session_id}/channels")
        assert {"team", "link"} <= {c["name"] for c in resp.json()}
        # Re-applying collides on creature names: rejected and rolled back.
        resp = client.post(recipes_url, json={"config_path": str(merge_dir)})
        assert resp.status_code == 400
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert {c["name"] for c in resp.json()} == merged_names
        resp = client.post(
            "/api/sessions/active/no-such-session/recipes",
            json={"config_path": str(merge_dir)},
        )
        assert resp.status_code == 404
        resp = client.post(
            recipes_url, json={"config_path": str(creature_dir.parent / "missing")}
        )
        assert resp.status_code == 400
        # A creature file is not a recipe; broken recipe YAML is a 400, not a 500.
        resp = client.post(
            recipes_url, json={"config_path": str(creature_dir / "config.yaml")}
        )
        assert resp.status_code == 400
        assert "defines no creatures" in resp.json()["detail"]
        bad_dir = creature_dir.parent / "bad-recipe"
        bad_dir.mkdir()
        (bad_dir / "terrarium.yaml").write_text("terrarium: [1\n", encoding="utf-8")
        resp = client.post(recipes_url, json={"config_path": str(bad_dir)})
        assert resp.status_code == 400
        # A recipe root cannot join a session that already has a privileged node.
        rooted_dir = creature_dir.parent / "rooted-team"
        rooted_dir.mkdir()
        (rooted_dir / "terrarium.yaml").write_text(
            """\
terrarium:
  name: rooted
  root:
    system_prompt: "You lead."
    input: {type: none}
    output: {type: stdout}
  creatures:
    - name: zed
      system_prompt: "You are zed."
      input: {type: none}
      output: {type: stdout}
""",
            encoding="utf-8",
        )
        resp = client.post(recipes_url, json={"config_path": str(rooted_dir)})
        assert resp.status_code == 400
        assert "privileged node" in resp.json()["detail"]
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert {c["name"] for c in resp.json()} == merged_names
        # Inline YAML may not carry recipe-level channel wiring.
        resp = client.post(
            add_url,
            json={"name": "eve", "config_yaml": "system_prompt: hi\nchannels: {}\n"},
        )
        assert resp.status_code == 400
        assert "recipe key" in resp.json()["detail"]

        # Members the user added stay in the session: deleting alice
        # (the last channel-less hot-plug) leaves dora/rex/sam in place,
        # and deleting dora after her channel was never shared still
        # leaves rex/sam — no unrelated topology change splits them off.
        resp = client.delete(f"/api/sessions/active/{session_id}/creatures/alice")
        assert resp.status_code == 200
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert {c["name"] for c in resp.json()} == {"dora", "rex", "sam"}
        resp = client.get("/api/runtime/graph")
        assert resp.status_code == 200
        assert [g["graph_id"] for g in resp.json()["graphs"]] == [session_id]

        resp = client.delete(f"/api/sessions/active/{session_id}/creatures/dora")
        assert resp.status_code == 200
        resp = client.get(f"/api/sessions/active/{session_id}/creatures")
        assert {c["name"] for c in resp.json()} == {"rex", "sam"}

        client.delete(f"/api/sessions/active/{session_id}")

        # ── connect / disconnect (graph editor's wire-by-id path) ─────
        # Driven on a fresh, isolated session: ``disconnect`` removing
        # the only link between two creatures auto-splits the graph, so
        # keeping it self-contained avoids perturbing the workflow
        # above. Spin up a two-creature session, connect them over a
        # channel, then disconnect.
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        cd_sid = resp.json()["session_id"]
        cd_alice = resp.json()["agent_id"]
        resp = client.post(
            f"/api/sessions/active/{cd_sid}/creatures",
            json={"name": "carol", "config_path": str(creature_dir)},
        )
        assert resp.status_code == 200
        cd_carol = resp.json()["creature_id"]
        # ``connect`` wires the pair over a fresh broadcast channel.
        resp = client.post(
            f"/api/sessions/topology/{cd_sid}/connect",
            json={"sender": cd_alice, "receiver": cd_carol, "channel": "link1"},
        )
        assert resp.status_code == 200
        assert resp.json()["channel"] == "link1"
        # The new channel is visible on the topology channel list.
        resp = client.get(f"/api/sessions/topology/{cd_sid}/channels")
        assert resp.status_code == 200
        assert any(c["name"] == "link1" for c in resp.json())
        # ``disconnect`` drops the link again — the result names the
        # channel that was removed.
        resp = client.post(
            f"/api/sessions/topology/{cd_sid}/disconnect",
            json={"sender": cd_alice, "receiver": cd_carol, "channel": "link1"},
        )
        assert resp.status_code == 200
        assert "link1" in resp.json()["channels"]
        # The pair stays in one session: both were enrolled when the
        # user added them, so dropping the shared link is no longer a
        # split.
        resp = client.get(f"/api/sessions/active/{cd_sid}/creatures")
        assert {c["name"] for c in resp.json()} == {"alice", "carol"}
        assert [s["session_id"] for s in client.get("/api/sessions/active").json()] == [
            cd_sid
        ]
        # Another session merges into this one. Its old id then names nothing:
        # stopping it is a 404 and leaves the merged session running.
        resp = client.post(
            "/api/sessions/active/agents",
            json={"config_path": str(creature_dir), "name": "dave"},
        )
        assert resp.status_code == 200
        dave_sid = resp.json()["session_id"]
        dave_id = resp.json()["agent_id"]
        resp = client.post(
            f"/api/sessions/{dave_sid}/creatures/{dave_id}/chat",
            json={"message": "only a walrus knows"},
        )
        assert resp.status_code == 200

        def listed(**query) -> list[str]:
            query = {"refresh": "true", "limit": 100, **query}
            rows = client.get("/api/sessions", params=query).json()["sessions"]
            return [row["name"] for row in rows]

        def in_terminal() -> set[str]:
            """What the list of ``kt resume`` offers."""
            with monkeypatch.context() as asked, StringIO() as said:
                asked.setattr("sys.stdin.isatty", lambda: True, raising=False)
                asked.setattr("builtins.input", lambda _: "0")
                with redirect_stderr(said):
                    resolve_session(None)
                return set(re.findall(r"(\S+)  \d{4}-\d\d-\d\d ", said.getvalue()))

        apart = listed()
        [dave_file] = listed(search="walrus")
        resp = client.post(f"/api/sessions/topology/{cd_sid}/merge/{dave_sid}")
        assert resp.status_code == 200
        merged_sid = resp.json()["session_id"]
        gone = ({cd_sid, dave_sid} - {merged_sid}).pop()
        resp = client.delete(f"/api/sessions/active/{gone}")
        assert resp.status_code == 404, resp.text
        resp = client.get(f"/api/sessions/active/{merged_sid}/creatures")
        assert {c["name"] for c in resp.json()} == {"alice", "carol", "dave"}
        # The list has the one it went into, a search for its words too, and that
        # one names it.
        [team_file] = listed(search="walrus")
        assert team_file != dave_file
        went_in = {*apart} - {*listed()}
        assert dave_file in went_in and len(listed()) == len(apart) - 1
        assert in_terminal() == {*listed()}
        tree = client.get(f"/api/sessions/{team_file}/tree").json()
        merged = {node["id"] for node in tree["nodes"] if node.get("is_merged_stub")}
        assert merged == went_in
        assert client.get(f"/api/sessions/{dave_file}/history").status_code == 200

        # Whole-log reads of the running session answer what its file answers
        # once it has stopped.
        resp = client.post(
            f"/api/sessions/{merged_sid}/creatures/{cd_alice}/chat",
            json={"message": "after the merge"},
        )
        assert resp.status_code == 200
        whole_log = {
            "turns": {"agent": "alice"},
            "timeline": {"agent": "alice"},
            "events": {"agent": "alice", "limit": 200},
            "export": {"format": "jsonl", "agent": "alice"},
        }
        live_reads = {
            route: client.get(f"/api/sessions/{merged_sid}/{route}", params=params)
            for route, params in whole_log.items()
        }
        assert "after the merge" in live_reads["export"].text
        resp = client.get(f"/api/sessions/{merged_sid}/summary")
        assert resp.status_code == 200
        assert set(resp.json()["agents"]) == {"alice", "carol", "dave"}
        resp = client.get(f"/api/sessions/{merged_sid}/creatures/{cd_alice}/branches")
        assert resp.status_code == 200
        assert resp.json()[-1]["branches"] != []

        # Tear the isolated session(s) down.
        for s in client.get("/api/sessions/active").json():
            client.delete(f"/api/sessions/active/{s['session_id']}")
        assert client.get("/api/sessions/active").json() == []
        for route, params in whole_log.items():
            saved = client.get(f"/api/sessions/{merged_sid}/{route}", params=params)
            assert saved.status_code == live_reads[route].status_code == 200
            if route == "export":
                assert saved.text.startswith(live_reads[route].text)
            elif route == "events":
                seen = live_reads[route].json()["events"]
                assert seen and saved.json()["events"][: len(seen)] == seen
            elif route == "turns":
                # Stopping adds events after the turn, which moves its end time.
                rows, seen = saved.json()["turns"], live_reads[route].json()["turns"]
                assert seen and [r["turn_index"] for r in rows] == [
                    r["turn_index"] for r in seen
                ]
        # Its file was kept: when that of the one it went into is lost, it is listed
        # again.
        assert not went_in & {*listed()}
        kept_in = Path(os.environ["KT_SESSION_DIR"])
        # Not while the server reads there what a later search will ask for.
        for lost in list(kept_in.glob(f"{team_file}.kohakutr*")):
            unlink_enrolled(lost)
        assert went_in <= {*listed()}
        assert in_terminal() == {*listed()}
        # It does not count as running or crashed, and goes on as a session of its
        # own, also a second time.
        rows = client.get("/api/sessions", params={"limit": 100}).json()["sessions"]
        ended = {row["stop_reason"] for row in rows if row["name"] in went_in}
        assert ended == {"user"}
        for words in ("a walrus again", "a walrus once more"):
            resp = client.post(f"/api/sessions/{dave_file}/resume")
            assert resp.status_code == 200, resp.text
            alone = resp.json()["instance_id"]
            [dave] = client.get(f"/api/sessions/active/{alone}/creatures").json()
            assert dave["name"] == "dave"
            url = f"/api/sessions/{alone}/creatures/{dave['creature_id']}"
            assert client.post(f"{url}/chat", json={"message": words}).is_success
            assert client.delete(f"/api/sessions/active/{alone}").is_success
        said = client.get(f"/api/sessions/{dave_file}/history/dave").text
        assert "only a walrus knows" in said and "a walrus once more" in said


def test_session_dir_env_isolation(client: TestClient, tmp_path: Path) -> None:
    """Sanity guard: the fixture really redirected ``KT_SESSION_DIR``
    into ``tmp_path`` so the suite never touches the user's real
    session directory."""
    assert os.environ["KT_SESSION_DIR"].startswith(str(tmp_path))
    assert deps._session_dir() == os.environ["KT_SESSION_DIR"]


async def test_managed_local_engine_receives_settings_derived_drive_runtime(
    monkeypatch, tmp_path
) -> None:
    """The API's managed lazy engine resolves the host Drive settings into an
    explicit runtime (design §8.4): with the runtime enabled in settings the
    deps-built engine is Drive-enabled and its service exposes the running
    registry; absent settings create and use enabled generic + goal defaults.
    """
    from kohakuterrarium.api.deps import get_service_legacy, set_service
    from kohakuterrarium.studio.identity.drive_settings import settings as ds
    from kohakuterrarium.studio.identity.drive_settings.settings import (
        DriveSettings,
        RegistrationSetting,
    )
    from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig

    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "managed-cfg"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "managed-sess"))
    set_service(None)
    try:
        # Absent settings are atomically initialized to enabled defaults.
        default_runtime = get_service_legacy().engine.drives
        assert default_runtime is not None
        assert {
            entry.descriptor.name for entry in default_runtime.snapshot.entries
        } == {
            "generic",
            "goal",
        }
        set_service(None)
        # Operator enables the generic runtime; the next managed build resolves it.
        ds.save_settings(
            DriveSettings(
                runtime=DriveRuntimeConfig(enabled=True),
                registrations={"generic": RegistrationSetting(enabled=True)},
            )
        )
        svc = get_service_legacy()
        assert svc.engine.drives is not None
        status = await svc.drive_runtime_status()
        assert status.enabled is True
        assert {r["name"] for r in status.registrations} == {"generic"}
    finally:
        set_service(None)


def test_drive_record_http_lifecycle(monkeypatch, tmp_path) -> None:
    """The Drive record HTTP surface end-to-end over a real Drive-enabled engine.

    Mirrors the web panel's own calls (design §12.3): create -> redacted list ->
    full detail -> CAS patch -> stale-revision 409 -> transition -> 404 for a
    missing id -> 422 for a disabled kind -> delivery history. The engine is
    entered by the TestClient lifespan so every async primitive lives in one loop.
    """
    from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
    from kohakuterrarium.terrarium.drive.registration.registration import (
        GenericDriveRegistration,
    )

    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "drive-sessions"))
    # The first answer waits for every reading, however slow the computer is.
    monkeypatch.setattr(ws_changes, "SETTLE_SECONDS", 20)
    engine = Terrarium(
        session_dir=str(tmp_path / "drive-sessions"),
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=(GenericDriveRegistration(),),
    )
    set_service(LocalTerrariumService(engine))
    app = create_app()
    try:
        with TestClient(app) as c:
            gid = c.portal.call(
                engine.add_creature, AgentConfig(name="keeper")
            ).graph_id
            created = c.post(
                f"/api/sessions/{gid}/drives",
                json={"kind": "generic", "title": "watch", "spec": {"k": 1}},
            )
            assert created.status_code == 200
            body = created.json()
            did, rev = body["drive_id"], body["revision"]
            assert body["spec"] == {"k": 1}  # detail keeps spec
            assert body["created_by"] == "user:local"  # actor from context

            rows = c.get(f"/api/sessions/{gid}/drives").json()["drives"]
            row = next(r for r in rows if r["drive_id"] == did)
            assert "spec" not in row and row["allowed_actions"]  # rows redact

            detail = c.get(f"/api/sessions/{gid}/drives/{did}").json()
            assert detail["spec"] == {"k": 1}

            patched = c.patch(
                f"/api/sessions/{gid}/drives/{did}",
                json={"expected_revision": rev, "title": "renamed"},
            )
            assert patched.status_code == 200 and patched.json()["title"] == "renamed"
            new_rev = patched.json()["revision"]

            stale = c.patch(
                f"/api/sessions/{gid}/drives/{did}",
                json={"expected_revision": rev, "title": "x"},
            )
            assert stale.status_code == 409  # optimistic-concurrency conflict

            paused = c.post(
                f"/api/sessions/{gid}/drives/{did}/transition",
                json={"target_status": "paused", "expected_revision": new_rev},
            )
            assert paused.status_code == 200 and paused.json()["status"] == "paused"

            # Its open view hears of a report, which leaves the revision as it was.
            with c.websocket_connect("/ws/changes") as ws:
                ws.send_json({"watch": [f"drive:{gid}/{did}", f"drive:{gid}"]})
                shown = ws.receive_json()
                assert shown["kinds"] == [f"drive:{gid}/{did}", f"drive:{gid}"]
                reported = c.post(
                    f"/api/sessions/{gid}/drives/{did}/progress",
                    json={"summary": "half of it"},
                )
                assert reported.status_code == 200, reported.text
                told = ws.receive_json()
                assert (told["type"], told["kinds"]) == (
                    "changed",
                    [f"drive:{gid}/{did}"],
                )

            assert c.get(f"/api/sessions/{gid}/drives/ghost").status_code == 404
            # R1-02: the same Drive addressed through a different graph URL is
            # not-found, and a cross-graph mutation does not leak through.
            assert c.get(f"/api/sessions/other-graph/drives/{did}").status_code == 404
            assert (
                c.post(
                    f"/api/sessions/other-graph/drives/{did}/transition",
                    json={"target_status": "active", "expected_revision": new_rev},
                ).status_code
                == 404
            )
            assert c.get(f"/api/sessions/{gid}/drives/{did}").json()["status"] == (
                "paused"
            )
            # A disabled kind fails closed with 422, not a generic 400/500.
            assert (
                c.post(
                    f"/api/sessions/{gid}/drives",
                    json={"kind": "goal", "title": "t"},
                ).status_code
                == 422
            )
            assert (
                c.get(f"/api/sessions/{gid}/drives/{did}/deliveries").status_code == 200
            )
            status = c.get("/api/settings/drives/runtime-status").json()
            assert status["enabled"] is True

            # 8. Drive structural events reach the runtime-graph WS (the stream
            #    the web panel reconciles on). Open the socket, mutate, and drain
            #    until a ``drive_*`` frame carrying the drive_id arrives — the
            #    generic engine-event forwarding serializes Drive events with no
            #    Drive-specific WS code (design §9.4; payload carries ids, not spec).
            with c.websocket_connect("/ws/runtime/graph") as ws:
                ws.receive_json()  # initial snapshot
                c.post(
                    f"/api/sessions/{gid}/drives/{did}/transition",
                    json={
                        "target_status": "active",
                        "expected_revision": paused.json()["revision"],
                    },
                )
                drive_frame = None
                for _ in range(40):
                    frame = ws.receive_json()
                    if str(frame.get("type", "")).startswith("drive"):
                        drive_frame = frame
                        break
                assert drive_frame is not None
                assert drive_frame["payload"].get("drive_id") == did
                # The event carries ids/revision, never the spec (redacted §9.4).
                assert "spec" not in drive_frame["payload"]
    finally:
        set_service(None)


# ── multi-node (lab-host) api workflow — regression coverage ──────────
#
# The integration tier had ZERO multi-node coverage. These drive the
# real ``api/`` consumers (the FastAPI routes + WS handlers) against a
# ``MultiNodeTerrariumService``-shaped service — the same surface the
# e2e tier exercises against a real HostEngine, narrowed to the api
# folder. They reproduce two reported lab-host failures: the
# ``attach/policies/<session_id>`` 404 and the chat-WS-by-name
# "creature not found" close.


class _IntegMultiNodeService:
    """A ``MultiNodeTerrariumService``-shaped fake for the api tier.

    Just enough Protocol surface for the routes under test: ``_home``
    + ``connected_nodes`` mark it multi-node, ``get_creature_info`` is
    id-only (the real Protocol contract), ``engine`` is one without creatures.
    """

    def __init__(self, engine, infos, *, homes=None):
        self.engine = engine
        self._by_id = {i.creature_id: i for i in infos}
        # creature_id → worker node id (defaults all to worker-1).
        self._home = {
            i.creature_id: (homes or {}).get(i.creature_id, "worker-1") for i in infos
        }
        self.host = "HOST"
        self.demux = "DEMUX"
        self.connect_calls: list[tuple[str, str]] = []

    def connected_nodes(self):
        return tuple(sorted(set(self._home.values())))

    async def list_creatures(self):
        return tuple(self._by_id.values())

    async def get_creature_info(self, cid):
        return self._by_id.get(cid)  # id-only — names do not resolve

    async def get_graph(self, graph_id):
        from types import SimpleNamespace

        members = {
            i.creature_id for i in self._by_id.values() if i.graph_id == graph_id
        }
        if not members:
            return None
        return SimpleNamespace(graph_id=graph_id, creature_ids=members)

    async def connect(self, sender_id, receiver_id, *, channel=None, into=None):
        from kohakuterrarium.terrarium.events import ConnectionResult

        # Capture ``channel`` so route tests can pin that the merge
        # endpoint passes the user-picked name through (vs. defaulting
        # to None which makes the underlying connect auto-name a fresh
        # ``a_to_b`` channel — the wrong UX).
        self.connect_calls.append((sender_id, receiver_id, channel))
        sender = self._by_id.get(sender_id)
        return ConnectionResult(
            channel=channel or "bridge",
            graph_id=sender.graph_id if sender else "",
            delta_kind="cross_node",
        )

    async def _resolve_home(self, cid):
        return self._home.get(cid)

    async def attach_policies(self, creature_id):
        if creature_id not in self._by_id:
            raise KeyError(creature_id)  # not a creature id
        return ["log", "trace", "io"]

    async def session_attach_policies(self, session_id):
        # Any known graph id is accepted — the worker session is live.
        if session_id in {i.graph_id for i in self._by_id.values()}:
            return ["log", "observer", "trace"]
        raise KeyError(session_id)


class TestMultiNodeApiIntegration:
    """The api folder driven against a lab-host service shape."""

    def _client(self, monkeypatch, tmp_path) -> tuple[TestClient, str, str]:
        from kohakuterrarium.terrarium.service.service import CreatureInfo

        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
        coord = Terrarium(session_dir=str(session_dir))
        info = CreatureInfo(
            creature_id="quiet_meadow_abcd1234",
            name="quiet-meadow",
            graph_id="graph_deadbeef",
            is_running=True,
            is_privileged=True,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        service = _IntegMultiNodeService(coord, [info])
        set_service(service)
        app = create_app()
        client = TestClient(app)
        client.__enter__()
        return client, info.creature_id, info.graph_id

    def test_attach_policies_for_worker_session_id(self, monkeypatch, tmp_path):
        # The frontend hits ``/api/attach/policies/<session_id>`` — in
        # lab-host mode the host engine has neither the creature nor the
        # graph, so the route 404s. It must resolve a known worker graph.
        client, _cid, gid = self._client(monkeypatch, tmp_path)
        try:
            resp = client.get(f"/api/attach/policies/{gid}")
            assert resp.status_code == 200, (
                f"/api/attach/policies/{gid} returned {resp.status_code} "
                f"for a live worker session: {resp.text}"
            )
            assert "log" in resp.json()["policies"]
        finally:
            client.__exit__(None, None, None)
            set_service(None)

    def test_chat_ws_attach_by_creature_name(self, monkeypatch, tmp_path):
        # The frontend keys its chat tab off the creature's display
        # name (``/creatures/quiet-meadow/chat``). In lab-host mode the
        # WS handler must resolve the name to the worker creature, not
        # close the socket with "creature not found".
        dispatched: list[str] = []

        class _OneFrame(NodeStream):
            setup = {}
            frames = [{"type": "idle", "source": "test"}]

            async def __anext__(self):
                if not self.frames:
                    raise StopAsyncIteration
                return self.frames.pop()

            async def aclose(self):
                return None

        async def _node_stream(_service, name, args, *, creature):
            dispatched.append(creature)
            return _OneFrame()

        monkeypatch.setattr(
            _IntegMultiNodeService, "node_stream", _node_stream, raising=False
        )
        client, cid, gid = self._client(monkeypatch, tmp_path)
        try:
            # Attach BY NAME — the frontend's chat-tab key.
            url = f"/ws/sessions/{gid}/creatures/quiet-meadow/chat"
            with client.websocket_connect(url) as ws:
                frame = ws.receive_json()
            assert frame.get("type") != "error", (
                f"chat WS attach by name produced an error frame: {frame} "
                "— the WebSocket closes 'creature not found'"
            )
            assert dispatched == [cid], (
                "attach_io did not resolve the creature display name to "
                f"the worker creature {cid!r}: dispatched={dispatched}"
            )
        finally:
            client.__exit__(None, None, None)
            set_service(None)

    def test_cross_node_merge_route(self, monkeypatch, tmp_path):
        # Regression: the graph editor's cross-molecule wire posts
        # ``/api/sessions/topology/{a}/merge/{b}``. With creatures on
        # two different workers the route must resolve both graphs
        # through the service and bridge via ``service.connect``.
        from kohakuterrarium.terrarium.service.service import CreatureInfo

        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
        coord = Terrarium(session_dir=str(session_dir))
        a = CreatureInfo(
            creature_id="alice_aaaa1111",
            name="alice",
            graph_id="graph_w1",
            is_running=True,
            is_privileged=True,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        b = CreatureInfo(
            creature_id="bob_bbbb2222",
            name="bob",
            graph_id="graph_w2",
            is_running=True,
            is_privileged=True,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        service = _IntegMultiNodeService(
            coord,
            [a, b],
            homes={"alice_aaaa1111": "worker-1", "bob_bbbb2222": "worker-2"},
        )
        set_service(service)
        app = create_app()
        client = TestClient(app)
        client.__enter__()
        try:
            resp = client.post("/api/sessions/topology/graph_w1/merge/graph_w2")
            assert resp.status_code == 200, (
                f"cross-node merge returned {resp.status_code} — the route "
                f"walked the empty host engine instead of the service: "
                f"{resp.text}"
            )
            assert resp.json()["merged"] is True
            # The bridge went through ``service.connect`` — the only
            # cross-node-capable path.  Channel is None because the
            # frontend didn't pass one in this call.
            assert service.connect_calls == [("alice_aaaa1111", "bob_bbbb2222", None)]
        finally:
            client.__exit__(None, None, None)
            set_service(None)

    def test_merge_route_threads_channel_param_to_connect(self, monkeypatch, tmp_path):
        """``POST /merge/{b}?channel=foo`` must pass ``channel=foo`` to
        ``service.connect`` so the merge reuses the existing user-
        picked channel name instead of creating a fresh auto-named
        ``{a}_to_{b}`` bridge.  Without this the graph editor's
        cross-molecule wire spawns a parallel channel alongside the
        user's, breaking the "user channel name is meaningful" UX
        invariant.
        """
        from kohakuterrarium.terrarium.service.service import CreatureInfo

        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
        coord = Terrarium(session_dir=str(session_dir))
        a = CreatureInfo(
            creature_id="aa",
            name="alpha",
            graph_id="graph_w1",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        b = CreatureInfo(
            creature_id="bb",
            name="bravo",
            graph_id="graph_w2",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        service = _IntegMultiNodeService(
            coord, [a, b], homes={"aa": "worker-1", "bb": "worker-2"}
        )
        set_service(service)
        app = create_app()
        client = TestClient(app)
        client.__enter__()
        try:
            resp = client.post(
                "/api/sessions/topology/graph_w1/merge/graph_w2?channel=my_named_ch"
            )
            assert resp.status_code == 200, resp.text
            assert resp.json()["merged"] is True
            # The user-picked channel threaded through to ``connect``.
            assert service.connect_calls == [("aa", "bb", "my_named_ch")]
        finally:
            client.__exit__(None, None, None)
            set_service(None)

    def test_cross_node_wire_route_replicates_user_channel(self, monkeypatch, tmp_path):
        """The user-named-channel cross-node wire bug ("VERY BAD").

        ``POST /api/sessions/topology/{graph_b}/creatures/{b_id}/wire``
        with a channel that lives on worker-1's graph (not worker-2's)
        must route through the service Protocol AND replicate the
        channel on the target.  Pre-fix the route forwarded straight to
        the target worker, which 400'd because the channel wasn't
        there, and the graph editor fell back to an auto-named
        ``a_to_b`` channel that ignored the user's name.

        This integration test stubs the service Protocol to record what
        the route did — full e2e proof lives in
        ``tests/e2e/machines/test_real.py``.
        """
        from kohakuterrarium.terrarium.service.service import CreatureInfo

        session_dir = tmp_path / "sessions"
        session_dir.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
        coord = Terrarium(session_dir=str(session_dir))
        a = CreatureInfo(
            creature_id="alpha_aaaa",
            name="alpha",
            graph_id="graph_w1",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        b = CreatureInfo(
            creature_id="bravo_bbbb",
            name="bravo",
            graph_id="graph_w2",
            is_running=True,
            is_privileged=False,
            parent_creature_id=None,
            listen_channels=(),
            send_channels=(),
        )
        wire_calls: list[tuple] = []

        class _Service(_IntegMultiNodeService):
            async def wire_creature(
                self,
                session_id,
                creature_id,
                channel,
                direction,
                *,
                enabled=True,
                join=False,
            ):
                wire_calls.append(
                    (session_id, creature_id, channel, direction, enabled)
                )

        service = _Service(
            coord,
            [a, b],
            homes={"alpha_aaaa": "worker-1", "bravo_bbbb": "worker-2"},
        )
        set_service(service)
        app = create_app()
        client = TestClient(app)
        client.__enter__()
        try:
            resp = client.post(
                f"/api/sessions/topology/graph_w2/creatures/{b.creature_id}/wire",
                json={"channel": "my_channel", "direction": "listen"},
            )
            assert resp.status_code == 200, (
                f"cross-node wire route returned {resp.status_code} — the "
                f"route should delegate to the service so multi-node lazy "
                f"replication can engage: {resp.text}"
            )
            assert wire_calls == [
                ("graph_w2", b.creature_id, "my_channel", "listen", True)
            ], (
                "wire_creature did not reach the service Protocol — the "
                "route bypassed it and short-circuited the cross-node "
                "replication path"
            )
        finally:
            client.__exit__(None, None, None)
            set_service(None)
