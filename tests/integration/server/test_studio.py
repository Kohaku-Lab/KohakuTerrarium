"""Integration suite for ``kohakuterrarium.studio`` — the management tier.

Studio is the management framework above the Terrarium engine. It
exposes seven namespaces — ``catalog``, ``identity``, ``sessions``,
``persistence``, ``editors``, ``attach``, ``setup`` — through the :class:`Studio`
façade. The real consumers (``api/routes/*`` and the ``cli/``
subcommands) drive studio through exactly that façade; this suite does
the same.

Each test method runs ONE complete lifecycle end-to-end:

* ``test_workspace_to_session_to_persistence_lifecycle`` — the headline
  flow: scaffold a workspace creature (editors), browse it back
  (catalog), start a session from it, chat, save, list saved, open the
  viewer panes, resume, fork.
* ``test_runtime_session_mutation`` — drive the per-creature runtime
  surface: scratchpad patch, model switch, plugin toggle, slash
  command, attach-policy advertisement.
* ``test_identity_and_catalog_surface`` — the read/write config tier:
  LLM profiles + keys + MCP registry + UI prefs CRUD, plus the
  read-only builtin catalog + introspection.

The only seams are genuine external I/O: BOTH ``create_llm_provider``
import sites (``bootstrap.llm`` and ``bootstrap.agent_init``) use a
:class:`ScriptedLLM`, and the auto memory-search workflow uses a
deterministic :class:`BaseEmbedder`. Every other collaborator is real
— a real :class:`Studio` over a real :class:`Terrarium` engine wrapped
in a real :class:`LocalTerrariumService`, real on-disk ``.kohakutr``
session files in a ``tmp_path`` dir, real workspace directories, the
real identity YAML stores (redirected to ``tmp_path``).

No shape asserts: every assertion pins an exact value or an observable
side effect.
"""

import asyncio
import io
import sys
import threading
import time
from contextlib import ExitStack
from functools import partial
from pathlib import Path

import numpy as np
import pytest
import yaml
from kohakuvault import KVault
from PIL import Image

import kohakuterrarium.session.vault.io as vault_io
from kohakuterrarium.bootstrap import agent_init as _agent_init_mod
from kohakuterrarium.bootstrap import llm as _bootstrap_llm_mod
from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
    SessionError,
    SessionNotFoundError,
)
from kohakuterrarium.session import job_reaper, run_state
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.packages.locations import ensure_local_project
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.resume import resume as _persistence_resume_mod
from kohakuterrarium.studio.persistence import store as _persistence_store_mod
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.session.search.models.embedding import BaseEmbedder
from kohakuterrarium.session.occupancy.gate import GATE, try_fast
from kohakuterrarium.session.machines.unanswered import cut_short
from kohakuterrarium.session.resume.images import (
    MissingResumeImagesError,
    inspect_resume_images,
)
from kohakuterrarium.studio.identity.grok import subscription as grok_subscription
from kohakuterrarium.studio.identity.module_defaults import patch_defaults
from kohakuterrarium.studio.persistence.projects import normalize_path, project_id
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.studio.sessions.search import search as _session_search_mod
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.studio.catalog.packages.scan import scan_creatures_in_dirs
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions
from kohakuterrarium.studio.sessions.live.run_classes import CONTINUE_NUDGE
from kohakuterrarium.studio.setup.approvals import choose
from kohakuterrarium.studio.setup.connect.choice import changed, request_for
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.detect import local_servers
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.setup.tutorial import run as lessons
from kohakuterrarium.utils.progress import progress_sink

from tests.helpers.models.fake_model_server import fake_model_server
from tests.helpers.packages.kt_biome import find_kt_biome_source

from tests.helpers.logins.grok_usage_script import (
    FAKE_ACCESS,
    assert_billing_request,
    assert_empty,
    assert_usage_ok,
    billing_body,
    install_billing_script,
    install_grok_home,
    patch_cli_version_probe,
    write_cli_auth,
    write_metadata_version,
)

pytestmark = pytest.mark.timeout(60)


# ---------------------------------------------------------------------------
# Fixtures — isolate module-global paths and genuine external I/O.
# ---------------------------------------------------------------------------


class _HashEmbedder(BaseEmbedder):
    """Deterministic stand-in for the external embedding provider."""

    dimensions = 64

    def encode(self, texts: list[str]) -> np.ndarray:
        vectors = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in text.lower().split():
                vectors[row, sum(token.encode("utf-8")) % self.dimensions] += 1.0
            norm = float(np.linalg.norm(vectors[row]))
            if norm > 0:
                vectors[row] /= norm
        return vectors


@pytest.fixture
def scripted_llm(monkeypatch):
    """Patch BOTH ``create_llm_provider`` import sites to a ScriptedLLM.

    ``bootstrap.agent_init`` imports the symbol by name and
    ``bootstrap.llm`` defines it — patching only one leaves a real
    provider on the other path. The returned dict lets a test set the
    script before it starts a creature.
    """
    holder: dict[str, list] = {"script": ["OK"]}

    def _fake_create(config, llm=None):
        return ScriptedLLM(holder["script"])

    monkeypatch.setattr(_bootstrap_llm_mod, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init_mod, "create_llm_provider", _fake_create)
    return holder


@pytest.fixture
def deterministic_embedder(monkeypatch):
    """Keep auto memory search on its real path without downloading a model."""
    monkeypatch.setattr(
        _session_search_mod,
        "create_embedder",
        lambda _config: _HashEmbedder(),
    )


@pytest.fixture
def isolated_paths(tmp_path, monkeypatch):
    """Redirect every studio config + session path into ``tmp_path``.

    The ``identity`` namespace (API keys / LLM profiles / MCP servers /
    UI prefs / Codex tokens) resolves its files through
    ``utils.config_dir.config_dir`` — ``KT_CONFIG_DIR`` is the single
    isolation seam.  The session dir is the documented
    ``KT_SESSION_DIR`` override.  Without both the suite would
    read/write the real user's ``~/.kohakuterrarium`` — the suite must
    never touch real state.
    """
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(session_dir))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt-config"))
    # Force the saved-session index to honour KT_SESSION_DIR rather than
    # the home-dir default baked in at import.
    monkeypatch.setattr(
        _persistence_store_mod, "_SESSION_DIR", session_dir, raising=False
    )
    return {"session_dir": session_dir, "tmp_path": tmp_path}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _drain_chat(
    studio: Studio, session_id: str, creature_id: str, msg: str | list[dict]
) -> str:
    """Consume ``sessions.chat.chat`` to completion — the documented drive."""
    chunks: list[str] = []
    async for chunk in studio.sessions.chat.chat(session_id, creature_id, msg):
        chunks.append(chunk)
    return "".join(chunks)


async def _take_the_tutorial(studio: Studio) -> None:
    """Every lesson as a screen leads through it: its button until the session shows that
    it happened, then the next one. The write is refused."""
    tutorial = studio.tutorial
    view = await tutorial.start("zh-TW", demo=True)
    folder = practice_folder()
    assert view["demo"] and (await studio.setup.view("en"))["step"] == "tutorial"
    steps, sessions, until = [], {view["session_id"]}, 0.0

    async def refuse() -> None:
        while True:
            if (guide := tutorial.guide()) is not None:
                router = guide.agent.output_router
                for asked in list(router._pending_replies):
                    router.submit_reply(UIReply(event_id=asked, action_id="deny"))
            await asyncio.sleep(0.02)

    person = asyncio.create_task(refuse())
    try:
        while (now := view["lesson"]) is not None:
            if now["done"]:
                lessons.go_on()
            elif steps[-1:] == [now["step"]]:
                assert (
                    time.monotonic() < until
                ), f"{now['id']}: {steps[-1]} had no effect"
                await asyncio.sleep(0.05)
            else:
                until = time.monotonic() + 20
                steps.append(now["step"])
                todo = await tutorial.act("en")
                sessions.add(todo["session_id"])
                if todo["send"]:
                    said = await _drain_chat(
                        studio, todo["session_id"], view["creature_id"], todo["send"]
                    )
                    assert said, "the script answers in the language it began in"
                if todo["open"]:
                    lessons.finish("creature")
            view = await tutorial.view("zh-TW")
    finally:
        person.cancel()
    assert steps == [
        "look",
        "creature",
        "list",
        "review",
        "check",
        "meanwhile",
        "session",
    ]
    assert not (folder / "清單.md").exists() and (folder / "待辦.txt").is_file()
    guide = tutorial.guide()
    assert guide.graph_id == view["session_id"]
    said = str(guide.agent.controller.conversation.get_messages())
    assert "好，我不寫" in said and "先回信給小林" in said, "the resumed one"
    await tutorial.remove()
    assert not folder.exists() and tutorial.guide() is None


def _scaffold_creature(studio: Studio, workspace_root: Path, name: str) -> Path:
    """Scaffold a workspace creature and give it a deterministic prompt.

    Returns the creature directory — the path ``sessions.start_creature``
    accepts.
    """
    creatures_dir = workspace_root / "creatures"
    creature_dir = studio.editors.creatures.scaffold(creatures_dir, name, None)
    studio.editors.creatures.write_prompt(
        creatures_dir,
        name,
        "prompts/system.md",
        f"# {name}\nYou are the {name} test creature. Reply tersely.",
    )
    return creature_dir


# ---------------------------------------------------------------------------
# The integration suite.
# ---------------------------------------------------------------------------


class TestStudioIntegration:
    """Each method runs one complete studio-tier lifecycle."""

    async def test_workspace_to_session_to_persistence_lifecycle(
        self, scripted_llm, deterministic_embedder, isolated_paths, monkeypatch
    ):
        """The headline flow, end-to-end through the Studio façade:

        editors.creatures.scaffold + write_prompt + save
            -> catalog.creatures.list / get / read_prompt sees it
            -> sessions.start_creature mints a 1-creature graph
            -> sessions.chat.chat streams a turn, chat.history persists it
            -> persistence.list surfaces the saved .kohakutr
            -> persistence.viewer.{tree,summary,turns,events} read it back
            -> persistence.resume adopts it into a fresh engine
            -> persistence.fork branches it at an event

        Mirrors ``api/routes/catalog/*`` + ``api/routes/sessions_v2/*`` +
        ``api/routes/persistence/*`` — every one of those routes funnels
        through these same studio functions.
        """
        scripted_llm["script"] = ["First reply.", "Second reply."]
        workspace_root = isolated_paths["tmp_path"] / "workspace"
        workspace_root.mkdir()
        session_dir = isolated_paths["session_dir"]

        async with Studio() as studio:
            # --- editors: scaffold + edit a workspace creature ----------
            creature_dir = _scaffold_creature(studio, workspace_root, "scout")
            assert creature_dir.is_dir()
            assert (creature_dir / "config.yaml").exists()
            # Edit the config through the editor save path (mirrors the
            # frontend creature-editor PUT).
            studio.editors.creatures.save(
                workspace_root / "creatures",
                "scout",
                {
                    "config": {
                        "name": "scout",
                        "version": "1.0",
                        "system_prompt_file": "prompts/system.md",
                        "description": "an integration-test scout",
                    },
                    "prompts": {},
                },
            )

            # Scaffold + edit a workspace module (a tool) so the module
            # catalog has a real entry to browse back. The workspace
            # helper resolves the on-disk path the editor primitives
            # need — the same drive ``api/routes/catalog/modules.py`` uses.
            ws = LocalWorkspace.open(workspace_root)
            scaffolded_mod = ws.scaffold_module("tools", "ping_tool", None)
            module_path = workspace_root / scaffolded_mod["path"]
            assert module_path.exists()
            starter_description = scaffolded_mod["form"]["description"]
            assert starter_description in scaffolded_mod["raw_source"]
            edited_source = scaffolded_mod["raw_source"].replace(
                starter_description, "an integration-test ping tool"
            )
            ws.save_module(
                "tools", "ping_tool", {"mode": "raw", "raw_source": edited_source}
            )
            assert "an integration-test ping tool" in module_path.read_text(
                encoding="utf-8"
            )
            # A simple-mode save round-trips the tool through its codegen
            # ``update_existing`` path (libcst patch in place).
            resaved = ws.save_module(
                "tools",
                "ping_tool",
                {
                    "mode": "simple",
                    "form": {"description": "a re-saved ping tool"},
                    "execute_body": 'return ToolResult(output="pong")',
                },
            )
            assert resaved["name"] == "ping_tool"
            assert "pong" in module_path.read_text(encoding="utf-8")
            # The skill-doc sidecar round-trips next to the module file.
            doc_before = ws.load_module_doc("tools", "ping_tool")
            assert doc_before["exists"] is False
            ws.save_module_doc("tools", "ping_tool", "# ping_tool\nUsage notes.")
            doc_after = ws.load_module_doc("tools", "ping_tool")
            assert doc_after["exists"] is True
            assert doc_after["content"] == "# ping_tool\nUsage notes."
            # Sync the tool into the workspace manifest so the catalog
            # can discover it; the second sync is idempotent (added
            # flips False the second time).
            sync_one = ws.sync_manifest("tools", "ping_tool")
            assert sync_one["ok"] is True
            assert sync_one["added"] is True
            sync_two = ws.sync_manifest("tools", "ping_tool")
            assert sync_two["ok"] is True
            assert sync_two["added"] is False

            # Scaffold a module of EVERY remaining kind — each kind
            # dispatches through its own codegen module (subagent /
            # plugin / trigger / io). Scaffold, load it back (parse_back),
            # then a raw-mode round-trip through ``save_module``.
            for mkind in ("subagents", "plugins", "triggers", "inputs", "outputs"):
                mname = f"{mkind[:-1]}_probe"
                scaffolded_k = ws.scaffold_module(mkind, mname, None)
                kpath = workspace_root / scaffolded_k["path"]
                assert kpath.exists()
                assert scaffolded_k["kind"] == mkind
                # parse_back reads the scaffold's form state.
                reloaded_k = ws.load_module(mkind, mname)
                assert reloaded_k["name"] == mname
                # raw-mode round-trip writes the exact bytes back.
                raw_k = reloaded_k["raw_source"] + "\n# probed\n"
                ws.save_module(mkind, mname, {"mode": "raw", "raw_source": raw_k})
                assert "# probed" in kpath.read_text(encoding="utf-8")
            # A raw save with an empty body is rejected — never a
            # silently-empty file write.
            with pytest.raises(ValueError):
                ws.save_module("tools", "ping_tool", {"mode": "raw", "raw_source": ""})
            # An unknown module kind is a hard ValueError on scaffold.
            with pytest.raises(ValueError):
                ws.scaffold_module("nonsense-kind", "x", None)
            # Scaffolding a duplicate name is a hard FileExistsError.
            with pytest.raises(FileExistsError):
                ws.scaffold_module("tools", "ping_tool", None)

            # --- local project: a starter creature with every kind of
            #     starter module plugged in builds as a real agent --------
            project_root = ensure_local_project()
            assert (
                project_root
                == (isolated_paths["tmp_path"] / "kt-config" / "project").resolve()
            )
            project = LocalWorkspace.open(project_root)
            assert project.summary()["is_project"] is True
            project.scaffold_creature(
                "hand", None, starter="coder", purpose="Integration helper."
            )
            plugged = [
                ("tools", "blank", "echo"),
                ("tools", "workspace_file", "lines"),
                ("plugins", "tool_guard", "guard"),
                ("triggers", "blank", "tick"),
                ("subagents", "blank", "look"),
                ("outputs", "blank", "log"),
                ("inputs", "blank", "inbox"),
            ]
            for mkind, starter, mname in plugged:
                project.scaffold_module(mkind, mname, starter, ["hand"])
                assert project.module_users(mkind, mname) == ["hand"]
            hand_dir = project.creatures_dir / "hand"
            hand_config = project.load_creature("hand")["config"]
            assert {
                "name": "echo",
                "type": "custom",
                "module": "@/modules/tools/echo.py",
                "class": "EchoTool",
            } in hand_config["tools"]
            assert hand_config["input"]["module"] == "@/modules/inputs/inbox.py"
            # The scan sees the project creature under its portable ref.
            scanned = {c["path"] for c in scan_creatures_in_dirs([])}
            assert "@/creatures/hand" in scanned

            agent = await Agent.build(
                str(hand_dir), llm=ScriptedLLM(["ok"]), strict=True
            )
            try:
                tools = set(agent.registry.list_tools())
                assert {"echo", "lines", "read", "bash"} <= tools
                echoed = await agent.registry.get_tool("echo").execute({"text": "hi"})
                assert echoed.output == "hi"
                assert "guard" in {p["name"] for p in agent.plugins.list_plugins()}
                assert "look" in agent.registry.list_subagents()
                assert (
                    type(agent.output_router.named_outputs["log"]).__name__
                    == "LogOutput"
                )
                assert type(agent.input).__name__ == "InboxInput"
                assert len(agent.trigger_manager.list()) == 1
            finally:
                await agent.stop()

            # Unplugging every module leaves a creature that still builds.
            for mkind, _, mname in plugged:
                assert project.unplug_module(mkind, mname, ["hand"]) == ["hand"]
            bare = project.load_creature("hand")["config"]
            assert "input" not in bare and "named_outputs" not in bare["output"]
            agent = await Agent.build(
                str(hand_dir), llm=ScriptedLLM(["ok"]), strict=True
            )
            try:
                assert "echo" not in set(agent.registry.list_tools())
            finally:
                await agent.stop()

            # --- catalog: browse the workspace creature back ------------
            listing = studio.catalog.creatures.list(ws)
            assert [c["name"] for c in listing] == ["scout"]
            assert listing[0]["description"] == "an integration-test scout"
            loaded = studio.catalog.creatures.get(ws, "scout")
            assert loaded["name"] == "scout"
            prompt_text = studio.catalog.creatures.read_prompt(
                ws, "scout", "prompts/system.md"
            )
            assert prompt_text.startswith("# scout")
            # The module catalog surfaces the tool we just scaffolded.
            mod_listing = studio.catalog.modules.list(ws, "tools")
            assert [m["name"] for m in mod_listing] == ["ping_tool"]
            mod_loaded = studio.catalog.modules.get(ws, "tools", "ping_tool")
            assert mod_loaded["name"] == "ping_tool"
            # The catalog surfaces a module of every authored kind.
            for mkind in ("subagents", "plugins", "triggers", "inputs", "outputs"):
                k_listing = studio.catalog.modules.list(ws, mkind)
                assert [m["name"] for m in k_listing] == [f"{mkind[:-1]}_probe"]
                k_loaded = studio.catalog.modules.get(ws, mkind, f"{mkind[:-1]}_probe")
                assert k_loaded["name"] == f"{mkind[:-1]}_probe"
            # The catalog surfaces the skill-doc sidecar we wrote.
            cat_doc = studio.catalog.modules.doc(ws, "tools", "ping_tool")
            assert cat_doc["exists"] is True
            assert cat_doc["content"] == "# ping_tool\nUsage notes."
            # introspect: builtin schemas for each module kind expose
            # the curated param surface the editor's option form renders.
            sub_schema = studio.catalog.introspect.builtin_schema("subagents")
            assert {"max_turns", "timeout", "can_modify"} <= {
                p["name"] for p in sub_schema["params"]
            }
            plug_schema = studio.catalog.introspect.plugin_schema("permgate")
            assert "gated_tools" in plug_schema["schema"]
            # introspect: a custom-schema AST-parse of the workspace tool
            # we authored — picks up the BaseTool subclass __init__.
            tool_src = (workspace_root / scaffolded_mod["path"]).read_text(
                encoding="utf-8"
            )
            custom = studio.catalog.introspect.custom_schema(tool_src, None)
            assert "params" in custom and "warnings" in custom
            # A syntactically broken source surfaces a syntax_error
            # warning rather than raising.
            broken = studio.catalog.introspect.custom_schema("def broke(\n", None)
            assert [w["code"] for w in broken["warnings"]] == ["syntax_error"]

            # --- sessions: start a session from that creature -----------
            # The scaffold carries the default ``cli`` input; host stdin has a line.
            console_line = "typed at the server console\n"
            console = io.StringIO(console_line)
            monkeypatch.setattr(sys, "stdin", console)
            config_file = creature_dir / "config.yaml"
            creature_data = yaml.safe_load(config_file.read_text())
            creature_data.setdefault("tools", []).append(
                {"name": "web_search", "need_content": False}
            )
            creature_data["plugins"] = [
                {
                    "name": "budget",
                    "enabled": False,
                    "options": {"turn_budget": [20, 40]},
                }
            ]
            config_file.write_text(yaml.safe_dump(creature_data))
            with pytest.raises(ValueError, match="numeric"):
                patch_defaults("plugin", "budget", {"turn_budget": {"hard": "abc"}})
            patch_defaults(
                "tool", "web_search", {"fallback": "duckduckgo", "need_content": True}
            )
            patch_defaults("plugin", "budget", {"walltime_budget": {"hard": 300}})
            project_root = (isolated_paths["tmp_path"] / "repo-x").resolve()
            app_dir = project_root / "app"
            app_dir.mkdir(parents=True)
            session = await studio.sessions.start_creature(
                str(creature_dir), pwd=str(app_dir)
            )
            initialized = studio.sessions.find_creature(
                session.session_id, "scout"
            ).agent
            assert (
                initialized.tool_options.get("web_search")["fallback"] == "duckduckgo"
            )
            assert initialized.tool_options.get("web_search")["need_content"] is False
            assert initialized.plugins.get_plugin("budget").get_options()[
                "turn_budget"
            ] == [20, 40]
            assert not initialized.plugins.is_enabled("budget")
            initialized.tool_options.set("web_search", {"need_content": True})
            patch_defaults(
                "tool", "web_search", {"fallback": "none", "need_content": False}
            )
            assert (
                initialized.tool_options.get("web_search")["fallback"] == "duckduckgo"
            )
            assert initialized.tool_options.get("web_search")["need_content"] is True
            assert session.name == "scout"
            assert len(session.creatures) == 1
            creature_id = session.creatures[0]["creature_id"]
            session_id = session.session_id
            # The session lists like any other active session.
            active = studio.sessions.list()
            assert [s.session_id for s in active] == [session_id]
            assert active[0].creatures == 1

            # --- sessions.chat: stream two turns ------------------------
            out = await _drain_chat(studio, session_id, creature_id, "ping one")
            assert out == "First reply."
            out2 = await _drain_chat(studio, session_id, creature_id, "ping two")
            assert out2 == "Second reply."
            history = await studio.sessions.chat.history(session_id, creature_id)
            # The user message + assistant reply are both in the
            # conversation snapshot the chat history endpoint returns
            # (index 0 is the system prompt).
            roles = [m["role"] for m in history["messages"]]
            assert "user" in roles
            user_msgs = [
                m["content"] for m in history["messages"] if m["role"] == "user"
            ]
            assert user_msgs == ["ping one", "ping two"]
            assert console.read() == console_line
            assert history["messages"][-1]["role"] == "assistant"
            assert "Second reply." in history["messages"][-1]["content"]
            assert any(e["type"] == "user_input" for e in history["events"])
            assert history["is_processing"] is False
            # Canonical user turns are branch 1 before any regenerate/edit fork.
            branches = await studio.sessions.chat.branches(session_id, creature_id)
            assert [row["turn_index"] for row in branches] == [1, 2]
            assert [row["selected"] for row in branches] == [1, 1]
            assert all(row["branches"][0]["branch_id"] == 1 for row in branches)

            # --- sessions.state: read-only runtime surface --------------
            # The system prompt carries the workspace creature's seeded
            # personality line.
            sysprompt = studio.sessions.state.system_prompt(session_id, creature_id)
            assert "scout test creature" in sysprompt["text"]
            # A scaffolded creature has no triggers declared.
            assert studio.sessions.state.triggers(session_id, creature_id) == []
            # env reports a working dir + a credential-redacted env map.
            env = studio.sessions.state.env(session_id, creature_id)
            assert env["pwd"]
            assert not any("secret" in k.lower() for k in env["env"])
            # working_dir read agrees with the env pwd.
            assert studio.sessions.state.working_dir(session_id, creature_id) == (
                env["pwd"]
            )
            # No provider-native tools on a bare scaffolded creature.
            assert (
                studio.sessions.model.native_tool_options(session_id, creature_id) == {}
            )

            # --- sessions.ctl: jobs + interrupt are idle no-ops ---------
            assert await studio.sessions.ctl.list_jobs(session_id, creature_id) == []
            # Interrupt on an idle creature is a clean no-op.
            await studio.sessions.ctl.interrupt(session_id, creature_id)
            assert (
                await studio.sessions.ctl.cancel_job(
                    session_id, creature_id, "no-such-job"
                )
                is False
            )

            # --- persistence.projects: the running session's folder is a
            # found project before anything is saved.
            live_projects = studio.persistence.projects.list()
            assert [
                (p["path"], p["saved"], p["running_count"])
                for p in live_projects["projects"]
            ] == [(str(app_dir), False, 1)]

            # Stop the session — flushes + closes the .kohakutr file.
            await studio.sessions.stop(session_id)

        # The session file landed on disk under KT_SESSION_DIR.
        saved_files = sorted(p.name for p in session_dir.glob("*.kohakutr"))
        assert len(saved_files) == 1
        saved_stem = saved_files[0].split(".kohakutr")[0]

        async with Studio() as studio:
            # --- persistence.list: the saved session is indexed --------
            # max_age=0.0 forces a rebuild — the index is a module global
            # that may be stale from an earlier test.
            saved = studio.persistence.list(refresh=True)
            entry = next(e for e in saved if e["name"] == saved_stem)
            assert entry["config_type"] == "agent"
            assert entry["agents"] == ["scout"]
            assert entry["preview"] == "ping one"

            saved_path = studio.persistence.resolve_path(saved_stem)
            assert saved_path is not None and saved_path.exists()

            # --- persistence.viewer: read the saved session's panes ----
            store = SessionStore(saved_path)
            try:
                tree = studio.persistence.viewer.tree(store, saved_stem)
                # No fork lineage yet — exactly one node, the session
                # itself, and no edges.
                assert [n["id"] for n in tree["nodes"]] == [tree["session_id"]]
                assert tree["edges"] == []

                summary = studio.persistence.viewer.summary(store, saved_stem, None)
                scoped_summary = studio.persistence.viewer.summary(
                    store, saved_stem, "scout"
                )
                # Only the summary of the whole session has these apart.
                for part in ("subagents", "side_conversations"):
                    assert summary["totals"].pop(part)["tokens"]["prompt"] == 0
                assert scoped_summary["totals"] == summary["totals"]
                assert scoped_summary["error_turns"] == summary["error_turns"]
                assert scoped_summary["compact_turns"] == summary["compact_turns"]
                assert summary["agents"] == ["scout"]
                assert summary["config_type"] == "agent"
                assert summary["totals"]["turns"] == 2

                turns = studio.persistence.viewer.turns(
                    store,
                    saved_stem,
                    agent=None,
                    from_turn=None,
                    to_turn=None,
                    limit=50,
                    offset=0,
                )
                assert turns["total"] == 2
                assert turns["agent"] == "scout"
                # A turn-range filter narrows to exactly the first turn.
                turns_first = studio.persistence.viewer.turns(
                    store,
                    saved_stem,
                    agent="scout",
                    from_turn=1,
                    to_turn=1,
                    limit=50,
                    offset=0,
                )
                assert [t["turn_index"] for t in turns_first["turns"]] == [1]
                # An offset past the end yields an empty page, total intact.
                turns_past = studio.persistence.viewer.turns(
                    store,
                    saved_stem,
                    agent=None,
                    from_turn=None,
                    to_turn=None,
                    limit=50,
                    offset=99,
                )
                assert turns_past["turns"] == []
                assert turns_past["total"] == 2

                events = studio.persistence.viewer.events(
                    store,
                    saved_stem,
                    agent=None,
                    turn_index=None,
                    types=None,
                    from_ts=None,
                    to_ts=None,
                    limit=200,
                    cursor=None,
                )
                assert events["agent"] == "scout"
                event_types = {e["type"] for e in events["events"]}
                assert "user_input" in event_types
                assert "text_chunk" in event_types
                event_reads = []
                original_read = KVault.get_many

                def read_event_values(table, keys, *args, **kwargs):
                    if table is store.events.raw.raw:
                        event_reads.extend(keys)
                    return original_read(table, keys, *args, **kwargs)

                with monkeypatch.context() as counters:
                    counters.setattr(vault_io, "READ_CHUNK", 1)
                    counters.setattr(KVault, "get_many", read_event_values)
                    cursor = None
                    for index in range(2):
                        event_reads.clear()
                        page = studio.persistence.viewer.events(
                            store,
                            saved_stem,
                            agent="scout",
                            turn_index=None,
                            types=None,
                            from_ts=None,
                            to_ts=None,
                            limit=1,
                            cursor=cursor,
                        )
                        assert page["events"] == events["events"][index : index + 1]
                        cursor = events["events"][index]["event_id"]
                        assert page["next_cursor"] == cursor
                        assert len(event_reads) == index + 1
                # Filtering events by type narrows the result set to
                # exactly the requested kind.
                only_inputs = studio.persistence.viewer.events(
                    store,
                    saved_stem,
                    agent=None,
                    turn_index=None,
                    types="user_input",
                    from_ts=None,
                    to_ts=None,
                    limit=200,
                    cursor=None,
                )
                assert {e["type"] for e in only_inputs["events"]} == {"user_input"}
                assert len(only_inputs["events"]) == 2
                # Filtering by turn_index narrows to a single turn's
                # events — turn 1 carries exactly one user_input.
                turn1_inputs = studio.persistence.viewer.events(
                    store,
                    saved_stem,
                    agent="scout",
                    turn_index=1,
                    types="user_input",
                    from_ts=None,
                    to_ts=None,
                    limit=200,
                    cursor=None,
                )
                assert len(turn1_inputs["events"]) == 1
                assert turn1_inputs["events"][0]["turn_index"] == 1

                # --- persistence.viewer.export: a markdown transcript ---
                content_type, body = studio.persistence.viewer.export(
                    store, saved_stem, "md", None
                )
                assert content_type == "text/markdown; charset=utf-8"
                assert "ping one" in body
                assert "Second reply." in body
                # jsonl export is one event per line.
                ct_jsonl, jsonl_body = studio.persistence.viewer.export(
                    store, saved_stem, "jsonl", None
                )
                assert ct_jsonl == "application/jsonl; charset=utf-8"
                assert jsonl_body.strip().count("\n") >= 1
                # html export wraps the same transcript in a document.
                ct_html, html_body = studio.persistence.viewer.export(
                    store, saved_stem, "html", None
                )
                assert ct_html == "text/html; charset=utf-8"
                assert "ping one" in html_body
                assert "<!doctype html>" in html_body.lower()
                # An agent-scoped export still renders the recorded turns.
                ct_agent, agent_body = studio.persistence.viewer.export(
                    store, saved_stem, "md", "scout"
                )
                assert ct_agent == "text/markdown; charset=utf-8"
                assert "ping one" in agent_body
                # An unsupported export format is a hard typed error
                # (mapped to 400 at the api adapter), never a
                # silently-empty body.
                with pytest.raises(InvalidRequestError):
                    studio.persistence.viewer.export(store, saved_stem, "pdf", None)
            finally:
                store.close(update_status=False)

            # --- persistence.resume: adopt the saved session -----------
            expected_saved = {
                row["filename"] for row in studio.persistence.list(search="scout")
            }
            assert saved_path.name in expected_saved
            close_session_index()
            resumed = await studio.persistence.resume(saved_path)
            assert {
                row["filename"] for row in studio.persistence.list(search="scout")
            } == expected_saved
            assert len(resumed.creatures) == 1
            resumed_cid = resumed.creatures[0]["creature_id"]
            resumed_agent = studio.sessions.find_creature(
                resumed.session_id, resumed_cid
            ).agent
            assert (
                resumed_agent.tool_options.get("web_search")["fallback"] == "duckduckgo"
            )
            assert resumed_agent.tool_options.get("web_search")["need_content"] is True
            assert resumed_agent.plugins.get_plugin("budget").get_options()[
                "walltime_budget"
            ] == {"hard": 300}
            assert resumed_agent.plugins.get_plugin("budget").get_options()[
                "turn_budget"
            ] == [20, 40]
            assert not resumed_agent.plugins.is_enabled("budget")
            resumed_history = await studio.sessions.chat.history(
                resumed.session_id, resumed_cid
            )
            # The resumed conversation carries the original turn forward.
            assert any(
                "First reply." in (m.get("content") or "")
                for m in resumed_history["messages"]
                if m["role"] == "assistant"
            )
            await studio.sessions.stop(resumed.session_id)

            # --- persistence.fork: branch the saved session ------------
            fork_store = SessionStore(saved_path)
            try:
                events_all = [evt for _k, evt in fork_store.get_all_events()]
                # Fork at the user_message event so a drop_trailing fork
                # is structurally valid.
                user_msg_evt = next(
                    e for e in events_all if e["type"] == "user_message"
                )
                fork_point = user_msg_evt["event_id"]
            finally:
                fork_store.close(update_status=False)

            fork_result = await studio.persistence.fork(
                saved_path,
                at_event_id=fork_point,
                mutate_kind="drop_trailing",
                mutate_args=None,
                name="branch-a",
            )
            assert fork_result["fork_point"] == fork_point
            fork_path = Path(fork_result["path"])
            assert fork_path.exists()
            assert "branch-a" in fork_path.name
            # The fork is a distinct session id from its parent.
            assert fork_result["session_id"] != saved_stem

            # --- persistence.history: per-target read-only history ------
            index = studio.persistence.history_index(saved_path)
            assert index["session_name"] == saved_stem
            assert "scout" in index["targets"]
            assert index["viewer_agents"] == ["scout"]
            scout_history = studio.persistence.history(saved_path, "scout")
            assert scout_history["session_name"] == saved_stem
            assert scout_history["meta"]["agents"] == ["scout"]
            # An unknown target is a hard typed NotFound (mapped to 404
            # at the api adapter), never a fake-empty payload.
            with pytest.raises(NotFoundError):
                studio.persistence.history(saved_path, "no-such-target")

            # --- persistence.viewer.diff: parent vs fork ---------------
            # The fork dropped the trailing turn, so the diff is a
            # structured comparison sliced to the one agent on each side.
            diff = studio.persistence.viewer.diff(saved_path, fork_path, agent=None)
            assert diff["a"]["agent"] == "scout"
            assert diff["b"]["agent"] == "scout"
            # Parent has every message the fork has plus more.
            assert diff["a"]["total_messages"] >= diff["b"]["total_messages"]
            # An explicit agent slice produces the same scout-vs-scout
            # comparison as the auto-resolved one.
            diff_scoped = studio.persistence.viewer.diff(
                saved_path, fork_path, agent="scout"
            )
            assert diff_scoped["a"]["agent"] == "scout"
            assert diff_scoped["b"]["agent"] == "scout"
            assert (
                diff_scoped["a"]["total_messages"] >= diff_scoped["b"]["total_messages"]
            )

            fork_history_before = studio.persistence.history(fork_path, "scout")
            attached = "scout:attached:review:0"
            discovery_store = SessionStore(fork_path)
            try:
                discovery_store.append_event(
                    attached, "user_input", {"content": "review the fork"}
                )
                discovery_store.set_viewer_default_agent(attached)
                viewer_summary = studio.persistence.viewer.summary(
                    discovery_store, fork_path.stem
                )
                first_turns = studio.persistence.viewer.turns(
                    discovery_store,
                    fork_path.stem,
                    agent=None,
                    from_turn=None,
                    to_turn=None,
                    limit=1,
                    offset=0,
                )
            finally:
                discovery_store.close(update_status=False)
            fork_index = studio.persistence.history_index(fork_path)
            assert fork_index["viewer_agents"] == [attached, "scout"]
            assert fork_index["targets"] == ["scout"]
            assert fork_index["meta"]["agents"] == ["scout"]
            assert viewer_summary["agents"] == fork_index["viewer_agents"]
            assert first_turns["agent"] == attached
            with pytest.raises(NotFoundError):
                studio.persistence.history(fork_path, attached)
            fork_history_after = studio.persistence.history(fork_path, "scout")
            assert fork_history_after["messages"] == fork_history_before["messages"]
            assert fork_history_after["events"] == fork_history_before["events"]

            # --- persistence.list sees both sessions now ----------------
            fork_stem = fork_path.name.split(".kohakutr")[0]
            both = studio.persistence.list(refresh=True)
            assert {saved_stem, fork_stem} <= {e["name"] for e in both}

            # --- persistence.projects: group, save, filter, forget ------
            projects_ns = studio.persistence.projects
            app_id = project_id("", normalize_path(str(app_dir), "")[1])
            found = projects_ns.list()
            assert [
                (p["id"], p["saved"], p["session_count"], p["running_count"])
                for p in found["projects"]
            ] == [(app_id, False, 2, 0)]
            assert found["unassigned"]["session_count"] == 0
            # Saving the parent folds the app sessions into it (deepest wins).
            parent = projects_ns.add(str(project_root) + "/", name="Repo X")
            assert (parent["path"], parent["session_count"]) == (str(project_root), 2)
            assert [p["id"] for p in projects_ns.list()["projects"]] == [parent["id"]]
            pinned = projects_ns.update(parent["id"], pinned=True)
            assert (pinned["pinned"], pinned["name"]) == (True, "Repo X")
            in_project = studio.persistence.list(project=parent["id"])
            assert {e["name"] for e in in_project} == {saved_stem, fork_stem}
            assert {e["project"]["name"] for e in in_project} == {"Repo X"}
            assert studio.persistence.list(project="none") == []
            projects_ns.update(parent["id"], hidden=True)
            assert projects_ns.list()["projects"] == []
            hidden = projects_ns.list(include_hidden=True)["projects"]
            assert [(p["id"], p["hidden"]) for p in hidden] == [(parent["id"], True)]
            # Forgetting removes the record only: the folder is found again.
            assert projects_ns.forget(parent["id"])["status"] == "forgotten"
            again = projects_ns.list()["projects"]
            assert [(p["id"], p["saved"], p["session_count"]) for p in again] == [
                (app_id, False, 2)
            ]
            assert {e["project"]["id"] for e in studio.persistence.list()} == {app_id}
            with pytest.raises(NotFoundError):
                projects_ns.forget(parent["id"])
            with pytest.raises(InvalidRequestError):
                projects_ns.add(str(project_root / "missing"))

            # --- sessions.search_history: FTS over the saved session ----
            # The session is not live in this engine, so the search
            # opens the .kohakutr off disk. ``ping one`` was a recorded
            # user_input — an FTS query for it must hit.
            mem = await studio.sessions.search_history(
                saved_stem, "ping", mode="fts", k=10, agent=None
            )
            assert mem["query"] == "ping"
            assert mem["mode"] == "fts"
            assert mem["session_name"] == saved_stem
            assert mem["count"] >= 1
            # ``auto`` resolves the deterministic embedder and exercises
            # hybrid search; its FTS side still finds the recorded turn.
            mem_auto = await studio.sessions.search_history(
                saved_path,  # a direct .kohakutr path works too
                "ping",
                mode="auto",
                k=5,
                agent=None,
            )
            assert mem_auto["mode"] == "auto"
            assert mem_auto["k"] == 5
            assert mem_auto["count"] >= 1
            # An agent-scoped search narrows to the named creature; every
            # hit is attributed to ``scout``.
            mem_scoped = await studio.sessions.search_history(
                saved_stem,
                "ping",
                mode="fts",
                k=10,
                agent="scout",
            )
            assert all(r["agent"] == "scout" for r in mem_scoped["results"])
            # A query with no matches is a clean empty result, not an error.
            mem_miss = await studio.sessions.search_history(
                saved_stem,
                "zzz-no-such-token-zzz",
                mode="fts",
                k=10,
                agent=None,
            )
            assert mem_miss["count"] == 0
            assert mem_miss["results"] == []
            # A MISSING session is a typed NotFound raised BEFORE any
            # file is opened — and never mints a junk .kohakutr in the
            # session dir as a lookup side effect.
            before = sorted(isolated_paths["session_dir"].glob("*.kohakutr*"))
            with pytest.raises(SessionNotFoundError):
                await studio.sessions.search_history("no-such-session", "x")
            assert sorted(isolated_paths["session_dir"].glob("*.kohakutr*")) == before

            image_path = isolated_paths["tmp_path"] / "resume-image.png"
            Image.new("RGB", (2, 2), "blue").save(image_path)
            scripted_llm["script"] = ["Image recorded."]
            media_session = await studio.persistence.resume(saved_path)
            media_cid = media_session.creatures[0]["creature_id"]
            await studio.engine.start(media_cid)
            assert (
                await _drain_chat(
                    studio,
                    media_session.session_id,
                    media_cid,
                    [
                        {"type": "text", "text": "Inspect this saved image."},
                        {
                            "type": "image_url",
                            "image_url": {"url": image_path.as_uri()},
                        },
                    ],
                )
            ) == "Image recorded."
            await studio.sessions.stop(media_session.session_id)
            image_path.unlink()

            with pytest.raises(MissingResumeImagesError) as blocked:
                await studio.persistence.resume(saved_path, missing_images="error")
            report = blocked.value.report
            assert report.detail()["files"] == report.detail()["repairable"] == 1
            with pytest.raises(MissingResumeImagesError):
                await Studio.resume(
                    saved_path,
                    missing_images="error",
                    image_repair_confirmation="stale-confirmation",
                )
            assert inspect_resume_images(saved_path) == report

            scripted_llm["script"] = ["Continued after image repair."]
            async with await Studio.resume(
                saved_path,
                missing_images="error",
                image_repair_confirmation=report.confirmation,
            ) as repaired:
                (repaired_listing,) = repaired.sessions.list()
                repaired_session = repaired.sessions.get(repaired_listing.session_id)
                repaired_cid = repaired_session.creatures[0]["creature_id"]
                await repaired.engine.start(repaired_cid)
                assert (
                    await _drain_chat(
                        repaired,
                        repaired_session.session_id,
                        repaired_cid,
                        "Continue after repairing the image.",
                    )
                ) == "Continued after image repair."
                repaired_history = await repaired.sessions.chat.history(
                    repaired_session.session_id, repaired_cid
                )
                assert "Historical image unavailable" in str(
                    repaired_history["messages"]
                )
            assert inspect_resume_images(saved_path).issues == ()

    @pytest.mark.timeout(120)
    async def test_server_restart_restores_live_sessions(
        self, scripted_llm, isolated_paths, monkeypatch
    ):
        """A clean server stop, then a new boot that restores what was running:

        sessions.start_creature x3 + start_terrarium -> one turn, one user
        stop, one creature stopped, one creature mid-turn -> engine shutdown
        (run records frozen) -> a new boot restores the live list: idle
        sessions run, the stopped creature stays stopped, the cut-off
        creature is told to keep working; the user-stopped session stays
        stopped.
        """
        scripted_llm["script"] = [
            ScriptEntry("Quick answer.", match="quick question"),
            ScriptEntry("Long work. " * 200, match="long task", delay_per_chunk=0.05),
            ScriptEntry(
                "[/bash]\n@@run_in_background=true\n"
                f'"{Path(sys.executable).as_posix()}" -c "import time; time.sleep(60)"'
                "\n[bash/]",
                match="start the sleeper",
            ),
            ScriptEntry("Rerunning the sleeper.", match="were killed"),
            ScriptEntry("Continuing the task.", match="runs you, restarted"),
            "OK",
        ]
        workspace_root = isolated_paths["tmp_path"] / "workspace"
        workspace_root.mkdir()
        recipe = workspace_root / "pair.yaml"

        async with Studio() as studio:
            creature_dir = _scaffold_creature(studio, workspace_root, "probe")
            rel = Path(creature_dir).resolve().as_posix()
            recipe.write_text(
                "terrarium:\n  name: pair\n  creatures:\n"
                f"    - {{ name: gamma, base_config: '{rel}' }}\n"
                f"    - {{ name: delta, base_config: '{rel}' }}\n",
                encoding="utf-8",
            )
            alpha = await studio.sessions.start_creature(
                str(creature_dir), name="alpha"
            )
            alpha_cid = alpha.creatures[0]["creature_id"]
            assert (
                await _drain_chat(studio, alpha.session_id, alpha_cid, "quick question")
                == "Quick answer."
            )

            gone = await studio.sessions.start_creature(str(creature_dir), name="gone")
            gone_store = studio.engine._session_stores[gone.session_id]
            gone_path = str(gone_store.path)
            await studio.sessions.stop(gone.session_id)
            assert live_sessions().get(gone_path) is None

            doomed = await studio.sessions.start_creature(
                str(creature_dir), name="doomed"
            )
            doomed_path = str(studio.engine._session_stores[doomed.session_id].path)

            # A closed team of the same recipe is open again beside the new one.
            early = await studio.sessions.start_terrarium(str(recipe), name="early")
            early_sid = early.session_id
            early_path = str(studio.engine._session_stores[early_sid].path)
            await studio.sessions.stop(early_sid)
            pair = await studio.sessions.start_terrarium(str(recipe), name="pair-run")
            early = await studio.persistence.resume(early_path)
            teams = {
                sid: set(studio.engine.get_graph(sid).creature_ids)
                for sid in (early_sid, pair.session_id)
            }
            assert teams[early_sid] == {"gamma_2", "delta_2"}
            delta = next(c for c in pair.creatures if c["name"] == "delta")
            await studio.service.stop_creature(delta["creature_id"])

            # epsilon's turn ends with a background job still running.
            jobber_dir = workspace_root / "creatures" / "jobber"
            jobber_dir.mkdir(parents=True)
            (jobber_dir / "config.yaml").write_text(
                "name: jobber\nsystem_prompt: You run jobs.\ntool_format: bracket\n"
                "tools:\n  - name: bash\n    type: builtin\n",
                encoding="utf-8",
            )
            epsilon = await studio.sessions.start_creature(
                str(jobber_dir), name="epsilon"
            )
            epsilon_cid = epsilon.creatures[0]["creature_id"]
            epsilon_store = studio.engine._session_stores[epsilon.session_id]
            await _drain_chat(
                studio, epsilon.session_id, epsilon_cid, "start the sleeper"
            )
            for _ in range(600):
                calls = [
                    e
                    for e in epsilon_store.get_events("epsilon")
                    if e.get("type") == "tool_call" and e.get("name") == "bash"
                ]
                if calls:
                    break
                await asyncio.sleep(0.05)
            assert calls, "the background bash job never started"
            sleeper_job = calls[0]["call_id"]

            beta = await studio.sessions.start_creature(str(creature_dir), name="beta")
            beta_cid = beta.creatures[0]["creature_id"]
            beta_store = studio.engine._session_stores[beta.session_id]
            chat_task = asyncio.create_task(
                _drain_chat(studio, beta.session_id, beta_cid, "long task")
            )
            for _ in range(600):
                record = run_state.read_run(beta_store, "beta")
                if record and record["state"] == run_state.STARTED:
                    break
                await asyncio.sleep(0.05)
            assert run_state.read_run(beta_store, "beta")["state"] == run_state.STARTED

            rows = {Path(r["path"]).name for r in live_sessions().rows()}
            assert Path(gone_path).name not in rows
            assert len(rows) == 6
            assert run_state.read_lifecycle(beta_store)["live"] is True
            alpha_store = studio.engine._session_stores[alpha.session_id]
            alpha_path = str(alpha_store.path)
            beta_path = str(beta_store.path)
        chat_task.cancel()
        await asyncio.gather(chat_task, return_exceptions=True)

        # The shutdown froze the records: beta is still mid-turn, delta stopped.
        for path, agent, state in (
            (beta_path, "beta", run_state.STARTED),
            (alpha_path, "alpha", run_state.IDLE),
        ):
            store = SessionStore.open_readonly(Path(path))
            try:
                assert run_state.read_run(store, agent)["state"] == state
                assert (
                    run_state.read_lifecycle(store)["stop_reason"]
                    == run_state.STOP_SHUTDOWN
                )
            finally:
                store.close(update_status=False)
        gone_ro = SessionStore.open_readonly(Path(gone_path))
        try:
            assert (
                run_state.stop_reason(run_state.read_lifecycle(gone_ro))
                == run_state.STOP_USER
            )
            # Stopping the session is not the user stopping its creature.
            assert run_state.classify(run_state.read_run(gone_ro, "gone")) == "idle"
        finally:
            gone_ro.close(update_status=False)

        # A session file deleted while the server was down drops out of the list.
        for leftover in Path(doomed_path).parent.glob(Path(doomed_path).name + "*"):
            leftover.unlink()

        monkeypatch.setattr(run_state, "BOOT_ID", "next-boot")
        async with Studio() as studio:
            outcomes = await restore_live_sessions(lambda _dir: studio.service)
            missing = [o for o in outcomes if o["status"] == "missing"]
            assert [Path(o["path"]).name for o in missing] == [Path(doomed_path).name]
            outcomes = [o for o in outcomes if o["status"] != "missing"]
            assert [o["status"] for o in outcomes] == ["restored"] * 5
            assert [r["claimed_by"] for r in live_sessions().rows()] == [
                "next-boot"
            ] * 5
            by_session = {o["session_id"]: o for o in outcomes}
            names = {s.session_id: s.name for s in studio.sessions.list()}
            by_name = {names[sid]: o for sid, o in by_session.items()}
            assert (by_name["alpha"]["stopped"], by_name["alpha"]["interrupted"]) == (
                [],
                [],
            )
            assert (by_name["beta"]["stopped"], by_name["beta"]["interrupted"]) == (
                [],
                ["beta"],
            )
            pair_name = next(
                n for n in by_name if n not in ("alpha", "beta", "epsilon", "early")
            )
            assert pair_name == "pair-run"

            # The graceful shutdown cancelled epsilon's background job; epsilon
            # is told so once, and the job is not reported on a later restore.
            assert by_name["epsilon"]["interrupted"] == []
            assert by_name["epsilon"]["killed"] == {
                "epsilon": [{"job_id": sleeper_job, "kind": "tool", "name": "bash"}]
            }
            assert by_name["alpha"]["killed"] == {}
            epsilon_sid = by_name["epsilon"]["session_id"]
            epsilon_cid2 = studio.sessions.get(epsilon_sid).creatures[0]["creature_id"]
            for _ in range(600):
                history = await studio.sessions.chat.history(epsilon_sid, epsilon_cid2)
                replies = [
                    m["content"]
                    for m in history["messages"]
                    if m["role"] == "assistant"
                ]
                if replies and replies[-1] == "Rerunning the sleeper.":
                    break
                await asyncio.sleep(0.05)
            # Told beside the message, so that it stands in the log and not in the chat.
            nudges = [
                str(e)
                for e in history["events"]
                if e["type"] == "slip" and "were killed" in str(e)
            ]
            assert len(nudges) == 1
            assert "tool `bash` (command=" in nudges[0]
            assert f"), job {sleeper_job}, started" in nudges[0]
            assert replies[-1] == "Rerunning the sleeper."
            epsilon_store2 = studio.engine._session_stores[epsilon_sid]
            assert job_reaper.reaped_ids(epsilon_store2, "epsilon") == {sleeper_job}
            assert (
                by_name[pair_name]["stopped"],
                by_name[pair_name]["interrupted"],
            ) == (["delta"], [])
            assert "gone" not in set(names.values())

            # History rows carry the persisted name, the first-turn summary,
            # the latest exchange and why each session is not running.
            rows = {
                Path(r["filename"]).name: r
                for r in studio.persistence.list(refresh=True)
            }
            alpha_row = rows[Path(alpha_path).name]
            assert (
                alpha_row["title"],
                alpha_row["summary"],
                alpha_row["summary_source"],
            ) == (
                "alpha",
                "quick question",
                "heuristic",
            )
            assert (
                alpha_row["last_user"],
                alpha_row["last_reply"],
                alpha_row["turn_count"],
            ) == (
                "quick question",
                "Quick answer.",
                1,
            )
            assert alpha_row["stop_reason"] is None
            assert rows[Path(gone_path).name]["stop_reason"] == run_state.STOP_USER
            assert rows[Path(gone_path).name]["title"] == "gone"
            assert any(r["title"] == "pair-run" for r in rows.values())
            gone_store = SessionStore(Path(gone_path))
            try:
                quoted = studio.persistence.viewer.exchanges(
                    gone_store, Path(gone_path).stem
                )
                assert (
                    quoted["title"],
                    quoted["exchanges"],
                    quoted["stop_reason"],
                ) == ("gone", [], "user")
                for typed, kept in (("Typed", "Typed"), ("  ", None)):
                    written = await studio.persistence.set_summary(gone_store, typed)
                    assert written.get("text") == kept
                written = await studio.persistence.set_summary(
                    gone_store, "Abandoned probe"
                )
                assert written["source"] == "user"
            finally:
                gone_store.close(update_status=False)
            found = studio.persistence.list(search="abandoned")
            assert [Path(r["filename"]).name for r in found] == [Path(gone_path).name]

            # A session the user stopped comes back running when resumed; a
            # creature stopped on its own inside it stays stopped.
            # Two who resume it get the one session, and both hear how far it is.
            # The second is slow: it looks at the file until the first is past its start.
            under_way, looks = threading.Event(), []

            def look(*args):
                looks.append(args)
                assert len(looks) == 1 or under_way.wait(30)
                return cut_short(*args)

            def hear(steps, *step):
                steps.append(step)
                if step[0] == "loading":
                    under_way.set()

            async def resumed_by(steps):
                with progress_sink(partial(hear, steps)):
                    return await studio.persistence.resume(gone_path)

            heard = ([], [])
            with monkeypatch.context() as patch:
                patch.setattr(_persistence_resume_mod, "cut_short", look)
                back, same = await asyncio.gather(*map(resumed_by, heard))
            assert back.session_id == same.session_id
            for steps in heard:
                assert list(dict.fromkeys(step[0] for step in steps)) == [
                    "opening",
                    "loading",
                ]
                counts = [done for _, done, _ in steps if done is not None]
                assert counts == sorted(set(counts))
                assert len(counts) > 1 and counts[-1] == steps[-1][2]
            back_cid = back.creatures[0]["creature_id"]
            assert studio.engine.get_creature(back_cid).is_running is True
            await studio.service.stop_creature(back_cid)
            await studio.sessions.stop(back.session_id)
            again = await studio.persistence.resume(gone_path)
            again_cid = again.creatures[0]["creature_id"]
            assert studio.engine.get_creature(again_cid).is_running is False
            # Starting it by hand is remembered, even with no turn run since.
            await studio.service.start_creature(again_cid)
            assert studio.engine.get_creature(again_cid).is_running is True
            await studio.sessions.stop(again.session_id)
            started = await studio.persistence.resume(gone_path)
            started_cid = started.creatures[0]["creature_id"]
            assert studio.engine.get_creature(started_cid).is_running is True
            await studio.sessions.stop(started.session_id)

            for sid, team in teams.items():
                assert studio.engine.get_graph(sid).creature_ids == team
            pair_sid = by_name[pair_name]["session_id"]
            running = {
                studio.engine.get_creature(cid)
                .name: studio.engine.get_creature(cid)
                .is_running
                for g in studio.engine.list_graphs()
                if g.graph_id == pair_sid
                for cid in g.creature_ids
            }
            assert running == {"gamma": True, "delta": False}
            # A recipe without ``root:`` must not claim a root after restore.
            assert studio.sessions.get(pair_sid).has_root is False

            beta_sid = by_name["beta"]["session_id"]
            beta_cid2 = studio.sessions.get(beta_sid).creatures[0]["creature_id"]
            for _ in range(600):
                history = await studio.sessions.chat.history(beta_sid, beta_cid2)
                users = [
                    m["content"] for m in history["messages"] if m["role"] == "user"
                ]
                replies = [
                    m["content"]
                    for m in history["messages"]
                    if m["role"] == "assistant"
                ]
                if replies and replies[-1] == "Continuing the task.":
                    break
                await asyncio.sleep(0.05)
            assert users == ["long task", CONTINUE_NUDGE]
            assert replies[-1] == "Continuing the task."

            alpha_sid = by_name["alpha"]["session_id"]
            alpha_cid2 = studio.sessions.get(alpha_sid).creatures[0]["creature_id"]
            assert (
                await _drain_chat(studio, alpha_sid, alpha_cid2, "quick question")
                == "Quick answer."
            )
            # Rows restored by this boot are skipped by a second pass.
            assert await restore_live_sessions(lambda _dir: studio.service) == []

    @pytest.mark.timeout(120)
    async def test_runtime_session_mutation(
        self, scripted_llm, isolated_paths, monkeypatch
    ):
        """Drive the per-creature runtime mutation surface end-to-end.

        sessions.start_creature
            -> chat one turn
            -> sessions.state.patch_scratchpad mutates + reads back
            -> identity.keys.set + identity.llm.save_profile, then
               sessions.model.switch flips the creature's live model
            -> sessions.plugins.toggle flips a plugin on and back off
            -> sessions.command.execute runs a slash command
            -> attach.policies_for_creature / _for_session advertise

        Mirrors ``api/routes/sessions_v2/creatures_ctl.py`` +
        ``creatures_chat.py`` + ``api/routes/attach/policies.py``.
        """
        scripted_llm["script"] = ["Acknowledged."]
        workspace_root = isolated_paths["tmp_path"] / "rt_workspace"
        workspace_root.mkdir()

        async with Studio() as studio:
            creature_dir = _scaffold_creature(studio, workspace_root, "operator")
            session = await studio.sessions.start_creature(str(creature_dir))
            session_id = session.session_id
            creature_id = session.creatures[0]["creature_id"]

            out = await _drain_chat(studio, session_id, creature_id, "do the thing")
            assert out == "Acknowledged."

            # --- lifecycle lookups: get / find by id + name -------------
            # ``get_session`` rebuilds a full handle from the graph id.
            handle = studio.sessions.get(session_id)
            assert handle.session_id == session_id
            assert handle.name == "operator"
            assert [c["creature_id"] for c in handle.creatures] == [creature_id]
            # ``find_creature`` resolves a creature by id and by name.
            by_id = studio.sessions.find_creature(session_id, creature_id)
            by_name = studio.sessions.find_creature(session_id, "operator")
            assert by_id.creature_id == creature_id
            assert by_name.creature_id == creature_id
            # ``find_session_for_creature`` maps a creature back to its
            # owning graph. It routes through the service Protocol, so it
            # resolves worker-hosted creatures too — hence ``await``.
            assert (
                await studio.sessions.find_session_for_creature(creature_id)
                == session_id
            )
            # An unknown graph id is a hard KeyError, never a fake handle.
            with pytest.raises(KeyError):
                studio.sessions.get("no-such-session")

            # --- scratchpad: patch then read back -----------------------
            patched = studio.sessions.state.patch_scratchpad(
                session_id, creature_id, {"phase": "running", "owner": "operator"}
            )
            assert patched == {"phase": "running", "owner": "operator"}
            assert studio.sessions.state.scratchpad(session_id, creature_id) == {
                "phase": "running",
                "owner": "operator",
            }
            # Deleting a key (value None) removes it.
            after_delete = studio.sessions.state.patch_scratchpad(
                session_id, creature_id, {"owner": None}
            )
            assert after_delete == {"phase": "running"}

            # --- model switch: needs a key + a profile ------------------
            studio.identity.keys.set("openai", "sk-integration-test-key")
            studio.identity.llm.save_profile("rt-fast", "gpt-4o-mini", "openai")
            with real_llm_providers():
                new_model = studio.sessions.model.switch(
                    session_id, creature_id, "openai/rt-fast"
                )
            assert new_model == "openai/rt-fast"
            # The live creature status reflects the swap.
            status = studio.sessions.list_creatures(session_id)[0]
            assert status["model"] == "gpt-4o-mini"
            assert status["llm_name"] == "openai/rt-fast"

            # --- plugin toggle: flip on, then back off ------------------
            plugins = studio.sessions.plugins.list(session_id, creature_id)
            assert any(p["name"] == "sandbox" for p in plugins)
            assert any(p["name"] == "goal" and p["enabled"] for p in plugins)
            assert any(p["name"] == "drive_runtime" and p["enabled"] for p in plugins)
            # The UI plugins, browser, computer, repeat_guard and persistent are on
            # by default; policy plugins are off.
            on_by_default = {
                "browser",
                "computer",
                "goal",
                "drive_runtime",
                "persistent",
                "repeat_guard",
                "ui.apps",
                "ui.declarative",
                "ui.view",
            }
            assert {p["name"] for p in plugins if p["enabled"]} == on_by_default
            assert all(
                p["enabled"] is False for p in plugins if p["name"] not in on_by_default
            )
            toggled_on = await studio.sessions.plugins.toggle(
                session_id, creature_id, "sandbox"
            )
            assert toggled_on == {"name": "sandbox", "enabled": True}
            toggled_off = await studio.sessions.plugins.toggle(
                session_id, creature_id, "sandbox"
            )
            assert toggled_off == {"name": "sandbox", "enabled": False}
            # An unknown plugin name is a hard KeyError, never a fake OK.
            with pytest.raises(KeyError):
                await studio.sessions.plugins.toggle(
                    session_id, creature_id, "no-such-plugin"
                )

            # --- slash command execution --------------------------------
            cmd_result = await studio.sessions.command.execute(
                session_id, creature_id, "status", ""
            )
            assert cmd_result["command"] == "status"
            assert cmd_result["success"] is True

            # --- chat history mutation: rewind drops the tail -----------
            # Conversation before rewind: [system, user, assistant].
            pre_rewind = await studio.sessions.chat.history(session_id, creature_id)
            assert pre_rewind["messages"][-1]["role"] == "assistant"
            # Rewind to msg index 1 (the user message) — drops the
            # assistant reply without re-running.
            await studio.sessions.chat.rewind(session_id, creature_id, 1)
            post_rewind = await studio.sessions.chat.history(session_id, creature_id)
            assert all(m["role"] != "assistant" for m in post_rewind["messages"])

            # --- channels: declare + introspect + broadcast -------------
            ch = await studio.sessions.add_channel(
                session_id, "ops", description="ops channel"
            )
            assert ch == {
                "name": "ops",
                "type": "broadcast",
                "description": "ops channel",
                "scope": "shared",
                "direct": False,
                "creator": None,
                "closed": False,
                "attendance": [],
                "former_names": [],
                "attention": {},
            }
            from kohakuterrarium.studio.sessions import topology as _topology

            channels = await _topology.list_channels(studio.service, session_id)
            assert [c["name"] for c in channels] == ["ops"]
            info = await _topology.channel_info(studio.service, session_id, "ops")
            assert info["name"] == "ops"
            assert info["scope"] == "shared"
            # Who joined and left stands on the channel, in the handle too.
            for enabled in (True, False):
                await _topology.wire_creature(
                    studio.service,
                    session_id,
                    creature_id,
                    "ops",
                    "listen",
                    enabled=enabled,
                )
            (row,) = studio.sessions.get(session_id).channels
            assert [(line["name"], line["joined"]) for line in row["attendance"]] == [
                ("operator", True),
                ("operator", False),
            ]
            # Sending to a non-existent channel is a hard ValueError.
            with pytest.raises(ValueError):
                await _topology.send_to_channel(
                    studio.service, session_id, "ghost-channel", "hi"
                )
            sent = await _topology.send_to_channel(
                studio.service, session_id, "ops", "status check", sender="scout"
            )
            kept = await studio.sessions.chat.history(session_id, "ch:ops")
            (said,) = [
                one for one in kept["events"] if one["content"] == "status check"
            ]
            assert (said["sender"], said["message_id"]) == ("scout", sent.message_id)

            # --- output wiring: list the creature's edges ---------------
            wiring = studio.sessions.list_output_wiring(creature_id)
            assert wiring == []

            # --- attach: policy advertisement ---------------------------
            from kohakuterrarium.studio.attach.policies import Policy

            creature_policies = studio.attach.policies_for_creature(creature_id)
            # The creature has no input module, so no IO — but the
            # ``ops`` channel we declared above puts it in a graph with
            # shared channels, so OBSERVER is now advertised on top of
            # the LOG + TRACE baseline.
            assert creature_policies == [Policy.LOG, Policy.TRACE, Policy.OBSERVER]
            session_policies = studio.attach.policies_for_session(session_id)
            # The session's privileged creature makes IO available; a
            # graph always advertises OBSERVER.
            assert Policy.IO in session_policies
            assert Policy.OBSERVER in session_policies

            await studio.sessions.stop(session_id)
            # After stop, the creature is gone from the engine.
            assert studio.sessions.list() == []

            # --- terrarium: a multi-creature graph + hot-plug + wiring --
            # Author a real recipe on disk and start it through the
            # façade — mirrors ``cli/run/run.py`` + the terrarium HTTP route.
            recipe = isolated_paths["tmp_path"] / "rt_team.yaml"
            recipe.write_text(
                "terrarium:\n"
                "  name: rt-team\n"
                "  channels:\n"
                "    ops-net:\n"
                "      description: ops coordination\n"
                "  creatures:\n"
                "    - name: lead\n"
                "      system_prompt: You are lead.\n"
                "      tool_format: bracket\n"
                "      input:\n"
                "        type: none\n"
                "      output:\n"
                "        type: stdout\n"
                "      channels:\n"
                "        listen: [ops-net]\n"
                "        can_send: [ops-net]\n"
                "    - name: worker\n"
                "      system_prompt: You are worker.\n"
                "      tool_format: bracket\n"
                "      input:\n"
                "        type: none\n"
                "      output:\n"
                "        type: stdout\n"
                "      channels:\n"
                "        listen: [ops-net]\n",
                encoding="utf-8",
            )
            scripted_llm["script"] = [
                ScriptEntry(
                    "w1",
                    usage={
                        "prompt_tokens": 500,
                        "completion_tokens": 30,
                        "total_tokens": 530,
                    },
                ),
                ScriptEntry(
                    "w2",
                    usage={
                        "prompt_tokens": 800,
                        "completion_tokens": 40,
                        "total_tokens": 840,
                    },
                ),
            ]
            patch_defaults(
                "plugin", "budget", {"walltime_budget": {"hard": 321}}, enabled=False
            )
            team = await studio.sessions.start_terrarium(str(recipe))
            for member in team.creatures:
                member_agent = studio.sessions.find_creature(
                    team.session_id, member["creature_id"]
                ).agent
                assert member_agent.plugins.get_plugin("budget").get_options()[
                    "walltime_budget"
                ] == {"hard": 321}
                assert not member_agent.plugins.is_enabled("budget")
            patch_defaults("plugin", "budget", {"walltime_budget": {"hard": 400}})
            for member in team.creatures:
                assert studio.sessions.find_creature(
                    team.session_id, member["creature_id"]
                ).agent.plugins.get_plugin("budget").get_options()[
                    "walltime_budget"
                ] == {
                    "hard": 321
                }
            assert team.name == "rt-team"
            team_sid = team.session_id
            assert {c["name"] for c in team.creatures} == {"lead", "worker"}
            # --- per-creature usage: a creature no viewer ever attached to
            # reports backend running totals and context fill after turns.
            worker_id = next(
                c["creature_id"] for c in team.creatures if c["name"] == "worker"
            )
            assert await _drain_chat(studio, team_sid, worker_id, "first") == "w1"
            assert await _drain_chat(studio, team_sid, worker_id, "second") == "w2"
            by_name = {c["name"]: c for c in studio.sessions.list_creatures(team_sid)}
            assert by_name["worker"]["token_usage"] == {
                "prompt": 1300,
                "completion": 70,
                "cached": 0,
                "total": 1370,
                "cost_usd": 0,
                "covered_usd": 0,
                "covered_tokens": 0,
                "unpriced_tokens": 1370,
                "pictures": 0,
                "videos": 0,
                "covered_media": 0,
                "unpriced_media": 0,
            }
            assert by_name["worker"]["context_tokens"] == 800
            assert by_name["lead"]["token_usage"]["total"] == 0
            # The graph view reads the same backend figures.
            graph_snap = await studio.service.runtime_graph_snapshot()
            snap_worker = next(
                c
                for g in graph_snap["graphs"]
                if g["graph_id"] == team_sid
                for c in g["creatures"]
                if c["name"] == "worker"
            )
            assert snap_worker["token_usage"]["total"] == 1370
            assert snap_worker["context_tokens"] == 800
            # The graph carries the declared channel + per-creature
            # implicit direct channels.
            assert {c["name"] for c in team.channels} == {
                "ops-net",
                "lead",
                "worker",
            }
            # Hot-plug a third creature into the running graph.
            from kohakuterrarium.terrarium.config import CreatureConfig

            hp_cfg = CreatureConfig(
                name="scout-hp",
                config_data={
                    "name": "scout-hp",
                    "system_prompt": "You are a hot-plugged scout.",
                    "tool_format": "bracket",
                    "input": {"type": "none"},
                    "output": {"type": "stdout"},
                },
                base_dir=isolated_paths["tmp_path"],
            )
            patch_defaults("plugin", "sandbox", {"fs_deny": ["kept"]}, enabled=True)
            hp_id = await studio.sessions.add_creature(team_sid, hp_cfg)
            assert hp_id
            # It starts with the defaults as they are now; who was there keeps theirs.
            guarded = {
                c["name"]: studio.sessions.find_creature(
                    team_sid, c["creature_id"]
                ).agent.plugins.is_enabled("sandbox")
                for c in studio.sessions.list_creatures(team_sid)
            }
            assert guarded == {"lead": False, "worker": False, "scout-hp": True}
            patch_defaults("plugin", "sandbox", {"fs_deny": []}, enabled=False)
            after_add = {c["name"] for c in studio.sessions.list_creatures(team_sid)}
            assert after_add == {"lead", "worker", "scout-hp"}
            # Wire the hot-plugged creature's output to the lead creature.
            edge_id = await studio.sessions.wire_output(hp_id, "lead")
            assert edge_id
            hp_wiring = studio.sessions.list_output_wiring(hp_id)
            assert [w["to"] for w in hp_wiring] == ["lead"]
            assert hp_wiring[0]["id"] == edge_id
            # Unwire it by edge id — the edge list goes back to empty.
            assert await studio.sessions.unwire_output(hp_id, edge_id) is True
            assert studio.sessions.list_output_wiring(hp_id) == []
            # Remove the hot-plugged creature — the graph shrinks back.
            assert await studio.sessions.remove_creature(team_sid, hp_id) is True
            assert {c["name"] for c in studio.sessions.list_creatures(team_sid)} == {
                "lead",
                "worker",
            }
            # Removing it twice is a clean False, never a hard error.
            assert await studio.sessions.remove_creature(team_sid, hp_id) is False
            # Broadcast a message onto the declared channel.
            team_msg = await _topology.send_to_channel(
                studio.service, team_sid, "ops-net", "all hands", sender="human"
            )
            assert team_msg.message_id

            # --- Studio.from_recipe: identical bookkeeping to
            # sessions.start_terrarium (the audit defect: it used to
            # apply the recipe onto a bare engine and silently skip the
            # session store + meta registration).
            studio2 = await Studio.from_recipe(str(recipe), name="rt-team-2")
            try:
                listed2 = studio2.sessions.list()
                assert [x.name for x in listed2] == ["rt-team-2"]
                sid2 = listed2[0].session_id
                # The session store was attached: a real .kohakutr for
                # this graph exists in the session dir.
                session_dir = isolated_paths["session_dir"]
                assert (session_dir / f"{sid2}.kohakutr").exists()
                # Its creatures know their group from the start.
                for row in studio2.sessions.list_creatures(sid2):
                    one = studio2.sessions.find_creature(sid2, row["creature_id"])
                    assert "ops-net" in one.agent.get_system_prompt()
                # Instance-scoped state: the FIRST studio must not see
                # the second studio's session (and vice versa) — two
                # engines in one process no longer share bookkeeping.
                assert sid2 not in {x.session_id for x in studio.sessions.list()}
                assert team_sid not in {x.session_id for x in listed2}
                await studio2.sessions.stop(sid2)
            finally:
                await studio2.shutdown()

            await studio.sessions.stop(team_sid)
            assert studio.sessions.list() == []

            # --- a session that a person watches asks before it changes ---
            choose(True)
            writer = isolated_paths["tmp_path"] / "writer"
            writer.mkdir()
            (writer / "config.yaml").write_text(
                "name: writer\ntool_format: bracket\nsystem_prompt: You write.\n"
                "tools:\n  - name: write\n    type: builtin\n"
            )
            scripted_llm["script"] = [
                "[/write]\n@@path=note.txt\nhello\n[write/]",
                "Done.",
            ]
            for watched in (True, False):
                folder = isolated_paths["tmp_path"] / f"watched_{watched}"
                folder.mkdir()
                asking = await studio.sessions.start_creature(
                    str(writer), pwd=str(folder), watched=watched
                )
                sid, who = asking.session_id, asking.creatures[0]["creature_id"]
                router = studio.sessions.find_creature(sid, who).agent.output_router
                asked = []

                async def refuse(event, timeout_s=None):
                    asked.append(event.payload["tool"])
                    return UIReply(event_id=event.id, action_id="deny")

                monkeypatch.setattr(router, "emit_and_wait", refuse)
                out = await _drain_chat(studio, sid, who, "write a note")
                assert out.endswith("Done.")
                assert asked == (["write"] if watched else [])
                assert (folder / "note.txt").exists() is not watched
                await studio.sessions.stop(sid)

    async def test_identity_and_catalog_surface(
        self, scripted_llm, isolated_paths, monkeypatch
    ):
        """The config + catalog tier — all CRUD round-trips through the façade.

        identity.keys  : set / get / list / delete
        identity.llm   : save_profile / list_profiles / set_default /
                         get_default / delete_profile
        identity.mcp   : upsert / find / list / delete
        identity.ui_prefs : save / load
        catalog.builtins  : list(kind) / info(name)
        catalog.introspect: builtin_schema(kind)
        setup          : a new install finds a server, connects, starts

        Mirrors ``api/routes/identity/*`` and ``api/routes/catalog/*``
        plus the ``cli/identity_*`` subcommands — all of which delegate
        straight into these studio functions.
        """
        async with Studio() as studio:
            # --- setup: a new install, from nothing to an answer ----------
            with monkeypatch.context() as fresh, fake_model_server() as server:
                fresh.setenv("KT_CONFIG_DIR", str(isolated_paths["tmp_path"] / "new"))
                fresh.setattr(local_servers, "_ADDRESSES", {server.base_url: "ollama"})
                fresh.setattr(local_servers, "_CONNECT_SECONDS", 30)
                fresh.setattr(local_servers, "_ANSWER_SECONDS", 30)
                view = await studio.setup.view("en", search=True)
                assert (view["needed"], view["step"]) == (True, "model")
                offer = next(s for s in view["found"] if s["kind"] == "server")

                broken = ConnectRequest("server", base_url=server.base_url)
                server.chat_error = (500, {"error": {"message": "out of memory"}})
                with real_llm_providers():
                    failed = [e async for e in studio.setup.connect(broken).events()]
                assert failed[-1]["problem"]["id"] == "service_down"
                assert studio.setup.needed()

                server.chat_error = None
                request = ConnectRequest(
                    "server", offer["provider"], base_url=offer["base_url"]
                )
                with real_llm_providers():
                    done = [e async for e in studio.setup.connect(request).events()]
                assert done[-1]["model"] == "ollama/test-model"
                assert studio.identity.llm.get_default() == "ollama/test-model"
                assert not studio.setup.needed()

                # another provider: an address, its key, and no list of models
                server.key, server.list_error = "own-key-1", (404, {"error": "none"})
                address = next(s for s in view["other"] if s["kind"] == "address")
                typed = server.base_url.replace("/v1", "/anthropic").split("://")[1]
                request = request_for(address, value=typed)
                for action, value in (("edit_key", "own-key-1"), ("choose_model", "m")):
                    with real_llm_providers():
                        told = [e async for e in studio.setup.connect(request).events()]
                    actions = [a["id"] for a in told[-1]["problem"]["actions"]]
                    assert action in actions
                    request = changed(request, action, value)
                with real_llm_providers():
                    done = [e async for e in studio.setup.connect(request).events()]
                # One that works stays the default when another provider comes in.
                assert done[-1]["stays"] and done[-1]["model"] != "ollama/test-model"
                assert studio.identity.llm.get_default() == "ollama/test-model"
                asked = [path for path, _, body in server.requests if body]
                assert asked[-1] == "/anthropic/v1/messages"

                creature = await studio.setup.choose_start("own")
                view = await studio.setup.view("en")
                assert (view["step"], view["defaults"]["creature"]) == (
                    "ready",
                    creature,
                )
                scripted_llm["script"] = ["three files"]
                started = await studio.sessions.start_creature(creature)
                (member,) = started.creatures
                said = await _drain_chat(
                    studio,
                    started.session_id,
                    member["creature_id"],
                    view["texts"]["first_message"]["text"],
                )
                assert said == "three files"
                studio.setup.first_answer()
                assert (await studio.setup.view("en"))["step"] == "done"
                await studio.sessions.stop(started.session_id)

                # --- the tutorial, on the demo, through all five lessons ---
                fresh.setattr(DemoProvider, "chunk_seconds", 0)
                with real_llm_providers():
                    await _take_the_tutorial(studio)

            # --- identity.keys ------------------------------------------
            studio.identity.keys.set("openai", "sk-key-one-2345")
            assert studio.identity.keys.get("openai") == "sk-key-one-2345"
            keys_listing = studio.identity.keys.list()
            openai_entry = next(k for k in keys_listing if k["provider"] == "openai")
            assert openai_entry["has_key"] is True
            studio.identity.keys.delete("openai")
            assert studio.identity.keys.get("openai") == ""

            # --- identity.llm: backend CRUD -----------------------------
            # The built-in backends ship with every install; no
            # user backends until we add one.
            baseline_backends = {
                b["name"]: b for b in studio.identity.llm.list_backends()
            }
            assert set(baseline_backends) == {
                "codex",
                "grok-subscription",
                "openai",
                "openrouter",
                "anthropic",
                "gemini",
                "mimo",
                "kimi-code",
                "glm-coding",
                "qwen",
                "deepseek",
                "opencode-go",
                "minimax",
                "groq",
            }
            grok = baseline_backends["grok-subscription"]
            assert {
                name
                for name, row in baseline_backends.items()
                if row["model_discovery"]
            } == set(baseline_backends)
            assert grok["backend_type"] == "grok-subscription"
            assert grok["provider_native_tools"] == [
                "image_gen",
                "video_gen",
            ]
            studio.identity.llm.save_backend(
                "acme",
                "openai",
                base_url="https://acme.example/v1",
                api_key_env="ACME_API_KEY",
            )
            acme = next(
                b for b in studio.identity.llm.list_backends() if b["name"] == "acme"
            )
            assert acme["base_url"] == "https://acme.example/v1"
            assert acme["built_in"] is False
            assert acme["has_token"] is False
            # An unsupported backend type is a hard ValueError.
            with pytest.raises(ValueError):
                studio.identity.llm.save_backend("bad", "not-a-real-type")

            # --- identity.llm: profile CRUD + default model -------------
            assert studio.identity.llm.list_profiles() == []
            saved = studio.identity.llm.save_profile(
                "house-model", "gpt-4o", "openai", max_context=200000
            )
            assert saved.name == "house-model"
            profiles = studio.identity.llm.list_profiles()
            assert [p["name"] for p in profiles] == ["house-model"]
            assert profiles[0]["model"] == "gpt-4o"
            assert profiles[0]["max_context"] == 200000
            studio.identity.llm.set_default("openai/house-model")
            assert studio.identity.llm.get_default() == "openai/house-model"
            resolved = studio.identity.llm.get_profile("openai/house-model")
            assert resolved is not None and resolved.model == "gpt-4o"
            assert studio.identity.llm.delete_profile("house-model", "openai") is True
            assert studio.identity.llm.list_profiles() == []

            # --- identity.llm: combined model list + native tools ------
            # With no user profiles the combined list is built purely
            # from backend presets — it is non-empty and every entry
            # carries a ``name`` selector.
            all_models = studio.identity.llm.list_models()
            assert all_models and all("name" in m for m in all_models)
            # No shipped tool is provider-native (image_gen runs locally).
            assert studio.identity.llm.list_native_tools() == []

            # --- identity.llm: delete the user backend ------------------
            assert studio.identity.llm.delete_backend("acme").name == "acme"
            assert "acme" not in {
                b["name"] for b in studio.identity.llm.list_backends()
            }
            # Built-in backends cannot be deleted.
            with pytest.raises(ValueError):
                studio.identity.llm.delete_backend("openai")

            # --- identity.settings: config path map ---------------------
            paths = studio.identity.settings.paths()
            # Every value is a Path; the keys name the on-disk stores.
            assert all(isinstance(p, Path) for p in paths.values())

            # --- identity.mcp: server registry CRUD ---------------------
            assert studio.identity.mcp.list() == []
            studio.identity.mcp.upsert(
                {"name": "fs-server", "command": "mcp-fs", "args": ["--root", "/tmp"]}
            )
            assert studio.identity.mcp.find("fs-server") == {
                "name": "fs-server",
                "command": "mcp-fs",
                "args": ["--root", "/tmp"],
            }
            # Upsert replaces by name.
            studio.identity.mcp.upsert(
                {"name": "fs-server", "command": "mcp-fs-v2", "args": []}
            )
            assert studio.identity.mcp.find("fs-server")["command"] == "mcp-fs-v2"
            assert [s["name"] for s in studio.identity.mcp.list()] == ["fs-server"]
            assert studio.identity.mcp.delete("fs-server") is True
            assert studio.identity.mcp.delete("fs-server") is False
            assert studio.identity.mcp.list() == []

            # --- identity.ui_prefs --------------------------------------
            # Default theme until a save lands.
            assert studio.identity.ui_prefs.load()["theme"] == "system"
            studio.identity.ui_prefs.save({"theme": "dark", "nav-expanded": False})
            reloaded = studio.identity.ui_prefs.load()
            assert reloaded["theme"] == "dark"
            assert reloaded["nav-expanded"] is False

            grok_home = install_grok_home(isolated_paths["tmp_path"], monkeypatch)
            patch_cli_version_probe(monkeypatch)
            write_metadata_version(grok_home)
            billing = install_billing_script(monkeypatch)
            assert_empty(await grok_subscription.get_usage(), "not_logged_in")
            assert billing.requests == []
            write_cli_auth(grok_home, FAKE_ACCESS)
            assert grok_subscription.get_status()["source"] == "grok-cli"
            for used in (1.0, 4.0):
                billing.push(200, billing_body(used))
                assert_usage_ok(await grok_subscription.get_usage(), used)
                assert_billing_request(
                    billing.requests[-1], FAKE_ACCESS, version="1.0.5"
                )
            for code, status in ((503, "unavailable"), (403, "auth_expired")):
                billing.push(code)
                assert_empty(await grok_subscription.get_usage(), status)
            (grok_home / "auth.json").unlink()
            assert_empty(await grok_subscription.get_usage(), "not_logged_in")
            assert len(billing.requests) == 4

            # --- catalog.builtins: read-only catalog --------------------
            tool_entries = studio.catalog.builtins.list("tools")
            tool_names = {t["name"] for t in tool_entries}
            # bash + read + write are core builtins every install ships.
            assert {"bash", "read", "write"} <= tool_names
            bash_info = studio.catalog.builtins.info("bash")
            assert bash_info is not None
            assert bash_info["name"] == "bash"
            assert bash_info["source"] == "builtin"
            subagent_entries = studio.catalog.builtins.list("subagents")
            assert {"explore", "critic"} <= {s["name"] for s in subagent_entries}
            assert not {"worker", "plan", "research", "coordinator"} & {
                s["name"] for s in subagent_entries
            }
            # Triggers are a first-class builtin kind too.
            trigger_names = {
                t["name"] for t in studio.catalog.builtins.list("triggers")
            }
            assert "add_timer" in trigger_names
            # ``list()`` with no kind returns the union of every kind.
            all_builtins = {b["name"] for b in studio.catalog.builtins.list()}
            assert {"bash", "explore", "add_timer"} <= all_builtins
            # An unknown builtin kind is a hard error, not a silent empty.
            with pytest.raises(ValueError):
                studio.catalog.builtins.list("nonsense-kind")
            assert studio.catalog.builtins.info("definitely-not-a-builtin") is None
            # ``info`` resolves a sub-agent by name just like a tool.
            explore_info = studio.catalog.builtins.info("explore")
            assert explore_info["name"] == "explore"

            # --- catalog.introspect: builtin schema ---------------------
            tool_schema = studio.catalog.introspect.builtin_schema("tools")
            param_names = {p["name"] for p in tool_schema["params"]}
            assert "timeout" in param_names
            # The triggers-kind schema is a distinct shape with its own
            # params surface.
            trigger_schema = studio.catalog.introspect.builtin_schema("triggers")
            assert "params" in trigger_schema

            # --- catalog.packages: the installed-package catalog --------
            # The packages dir honours ``KT_CONFIG_DIR`` (per-test
            # isolation), so the isolated catalog starts EMPTY — install
            # ``kt-biome`` through the façade's own install op (editable)
            # and assert the catalog surfaces it.  The source is the
            # repo-local checkout on dev machines, or the operator-level
            # editable install CI provisions before running the suite.
            biome_src = find_kt_biome_source()
            if biome_src is None:
                pytest.skip("kt-biome source not available on this machine")
            assert studio.catalog.packages.list() == []
            installed_name = studio.catalog.packages.install(
                str(biome_src), editable=True
            )
            assert installed_name == "kt-biome"
            installed = studio.catalog.packages.list()
            assert "kt-biome" in {p["name"] for p in installed}
            biome = next(p for p in installed if p["name"] == "kt-biome")
            assert biome["editable"] is True
            assert "general" in {c["name"] for c in biome["creatures"]}
            # The catalog scan walks every creature/terrarium in the
            # package — ``general`` is the base creature kt-biome ships.
            scanned = studio.catalog.packages.scan()
            assert "general" in {e.name for e in scanned}

    async def test_search_history_releases_file_handle(
        self, scripted_llm, deterministic_embedder, isolated_paths, monkeypatch
    ):
        """A search over a saved session must not leave the .kohakutr
        locked — deleting it right after the search should succeed.

        Regression guard for B-fat-studio-1 (FIXED):
        ``search_session_history`` constructed a ``HistoryIndex`` over
        the saved ``.kohakutr`` but never closed it — ``HistoryIndex``
        opens its own ``TextVault`` / ``KVault`` / ``VectorKVault``
        SQLite handles, and only the ``SessionStore`` was closed. On
        Windows the leaked handles kept the file locked, so a subsequent
        ``persistence.delete`` failed with WinError 32. The fix adds
        ``HistoryIndex.close()`` and calls it from the search.
        """
        scripted_llm["script"] = ["A reply."]
        workspace_root = isolated_paths["tmp_path"] / "mem_workspace"
        workspace_root.mkdir()
        session_dir = isolated_paths["session_dir"]

        async with Studio() as studio:
            creature_dir = _scaffold_creature(studio, workspace_root, "archivist")
            session = await studio.sessions.start_creature(str(creature_dir))
            session_id = session.session_id
            creature_id = session.creatures[0]["creature_id"]
            await _drain_chat(studio, session_id, creature_id, "index this turn")
            await studio.sessions.stop(session_id)

        saved_files = sorted(session_dir.glob("*.kohakutr"))
        assert len(saved_files) == 1
        saved_path = saved_files[0]
        saved_stem = saved_path.name.split(".kohakutr")[0]

        async with Studio() as studio:

            def fail_encode(self, texts):
                raise RuntimeError("embedding unavailable during indexing")

            with monkeypatch.context() as fault:
                fault.setattr(_HashEmbedder, "encode", fail_encode)
                with pytest.raises(SessionError, match="embedding unavailable"):
                    await studio.sessions.search_history(
                        saved_stem, "index", mode="auto"
                    )
            released_path = saved_path.with_suffix(".released")
            saved_path.rename(released_path)
            released_path.rename(saved_path)

            mem = await studio.sessions.search_history(
                saved_stem,
                "index",
                mode="fts",
                k=10,
                agent=None,
            )
            assert mem["count"] >= 1
            alias = session_dir / "inspection-alias.kohakutr"
            try:
                alias.symlink_to(saved_path)
            except OSError:
                alias = None
            if alias is not None:
                original = saved_path.read_bytes()
                with ExitStack() as guards:
                    for suffix in (".lock", ".drives.migrate-lock"):
                        lock = FileLock(str(saved_path) + suffix)
                        lock.acquire()
                        guards.callback(lock.release)
                    removed_alias = await asyncio.to_thread(
                        studio.persistence.delete, "inspection-alias"
                    )
                assert removed_alias == [alias]
                assert not alias.is_symlink()
                assert saved_path.read_bytes() == original
                assert not GATE.snapshot(saved_path).registered
                again = await studio.sessions.search_history(
                    saved_stem, "index", mode="fts"
                )
                assert again["count"] >= 1
            # The search is done — the file must be releasable. With the
            # leak this delete raises PermissionError on Windows.
            admission = try_fast(saved_path, eligible=True)
            assert admission.lease is not None, admission.reason
            deleting = asyncio.create_task(
                asyncio.to_thread(studio.persistence.delete, saved_stem)
            )
            try:
                deadline = asyncio.get_running_loop().time() + 5
                while GATE.snapshot(saved_path).legacy_pending == 0:
                    assert asyncio.get_running_loop().time() < deadline
                    await asyncio.sleep(0.01)
                assert saved_path.exists()
                assert not deleting.done()
            finally:
                admission.lease.finish(source_released=True)
            removed = await deleting
            assert saved_path in removed
            assert all(not p.exists() for p in removed)
            assert not GATE.snapshot(saved_path).registered

    async def test_drive_settings_resolver_and_service_lifecycle(
        self, scripted_llm, isolated_paths
    ):
        """The Drive management flow, end-to-end through the Studio façade:

        identity.drives.save (operator settings)
            -> Studio()-owned engine resolves the settings -> Drive-enabled
            -> identity.drives.status joins catalog + enabled state
            -> sessions.start_creature mints a graph
            -> service.create_drive / assign / report / transition / status
               administer a Drive WITHOUT the engine escape hatch
            -> identity.drives.save round-trips a new revision

        Mirrors the managed CLI/TUI/web path: Studio is the settings owner and
        every Drive op funnels through ``TerrariumService`` (design §8.4, §9.2).
        """
        from kohakuterrarium.studio.identity.drive_settings import settings as ds
        from kohakuterrarium.studio.identity.drive_settings.settings import (
            DriveSettings,
            RegistrationSetting,
        )
        from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
        from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
        from kohakuterrarium.terrarium.drive.requests import (
            CreateDriveRequest,
            DrivePatch,
        )

        scripted_llm["script"] = ["ok"] * 12
        workspace_root = isolated_paths["tmp_path"] / "drive_workspace"
        workspace_root.mkdir()
        actor = ActorRef("user", "operator")

        # Operator enables the generic Drive runtime BEFORE the engine is built.
        ds.save_settings(
            DriveSettings(
                runtime=DriveRuntimeConfig(enabled=True),
                registrations={"generic": RegistrationSetting(enabled=True)},
            )
        )

        async with Studio() as studio:
            # The Studio-owned engine resolved the managed settings.
            assert studio.engine.drives is not None
            status = studio.identity.drives.status()
            assert any(
                r["name"] == "generic" and r["enabled"] for r in status["registrations"]
            )

            creature_dir = _scaffold_creature(studio, workspace_root, "scout")
            session = await studio.sessions.start_creature(str(creature_dir))
            creature_id = session.creatures[0]["creature_id"]
            gid = (await studio.service.get_creature_info(creature_id)).graph_id
            svc = studio.service

            # Create + administer a graph Drive through the service surface only.
            view = await svc.create_drive(
                CreateDriveRequest(
                    kind="generic",
                    title="watch deploy",
                    scope_type="graph",
                    scope_id=gid,
                    owner=actor,
                    owner_scope="service",
                    created_by=actor,
                    spec={"instruction": "monitor"},
                ),
                graph_id=gid,
                actor=actor,
                is_privileged=True,
            )
            did = view.record.drive_id
            assert view.record.status is DriveStatus.ACTIVE

            renamed = await svc.update_drive(
                did,
                DrivePatch(title="watch prod deploy"),
                expected_revision=view.record.revision,
                actor=actor,
                is_privileged=True,
            )
            assert renamed.record.title == "watch prod deploy"

            assigned = await svc.assign_drive(
                did,
                creature_id,
                gid,
                expected_revision=renamed.record.revision,
                actor=actor,
                is_privileged=True,
            )
            assert assigned.assignee_creature_id == creature_id

            progress = await svc.report_drive_progress(
                did,
                summary="halfway",
                evidence={"pct": 50},
                actor=actor,
                is_privileged=True,
            )
            assert progress.drive_id == did

            current = await svc.get_drive(did, actor=actor, is_privileged=True)
            paused = await svc.transition_drive(
                did,
                DriveStatus.PAUSED,
                expected_revision=current.record.revision,
                actor=actor,
                is_privileged=True,
            )
            assert paused.record.status is DriveStatus.PAUSED

            runtime_status = await svc.drive_runtime_status()
            assert runtime_status.enabled is True
            assert runtime_status.counts.get("paused") == 1
            assert {r["name"] for r in runtime_status.registrations} == {"generic"}

            # A settings save is distinct from apply and round-trips a revision.
            saved = studio.identity.drives.save(
                {
                    "runtime": {"enabled": True},
                    "registrations": {
                        "generic": {"enabled": True, "unconditional_wake": True}
                    },
                }
            )
            assert saved.revision == ds.current_revision()
            assert ds.load_settings().registrations["generic"].unconditional_wake
            assert not studio.engine.drives.snapshot.for_kind(
                "generic"
            ).unconditional_wake
            before_apply = ds._engine_runtime_revision(studio.engine)
            applied = studio.identity.drives.apply()
            assert applied["result"] == "applied_live"
            assert applied["running_revision"] != before_apply
            assert studio.engine.drives.snapshot.for_kind("generic").unconditional_wake
            assert applied["desired_revision"] != applied["running_revision"]

            # The existing graph manager receives the new policy only on Apply.
            resumed = await svc.transition_drive(
                did,
                DriveStatus.ACTIVE,
                expected_revision=paused.record.revision,
                actor=actor,
                is_privileged=True,
            )
            await svc.transition_drive(
                did,
                DriveStatus.WAITING,
                expected_revision=resumed.record.revision,
                actor=actor,
                is_privileged=True,
            )
            manager = studio.engine.drives.peek_manager(gid)
            await manager._scan_ready()
            assert (
                await svc.get_drive(did, actor=actor, is_privileged=True)
            ).record.status is DriveStatus.ACTIVE
            studio.identity.drives.save(
                {
                    "registrations": {
                        "generic": {"enabled": True, "unconditional_wake": False}
                    }
                }
            )
            assert studio.engine.drives.snapshot.for_kind("generic").unconditional_wake
            assert studio.identity.drives.apply()["result"] == "applied_live"
            current = await svc.get_drive(did, actor=actor, is_privileged=True)
            waiting = await svc.transition_drive(
                did,
                DriveStatus.WAITING,
                expected_revision=current.record.revision,
                actor=actor,
                is_privileged=True,
            )
            await manager._scan_ready()
            assert (
                await svc.get_drive(did, actor=actor, is_privileged=True)
            ).record.revision == waiting.record.revision
            assert not studio.engine.drives.snapshot.for_kind(
                "generic"
            ).unconditional_wake

            # The session-scoped record façade (studio.sessions.drives) is the
            # surface the HTTP routes / CLI / /drives command all delegate to:
            # session_id == graph_id, rows redact spec, detail keeps it.
            drive_ns = studio.sessions.drives
            new_detail = await drive_ns.create(
                gid,
                {"kind": "generic", "title": "second watch", "spec": {"s": 1}},
                actor="user:operator",
            )
            assert new_detail["spec"] == {"s": 1}  # detail keeps spec
            rows = await drive_ns.list(gid, actor="user:operator")
            listed = next(r for r in rows if r["drive_id"] == new_detail["drive_id"])
            assert "spec" not in listed  # rows redact spec
            assert listed["allowed_actions"]
            fetched = await drive_ns.get(new_detail["drive_id"], actor="user:operator")
            assert fetched["drive_id"] == new_detail["drive_id"]
            cancelled = await drive_ns.transition(
                new_detail["drive_id"],
                "cancelled",
                expected_revision=new_detail["revision"],
                actor="user:operator",
            )
            assert cancelled["status"] == "cancelled"

            await studio.sessions.stop(session.session_id)
