"""Unit tests for resume-mode routing + the kt-cli / kt-tui resume verb.

Pins two bugs:

- ``cli.resume._run`` must route ``io_mode`` to the RIGHT engine
  launcher — ``cli`` / ``plain`` mount the rich inline CLI, everything
  else the full-screen TUI. The old ``_run`` ignored ``io_mode`` and
  always called ``run_engine_with_tui``; the ``cli``/``plain`` cases
  below fail against that behaviour.
- ``kt-cli resume`` / ``kt-tui resume`` dispatch to ``resume_cli`` with
  the surface's fixed mode, and do NOT fall through to ``resolve_then_run``.

The engine + launchers are stubbed so the tests observe routing, not a
real resume.
"""

import asyncio
import os
import sys
import types

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.cli.entry import cli as entry_cli
from kohakuterrarium.cli.entry import follow
from kohakuterrarium.cli.entry import tui as entry_tui
from kohakuterrarium.cli.entry import ui as entry_ui
from kohakuterrarium.terrarium.engine.cli.ktui_support import (
    RENDERER_ENV,
    request_creature,
)
from kohakuterrarium.cli import resume as resume_mod
from kohakuterrarium.terrarium.engine import engine as engine_mod
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.identity.drive_settings.settings import save_settings
from kohakuterrarium.terrarium.creature.kept_inputs import KeptInput
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM


class _FakeEngine:
    def __init__(self):
        self._topology = types.SimpleNamespace(graphs={"g1": object()})
        self._session_stores = {"g1": _FakeStore("attached")}

    def get_graph(self, graph_id):
        return types.SimpleNamespace(creature_ids=set())

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeStore:
    def __init__(self, path):
        self.path = path
        self.closed = False

    def close(self, *a, **k):
        self.closed = True


class _FakeTerrarium:
    @staticmethod
    async def resume(store, *, pwd=None, llm=None, **kwargs):
        return _FakeEngine()


def _install_run_fakes(monkeypatch) -> list:
    """Stub the engine + both launchers; return the call-record list."""
    calls: list = []
    monkeypatch.setattr(engine_mod, "Terrarium", _FakeTerrarium)
    monkeypatch.setattr(resume_mod, "_pick_focus", lambda engine, gid: "focus-1")
    monkeypatch.setattr(resume_mod, "stdin_is_piped", lambda: False)

    async def fake_rich(engine, focus, store):
        calls.append(("rich", focus, store))

    async def fake_tui(engine, focus, store):
        calls.append(("tui", focus, store))

    monkeypatch.setattr(resume_mod, "run_engine_with_rich_cli", fake_rich)
    monkeypatch.setattr(resume_mod, "run_engine_with_tui", fake_tui)
    return calls


class TestResumeRunRouting:
    @pytest.mark.parametrize("enabled", [False, True])
    async def test_resume_uses_current_managed_drive_settings(
        self, tmp_path, monkeypatch, enabled
    ):
        path = tmp_path / "resume.kohakutr"
        async with Terrarium(drive_config=DriveRuntimeConfig(enabled=False)) as engine:
            creature = await engine.add_creature(
                AgentConfig(name="worker"),
                session=path,
                pwd=tmp_path,
                llm=ScriptedLLM(["saved reply"]),
                io="headless",
                start=True,
            )
            assert (await creature.run("saved question")).text == "saved reply"
            kept = KeptInput(creature, "p1")
            kept.entry = {"content": "typed, not sent"}
            await kept.leave_unsent()

        save_settings(
            {
                "runtime": {"enabled": enabled, "max_pending_per_graph": 23},
                "registrations": {"generic": {"enabled": True}},
            }
        )
        observed = []

        async def inspect(engine, focus, store):
            runtime = engine._drive_runtime
            assert (runtime is not None) is enabled
            if enabled:
                assert runtime.config.max_pending_per_graph == 23
                assert [r.descriptor.name for r in runtime.snapshot.entries] == [
                    "generic"
                ]
            worker = engine.get_creature(focus)
            await asyncio.sleep(0)
            (unsent,) = worker.agent.waiting_events
            assert unsent["unsent"] and unsent["preview"] == "typed, not sent"
            assert (await worker.run("next question")).text == "resumed reply"
            observed.append(store.get_events("worker"))

        monkeypatch.setattr(resume_mod, "run_engine_with_rich_cli", inspect)
        assert (
            await resume_mod._run(path, None, ScriptedLLM(["resumed reply"]), "cli")
            == 0
        )
        assert observed
        assert any(e.get("content") == "saved question" for e in observed[0])

    @pytest.mark.parametrize("io_mode", ["cli", "plain"])
    def test_cli_and_plain_route_to_rich(self, monkeypatch, io_mode):
        calls = _install_run_fakes(monkeypatch)
        rc = asyncio.run(resume_mod._run("s.kohakutr", None, None, io_mode))
        assert rc == 0
        assert [(name, focus) for name, focus, _ in calls] == [("rich", "focus-1")]

    @pytest.mark.parametrize("io_mode", ["tui", "none"])
    def test_tui_routes_to_tui(self, monkeypatch, io_mode):
        calls = _install_run_fakes(monkeypatch)
        rc = asyncio.run(resume_mod._run("s.kohakutr", None, None, io_mode))
        assert rc == 0
        assert [(name, focus) for name, focus, _ in calls] == [("tui", "focus-1")]

    def test_engine_owns_store_after_run(self, monkeypatch):
        calls = _install_run_fakes(monkeypatch)
        asyncio.run(resume_mod._run("s.kohakutr", None, None, "cli"))
        _, _, store = calls[0]
        assert store.closed is False


def _install_entry_fakes(monkeypatch, module) -> dict:
    """Stub a front-door module's side-effecting deps; return the sink."""
    seen: dict = {}
    monkeypatch.setattr(module, "configure_utf8_stdio", lambda **_k: None)

    def fake_resume(query, pwd, log_level, **kw):
        seen["resume"] = dict(query=query, pwd=pwd, log_level=log_level, **kw)
        return 0

    def fake_run(agent_path, **kw):
        seen["run"] = dict(agent_path=agent_path, **kw)
        return 0

    monkeypatch.setattr(module, "resume_cli", fake_resume)
    monkeypatch.setattr(module, "resolve_then_run", fake_run)
    # without kohakutui (and as legacy-cli / legacy-tui) they are the previous front ends
    monkeypatch.setattr(
        module, "ktui_unavailable", lambda: "kohakutui is not installed"
    )
    return seen


class TestFrontDoorsOpenKtui:
    """With kohakutui installed, kt-cli and kt-tui are kt-ui opening in their renderer."""

    @pytest.fixture
    def ui(self, monkeypatch):
        seen = _install_entry_fakes(monkeypatch, entry_ui)
        monkeypatch.setattr(entry_ui, "ktui_unavailable", lambda: None)
        monkeypatch.delenv(RENDERER_ENV, raising=False)
        for module in (entry_cli, entry_tui):
            monkeypatch.setattr(module, "ktui_unavailable", lambda: None)
        return seen

    @pytest.mark.parametrize(
        ("module", "remembered", "opens"),
        [
            (entry_cli, "inline", "inline"),
            (entry_cli, "hybrid", "hybrid"),
            (entry_cli, "fullscreen", "hybrid"),
            (entry_tui, "inline", "fullscreen"),
        ],
    )
    def test_run_and_resume_go_to_ktui_in_the_door_renderer(
        self, ui, monkeypatch, module, remembered, opens
    ):
        monkeypatch.setattr(entry_ui, "remembered_renderer", lambda: remembered)
        assert module.main(["general"]) == 0
        assert ui["run"]["agent_path"] == "general"
        assert ui["run"]["io_mode"] == "ktui"
        assert os.environ[RENDERER_ENV] == opens
        assert module.main(["resume", "mysess", "--last"]) == 0
        assert ui["resume"]["io_mode"] == "ktui"
        assert ui["resume"]["last"] is True

    def test_a_renderer_flag_wins_over_the_door(self, ui, monkeypatch):
        monkeypatch.setattr(entry_ui, "remembered_renderer", lambda: "hybrid")
        assert entry_tui.main(["general", "--inline"]) == 0
        assert os.environ[RENDERER_ENV] == "inline"


class TestResumeCommand:
    """``kt resume`` without ``--mode``, the command every saved session is told with."""

    @pytest.mark.parametrize(
        ("missing", "opens"), [(None, "ktui"), ("kohakutui is not installed", "tui")]
    )
    def test_opens_ktui_and_follows_what_is_chosen_there(
        self, tmp_path, monkeypatch, missing, opens
    ):
        path = tmp_path / "s.kohakutr"
        opened, started = [], []

        async def surface(engine, focus, store):
            opened.append("ktui")
            request_creature("@helpers/creatures/next")

        async def legacy(engine, focus, store):
            opened.append("tui")

        _install_run_fakes(monkeypatch)
        monkeypatch.setattr(resume_mod, "run_engine_with_ktui", surface)
        monkeypatch.setattr(resume_mod, "run_engine_with_tui", legacy)
        monkeypatch.setattr(resume_mod, "ktui_unavailable", lambda: missing)
        monkeypatch.setattr(resume_mod, "resolve_session", lambda *_a, **_k: path)
        monkeypatch.setattr(resume_mod, "resolve_resume_path", lambda found: found)
        monkeypatch.setattr(
            follow, "run_agent_cli", lambda ref, *_a, **_k: started.append(ref) or 0
        )
        monkeypatch.setattr(sys, "argv", ["kt", "resume", "s"])
        assert main() == 0
        assert opened == [opens]
        assert started == ([] if missing else ["@helpers/creatures/next"])


class TestFrontDoorResumeVerb:
    def test_kt_cli_resume_dispatches_cli_mode(self, monkeypatch):
        seen = _install_entry_fakes(monkeypatch, entry_cli)
        monkeypatch.setattr(sys, "argv", ["kt-cli", "resume", "mysess", "--last"])
        assert entry_cli.main() == 0
        assert "run" not in seen
        assert seen["resume"]["query"] == "mysess"
        assert seen["resume"]["last"] is True
        assert seen["resume"]["io_mode"] == "cli"

    def test_kt_tui_resume_dispatches_tui_mode(self, monkeypatch):
        seen = _install_entry_fakes(monkeypatch, entry_tui)
        monkeypatch.setattr(sys, "argv", ["kt-tui", "resume", "sess"])
        assert entry_tui.main() == 0
        assert "run" not in seen
        assert seen["resume"]["query"] == "sess"
        assert seen["resume"]["last"] is False
        assert seen["resume"]["io_mode"] == "tui"

    def test_kt_cli_without_resume_still_runs(self, monkeypatch):
        seen = _install_entry_fakes(monkeypatch, entry_cli)
        monkeypatch.setattr(sys, "argv", ["kt-cli", "foo"])
        assert entry_cli.main() == 0
        assert "resume" not in seen
        assert seen["run"]["agent_path"] == "foo"
        assert seen["run"]["io_mode"] == "cli"

    def test_kt_tui_without_resume_still_runs(self, monkeypatch):
        seen = _install_entry_fakes(monkeypatch, entry_tui)
        monkeypatch.setattr(sys, "argv", ["kt-tui"])
        assert entry_tui.main() == 0
        assert "resume" not in seen
        assert seen["run"]["agent_path"] is None
        assert seen["run"]["io_mode"] == "tui"
