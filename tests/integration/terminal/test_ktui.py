"""ktui workflow: a real engine-hosted agent driven through kohakutui's emulated terminal.

One user journey per test: keys go in through ``App.inject`` exactly as a terminal would send
them, and assertions read what the user would see (scrollback plus screen). The agent is a
real ``Agent`` on a ``ScriptedLLM`` inside a real ``Terrarium``.
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import httpx
import psutil
import pytest
import uvicorn
from kohakutui import App as KohakuApp
from rich.cells import cell_len

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import get_service_legacy, set_service

from kohakuterrarium.bootstrap import agent_init as _agent_init_mod
from kohakuterrarium.bootstrap import llm as _bootstrap_llm_mod
from kohakuterrarium.builtins.kt_ui.markup import convert_block
from kohakuterrarium.builtins.plugins.permgate import asking
from kohakuterrarium.terminal.ktui.remote.servers import running_sessions
from kohakuterrarium.terminal.ktui import KtuiConfig, KtuiShell
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, Place
from kohakuterrarium.terminal.ktui.pages.graph.growth import Growth, growth
from kohakuterrarium.terminal.ktui.pages.work.work import WORK
from kohakuterrarium.terminal.ktui import channels as ktui_channels
from kohakuterrarium.terminal.ktui.around import kt as ktui_kt
from kohakuterrarium.terminal.ktui.settings import everywhere
from kohakuterrarium.terminal.ktui import guests
from kohakuterrarium.terminal.ktui.asked import interactions
from kohakuterrarium.terminal.ktui.shell import shell as ktui_shell
from kohakuterrarium.terminal.ktui.settings import sign_in as ktui_sign_in
from kohakuterrarium.terminal.ktui.view import view as ktui_view
from kohakuterrarium.terminal.ktui.pages.work import output as output_page
from kohakuterrarium.terminal.ktui.remote import session as ktui_remote
from kohakuterrarium.terminal.ktui.settings import kept
from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.terminal.ktui.setup import lessons
from kohakuterrarium.terminal.ktui.words import WORDS, say
from kohakuterrarium.builtins.plugins.permgate.arguments import shown_args
from kohakuterrarium.builtins.tools.bash.bash import BashTool
from kohakuterrarium.builtins.tools.subprocess import terminal
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.jobs.job import JobState
from kohakuterrarium.llm.codex.sign_in import flow as codex_flow
from kohakuterrarium.llm.deferred_provider import DeferredLLMProvider
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.llm.demo.script import script
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import load_presets, save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
)
from kohakuterrarium.session import typed_inputs
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terminal.launch import ktui as ktui_launch
from kohakuterrarium.terminal.launch.ktui import run_engine_with_ktui
from kohakuterrarium.terminal.launch.ktui_remote import attach_ktui, draw, show_in
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.direct import (
    answer_question,
    open_questions_of,
)
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.studio.identity.ui_prefs import save_prefs
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.studio.setup import state as setup_state
from kohakuterrarium.studio.setup.detect import local_servers, logins
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.sessions.live.run_classes import read_waiting_inputs
from kohakuterrarium.studio.setup.tutorial import run as tutorial
from kohakuterrarium.terrarium.spawn.budget import spawn_limit
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import real_llm_providers
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.wording.language import LANGUAGES, prefer
from tests.helpers.browser.site import FixtureSite
from tests.helpers.system.converter import nothing_opens
from tests.helpers.models.fake_model_server import fake_model_server
from tests.helpers.network.local_http import LocalHTTPServer
from tests.helpers.models.recordings import sounding
from tests.helpers.packages.stickers import TIRED, packed

# a value for each group of what holds for a whole KT
KEPT_IN_SERVER = {
    kept.ASKING: {"ask": False},
    kept.SPAWNING: {"first": 5},
    kept.ATTENTION: {"mode": "named", "messages": 4},
    kept.SUMMARIES: {"every_n_turns": 9},
    kept.PICTURES: {"count": 12},
    kept.PROCESS: {"process": "separate"},
    kept.LOGS: {"keep_days": 21},
}


class App(KohakuApp):
    """A terminal; the newest one says in a timeout what stood on it."""

    newest: "App | None" = None

    def __init__(self, **given) -> None:
        super().__init__(**given)
        App.newest = self

    async def run_dialog_async(self, spec, timeout=None, on_open=None, **how):
        """A frame that had the dialog without what its opening changes around it would be
        on the screen here."""

        def opened(node) -> None:
            self.sync()
            if on_open is not None:
                on_open(node)

        return await super().run_dialog_async(spec, timeout, opened, **how)


class _EchoTool(BaseTool):
    """DIRECT tool returning its bracket body."""

    @property
    def tool_name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "Echo the call body back."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        return ToolResult(output=f"echoed:{args.get('content', '')}")


class _GateTool(BaseTool):
    """DIRECT tool that holds the turn open until the test opens the gate."""

    def __init__(self):
        super().__init__()
        self.gate = asyncio.Event()

    @property
    def tool_name(self) -> str:
        return "gate"

    @property
    def description(self) -> str:
        return "Wait for the gate."

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        await self.gate.wait()
        return ToolResult(output="gate opened")


# sixty lines at once, then one every tenth of a second until it is stopped
PRINTER = """import itertools, time
for i in range(60):
    print("early %02d" % i, flush=True)
for i in itertools.count():
    print("late %03d" % i, flush=True)
    time.sleep(0.1)
"""


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    yield
    prefer(None)


def _printer(folder: Path) -> str:
    """The bracket call that runs :data:`PRINTER`."""
    path = folder / "printer.py"
    path.write_text(PRINTER, encoding="utf-8")
    python = Path(sys.executable).as_posix()
    return f'[/bash]\n@@command="{python}" "{path.as_posix()}"\n[bash/]'


# The event loop of each server of :func:`_served`, by its address.
_loops: dict[str, asyncio.AbstractEventLoop] = {}


@contextlib.contextmanager
def _served(sessions: Path) -> Iterator[str]:
    """The address of a KT server of this process, its sessions kept in ``sessions``."""
    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    app, url = create_app(), f"http://127.0.0.1:{port}"

    async def served(scope, receive, send) -> None:
        _loops[url] = asyncio.get_running_loop()
        await app(scope, receive, send)

    config = uvicorn.Config(served, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(600):
            try:
                httpx.get(f"{url}/api/sessions/active", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(0.05)
        yield url
    finally:
        server.should_exit = True
        thread.join(30)
        set_service(None)


def _handed_in(folder: Path) -> str:
    shown = (folder / "lamp.diff").as_posix()
    return (
        f'[/ask]\n@@title=Take the new lamp?\n@@wait=false\n@@show=["{shown}"]\n'
        "@@yes=It hangs in the hall.\n"
        '@@then=["echo lamp", {"tool": "ask", "args": {"title": "Which bulb?"}}]\n'
        "The lamp is brighter.\n[ask/]"
    )


async def _work_handed_in(shell: KtuiShell, app: App, folder: Path, url: str) -> None:
    """What the creature hands in and goes on without: it stands at the input and on the
    Work page with its files, may be put off, and own words reach the creature."""
    screen = lambda: "\n".join(app.screen())  # noqa: E731
    changed = "--- a/lamp\n+++ b/lamp\n@@ -1 +1 @@\n-dim light\n+bright light\n"
    (folder / "lamp.diff").write_text(changed, encoding="utf-8")
    await _type(app, "mend it")
    await _until(lambda: "mended, and I go on" in screen(), "it goes on")
    await _until(lambda: "it goes on without the answer" in screen(), "its notice")
    (folder / "lamp.diff").unlink()
    await _settled()
    app.inject({"key": "f2"})
    await _until(lambda: "2 In my own words" in screen(), "the answers by key")
    # Of the call of a tool the sentence is enough there; a command stands as it is.
    assert "It hangs in the hall." in screen() and "echo lamp" in screen()
    assert "Show all of it" in screen() and "title: Which bulb?" not in screen()
    app.inject({"key": "esc"}, {"key": "alt+3"})
    await _until(lambda: "bright light" in screen(), "the file as it was handed in")
    assert "echo lamp" in screen() and "Take the new lamp?" in screen()
    assert "title: Which bulb?" in screen()
    # A long path pushes the words onto the next line of the card.
    card = " ".join(row.partition("│")[2].strip() for row in app.screen())
    assert "is gone" in card, screen()
    # What a manager says to it stands there, and it stays open for the user.

    async def remark() -> None:
        creature = get_service_legacy().engine.get_creature(
            shell.focused.creature.creature_id
        )
        [handed] = open_questions_of(creature)
        answer_question(handed, "too bright for me", user="Ruby")

    said = asyncio.run_coroutine_threadsafe(remark(), _loops[url])
    await asyncio.wait_for(asyncio.wrap_future(said), 30)
    await _until(lambda: "Ruby says: too bright for me" in screen(), "the remark")
    app.inject({"key": "enter"})
    await _until(lambda: "2 In my own words" in screen(), "the same dialog there")
    app.inject({"text": "2"})
    await _until(lambda: "esc later" in screen(), "room for words")
    app.inject({"text": "without the lamp"}, {"key": "enter"})
    await _until(lambda: "Take the new lamp?" not in screen(), "off the list")
    app.inject({"key": "alt+1"})
    await _until(lambda: "then I leave it out" in screen(), "the creature knows")
    assert "→ without the lamp" in screen() and "F2 to answer" not in screen()


async def _go_on_there(url: str, session_id: str) -> None:
    """Inline, a session shown after another one begins with the creature's name. Nothing
    was said in it yet: the name is all of it, also when the link comes back before the
    terminal has drawn anything."""
    app = App(backend="test", size=(100, 30), interrupt="event", mode="inline")
    session = RemoteSession(url, session_id)
    await session.open()
    (creature,) = session.creatures.values()
    config = KtuiConfig(renderer="inline")
    shell = KtuiShell(session.engine, creature.creature_id, config, app=app)
    shell.follows_another = True
    shell.attach(creature)
    drawn = []

    async def connected() -> None:
        await draw(session, shell)
        drawn.append(True)

    session.on_connect = connected
    link = asyncio.create_task(session.run())
    run = asyncio.create_task(shell.run())
    try:
        await shell.mounted.wait()
        with app.batch():
            await _until(lambda: len(drawn) == 1, "the link")
            await _drop(session)
            await _until(lambda: len(drawn) == 2, "the link again")
        app.sync()
        shown = [line for line in app.history() if line.strip()]
        name = f"── {creature.name} ──"
        dividers = [line for line in shown if line.rstrip().endswith(" ──")]
        assert len(dividers) == 1 and name in dividers[0] == shown[0], shown
    finally:
        shell.exit()
        await asyncio.wait_for(run, 30)
        link.cancel()
        await session.close()


async def _begins_with_the_leader(url: str, folder: Path) -> None:
    """``kt attach`` without a creature's name opens a team on root, one without a root on its
    privileged creature, wherever they stand in the list, and of several on the first
    that joined, which the server names to the page too."""
    alone = (folder / "alice" / "config.yaml").read_text(encoding="utf-8")
    for lead, recipe in (
        ("root", "  root:\n    base_config: ./root\n"),
        ("chief", "    - {name: chief, base_config: ./chief, privileged: true}\n"),
        ("zoe", "    - {name: zoe, base_config: ./zoe, privileged: true}\n"),
    ):
        team = folder / f"team-{lead}"
        for name in ("aide", lead):
            (team / name).mkdir(parents=True)
            config = alone.replace("alice", name)
            (team / name / "config.yaml").write_text(config, encoding="utf-8")
        members = "  creatures:\n    - {name: aide, base_config: ./aide}\n"
        if lead == "zoe":
            members = "    - {name: aide, base_config: ./aide, privileged: true}\n"
            recipe = "  creatures:\n" + recipe
        blocks = [members, recipe] if lead == "chief" else [recipe, members]
        (team / "terrarium.yaml").write_text(
            f"terrarium:\n  name: {lead}s-team\n" + "".join(blocks), encoding="utf-8"
        )
        async with httpx.AsyncClient(base_url=url, timeout=30) as http:
            made = await http.post(
                "/api/sessions/active/terrariums", json={"config_path": str(team)}
            )
            assert made.status_code == 200, made.text
            session_id = made.json()["terrarium_id"]
            shown = (await http.get(f"/api/sessions/active/{session_id}")).json()
        assert [c["name"] for c in shown["creatures"] if c["is_root"]] == [lead]
        with _terminals() as apps:
            run = asyncio.create_task(
                attach_ktui(url, session_id, renderer="fullscreen")
            )
            await _until(
                lambda: apps and f"message {lead}" in "\n".join(apps[0].screen()),
                f"{lead}'s chat",
            )
            assert "aide" in "\n".join(apps[0].screen())
            # ctrl+d leaves an empty input; it takes nothing that is still being written
            apps[0].inject({"text": "half a thought"}, {"key": "ctrl+d"}, {"text": "!"})
            await _until(
                lambda: "half a thought!" in "\n".join(apps[0].screen()), "the draft"
            )
            apps[0].inject({"key": "esc"}, {"key": "ctrl+d"})
            assert await asyncio.wait_for(run, 30) == 0


PEARL = (
    "[/canvas]\n@@action=make\n@@kind=doc\n@@title=Kelp\n@@content=# Kelp\n[canvas/]"
)


@contextlib.contextmanager
def _terminals():
    """The screens ``attach_ktui`` opens one after another, each a list of its rows."""
    apps: list[App] = []

    def terminal(**given) -> App:
        apps.append(App(backend="test", size=(100, 30), **given))
        return apps[-1]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ktui_shell, "App", terminal)
        yield apps


async def _a_team_from_inside(url: str, session_id: str, folder: Path) -> None:
    """Attached to a server, ctrl+k starts an installed team there and shows it; the session
    before goes on."""
    alone = (folder / "alice" / "config.yaml").read_text(encoding="utf-8")
    team = folder / "place" / "terrariums" / "pair"
    for name in ("lead", "hand"):
        (team / name).mkdir(parents=True)
        config = alone.replace("alice", name)
        (team / name / "config.yaml").write_text(config, encoding="utf-8")
    (team / "terrarium.yaml").write_text(
        "terrarium:\n  name: pair\n  root:\n    base_config: ./lead\n"
        "  creatures:\n    - {name: hand, base_config: ./hand, output_wiring: [rooot]}\n",
        encoding="utf-8",
    )
    with pytest.MonkeyPatch.context() as patch, _terminals() as apps:
        patch.chdir(folder / "place")
        run = asyncio.create_task(attach_ktui(url, session_id, renderer="fullscreen"))

        def shows(at: int, words: str) -> bool:
            return len(apps) > at and words in "\n".join(apps[at].screen())

        await _until(lambda: shows(0, "message alice"), "alice's chat")
        apps[0].inject({"key": "ctrl+k"})
        await _until(lambda: shows(0, "a name, a command"), "the palette")
        # what the server keeps is found by name before the Settings page was ever open
        apps[0].inject({"text": "log files"})
        await _until(lambda: shows(0, "≡ Log files"), "a setting of the server")
        apps[0].inject({"key": "ctrl+u"})
        await _type(apps[0], "start team")
        await _until(lambda: shows(0, "▦ pair"), "what there is to start")
        await _type(apps[0], "pair")
        await _until(lambda: shows(1, "message root"), "the team's chat", 30)
        await _until(lambda: shows(1, "'rooot'"), "what the recipe says in vain")
        assert shows(1, "hand")
        await _type(apps[1], "/exit")
        assert await asyncio.wait_for(run, 30) == 0
    running = {s["session_id"] for s in await running_sessions(url)}
    assert session_id in running and len(running) >= 2


def _left_in_english(rows: list[str]) -> list[str]:
    """What the rows say in English though it has a translation: whole sentences of ktui,
    and the one-word labels that stand between two gaps."""
    screen = "\n".join(rows)
    parts = {part.strip() for part in re.split(r"\s{2,}|[│·\n]", screen)}
    found = []
    for sentence, translated in WORDS.items():
        if sentence in translated or "{" in sentence or sentence.isascii() is False:
            continue
        if sentence in parts or (" " in sentence and sentence in screen):
            found.append(sentence)
    return found


async def _speak_another_language(shell: KtuiShell, app: App) -> None:
    """The language chosen on the Settings page is the one of the whole screen at once: tabs,
    input, key line, every page, an approval and its dialog, all within 80 columns. Ends in
    the language of the computer."""

    def screen() -> str:
        return "\n".join(app.screen())

    async def shows(*words: str) -> None:
        try:
            await _until(lambda: all(w in screen() for w in words), " and ".join(words))
        except AssertionError as late:
            raise AssertionError(f"{late}; it shows:\n{screen()}")

    def chosen(row: str = "") -> str:
        """The value of the row the page is on (only if that is ``row``), as shown."""
        rows = (r[3:].strip() for r in app.screen() if r.startswith("  ›"))
        at = next((r for r in rows if r.startswith(row)), "")
        return at.partition("‹ ")[2].partition(" ›")[0]

    async def turn_to(row: str, language: str) -> None:
        """Finds the setting by its present name and goes on to ``language``."""
        app.inject({"key": "alt+5"})
        await _until(lambda: shell.chrome.page == "settings", "the Settings page")
        app.inject({"key": "/"})
        await shows("│ › ")
        app.inject({"text": row})
        # Other settings may begin with the same letters.
        await shows(f"› {row}", f"{row}  ‹")

        def marked() -> list[str]:
            return [line for line in app.screen() if line.startswith("│ › ")]

        for _ in range(9):
            before = marked()
            if any(f"› {row}  ‹" in line for line in before):
                break
            app.inject({"key": "down"})
            # the mark of the list itself: the page behind it changes too
            await _until(lambda: marked() != before, "the next setting")
        app.inject({"key": "enter"})
        await _until(lambda: "╭" not in screen() and chosen(row), "the row")
        for _ in LANGUAGES:
            before = chosen()
            if before == language:
                break
            app.inject({"key": "right"})
            # the value itself: a notice that goes by changes the screen too
            await _until(lambda: chosen() not in ("", before), "the next language")
        assert chosen() == language, screen()

    async def deny(prompt: str, no: str) -> None:
        event = OutputEvent(
            type="confirm",
            interactive=True,
            id=f"ask-{no}",
            payload={
                "prompt": "Allow tool: bash?",
                "tool": "bash",
                "detail": "rm -rf build",
                "options": [
                    {"id": "allow_once", "label": "Allow once", "style": "primary"},
                    {"id": "deny", "label": "Deny", "style": "danger"},
                ],
            },
        )
        router = shell.focused.agent.output_router
        answer = asyncio.create_task(router.emit_and_wait(event, timeout_s=60))
        await shows(prompt, "F2 ")
        await _settled()
        app.inject({"key": "f2"})
        await shows(f"✗  {no}")
        assert "Allow" not in screen() and "Deny" not in screen()
        hint = say("enter select · esc {esc}", esc=say("later"))
        assert hint in screen(), "the engine's own hint, once and without 'cancel'"
        assert screen().count("esc ") == 1, screen()
        box = [row for row in app.screen() if row.startswith("│")]
        assert not _left_in_english(box), screen()
        app.inject({"key": "enter"})
        assert (await asyncio.wait_for(answer, 30)).action_id == "deny"

    app.inject({"resize": (80, 30)})
    await _until(lambda: shell.size[0] == 80, "80 columns")
    await turn_to("Language", "Deutsch")
    for row, to, tab, talk, back, prompt, no in (
        (
            "Sprache",
            "繁體中文",
            "Arbeit",
            "Nachricht an",
            "esc zurück",
            "Darf sie einen Befehl ausführen?",
            "Ablehnen",
        ),
        ("語言", "auto", "工作", "傳訊息給", "esc 返回", "允許它執行指令？", "拒絕"),
    ):
        for number, page in enumerate(("graph", "work", "debug", "settings"), 2):
            app.inject({"key": f"alt+{number}"})
            await _until(lambda: shell.chrome.page == page, page)
            await asyncio.sleep(0.2)
            await shows(back, tab)
            assert not _left_in_english(app.screen()), screen()
        app.inject({"key": "alt+1"})
        await shows(talk, tab)
        await deny(prompt, no)
        await turn_to(row, to)
    assert KtuiConfig.load().language == "auto"
    app.inject({"key": "alt+1"})
    await shows("message ", "Work")
    app.inject({"resize": (100, 30)})
    await _until(lambda: shell.size[0] == 100, "100 columns")


async def _same_place_whatever_runs(shell: KtuiShell, app: App) -> None:
    """Full screen, a long conversation: the input box stays where it is before, during and
    after a turn in every width; crossing a limit keeps the draft, what is read and the keys.
    """

    def box() -> tuple[int, int, int]:
        rows = app.screen()
        y = next((i for i, line in enumerate(rows) if "╭" in line), -1)
        return y, rows[y].find("╭"), rows[y].find("╮")

    def screen() -> str:
        return "\n".join(app.screen())

    async def resize(columns: int) -> None:
        app.inject({"resize": (columns, 30)})
        await _until(lambda: shell.size[0] == columns, f"{columns} columns")
        app.sync()

    def said() -> str:
        """The row above the input (above the tabs, where there are some)."""
        rows, y = app.screen(), box()[0]
        return rows[y - 1 - ("#review" in rows[y - 1])].rpartition("│ ")[2].strip()

    def in_first(rail: bool) -> list[str]:
        """Which of the two the first column shows at work, where it is there."""
        rows = [row.partition("│")[0] for row in app.screen()] if rail else []
        both = ("◆ scout", "◆ moth")
        return [name for name in both if any(name in row for row in rows)]

    def third() -> bool:
        """Whether the third column has what both do."""
        return "▾ ◆ scout" in screen() and "▾ ◆ moth" in screen()

    out = shell.focused.output
    helper = next(e.output for e in shell.entries.values() if e is not shell.focused)
    for columns in (80, 99, 100, 120, 159, 160, 200):
        await resize(columns)
        before = box()
        rail, tabs = "creatures" in screen(), "#review" in app.screen()[before[0] - 1]
        assert (rail, tabs) == (columns >= 100, columns < 100), columns
        assert ("no tool or" in screen()) == (columns >= 160), columns
        # the box says whose it is, unless the tabs above it do
        border = app.screen()[before[0]][before[1] :]
        assert (shell.focused.view.name in border) == rail, columns
        assert not said().replace("│", ""), "a row is kept free"
        await out.on_processing_start()
        md = {"job_id": f"w{columns}", "task": "look around", "background": True}
        out.on_activity_with_metadata("subagent_start", "[agent_scout[1]] look", md)
        moth = {**md, "job_id": f"m{columns}"}
        helper.on_activity_with_metadata("subagent_start", "[agent_moth[1]] look", moth)
        shell.refresh()
        # all that runs stands in one place: the third column where there is one, and beside
        # it only what the creature on screen does
        wide = columns >= 160
        await _until(lambda: "kohakUwUing" in screen(), "the turn")
        await _until(
            lambda: third() if wide else "kohakUwUing · 2 running" in screen(),
            "both said",
        )
        assert box() == before and ("2 running" in said()) != wide, (columns, "during")
        assert third() == wide, columns
        # the first column hears of the other creature by itself
        listed = ["◆ scout"] * rail + ["◆ moth"] * (rail and not wide)
        await _until(lambda: in_first(rail) == listed, f"{columns}: {listed}")
        await out.on_processing_end()
        shell.refresh()
        await _until(lambda: "kohakUwUing" not in screen(), "the turn over")
        assert box() == before and said().startswith("2 running") != wide, columns
        out.on_activity_with_metadata("subagent_done", "[agent_scout[1]] seen", md)
        helper.on_activity_with_metadata("subagent_done", "[agent_moth[1]] seen", moth)
        shell.refresh()
        await _until(lambda: not re.search(r"\d running", screen()), "all over")
        assert box() == before and not said().replace("│", ""), (columns, "after")

    def top() -> str:
        numbers = (w for w in screen().split() if w.endswith("."))
        return next((w for w in numbers if w[:-1].isdigit()), "")

    await resize(120)
    app.inject({"text": "half a thought"}, {"key": "pageup"}, {"key": "pageup"})
    await _until(lambda: "half a thought" in screen(), "the draft")
    await _until(lambda: "more · ctrl+end" in screen(), "further up")
    read = ""
    while not read or read != top():
        read = top()
        await asyncio.sleep(0.1)
    for columns in (90, 170, 120):
        await resize(columns)
        await _until(lambda: top() == read, f"the same place at {columns} columns")
        assert "half a thought" in screen(), columns
    app.inject({"text": ", and the rest"}, {"key": "enter"})
    await _until(lambda: "> half" not in screen(), "it sent: the input had the keys")
    # the rail had the keys: without it they are the input's again
    await _until(lambda: "◯ helper" in screen(), "the rail")
    y = next(i for i, line in enumerate(app.screen()) if "◯ helper" in line)
    app.inject({"click": (8, y)})
    await asyncio.sleep(0.1)
    await resize(90)
    app.inject({"text": "typed"}, {"key": "left"}, {"text": "!"})
    await _until(lambda: "> type!d" in screen(), "typed into the input")
    app.inject({"key": "esc"})
    await _until(lambda: "> type" not in screen(), "cleared")
    # the tabs above the input switch, and alt+s goes to the Work page without the column
    app.inject(
        {"click": (app.screen()[box()[0] - 1].index("#review") + 1, box()[0] - 1)}
    )
    await _until(lambda: "you send as human" in screen(), "the channel")
    app.inject({"key": "alt+up"})
    await _until(lambda: "you send as human" not in screen(), "the creature")
    view = shell.focused.view
    view.render("media", "/files/clip.mp4", "the clip", "video")
    app.inject({"key": "alt+s"})
    await _until(lambda: shell.chrome.page == "work", "the Work page")
    await _until(lambda: "▶ the clip" in screen(), "what the conversation shows")
    shell.chrome.choose(f"art:{view.creature_id}:0")
    await _until(lambda: "open it in a player" in screen(), "the clip")
    app.inject({"key": "esc"})
    await _until(lambda: "enter read" in screen(), "the list")
    app.inject({"key": "esc"})
    await _until(lambda: shell.chrome.page == "chat", "the chat")
    await resize(100)


def _areas(app: App, color: str | None = None) -> list[set[tuple[int, int]]]:
    """The connected areas with ``color`` behind them (any colour without one)."""
    app.sync()
    left = set()
    for y, row in enumerate(app.screen_cells()):
        at = 0
        for symbols, _, bg, _ in row:
            for x in range(at, at := at + cell_len(symbols)):
                if bg and color in (None, bg):
                    left.add((x, y))
    areas = []
    while left:
        area, edge = set(), [left.pop()]
        while edge:
            x, y = edge.pop()
            area.add((x, y))
            near = {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & left
            left -= near
            edge.extend(near)
        areas.append(area)
    return areas


async def _one_area_has_the_keys(shell: KtuiShell, app: App) -> None:
    """Every page, wherever tab goes on it: violet is behind one thing, behind none while text
    is typed. In the terminal's own colours nothing else has a background."""
    pages = ("chat", "graph", "work", "debug", "settings")
    for theme, violet in (("kohaku-dark", "#312a7a"), ("terminal", None)):
        await _type(app, f"/theme {theme}")
        for columns in (80, 120, 200):
            app.inject({"resize": (columns, 30)})
            await _until(lambda: shell.size[0] == columns, f"{columns} columns")
            for number, page in enumerate(pages, 1):
                app.inject({"key": f"alt+{number}"})
                await _until(lambda: shell.chrome.page == page, page)
                for step in range(4):
                    # the chat: the input, the pages' tabs, the conversations, the input
                    lit = 0 if page == "chat" and step in (0, 3) else 1
                    await _until(
                        lambda: len(_areas(app, violet)) == lit,
                        f"{lit} violet: {(theme, columns, page, step)}",
                    )
                    app.inject({"key": "tab"})
            app.inject({"key": "alt+1"})
            await _until(lambda: shell.chrome.page == "chat", "chat")


# Its agent looks once, during the first turn of the creature.
WATCH = """
from kohakuterrarium import tool
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

@tool
def jot(text: str) -> str:
    '''Write a line down.'''
    return f"JOTTED {text}"

class Watch(BasePlugin):
    name = "watch"
    looked = False

    async def on_load(self, context):
        self.context = context

    async def post_llm_call(self, messages, response, usage, **more):
        if self.looked:
            return
        self.looked = True
        agent = await self.context.build_agent(
            AgentConfig(name="w", system_prompt="WATCH the shore.", tool_format="native"),
            role="watcher",
            llm=ScriptedLLM([ScriptEntry(calls=[("jot", {"text": "gulls"})]), "Noted."]),
            tools=[jot],
            io="headless",
        )
        async with agent:
            await agent.run("A PELICAN landed")
"""


@contextlib.contextmanager
def _records_held(session: RemoteSession) -> Iterator[None]:
    """The server does not answer what is asked of its records until this ends."""
    answered, viewed = asyncio.Event(), session.viewed

    async def late(view: str, **params) -> dict:
        await answered.wait()
        return await viewed(view, **params)

    session.viewed = late
    try:
        yield
    finally:
        session.viewed = viewed
        answered.set()


async def _read_records(shell: KtuiShell, app: App) -> None:
    """The Debug page: a call with its result among the events, as text and as JSON, only the
    calls, then the log following its newest line. A server that is slow with its records is
    waited for, and loses nothing that was typed. Ends in the conversation."""

    async def says(*words: str) -> None:
        def there() -> bool:
            screen = "\n".join(app.screen())
            return all(w in screen for w in words)

        try:
            await _until(there, " and ".join(words))
        except AssertionError as late:
            raise AssertionError(f"{late}; it shows:\n" + "\n".join(app.screen()))

    app.inject({"key": "alt+4"})
    await says("this terminal", "↑↓ pick")
    app.inject({"key": "right"})
    await says("you     print please", "small records")
    app.inject({"key": "/"})
    await says("Find in events")
    # words of the call that its row does not show
    app.inject({"text": "printer took"})
    await says("> printer took", "tool bash")
    app.inject({"key": "enter"})
    await _until(lambda: "> printer took" not in "\n".join(app.screen()), "it found it")
    await says("command", "took", "enter as JSON")
    app.inject({"key": "enter"})
    await says('"args": {')
    # what is typed on a page reaches no input, and the next view starts as text again
    app.inject({"text": "zz"}, {"key": "right"})
    await says("the whole prompt", "Execution model")
    app.inject({"key": "right"})
    await says("command", "took")
    assert "small record" not in "\n".join(app.screen()), "the calls only"
    app.inject({"key": "right"})
    await says("this terminal")
    # a server is another process, whose lines are not among those of this terminal
    logging.getLogger("kohakuterrarium").removeHandler(shell.chrome.logs)
    shell.chrome.logs.add("12:00:00 W earlier: a line before it")
    shell.chrome.logs.add("12:00:00 W probe: one more line")
    await says("from   probe", "one more line")
    app.inject({"key": "up"})
    await says("from   earlier")
    held = shell.chrome.pages.debug.record()
    shell.chrome.logs.add("12:00:01 W probe: and another")
    await says("warning probe: and")
    assert shell.chrome.pages.debug.record() == held, "it stays on what is read"
    # the agent that a plugin ran beside the creature has records of its own
    app.inject({"key": "right"})
    await says("you     print please")
    app.inject({"key": "w"})
    await says("whose records", "watch · watcher")
    with _records_held(shell.engine.session):
        app.inject({"text": "watcher"}, {"key": "enter"})
        await says("watch · watcher", "reading the records…")
    await says("you     A PELICAN landed", "jot  gulls")
    app.inject({"key": "right"})
    await says("WATCH the shore.")
    app.inject({"key": "right"})
    await says("JOTTED gulls")
    with _records_held(shell.engine.session):
        app.inject({"key": "w"})
        await says("whose records")
        app.inject({"text": "alice"}, {"key": "enter"})
        await says("> alice", "reading the records…")
        await _settled()
    await says("command", "took")
    app.inject({"key": "esc"})
    await _until(lambda: shell.chrome.page == "chat", "the conversation again")
    assert "> zz" not in "\n".join(app.screen())


def _creature(monkeypatch, tmp_path, script, name: str = "solo") -> Creature:
    def _fake_create(config, llm=None):
        return ScriptedLLM(script)

    monkeypatch.setattr(_bootstrap_llm_mod, "create_llm_provider", _fake_create)
    monkeypatch.setattr(_agent_init_mod, "create_llm_provider", _fake_create)
    cfg = AgentConfig(
        name=name,
        llm_profile="openai/gpt-4-test",
        model="gpt-4",
        provider="openai",
        api_key_env="",
        system_prompt="You are a test agent.",
        include_tools_in_prompt=True,
        include_hints_in_prompt=False,
        tool_format="bracket",
        agent_path=tmp_path,
        input=InputConfig(type="none"),
        output=OutputConfig(type="stdout"),
    )
    agent = Agent(cfg)
    return Creature(creature_id=name, name=name, agent=agent)


async def _drop(session: RemoteSession) -> None:
    """Break the link as a network would; one that is still being opened cannot break."""
    await _until(lambda: session.line.up, "an open link")
    await session.drop()


async def _until(
    predicate: Callable[[], bool], what: str, budget: float = 40.0
) -> None:
    deadline = time.monotonic() + budget
    while not predicate():
        if time.monotonic() > deadline:
            shown = App.newest.history()[-60:] if App.newest else []
            raise AssertionError("\n".join([f"timed out waiting for {what}", *shown]))
        await asyncio.sleep(0.02)


async def _settled() -> None:
    """A question that F2 opens takes keys at once only after it was there for a moment."""
    await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)


def _seen(app: App) -> str:
    return "\n".join(app.history())


def _page_text(app: App) -> str:
    return "\n".join(app.screen())


def _words(app: App, words: tuple[str, ...]) -> list[str]:
    """Those of ``words`` that one reading of the screen shows."""
    screen = "\n".join(app.screen())
    return [word for word in words if word in screen]


def _key_line(app: App) -> str:
    """The lowest row with text. Inline, rows below it stay empty after the row that says a
    turn runs is gone."""
    return next((row for row in reversed(app.screen()) if row.strip()), "")


def _page(app: App) -> list:
    """The rows above the notices, which come and go by themselves."""
    return app.screen_cells()[:20]


def _left(app: App) -> str:
    """What the list of a page says."""
    return "\n".join(line.partition("│")[0] for line in app.screen()[1:])


class _ModelList(BaseHTTPRequestHandler):
    """A provider's ``/models``: one model no preset knows."""

    def do_GET(self) -> None:
        body = json.dumps(
            {"data": [{"id": "fresh-model", "context_window": 64000}]}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


async def _type(app: App, text: str, key: str = "enter") -> None:
    app.inject({"text": text}, {"key": key})
    # the composer takes typed text at human pace; wait until it was submitted
    await asyncio.sleep(0.05 + 0.012 * len(text))


async def test_the_first_start_without_a_model(monkeypatch, tmp_path) -> None:
    """No model yet: the offer opens once and then waits, as does the first message; a wrong address is put right
    and the creature answers the message."""
    creature = _creature(monkeypatch, tmp_path, [], "newcomer")
    creature.agent._adopt_llm(DeferredLLMProvider("No key. Run something."), "")
    monkeypatch.setattr(everywhere, "LOOKS_EVERY", 0.1)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "new-install"))
    monkeypatch.setenv("LC_ALL", "en")
    monkeypatch.setattr(local_servers, "_ADDRESSES", {})
    monkeypatch.setattr(logins.shutil, "which", lambda _name: None)
    app = App(backend="test", size=(110, 40), interrupt="event")

    def screen() -> str:
        return "\n".join(app.screen())

    async with Terrarium() as engine:
        await engine.add_creature(creature)
        shell = KtuiShell(
            engine, "newcomer", KtuiConfig(renderer="fullscreen"), app=app
        )
        shell.attach(creature)
        with fake_model_server() as server, real_llm_providers():
            server.reply = "hello from the server"
            run = asyncio.create_task(shell.run())
            await _until(lambda: "What would you like first?" in screen(), "the ways")
            await _until(lambda: "A Gems that looks" in screen(), "both of them")
            await _settled()
            app.inject({"key": "enter"})
            await _until(lambda: "Add a provider · No key" in screen(), "the offer")
            await _until(lambda: "My own server or" in screen(), "the open list")
            # A hand that is quicker than KT: it has heard of nothing yet.
            app.inject({"key": "esc"}, {"text": "who are you"}, {"key": "enter"})
            await _until(lambda: "F2 to answer" in screen(), "the waiting line")
            await _until(lambda: "queued · who are you" in screen(), "the held message")
            await _until(
                lambda: "waits here" in _seen(app) or "waits here" in screen(),
                "the reason it is held",
            )
            assert server.requests == []

            await _settled()
            app.inject({"key": "f2"})
            await _until(lambda: "My own server or" in screen(), "the sources")
            await _type(app, "own server")
            await _until(lambda: "Address of the server" in screen(), "the address")
            app.inject({"key": "esc"})
            await _until(lambda: "My own server or" in screen(), "the open list")
            assert "queued · who are you" in screen()
            await _settled()
            # Pasted before KT has heard of the choice: never into the message below.
            app.inject({"text": "own server"}, {"key": "enter"}, {"paste": "sk-secret"})
            app.inject({"key": "enter"})
            await _until(lambda: "Address of the server" in screen(), "the address")
            assert "sk-secret" not in _seen(app)
            await _type(app, "http://127.0.0.1:9/v1")
            await _until(lambda: "Change the address" in screen(), "the problem")
            assert "queued · who are you" in screen()
            app.inject({"key": "right"}, {"key": "enter"})
            await _until(lambda: "› http://127.0.0.1:9/v1" in screen(), "the address")
            app.inject({"key": "ctrl+u"})
            await _type(app, server.base_url)
            await _until(lambda: "Do creatures ask before" in screen(), "the question")
            assert "queued · who are you" in screen()
            assert screen().count("Yes, ask me first") == 1
            app.inject({"key": "down"}, {"key": "enter"})
            await _until(lambda: "hello from the server" in screen(), "the answer")
            assert not approvals.asks()
            assert "queued" not in screen() and "F2 to answer" not in screen()
            asked = [body["messages"][-1]["content"] for body in server.chats]
            assert "who are you" in str(asked[-1])

            shell.composing.suggest("What can you do?")
            await _until(lambda: "What can you do?" in screen(), "the suggestion")
            await _type(app, "just this")
            await _until(lambda: len(server.chats) > len(asked), "the second message")
            assert server.chats[-1]["messages"][-1]["content"] == "just this"
            shell.composing.suggest("What can you do?")
            await _type(app, "")
            await _until(
                lambda: ("What can you do?" in str(server.chats[-1]["messages"][-1])),
                "the suggestion as it was",
            )

            # A key pasted before KT has heard which provider it is for.
            sent = len(server.chats)
            await _type(app, "/login")
            await _until(lambda: "which provider?" in screen(), "the providers")
            app.inject({"text": "openrouter"}, {"key": "enter"}, {"paste": "sk-secret"})
            app.inject({"key": "enter"})
            await _until(lambda: "API key for openrouter" in screen(), "the key")
            assert "sk-secret" not in _seen(app) + screen() + shell.composing.draft
            app.inject({"key": "esc"})
            await _until(lambda: shell.dialogs == 0, "the end of it")
            assert len(server.chats) == sent
            shell.exit()
            await asyncio.wait_for(run, 30)


@pytest.mark.real_llm_provider
async def test_the_tutorial_without_a_model(monkeypatch, tmp_path) -> None:
    """Without a model the tutorial plays its script: five lessons, one waiting question
    each, the last one in the session that was closed and resumed."""
    monkeypatch.setattr(everywhere, "LOOKS_EVERY", 0.1)
    monkeypatch.setattr(lessons, "CHECK_SECONDS", 0.05)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "learner"))
    monkeypatch.setenv("LC_ALL", "en")
    monkeypatch.setattr(DemoProvider, "chunk_seconds", 0)
    home = tutorial.begin("en")
    app = App(backend="test", size=(120, 44), mode="fullscreen", interrupt="event")

    def screen() -> str:
        return "\n".join(app.screen())

    async def next_step(title: str, action: str, *, opened: bool = False) -> None:
        """Answer a lesson; ``opened`` after a choice of the user, else it waits for F2."""
        await _until(lambda: title in screen(), title)
        await _settled()
        if not opened:
            app.inject({"key": "f2"})
        await _until(lambda: action in screen(), action)
        app.inject({"key": "enter"})

    saved = tmp_path / "practice-sessions"
    async with Terrarium(session_dir=str(saved)) as engine:
        guide = await engine.add_creature(
            str(home), pwd=str(practice_folder()), io="none"
        )
        shell = KtuiShell(
            engine, guide.creature_id, KtuiConfig(renderer="fullscreen"), app=app
        )
        shell.attach(guide)
        running = asyncio.create_task(shell.run())
        await next_step("1/5  Creatures", "Ask what is in the folder", opened=True)
        await _until(lambda: "There are three files" in screen(), "the answer")
        await next_step("1/5  Creatures", "See what guide has")
        await _until(lambda: "practice_check" in screen(), "the card")
        app.inject({"key": "enter"})
        await next_step("1/5  Creatures", "Next lesson", opened=True)

        await next_step("2/5  Tools", "Ask it to write a file", opened=True)
        await _until(lambda: "[ ] Reply to Robin" in screen(), "what it would write")
        assert not (practice_folder() / "list.md").exists()
        # the call is not told as running while it is the user's turn
        assert "waiting for your answer" in screen() and "1 running" not in screen()
        await _settled()
        app.inject({"key": "f2"})
        await _until(lambda: "Allow once" in screen(), "the answers")
        app.inject({"key": "down"})
        await _until(lambda: "› •  Allow once" in screen(), "one that is chosen")
        # a bottom split, a side pane and back: it stays chosen, under what it is about
        asked = "Allow it to write list.md?"
        for size, times in (((120, 10), 1), ((43, 38), 2), ((120, 44), 2)):
            app.inject({"resize": size})
            app.sync()
            # as it is drawn before ktui knows of the size
            assert "path: list.md" in screen() and "› •  Allow once" in screen(), size
            await _until(
                lambda: shell.size == size
                and screen().count(asked) == times
                and ("Settings" in screen()) is (size == (120, 44)),
                f"the question and the tabs of pages at {size}",
            )
            assert "path: list.md" in screen() and "› •  Allow once" in screen(), size

        # every answer stands there whole, in each language and at each size
        def missing() -> list[str]:
            said = "".join(screen().replace("│", " ").split())
            answers = [one["label"] for one in shell.interactions.current.options()]
            assert len(answers) == 4
            return [one for one in answers if "".join(one.split()) not in said]

        for language in (*LANGUAGES[1:], "en"):
            app.inject({"key": "esc"})
            await _until(lambda: len(missing()) == 4, "the dialog closed")
            monkeypatch.setenv("LC_ALL", language)
            await _settled()
            app.inject({"key": "f2"})
            # in ten rows the long answers in German are a list that scrolls
            low = [] if language == "de" else [(120, 10)]
            for size in (*low, (43, 38), (120, 44)):
                app.inject({"resize": size})
                await _until(
                    lambda: shell.size == size and not missing(),
                    f"every answer in {language} at {size}",
                )
        app.inject({"key": "down"})
        await _until(lambda: "› •  Allow once" in screen(), "it is chosen again")
        app.inject({"key": "enter"})
        await _until(lambda: "Five tasks are in" in screen(), "the file")
        assert (practice_folder() / "list.md").is_file()

        # asked for it again and refused: one plain line for the user
        await _settled()
        await _type(app, script("en").send["list"])
        await _until(lambda: shell.interactions.count == 2, "the question again")
        app.inject({"key": "alt+j"})
        await _until(lambda: "Allow it to write list.md?" in screen(), "the next one")
        await _settled()
        app.inject({"key": "f2"})
        await _until(lambda: "Allow once" in screen(), "the answers")
        app.inject({"key": "enter"})
        await _until(lambda: "You said no to write." in screen(), "the refusal")
        assert not any(word in screen() for word in ("ERROR", "permgate"))
        assert "waiting for your answer" not in screen()
        await next_step("2/5  Tools", "Next lesson")

        await next_step("3/5  Channels", "Add reviewer and ask it", opened=True)
        await _until(lambda: "found a task I missed" in screen(), "the reviewer")
        await next_step("3/5  Channels", "Next lesson")

        # what a lesson sends goes to the guide, whoever is on screen
        reviewer = next(c for c in engine.list_creatures() if c.name == "reviewer")
        shell.focus(reviewer.creature_id)
        await next_step("4/5  Background", "Start a check", opened=True)
        await _until(lambda: "in the background (ctrl+b)" in screen(), "the job")
        await next_step("4/5  Background", "Ask something else")
        await _until(lambda: "Reply to Robin first" in screen(), "the answer meanwhile")
        assert guide.agent.executor.get_running_jobs()
        await next_step("4/5  Background", "Next lesson")

        await next_step("5/5  Sessions", "Stop it and come back", opened=True)
        await asyncio.wait_for(running, 30)
        assert Path(shell.next_session).is_file()
    assert not setup_state.load().first_answer, "a demo is no answer"

    app = App(backend="test", size=(120, 44), interrupt="event")
    async with Terrarium(session_dir=str(saved)) as engine:
        graph = await engine.adopt_session(shell.next_session)
        guide = next(c for c in engine.list_creatures() if c.name == "guide")
        assert guide.graph_id == graph
        shell = KtuiShell(
            engine, guide.creature_id, KtuiConfig(renderer="fullscreen"), app=app
        )
        shell.attach(guide)
        running = asyncio.create_task(shell.run())
        await next_step("5/5  Sessions", "Finish")
        await _until(lambda: "Use KT from your phone" in screen(), "what comes next")
        assert "kt gems new Ruby" in screen(), "nothing else leads to a Gems here"
        assert setup_state.load().lesson == ""

        # on to a model, and to the question how to begin, without the lessons just had
        with fake_model_server() as server:
            app.inject({"key": "enter"})
            await _until(lambda: "My own server or" in screen(), "the sources")
            await _type(app, "own server")
            await _until(lambda: "Address of the server" in screen(), "the address")
            await _type(app, server.base_url)
            await _until(lambda: "Do creatures ask before" in screen(), "the question")
            app.inject({"key": "enter"})
            await _until(lambda: "How do you want to begin" in screen(), "the ways")
        assert "Design my own" in screen() and "five short lessons" not in screen()
        shell.exit()
        await asyncio.wait_for(running, 30)


async def _read_a_running_job(shell: KtuiShell, app: App, name: str) -> None:
    """The Work page on a call that prints: its newest line, back up while more arrive, stopped,
    and the conversation again. ``name`` is the creature on screen."""

    def lines() -> list[str]:
        return [line.rpartition("│")[2].strip() for line in app.screen()]

    def printed() -> list[str]:
        return [line for line in lines() if line.startswith(("early", "late"))]

    def below() -> list[str]:
        return [line for line in lines() if "more · ctrl+end" in line]

    await _type(app, "print please")
    jobs = shell.focused.view.jobs
    await _until(lambda: jobs, "the running call")
    # a line of the user after it is what one ctrl+c stops
    wait = f'!"{Path(sys.executable).as_posix()}" -c "import time; time.sleep(60)"'
    app.inject({"text": wait}, {"key": "enter"})
    await _until(lambda: len(jobs) == 2, "a line of the user beside it")
    app.inject({"key": "ctrl+c"})
    await _until(lambda: len(jobs) == 1, "the end of that line")
    assert [job.name for job in jobs.values()] == ["bash"]
    app.inject({"key": "alt+3"})
    await _until(lambda: "late" in "".join(printed()[-1:]), "its newest line")
    screen = "\n".join(app.screen())
    assert "› ⚙ bash" in screen, "the page opens on what runs"
    assert "running" in screen and "s stop" in screen
    assert "…" not in app.screen()[-1].split("esc back")[0], "whole keys only"
    newest = printed()[-1]
    await _until(lambda: printed()[-1] > newest, "the next lines, by themselves")

    # read further up: what arrives meanwhile does not move it
    app.inject({"key": "pageup"})
    await _until(lambda: below(), "the lines before")
    held, more = printed(), below()
    await _until(lambda: below() != more, "more lines below")
    # the page may have got a line taller
    assert all(now == before for now, before in zip(printed(), held))
    app.inject({"key": "ctrl+end"})
    await _until(lambda: "late" in "".join(printed()[-1:]), "the end again")

    # letters without a meaning here never reach the hidden input
    app.inject({"text": "xyz"}, {"key": "enter"})
    app.inject({"key": "s"})
    await _until(lambda: "› ◯ bash" in "\n".join(app.screen()), "it stopped")
    await _until(
        lambda: any(line.startswith("stopped ") for line in lines()), "said beside it"
    )
    assert "late" in "".join(printed()), "and can still be read"
    app.inject({"key": "esc"})
    await _until(lambda: shell.chrome.page == "chat", "the conversation again")
    assert shell.focused.view.name == name and "> xyz" not in "\n".join(app.screen())


# Leaves two programs behind, notes them and its own group, and may stay or talk on.
LEAVES_TWO = """
import os, subprocess, sys, time
if sys.argv[1] == "start":
    quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    wait = [sys.executable, "-c", "import time; time.sleep(60)"]
    print(*(subprocess.Popen(wait, **quiet).pid for _ in "ab"), flush=True)
else:
    group = os.getpgrp() if hasattr(os, "getpgrp") else 0
    left = subprocess.check_output([sys.executable, __file__, "start"], text=True)
    open(sys.argv[2], "w").write(f"{left.strip()} {group}")
    print("noted by", sys.argv[1], flush=True)
    if sys.argv[1] == "talk":
        for number in range(100_000_000):
            print("said", number, flush=True)
    time.sleep(0 if sys.argv[1] == "go" else 60)
"""


class _Lines:
    """The user's ``!`` lines in a server: each leaves a helper and a program that has a
    window. The server is no part of their process group, so that a stop does not reach it.
    """

    def __init__(self, shell: KtuiShell, app: App, folder: Path, monkeypatch) -> None:
        self.shell, self.app, self.folder = shell, app, folder
        # The program with a window of the last line; those before it have ended, and
        # Windows gives their ids to others.
        self.open: set[int] = set()
        (folder / "leaves.py").write_text(LEAVES_TWO, encoding="utf-8")
        monkeypatch.setattr(terminal, "with_window", lambda these: self.open & {*these})

    async def left_by(self, how: str) -> tuple[psutil.Process, psutil.Process]:
        """Types a line and waits until it said so, while it may still run."""
        note = self.folder / f"left by {how}"
        note.unlink(missing_ok=True)
        python, script = Path(sys.executable).as_posix(), self.folder / "leaves.py"
        line = f'!"{python}" "{script.as_posix()}" {how} "{note.as_posix()}"'
        self.app.inject({"text": line}, {"key": "enter"})
        await _until(lambda: note.exists() and note.read_text(), f"the line to {how}")
        helper, shown, group = note.read_text(encoding="utf-8").split()
        assert not hasattr(os, "getpgrp") or int(group) != os.getpgrp()
        self.open = {int(shown)}
        await _until(
            lambda: "noted by" in self._screen(), f"what the line to {how} says"
        )
        return psutil.Process(int(helper)), psutil.Process(int(shown))

    async def ended(self, left: tuple[psutil.Process, psutil.Process]) -> None:
        helper, shown = left
        await _until(lambda: not _alive(helper), "the end of the helper")
        assert _alive(shown), "a program with a window stays open"
        shown.kill()

    def runs(self) -> list[str]:
        return [job.name for job in self.shell.focused.view.jobs.values()]

    def _screen(self) -> str:
        return "\n".join(self.app.screen())

    async def one_after_the_other(self) -> None:
        """One that ends leaves both running; stopped by key and on the Work page only the
        program with a window stays. One that talks without an end is shown as it talks.
        """
        app, screen = self.app, self._screen
        kept = await self.left_by("go")
        await _until(lambda: not self.runs(), "its end")
        assert all(map(_alive, kept))
        for one in kept:
            one.kill()

        left = await self.left_by("stay")
        await _until(lambda: "esc esc" in screen(), "how to stop it")
        assert self.runs() == ["!"]
        app.inject({"key": "esc"})
        await _until(lambda: "esc again" in _key_line(app), "the first press")
        assert self.runs() == ["!"]
        app.inject({"key": "esc"})
        await _until(lambda: not self.runs(), "the stop by key")
        await self.ended(left)

        def newest() -> int:
            return max(map(int, re.findall(r"said (\d+)", screen())), default=0)

        left = await self.left_by("talk")
        await _until(lambda: newest() > 2000, "what it says, as it comes")
        assert "output left out" in screen()
        app.inject({"key": "alt+3"})
        await _until(lambda: "› ⚙ !" in screen() and newest(), "it on the Work page")
        seen = newest()
        await _until(lambda: newest() > seen, "its next lines")
        app.inject({"key": "s"})
        await _until(lambda: not self.runs(), "the stop on the page")
        await self.ended(left)
        app.inject({"key": "alt+1"})
        await _until(lambda: self.shell.chrome.page == "chat", "the conversation")


def _alive(process: psutil.Process) -> bool:
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


async def _change_a_note(shell: KtuiShell, app: App) -> None:
    """The creature's memory on the Work page: a note is read, edited, and deleted from its
    menu. Ends in the conversation."""

    def screen() -> str:
        return "\n".join(app.screen())

    await _type(app, "/memory set plan LINE ONE")
    await _until(lambda: "Saved note 'plan'" in screen(), "the note")
    app.inject({"key": "alt+3"})
    await _until(lambda: "≡ plan" in screen(), "the note in the list")
    plan = Place(page=WORK, area=DETAIL, item=f"note:{shell.focus_id}:plan")
    shell.chrome.go(plan)
    await _until(lambda: "changed by you" in screen(), "who wrote it")
    app.inject({"key": "e"})
    await _until(lambda: "Note plan" in screen(), "the text to edit")
    app.inject({"text": " MORE"}, {"key": "enter"})
    await _until(lambda: "Note plan" not in screen(), "saved")
    await _until(lambda: screen().count("LINE ONE MORE") >= 2, "listed and read as new")
    app.inject({"key": "enter"})
    await _until(lambda: "delete" in screen(), "what can be done with it")
    assert "keep it for later sessions" in screen()
    assert "share it with the team" not in screen(), "it is alone in its graph"
    app.inject({"text": "delete"}, {"key": "enter"})
    await _until(lambda: "≡ plan" not in screen(), "gone")
    app.inject({"key": "esc"}, {"key": "alt+1"})
    await _until(lambda: shell.chrome.page == "chat", "the conversation again")
    await _type(app, "/memory")
    await _until(lambda: "The memory is empty" in screen(), "nothing left")


async def _invite_an_outside_agent(shell: KtuiShell, app: App, url: str) -> None:
    """On the Graph page: ``i`` gives the line, the card closes once the agent used it, the
    agent is in the picture with a mark of its own, and the list of them takes it out again.
    """
    screen = lambda: "\n".join(app.screen())  # noqa: E731
    app.inject({"key": "i"})
    await _until(lambda: "Come into this session" in screen(), "the ways to connect")
    app.inject({"key": "down"}, {"key": "enter"})
    await _until(lambda: "Privileged" in screen(), "the two kinds")
    app.inject({"key": "down"}, {"key": "enter"})
    await _until(lambda: "kt-link join" in screen(), "the line to give away")
    code = re.search(r"kt-link join (\S+)", screen()).group(1)
    async with httpx.AsyncClient(base_url=f"{url}/api/link", timeout=30) as agent:
        joined = await agent.post("/join", json={"code": code, "name": "claude"})
        assert joined.status_code == 200, joined.text
        await _until(lambda: "Give this to the agent" not in screen(), "the card shut")
        await _until(lambda: "◇ claude" in screen(), "the agent in the picture")
        assert "outside KT" in screen()
        rows = {i["label"]: i["detail"] for i in shell.board.items()}
        assert rows["◇ claude"].endswith("outside KT")
        (seat,) = [e for e in shell.entries.values() if e.view.name == "claude"]
        assert seat.creature.is_privileged

        app.inject({"key": "i"})
        await _until(lambda: "in this session · privileged" in screen(), "who is here")
        app.inject({"key": "enter"})
        await _until(lambda: "Take it out" in screen(), "what to do with it")
        app.inject({"key": "right"}, {"key": "enter"})
        await _until(lambda: len(shell.entries) == 1, "the agent gone")
        await _until(lambda: "◇ claude" not in screen(), "and from the picture")
        call = {"name": "who", "arguments": {}}
        headers = {"Authorization": f"Bearer {joined.json()['key']}"}
        refused = await agent.post("/call", json=call, headers=headers)
        assert refused.status_code in (401, 403), refused.text


def _kept_output(engine: Terrarium, name: str) -> Path:
    """Where what the stopped call of :func:`_read_a_running_job` wrote is."""
    jobs = engine.get_creature(name).agent.executor.job_store.get_all_statuses()
    (path,) = [job.output_file for job in jobs if job.state is JobState.CANCELLED]
    return path


class TestKtuiWorkflow:
    @pytest.mark.timeout(120)
    async def test_chat_queue_approval_commands_and_exit(self, monkeypatch, tmp_path):
        """Chat with a tool, queue while busy, hide and answer an approval, run commands."""
        monkeypatch.setattr(everywhere, "LOOKS_EVERY", 0.1)
        monkeypatch.setattr(lessons, "CHECK_SECONDS", 0.05)
        script = [
            ScriptEntry("[/echo]ping[echo/]", match="hello"),
            ScriptEntry("direct done", match="echoed:ping"),
            ScriptEntry("", match="wake up", breaks=True),
            ScriptEntry("", match="wake up", breaks=True),
            ScriptEntry("awake now", match="wake up"),
            ScriptEntry(
                'Here is the plan.\n\n<ui title="Plan cost">\n'
                '<state seats={8} plan="team"/>\n'
                '<let price={plan == "team" ? 29 : 49}/>\n'
                '<stat label="Monthly">${fmt(seats * price)}</stat>\n'
                '<steps items={["Pick", "Ship"]} current={1}/>\n'
                "</ui>\n\nThat's all.",
                match="ui please",
                chunk_size=10,
                delay_per_chunk=0.03,
            ),
            ScriptEntry(
                'Pick a size.\n\n<ui title="Plan">\n<state seats={8}/>\n'
                "<let total={seats * 29}/>\n"
                '<slider label="Seats" bind="seats" min={1} max={50}/>\n'
                '<stat label="Monthly">${fmt(total)}</stat>\n'
                '<button send="Go with {seats} seats">Choose</button>\n</ui>',
                match="form please",
            ),
            ScriptEntry("ten it is", match="Go with 10 seats"),
            ScriptEntry(
                "[/echo]a[echo/]\n[/echo]b[echo/]\n[/echo]c[echo/]\n[/echo]d[echo/]",
                match="four calls",
            ),
            ScriptEntry("batch done", match="echoed:d"),
            ScriptEntry("[/gate][gate/]", match="slow please"),
            ScriptEntry("slow finished", match="gate opened"),
            ScriptEntry("[/gate][gate/]", match="hold on"),
            # the folded message's call ends on the tool result, so it is the fallback
            ScriptEntry("queued reply"),
        ]
        creature = _creature(monkeypatch, tmp_path, script)
        gate = _GateTool()
        for tool in (_EchoTool(), gate):
            creature.agent.registry.register_tool(tool)
            creature.agent.executor.register_tool(tool)

        app = App(backend="test", size=(100, 30), interrupt="event", report_keys=True)
        config = KtuiConfig(renderer="inline")
        async with Terrarium() as engine:
            await engine.add_creature(creature)
            shell = KtuiShell(engine, "solo", config, app=app)
            shell.attach(creature)
            run = asyncio.create_task(shell.run())
            await _until(lambda: shell.composer is not None, "the composer")

            # a turn with a direct tool: user message, folded ✓ tool cell, the answer
            await _type(app, "hello there")
            await _until(lambda: "direct done" in _seen(app), "the first answer")
            seen = _seen(app)
            assert "hello there" in seen
            assert "✓ echo" in seen and "echoed:ping" in seen, seen

            # the model's service is away: ktui says when it is asked again, alt+t asks now
            await _type(app, "wake up")
            for nth in (1, 2):
                again = f"({nth} of 20)"
                await _until(lambda: again in "\n".join(app.screen()), again)
                await _until(lambda: "alt+t try now" in _key_line(app), "its key")
                app.inject({"key": "alt+t"})
            await _until(lambda: "awake now" in _seen(app), "the answer at last")
            await _until(
                lambda: "of 20" not in "\n".join(app.screen()), "the line gone"
            )

            # ktui reports kt.ui, so the model is taught <ui>, and a block in a reply is drawn
            await _type(app, "ui please")
            await _until(lambda: "That's all." in _seen(app), "the reply with a block")
            seen = _seen(app)
            prompt = creature.agent.llm.last_messages[0]["content"]
            assert "### Inline components" in prompt, "the ui.declarative prompt"
            assert "Plan cost" in seen and "Monthly  $232" in seen, seen
            assert "✓ Pick" in seen and "● Ship" in seen, seen
            assert (
                "<ui" not in seen and "<stat" not in seen
            ), "no markup reaches the screen"

            # an interactive block: tab reaches its slider, the let value follows, the button
            # sends a message, the state is saved for the reply's turn, the next turn freezes it
            await _type(app, "form please")
            await _until(
                lambda: "tab to use" in "\n".join(app.screen()), "the live form"
            )
            app.inject({"key": "tab"}, {"key": "right"}, {"key": "right"})
            await _until(
                lambda: "Monthly  $290" in "\n".join(app.screen()), "the updated total"
            )
            # the block has the keys: the key line names them, and how to leave
            await _until(
                lambda: "esc leave " in _key_line(app)
                and "←→ change" in _key_line(app),
                "the block's keys",
            )
            app.inject({"key": "down"}, {"key": "enter"})
            await _until(
                lambda: "ten it is" in _seen(app), "the button's message answered"
            )
            assert not shell.ui_host.inside, "sending gives the keys back to the input"
            assert "› Go with 10 seats" in _seen(app)
            saved = creature.agent.output_router.inline_ui._states
            await _until(lambda: saved, "the saved block state")
            assert list(saved.values()) == [{"seats": 10}], saved
            assert "tab to use" not in "\n".join(
                app.screen()
            ), "frozen by the next turn"

            # a kt.ui widget a tool opens: drawn by the same mapper, its state goes to the
            # widget service and its button sends a named widget message, never a user turn
            spec = convert_block(
                '<ui>\n<state n={3}/>\n<slider label="Workers" bind="n" min={1} max={8}/>\n'
                "<text>will start {n} workers</text>\n</ui>"
            )
            spec["root"]["children"].append(
                {
                    "type": "button",
                    "label": "Start",
                    "send": "start",
                    "data": {"n": "{{ n }}"},
                }
            )
            turns = _seen(app).count("› ")
            widgets = creature.agent.output_router.widgets
            handle = await widgets.open("kt.ui", spec, title="Deploy", routing="drop")
            await _until(
                lambda: "will start 3 workers" in "\n".join(app.screen()), "widget"
            )
            waiter = asyncio.create_task(handle.wait({"start"}, timeout_s=10))
            app.inject({"key": "tab"}, {"key": "right"}, {"key": "right"})
            # same-length text: the redraw must not come from a stale render cache
            await _until(
                lambda: "will start 5 workers" in "\n".join(app.screen()), "the redraw"
            )
            assert handle.state == {"n": 5}, handle.state
            app.inject({"key": "down"}, {"key": "enter"})
            msg = await waiter
            assert msg is not None and (msg.name, msg.data) == ("start", {"n": 5})
            await handle.update(state={"n": 7}, title="Deploy now")
            await _until(
                lambda: "will start 7 workers" in "\n".join(app.screen()), "tool update"
            )
            assert "Deploy now" in "\n".join(app.screen())
            await handle.close()
            await _until(
                lambda: "tab to use" not in "\n".join(app.screen()), "frozen on close"
            )
            assert _seen(app).count("› ") == turns, "the widget started no turn"
            assert not shell.tool_widgets.open

            # a side note: opened and closed at once, it stays as one line of the conversation
            note = {
                "type": "accordion",
                "title": "↺ An earlier session",
                "children": [{"type": "code", "value": "what the creature read"}],
            }
            line = await widgets.open(
                "kt.ui", {"layout": "line", "root": note}, interactive=False
            )
            await line.close()
            await _until(lambda: "↺ An earlier session" in _seen(app), "the side note")
            assert "what the creature read" not in _seen(app)

            # four calls in a row fold into one web-style batch line, sealed into scrollback
            await _type(app, "four calls please")
            await _until(
                lambda: "batch done" in _seen(app), "the batched turn's answer"
            )
            seen = _seen(app)
            assert "✓ 4 tool calls  echo ×4  ▸" in seen, seen
            assert "echoed:a" not in seen, "folded: the calls are inside the batch"

            # Enter while the agent works queues the message; KT folds it into the running
            # turn (moving the blocking tool to the background), so it lands as a user message
            await _type(app, "slow please")
            await _until(
                lambda: "gate" in "\n".join(app.screen()), "the running gate tool"
            )
            # a call that waits for another job says for which one
            tell = creature.agent.output_router.notify_activity
            waits = {"job_id": next(iter(shell.focused.view.jobs))}
            held = {"waiting_for": "bash_6ebd80aa", "waiting_for_about": "npm run dev"}
            tell("tool_waiting", "", metadata={**waits, **held})
            told = "waiting for bash npm run dev"
            await _until(lambda: told in "\n".join(app.screen()), "the wait")
            tell("tool_waiting", "", metadata={**waits, "waiting_for": ""})
            await _until(lambda: told not in "\n".join(app.screen()), "its end")
            await _type(app, "and then this")
            await _until(
                lambda: "queued reply" in _seen(app), "the queued message's answer"
            )
            assert "and then this" in _seen(app)
            assert "queued · and then this" not in "\n".join(app.screen())
            gate.gate.set()
            await _until(
                lambda: "slow finished" in _seen(app), "the backgrounded tool's result"
            )
            seen = _seen(app)
            assert "gate  background" in seen, "a promoted call closes its cell at once"
            assert "background result delivered · gate\n" in seen + "\n"
            assert "gate[" not in seen

            # esc never stops at the first press: a draft goes first (↑ brings it back), then
            # the last line says what a second one does, and another key takes that back
            gate.gate = asyncio.Event()
            await _type(app, "hold on")
            await _until(lambda: shell.focused.view.jobs, "the second gate call")
            app.inject({"text": "half a thought"})
            await _until(lambda: "esc clear" in "\n".join(app.screen()), "the draft")
            app.inject({"key": "esc"})
            await _until(
                lambda: "half a thought" not in "\n".join(app.screen()), "cleared"
            )
            await _until(lambda: "esc esc stop" in "\n".join(app.screen()), "the hint")
            app.inject({"key": "up"})
            await _until(
                lambda: "half a thought" in "\n".join(app.screen()), "the draft again"
            )
            # down again: the empty input it was opened from
            app.inject({"key": "down"}, {"text": "other"}, {"key": "ctrl+c"})
            app.inject({"key": "esc"})
            await _until(
                lambda: "esc again stops solo" in "\n".join(app.screen()), "the warning"
            )
            app.inject({"text": "x"}, {"key": "backspace"}, {"key": "esc"})
            await asyncio.sleep(0.2)
            assert "esc again stops solo" in "\n".join(app.screen())
            assert shell.is_busy(shell.focused) and "◯ Stopped by you" not in _seen(app)
            app.inject({"key": "esc"})
            await _until(lambda: "◯ Stopped by you" in _seen(app), "the interrupt")
            await _until(lambda: not shell.is_busy(shell.focused), "the idle prompt")

            # an approval is only announced: what is typed, pasted or repeated stays in the
            # input and answers nothing; F2 opens it on Deny, and typing there chooses nothing
            router = creature.agent.output_router

            def screen() -> str:
                return "\n".join(app.screen())

            def approval(event_id: str, prompt: str, **about) -> asyncio.Task:
                event = OutputEvent(
                    type="confirm",
                    interactive=True,
                    id=event_id,
                    payload={
                        "prompt": prompt,
                        "detail": "rm -rf build",
                        "options": [
                            {
                                "id": "allow_once",
                                "label": "Allow once",
                                "style": "primary",
                            },
                            {"id": "allow_session", "label": "Always allow"},
                            {"id": "deny", "label": "Deny", "style": "danger"},
                        ],
                        **about,
                    },
                )
                return asyncio.create_task(router.emit_and_wait(event, timeout_s=60))

            # the path of an image, dropped or pasted, is the image
            picture = tmp_path / "a shot.png"
            picture.write_bytes(b"an image")
            app.inject({"paste": f'"{picture}"'})
            await _until(lambda: "a shot.png · 8 B]" in screen(), "the image")
            assert str(tmp_path) not in "".join(screen().split())
            app.inject({"key": "backspace"})
            await _until(lambda: "a shot.png · 8 B]" not in screen(), "no image")

            # F2 opens one that only just came up too; what is pressed with it is lost
            monkeypatch.setattr(interactions, "SETTLE_SECONDS", 600)
            with monkeypatch.context() as unseen:
                unseen.setattr(interactions, "UNSEEN_SECONDS", 600)
                early = approval("ask-0", "Allow tool: glob?")
                await _until(lambda: "F2 to answer" in screen(), "the first approval")
                app.inject({"key": "f2"})
                await _until(lambda: "› ✗  Deny" in screen(), "its dialog at once")
                app.inject({"key": "down"}, {"key": "enter"}, {"text": "y"})
                app.sync()
                await asyncio.sleep(0.1)
                assert "› ✗  Deny" in screen() and not early.done()
                router.submit_reply(UIReply(event_id="ask-0", action_id="deny"))
                await _until(lambda: "✗  Deny" not in screen(), "the input")
            app.inject({"text": "fix"})
            answer = approval("ask-1", "Allow tool: bash?")
            app.inject({"text": " 2 files y1"})
            await _until(lambda: "F2 to answer" in screen(), "the announced approval")
            app.inject({"text": "22"})
            await _until(lambda: "fix 2 files y122" in screen(), "the draft")
            assert "enter or F2" not in screen(), "enter would send the draft"
            assert "rm -rf build" in screen()
            assert "waiting" not in screen(), "the notice says it, once"
            assert not answer.done(), "nothing answers an approval by itself"
            assert "✗  Deny" not in screen(), "it is only announced"
            monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
            await _settled()
            app.inject({"key": "f2"})
            await _until(lambda: "› ✗  Deny" in screen(), "the dialog, on Deny")
            # docked: it sits where the input box was, under what it is about
            assert "fix 2 files" not in screen() and "rm -rf build" in screen()
            # in a split of ten rows the question stands once, with what it is about
            for size, times in (((120, 10), 1), ((43, 38), 2), ((100, 30), 2)):
                app.inject({"resize": size})
                app.sync()
                # as it is drawn before ktui knows of the size
                assert "rm -rf build" in screen() and "› ✗  Deny" in screen(), size
                await _until(
                    lambda: shell.size == size
                    and screen().count("Allow tool: bash?") == times,
                    f"the question at {size}",
                )
                assert "rm -rf build" in screen() and "› ✗  Deny" in screen(), size
            # put off and wanted again in one delivery
            app.inject({"key": "esc"}, {"key": "f2"})
            app.sync()
            await _until(lambda: "› ✗  Deny" in screen(), "the same dialog again")
            app.inject({"text": "2 always allow"}, {"key": "enter"})
            await _until(lambda: "no matches" in screen(), "typing finds no answer")
            assert not answer.done()
            app.inject({"key": "esc"})
            await _until(
                lambda: "fix 2 files y122" in screen() and "F2 to answer" in screen(),
                "the draft is back",
            )
            assert not answer.done()

            # a second one waits its turn: alt+j announces it without giving it the keys
            kept = "\n".join(f"kept {n}" for n in range(9))
            change = {"path": "a.md", "old": kept, "new": f"{kept}\nadded"}
            second = approval(
                "ask-1b", "Allow tool: edit?", tool="edit", args=shown_args(change)
            )
            await _until(lambda: "? 2 waiting" in screen(), "both waiting")
            assert "Allow tool: bash?" in screen() and "1 of 2" in screen()
            app.inject({"key": "alt+j"}, {"text": "1"}, {"key": "alt+j"})
            await _until(lambda: "fix 2 files y1221" in screen(), "still the input's")
            app.inject({"key": "f2"})
            await _until(lambda: "› ✗  Deny" in screen(), "the first one's dialog")
            # answered by its second row; the keys go back to the input, not to the second
            app.inject({"key": "down"}, {"key": "enter"})
            reply = await asyncio.wait_for(answer, 30)
            assert reply.action_id == "allow_once"
            await _until(
                lambda: "Allow it to change a.md?" in screen(), "the second announced"
            )
            assert "path: a.md" in screen() and "+ added" in screen(), "what changes"
            assert "kept 3" not in screen()
            app.inject({"text": "1"})
            await _until(lambda: "fix 2 files y12211" in screen(), "the input again")
            assert not second.done() and "✗  Deny" not in screen()

            # ctrl+k lists what waits first, the oldest on top; enter opens it, nothing more
            third = approval("ask-1c", "Allow tool: glob?")
            await _until(lambda: "? 2 waiting" in screen(), "two again")
            app.inject({"key": "ctrl+k"})
            await _until(lambda: "needs you · solo" in screen(), "the palette")
            assert "fix 2 files" not in screen(), "in place of the input"
            waits = [line for line in app.screen() if "needs you" in line]
            assert ["change a.md?" in waits[0], "glob?" in waits[1]] == [
                True,
                True,
            ], waits
            app.inject({"key": "enter"})
            await _until(lambda: "› ✗  Deny" in screen(), "the oldest one's dialog")
            assert "Allow it to change a.md?" in screen()
            assert not second.done() and not third.done()
            # from a dialog too: it closes unanswered
            app.inject({"key": "ctrl+k"})
            await _until(lambda: "esc close" in screen(), "the palette over it")
            assert "✗  Deny" not in screen() and shell.interactions.count == 2
            app.inject({"text": "no such thing"}, {"key": "enter"})
            await _until(lambda: "nothing found" in screen(), "no match")
            app.inject({"key": "esc"})
            await _until(lambda: "fix 2 files y12211" in screen(), "the draft kept")

            # from the active row (↓), enter opens it and enter again denies
            await _settled()
            app.inject({"key": "down"}, {"key": "enter"})
            await _until(lambda: "› ✗  Deny" in screen(), "the dialog from the row")
            app.inject({"key": "enter"})
            assert (await asyncio.wait_for(second, 30)).action_id == "deny"
            router.submit_reply(UIReply(event_id="ask-1c", action_id="deny"))
            await asyncio.wait_for(third, 30)
            await _until(lambda: "waiting" not in screen(), "the row cleared")
            await _until(lambda: "fix 2 files y12211" in screen(), "the draft kept")
            app.inject(*[{"key": "backspace"}] * 20)

            # with nothing typed the oldest one that waits follows an answer by itself; what
            # is pressed before it was seen is lost
            monkeypatch.setattr(interactions, "UNSEEN_SECONDS", 600)
            row = [approval(f"row-{n}", f"Allow tool: row{n}?") for n in range(1, 5)]
            await _until(lambda: "? 4 waiting" in screen(), "four waiting")
            await _settled()
            # enter opens it too, with nothing typed
            app.inject({"key": "enter"})
            await _until(lambda: "row1? · 1 of 4" in screen(), "the first")
            app.inject({"key": "enter"})
            # it is announced a moment before its dialog is drawn
            await _until(lambda: "row2? · 2 of 4" in screen(), "the second")
            await _until(lambda: "› ✗  Deny" in screen(), "its dialog")
            app.inject({"key": "down"}, {"key": "enter"}, {"text": "y"})
            app.sync()
            await asyncio.sleep(0.1)
            assert "› ✗  Deny" in screen() and [r.done() for r in row] == [
                True,
                *[False] * 3,
            ]
            # that one is answered elsewhere: the keys are the input's again
            router.submit_reply(UIReply(event_id="row-2", action_id="deny"))
            await _until(lambda: "✗  Deny" not in screen(), "the input")
            monkeypatch.setattr(interactions, "UNSEEN_SECONDS", 0)
            await _settled()
            app.inject({"key": "f2"})
            await _until(lambda: "row3? · 2 of 3" in screen(), "the third")
            app.inject({"key": "enter"})
            await _until(lambda: "row4? · 3 of 3" in screen(), "the last")
            app.inject({"key": "enter"})
            replies = await asyncio.wait_for(asyncio.gather(*row), 30)
            assert {reply.action_id for reply in replies} == {"deny"}
            await _until(lambda: "waiting" not in screen(), "nothing waits")

            # one that arrives soon after an answer follows it too, on Deny
            monkeypatch.setattr(interactions, "FOLLOWS_SECONDS", 600)
            soon = approval("soon-1", "Allow tool: soon1?")
            await _until(lambda: "soon1?" in screen(), "it is announced")
            await _until(lambda: "› ✗  Deny" in screen(), "it opened by itself")
            app.inject({"key": "enter"})
            assert (await asyncio.wait_for(soon, 30)).action_id == "deny"
            # not once something was typed, also when the input is empty again
            await _until(lambda: "waiting" not in screen(), "the input")
            app.inject({"text": "n"})
            await _until(lambda: "> n" in screen(), "typed")
            app.inject({"key": "backspace"})
            await _until(lambda: "> n" not in screen(), "empty again")
            typed = approval("soon-2", "Allow tool: soon2?")
            await _until(lambda: "F2 to answer" in screen(), "announced")
            await asyncio.sleep(0.1)
            assert "✗  Deny" not in screen() and not typed.done()
            await _settled()
            app.inject({"key": "f2"})
            await _until(lambda: "› ✗  Deny" in screen(), "opened by hand")
            # and not later
            monkeypatch.setattr(interactions, "FOLLOWS_SECONDS", 0)
            app.inject({"key": "enter"})
            await asyncio.wait_for(typed, 30)
            late = approval("late-1", "Allow tool: late1?")
            await _until(lambda: "F2 to answer" in screen(), "announced")
            await asyncio.sleep(0.1)
            assert "✗  Deny" not in screen()
            router.submit_reply(UIReply(event_id="late-1", action_id="deny"))
            await asyncio.wait_for(late, 30)

            # "never ask again" tells whose creatures that is about; ctrl+k takes it back
            never = [
                {"id": "never_ask", "label": "Never", "reach": asking.ALL},
                {"id": "deny", "label": "Deny", "style": "danger"},
                {"id": "allow_once", "label": "Allow once"},
            ]
            ends = approval("permgate_n", "", tool="n", options=never)
            await _until(lambda: "to answer" in screen(), "it is announced")
            await _settled()
            app.inject({"key": "f2"})
            await _until(
                lambda: "in any conversation" in screen(), "how far it reaches"
            )
            app.inject({"key": "down"}, {"key": "enter"})
            await asyncio.wait_for(ends, 30)
            asking.end_with(asking.host_file(), "permgate_n")
            await _until(
                lambda: "All of KT no longer asks" in screen(), "whom it is about"
            )
            app.inject({"key": "ctrl+k"}, {"text": "ask as before"})
            await _until(lambda: "› ? Ask as before" in screen(), "the way back")
            app.inject({"key": "enter"})
            await _until(
                lambda: "asks again, as before" in screen(), "it is taken back"
            )
            assert not asking.host_file().exists()

            # answered by another client (the web UI): the card and the waiting item go away
            other = OutputEvent(
                type="confirm",
                interactive=True,
                id="ask-2",
                payload={"prompt": "Allow tool: write?", "options": []},
            )
            waiting = asyncio.create_task(router.emit_and_wait(other, timeout_s=60))
            await _until(
                lambda: "Allow tool: write?" in "\n".join(app.screen()),
                "the second card",
            )
            router.submit_reply(UIReply(event_id="ask-2", action_id="confirm"))
            assert (await asyncio.wait_for(waiting, 30)).action_id == "confirm"
            await _until(
                lambda: "Allow tool: write? · answered elsewhere: Yes" in _seen(app),
                "the card closed by the other client",
            )
            assert app.sync(20)
            assert "F2 to answer" not in screen(), "the notice goes with it"
            assert shell.interactions.count == 0

            # the job that asked was stopped: the card says so
            gone = OutputEvent(
                type="confirm",
                interactive=True,
                id="ask-gone",
                payload={"prompt": "Allow tool: edit?", "options": []},
            )
            waiting = asyncio.create_task(router.emit_and_wait(gone))
            await _until(
                lambda: "Allow tool: edit?" in "\n".join(app.screen()), "the third card"
            )
            waiting.cancel()
            await _until(
                lambda: "Allow tool: edit? · cancelled" in _seen(app),
                "the card of the stopped job closed",
            )
            await _until(
                lambda: not any(l.startswith("│ Allow tool") for l in app.screen()),
                "the third card gone from the screen",
            )

            # a multi-select question: the default is ticked, space ticks more, enter answers
            # every ticked id in option order (one id, not a list, for single choice)
            options = [{"id": c, "label": c.title()} for c in ("red", "green", "blue")]
            pick = OutputEvent(
                type="selection",
                interactive=True,
                id="ask-3",
                payload={
                    "prompt": "Pick colours",
                    "multi": True,
                    "options": options,
                    "default": ["green"],
                },
            )
            asked = asyncio.create_task(router.emit_and_wait(pick, timeout_s=60))
            await _until(lambda: "Red · Green · Blue" in screen(), "the options")
            await _settled()
            app.inject({"key": "f2"})
            await _until(lambda: "☑ Green" in screen(), "the ticked default")
            app.inject(
                {"key": "down"}, {"key": "down"}, {"text": " "}, {"key": "enter"}
            )
            reply = await asyncio.wait_for(asked, 30)
            assert reply.values == {"selected": ["green", "blue"]}, reply
            single = OutputEvent(
                type="selection",
                interactive=True,
                id="ask-4",
                payload={"prompt": "Pick one", "options": options},
            )
            asked = asyncio.create_task(router.emit_and_wait(single, timeout_s=60))
            await _until(lambda: "Pick one" in screen(), "single choice")
            await _settled()
            app.inject({"key": "f2"})
            await _until(lambda: "› Red" in screen(), "its list")
            app.inject({"key": "down"}, {"key": "enter"})
            reply = await asyncio.wait_for(asked, 30)
            assert reply.values == {"selected": "green"}, reply

            # local and unknown commands
            await _type(app, "/theme tokyo-night")
            await _until(
                lambda: KtuiConfig.load().theme == "tokyo-night", "the saved theme"
            )
            # what a Gem or an outside agent set for every screen is taken, once
            save_prefs(
                {"theme": "light", "kt.attention.attentionSound": True}, everywhere=True
            )
            await _until(
                lambda: (KtuiConfig.load().theme, KtuiConfig.load().attention["bell"])
                == ("kohaku-light", True),
                "the light theme and the bell",
            )
            await _type(app, "/theme tokyo-night")
            save_prefs({"theme": "light"})
            await asyncio.sleep(5 * everywhere.LOOKS_EVERY)
            assert KtuiConfig.load().theme == "tokyo-night", "chosen here, it stays"
            # the page's light or dark says nothing about this terminal
            await _type(app, "/theme auto")
            save_prefs(
                {"theme": "dark", "kt.attention.attentionSound": False}, everywhere=True
            )
            await _until(lambda: not KtuiConfig.load().attention["bell"], "no bell")
            assert KtuiConfig.load().theme == "auto", "it still follows the terminal"
            await _type(app, "/definitely-not-a-command")
            await _until(
                lambda: "unknown command" in _seen(app), "the unknown-command error"
            )

            # / lists the commands under the input box; what is typed narrows them, tab fills
            # one in, enter runs the one the list is on, esc closes the list
            app.inject({"text": "/"})
            await _until(lambda: "/new  start another" in screen(), "the commands")
            assert "| > /" in screen().replace("│", "|"), "typed in the input box"
            app.inject({"text": "att"})
            await _until(lambda: "/new" not in screen(), "fewer of them")
            app.inject({"key": "enter"})
            await _until(lambda: "> /attach " in screen(), "it needs a path: filled in")
            app.inject({"key": "esc"})
            await _until(
                lambda: "next message" not in screen() and "> /attach" in screen(),
                "the list closed and what was typed left",
            )
            app.inject({"key": "esc"})
            await _until(lambda: "message solo" in screen(), "the input empty")
            app.inject({"text": "/them"})
            await _until(lambda: "/theme  colour" in screen(), "the theme command")
            app.inject({"key": "enter"})
            await _until(lambda: "kohaku-light" in screen(), "the list of themes")
            app.inject({"key": "esc"})
            await _until(lambda: "message solo" in screen(), "the input box back")

            # whoever looks for a Gems is led to the list of them, not to the plugin inside
            # it; without a KT to ask it says why, and the input is there again
            def no_server() -> dict:
                raise RuntimeError("KT has no room here")

            monkeypatch.setattr(ktui_kt, "ensure_server", no_server)
            app.inject({"key": "ctrl+k"})
            await _until(lambda: "a name, a command" in screen(), "the palette")
            app.inject({"text": "gem"})
            await _until(lambda: "›   /gems " in screen(), "the command found first")
            app.inject({"key": "enter"})
            await _until(
                lambda: "KT has no room here" in screen(), "why there is no list"
            )
            await _until(lambda: "message solo" in screen(), "the input box again")

            # bare /model opens the picker (not a printed list); esc leaves the model alone
            before = creature.agent.llm_identifier()
            await _type(app, "/model")
            await _until(
                lambda: any("Model · solo · now" in line for line in app.screen()),
                "the model picker",
            )
            # docked where the input box was, with a provider column; no mode switch
            await asyncio.sleep(0.2)
            screen = app.screen()
            assert not any("message solo" in line for line in screen), "input replaced"
            assert any(" │ " in line and "openai" in line for line in screen), screen
            assert shell.mode == "inline"
            app.inject({"key": "esc"})
            await _until(
                lambda: not any("Model · solo" in line for line in app.screen()),
                "the picker closed",
            )
            await _until(
                lambda: any("message solo" in line for line in app.screen()),
                "the input box back",
            )
            assert creature.agent.llm_identifier() == before

            # completing a file: the keys say what they do to the list, esc closes it alone
            (tmp_path / "tidepool.md").write_text("crab", encoding="utf-8")
            (tmp_path / "tidelands").mkdir()
            creature.agent.workspace.set(tmp_path)
            app.inject({"text": "read @tide"})
            await _until(lambda: "tidelands/" in _page_text(app), "the files")
            await _until(lambda: "enter fill in" in _key_line(app), "its keys")
            assert "esc close" in _key_line(app) and "send" not in _key_line(app)
            app.inject({"key": "esc"})
            await _until(lambda: "tidelands/" not in _page_text(app), "closed")
            await _until(lambda: "enter send" in _key_line(app), "sending again")
            assert "read @tide" in _page_text(app)
            app.inject({"text": "p"})
            await _until(lambda: "tidepool.md" in _page_text(app), "listed anew")
            app.inject({"key": "enter"})
            await _until(lambda: "@tidepool.md " in _page_text(app), "filled in")
            await _until(lambda: "enter send" in _key_line(app), "and closed")
            app.inject({"key": "esc"})
            await _until(lambda: "@tidepool.md" not in _page_text(app), "cleared")

            # \ + enter is a newline, not a send
            app.inject({"text": "first line\\"}, {"key": "enter"}, {"text": "second"})
            await _until(
                lambda: "second" in "\n".join(app.screen()), "the second composer line"
            )
            assert "first line" in "\n".join(app.screen())
            assert "› first line" not in _seen(app), "nothing was sent yet"
            app.inject({"key": "enter"})
            await _until(
                lambda: "› first line\n  second" in _seen(app), "one two-line message"
            )
            await _until(lambda: not shell.is_busy(shell.focused), "the idle prompt")

            # the first time enter downloads the stickers; one is chosen by its words, and sent as them
            pack, checksum = packed(tmp_path / "friends")
            site = FixtureSite()
            site.file("/pack.zip", pack, "application/zip")
            address = f"{site.url('/pack.zip')}#sha256={checksum}"
            monkeypatch.setenv("KT_STICKERS_URL", address)
            await _type(app, "/sticker")
            await _until(lambda: "Download the" in _page_text(app), "the question")
            await _settled()
            app.inject({"key": "enter"})
            await _until(lambda: "Cat hugs you" in "\n".join(app.screen()), "the list")
            app.inject({"text": "tired"})
            await _until(
                lambda: "Cat hugs you" not in "\n".join(app.screen()), "one that fits"
            )
            app.inject({"key": "enter"})
            await _until(lambda: f"› {TIRED}" in _seen(app), "the sticker sent")
            site.close()
            await _until(lambda: not shell.is_busy(shell.focused), "its answer")

            # a sub-agent's trace: listed on the board, opened docked, live, then kept
            out = shell.focused.output
            job = {"job_id": "sa-1"}
            out.on_activity_with_metadata(
                "subagent_start",
                "[explore] find the flaky test",
                {**job, "task": "find the flaky test", "background": True},
            )
            # Two calls of one tool overlap, and the later one ends first.
            for step, call, tool, detail in (
                ("start", "c1", "grep", "in a.py"),
                ("start", "c2", "grep", "in b.py"),
                ("done", "c2", "grep", "3 matches"),
                ("start", "c3", "read", "b.py"),
                ("done", "c3", "read", "40 lines"),
            ):
                md = {**job, "tool": tool, "detail": detail, "call": call}
                out.on_activity_with_metadata(
                    f"subagent_tool_{step}", f"[explore] {tool}", md
                )
            app.inject({"key": "ctrl+b"})
            await _until(
                lambda: "⚙ explore  find the flaky test" in "\n".join(app.screen()),
                "the running sub-agent on the board",
            )
            app.inject({"key": "enter"})
            await _until(
                lambda: "3 tool calls" in "\n".join(app.screen()), "the trace's body"
            )
            screen = "\n".join(app.screen())
            assert "sub-agent trace" in screen and "find the flaky test" in screen
            assert "e list calls" in screen and "s stop" in screen
            app.inject({"text": "e"})
            await _until(
                lambda: "3 matches" in "\n".join(app.screen()), "the calls listed"
            )
            assert "e group calls" in "\n".join(app.screen())
            (found,) = [line for line in app.screen() if "3 matches" in line]
            assert "in b.py" in found
            out.on_activity_with_metadata(
                "subagent_done",
                "[explore] done",
                {**job, "result": "it is test_retry, a timing race"},
            )
            await _until(
                lambda: "timing race" in "\n".join(app.screen()),
                "the open trace following the result",
            )
            assert "s stop" not in "\n".join(app.screen()), "nothing left to stop"
            # closed and the board wanted in one delivery, while KT is busy
            app.inject({"key": "esc"}, {"key": "ctrl+b"})
            app.sync()
            await _until(
                lambda: "✓ explore  find the flaky test" in "\n".join(app.screen()),
                "the board right after the trace",
            )
            app.inject({"key": "esc"})
            await _until(
                lambda: any("message solo" in line for line in app.screen()),
                "the input box back after the trace",
            )
            await _type(app, "/agents")
            await _until(
                lambda: "✓ explore  find the flaky test" in "\n".join(app.screen()),
                "the finished sub-agent kept on the board",
            )
            app.inject({"key": "esc"})
            await _until(
                lambda: any("message solo" in line for line in app.screen()),
                "the input box back after the board",
            )

            # /config: one categorised list; enter asks for the new value, or switches, and
            # the list is back
            await _type(app, "/config")
            await _until(
                lambda: any("Settings" in line for line in app.screen()), "/config"
            )
            screen = "\n".join(app.screen())
            for section in ("display", "models", "behaviour"):
                assert section in screen, screen
            app.inject({"text": "tool calls"})
            await asyncio.sleep(0.3)
            app.inject({"key": "enter"})
            await _until(lambda: "high lists every" in _page_text(app), "its options")
            app.inject({"key": "down"}, {"key": "enter"})
            await _until(
                lambda: KtuiConfig.load().verbosity == "high", "the saved verbosity"
            )
            await _until(lambda: "type to filter" in _page_text(app), "the list again")
            app.inject({"text": "bell"}, {"key": "enter"})
            await _until(lambda: "off · a bell with" in _page_text(app), "switched off")
            assert not KtuiConfig.load().attention["bell"]
            app.inject({"key": "enter"})
            await _until(lambda: "on · a bell with" in _page_text(app), "and on")
            # what holds for the whole KT is switched in the list as well
            assert approvals.asks()
            app.inject({"key": "ctrl+u"}, {"text": "ask before"}, {"key": "enter"})
            await _until(lambda: not approvals.asks(), "no asking")
            await _until(lambda: "off · before they" in _page_text(app), "said there")
            app.inject({"key": "enter"})
            await _until(approvals.asks, "asking again")
            await _until(lambda: "on · before they" in _page_text(app), "said again")
            # every group is there in another language too
            app.inject({"text": "language"}, {"key": "enter"})
            await _until(lambda: "auto follows" in _page_text(app), "the languages")
            app.inject({"text": "繁體"}, {"key": "enter"})
            await _until(lambda: "你的模型" in _page_text(app), "all in Chinese")
            app.inject({"key": "enter"})
            await _until(lambda: "日本語" in _page_text(app), "the languages again")
            app.inject({"text": "English"}, {"key": "enter"})
            await _until(lambda: "type to filter" in _page_text(app), "in English")
            # a value that is refused is asked for again, with what was typed
            app.inject({"text": "log files"}, {"key": "enter"})
            await _until(lambda: "0 keeps all" in _page_text(app), "the days")
            app.inject({"text": "2x"}, {"key": "enter"})
            await _until(lambda: "not saved: Days" in _page_text(app), "why not")
            await _until(lambda: "› 2x" in _page_text(app), "what was typed")
            app.inject({"key": "backspace"}, {"text": "0"}, {"key": "enter"})
            await _until(lambda: log_files.load_settings().keep_days == 20, "saved")
            await _until(lambda: "message solo" in _page_text(app), "the input back")

            # ctrl+k finds one by its name and opens the list on it
            app.inject({"key": "ctrl+k"})
            await _until(lambda: "esc close" in _page_text(app), "the palette")
            app.inject({"text": "window title"})
            await _until(lambda: "≡ Window title" in _page_text(app), "the setting")
            app.inject({"key": "enter"})
            await _until(lambda: "type to filter" in _page_text(app), "the list")
            app.inject({"key": "enter"})
            await _until(lambda: "off · the terminal" in _page_text(app), "changed")
            assert not KtuiConfig.load().attention["title"]
            app.inject({"key": "enter"})
            await _until(lambda: "on · the terminal" in _page_text(app), "changed back")
            assert KtuiConfig.load().attention["title"]
            app.inject({"key": "esc"})
            await _until(lambda: "message solo" in _page_text(app), "the input again")

            await _type(app, "/config")
            await _until(
                lambda: "type to filter settings" in "\n".join(app.screen()),
                "the settings picker",
            )
            await _type(app, "Browse provider models")
            asked = ("choose provider", "deepseek", "opencode-go", "qwen")
            await _until(
                lambda: _words(app, asked) == list(asked),
                "the provider catalog picker",
            )
            app.inject({"key": "esc"})
            await _until(
                lambda: "message solo" in "\n".join(app.screen()),
                "the input box after cancelling discovery",
            )

            # a sign-in: esc ends it, and leaving ktui during one does not wait for it
            flows: list[str] = []

            async def waits(*args, **kwargs):
                flows.append("begun")
                try:
                    await asyncio.Event().wait()
                finally:
                    flows.append("ended")

            monkeypatch.setattr(codex_flow, "has_browser", lambda: True)
            monkeypatch.setattr(ktui_sign_in, "has_browser", lambda: True)
            monkeypatch.setattr(codex_flow, "browser_login", waits)
            monkeypatch.setattr(codex_flow, "code_login", waits)
            await _type(app, "/login codex")
            await _until(
                lambda: "Sign in to Codex" in "\n".join(app.screen()), "the sign-in"
            )
            await _until(lambda: flows == ["begun"], "the browser way")
            app.inject({"key": "esc"})
            await _until(lambda: flows == ["begun", "ended"], "its end")
            await _until(
                lambda: "message solo" in "\n".join(app.screen()),
                "the input box after the sign-in",
            )
            await _type(app, "/login codex")
            await _until(lambda: flows.count("begun") == 2, "the second sign-in")
            shell.exit()
            await asyncio.wait_for(run, 30)
            await _until(lambda: flows.count("ended") == 2, "the end of the second")
            assert (
                creature.agent.output_router.default_output is not shell.focused.output
            )

    async def test_the_conversation_of_one_that_left_opens_over_the_input(
        self, monkeypatch, tmp_path
    ):
        used = {"prompt_tokens": 1200, "completion_tokens": 30}
        answer = [ScriptEntry("the newt has slept", usage=used)]
        app = App(backend="test", size=(100, 30), interrupt="event", report_keys=True)

        def screen():
            return "\n".join(app.screen())

        async with Terrarium(session_dir=tmp_path / "sessions") as engine:
            root = _creature(monkeypatch, tmp_path, ["root here"], "root")
            await engine.add_creature(root)
            newt = _creature(monkeypatch, tmp_path, answer, "newt")
            await engine.add_creature(newt, graph=root.graph_id)
            shell = KtuiShell(engine, "root", KtuiConfig(renderer="inline"), app=app)
            shell.attach(root)
            shell.attach(newt)
            run = asyncio.create_task(shell.run())
            await _until(lambda: shell.composer is not None, "the composer")
            await _type(app, "@newt how did you sleep")
            await _until(
                lambda: newt.status == "idle" and newt.agent.llm.call_log, "it"
            )
            await engine.remove_creature(newt)
            await _until(lambda: "newt" not in shell.entries, "the newt gone")
            app.inject({"key": "ctrl+k"})
            await _until(lambda: shell.palette.covers, "the palette")
            await _type(app, "newt")
            await _until(
                lambda: "newt left" in screen()
                and "how did you sleep" in screen()
                and "the newt has slept" in screen(),
                "what it said",
            )
            app.inject({"key": "esc"})
            await _until(lambda: "message root" in screen(), "the input box back")
            shell.exit()
            await asyncio.wait_for(run, 30)

    @pytest.mark.timeout(120)
    async def test_second_creature_buffers_until_focused(self, monkeypatch, tmp_path):
        """``@name`` talks to another creature; its reply waits off-screen until /focus.
        Then full screen: rail, tabs, a channel tab that sends, aux tabs, sizes saved.
        """
        saved = tmp_path / "ktui.json"
        monkeypatch.setattr(KtuiConfig, "default_path", staticmethod(lambda: saved))
        monkeypatch.setattr(output_page, "EVERY", 0.1)
        monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
        root = _creature(monkeypatch, tmp_path, ["root here"], "root")
        helper = _creature(
            monkeypatch,
            tmp_path,
            [
                ScriptEntry('[/bash]\n@@command="echo first"\n[bash/]', match="hi"),
                "helper reply",
                ScriptEntry(_printer(tmp_path), match="print please"),
                ScriptEntry("[/gate][gate/]", match="work quietly"),
                ScriptEntry("the gate is open", match="gate opened"),
            ],
            "helper",
        )
        gate = _GateTool()
        for tool in (BashTool(), gate):
            helper.agent.registry.register_tool(tool)
            helper.agent.executor.register_tool(tool)
        app = App(backend="test", size=(100, 30), interrupt="event", report_keys=True)
        async with Terrarium() as engine:
            await engine.add_creature(root)
            await engine.add_creature(helper)
            shell = KtuiShell(engine, "root", KtuiConfig(renderer="inline"), app=app)
            shell.attach(root)
            shell.attach(helper)
            run = asyncio.create_task(shell.run())
            await _until(lambda: shell.composer is not None, "the composer")

            def screen():
                return "\n".join(app.screen())

            await _type(app, "@helper hi")
            await _until(
                lambda: "helper reply"
                in str(
                    helper.agent.controller.conversation.get_last_assistant_message()
                ),
                "helper's answer",
            )
            # nothing runs: ctrl+b still lists who is here
            app.inject({"key": "ctrl+b"})
            await _until(
                lambda: "Creatures · jobs · approvals" in screen(), "the board"
            )
            app.inject({"key": "esc"})
            await _until(lambda: "Creatures · jobs" not in screen(), "closed again")
            unread = shell.entries["helper"].view
            await _until(lambda: unread.unread > 0, "the unread count")
            assert unread.unread == 1, "one answer, whatever it did before it"
            assert "helper reply" not in _seen(app), "unfocused output stays off-screen"

            await _type(app, "/focus helper")
            await _until(lambda: "helper reply" in _seen(app), "the replayed backlog")
            seen = _seen(app)
            assert seen.index("── helper ──") < seen.index("helper reply")
            assert shell.focused.creature is helper
            assert unread.unread == 0

            # a creature that joins the graph while ktui runs is attached and can be talked to
            used = {"prompt_tokens": 1200, "completion_tokens": 30}
            reply = ScriptEntry("late reply", match="hey", usage=used)
            late = _creature(monkeypatch, tmp_path, [reply], "late")
            await engine.add_creature(late, graph=helper.graph_id)
            await _until(lambda: "late" in shell.entries, "the late creature attached")
            await _type(app, "@late hey")
            await _until(
                lambda: late.agent.controller.conversation.get_last_assistant_message()
                is not None,
                "late's answer",
            )

            # and one that leaves the engine is let go, the one shown too, with what it asked
            await _type(app, "/focus late")
            await _until(lambda: shell.focused.creature is late, "late shown")
            ask = OutputEvent(
                type="confirm",
                interactive=True,
                id="late-asks",
                payload={"prompt": "Shall I go on?"},
            )
            asked = asyncio.create_task(late.agent.output_router.emit_and_wait(ask))
            await _until(
                lambda: "Shall I go on?" in "\n".join(app.screen()), "its question"
            )
            await engine.remove_creature(late)
            await _until(lambda: "late" not in shell.entries, "the late creature gone")
            await _until(
                lambda: "Shall I go on?" not in "\n".join(app.screen()),
                "nor its question",
            )
            assert not run.done()
            asked.cancel()
            await _type(app, "@helper")
            await _until(lambda: shell.focused.creature is helper, "back")

            # one whom only a channel held here goes on in a session of its own: told
            # with how to reach it, and reached by its name like before
            scout = _creature(monkeypatch, tmp_path, ["found it"], "scout")
            await engine.add_creature(scout)
            await engine.connect(helper, scout, channel="tips")
            await _until(lambda: "scout" in shell.entries, "the scout attached")
            await engine.disconnect(helper, scout, channel="tips")
            told = "scout now lives in a session of its own · @scout opens it"
            await _until(lambda: told in _seen(app), "where the scout is")
            assert "scout left" not in _seen(app)
            await _type(app, "@scout")
            await _until(lambda: shell.focused.creature is scout, "the scout shown")
            await _type(app, "@helper")
            await _until(lambda: shell.focused.creature is helper, "back")
            assert _seen(app).count(told) == 1
            await engine.remove_creature(scout)
            await _until(lambda: "scout left" in _seen(app), "the scout gone")

            # ctrl+k adds a creature to the one on screen, without the Graph page
            folder = tmp_path / "newt"
            folder.mkdir()
            (folder / "config.yaml").write_text("name: newt\n", encoding="utf-8")
            app.inject({"key": "ctrl+k"})
            await _until(lambda: shell.palette.covers, "the palette")
            await _type(app, "add creature")
            await _until(lambda: "a config path" in screen(), "what may be added")
            app.inject({"key": "enter"})
            await _until(lambda: "Creature config path" in screen(), "the path")
            await _type(app, str(folder))
            await _until(lambda: "Name (empty" in screen(), "the name")
            app.inject({"key": "enter"})

            def newts():
                return [e for e in shell.entries.values() if e.view.name == "newt"]

            await _until(lambda: "added newt" in screen(), "the added creature")
            [newt] = [e.creature for e in newts()]
            # it stays in the session the user put it in, without a line too
            await engine.connect(helper, newt, channel="passing")
            await engine.disconnect(helper, newt, channel="passing")
            assert newt.graph_id == helper.graph_id
            await engine.remove_channel(helper.graph_id, "passing")
            await engine.remove_creature(newt)
            await _until(lambda: not newts(), "it gone again")

            # full screen: pages on top, the rail lists agents and the graph's channels
            await engine.add_channel(helper.graph_id, "review", "review requests")
            await engine.add_channel(helper.graph_id, "helper", direct=True)
            app.inject({"key": "ctrl+t"})
            await _until(lambda: "# review" in "\n".join(app.screen()), "the rail")
            rows = app.screen()
            assert "Chat" in rows[0] and "Work" in rows[0], "the page tabs"
            assert "# helper" not in "\n".join(rows), "a direct link is no channel"

            def click(word: str) -> None:
                rows = app.screen()
                y = next(i for i, line in enumerate(rows) if word in line[:30])
                app.inject({"click": (rows[y].index(word), y)})

            # a channel picked in the rail: its chat, and typing sends to the channel
            click("# review")
            await _until(lambda: "› # review" in "\n".join(app.screen()), "the channel")
            await _type(app, "please look")
            channel = engine.channel(helper.graph_id, "review")
            await _until(
                lambda: any(m.content == "please look" for m in channel.history),
                "the message on the channel",
            )
            await _until(
                lambda: "please look" in "\n".join(app.screen()), "it in the chat"
            )
            asked = channel.history[-1].message_id
            await channel.send(ChannelMessage("kimi", "I do", reply_to=asked))
            await _until(
                lambda: "↳ you: please look" in "\n".join(app.screen()),
                "whom the answer in the channel answers",
            )

            # a message picked in it is answered or marked, and is found again
            app.inject({"key": "ctrl+up"}, {"key": "r"})
            await _until(lambda: "↳ kimi" in "\n".join(app.screen()), "whom it answers")
            await _type(app, "thank you")
            await _until(lambda: channel.history[-1].content == "thank you", "it sent")
            assert channel.history[-1].reply_to == channel.history[-2].message_id
            app.inject({"key": "ctrl+up"}, {"key": "d"})
            await _until(lambda: "not saved" in "\n".join(app.screen()), "why no mark")
            app.inject({"key": "esc"})

            # every tab on a page or a form shows the control that has the keys now
            async def tab_shows(what: str, times: int) -> None:
                await asyncio.sleep(0.1)
                for i in range(times):
                    before = _page(app)
                    app.inject({"key": "tab"})
                    await _until(lambda: _page(app) != before, f"{what}: tab {i + 1}")

            fields = [
                {"name": "a", "label": "First", "value": "x"},
                {
                    "name": "b",
                    "label": "Second",
                    "control": "select",
                    "options": ["y", "z"],
                    "value": "y",
                },
                {
                    "name": "c",
                    "label": "Only with z",
                    "hint": "what c is for",
                    "when": lambda values: values["b"] == "z",
                },
            ]
            form = asyncio.create_task(shell.forms.ask("A form", fields))
            await _until(lambda: "A form" in "\n".join(app.screen()), "the form")
            await tab_shows("form", 3)
            app.inject({"key": "esc"})
            assert await asyncio.wait_for(form, 30) is None
            await _until(lambda: "A form" not in "\n".join(app.screen()), "it closed")
            # a field that a choice brings along comes and goes with it, and so does
            # what was typed there
            form = asyncio.create_task(shell.forms.ask("A form", fields))
            await _until(lambda: "A form" in "\n".join(app.screen()), "the form")
            assert "Only with z" not in "\n".join(app.screen())
            app.inject({"key": "tab"}, {"key": "right"})
            await _until(
                lambda: "Only with z" in "\n".join(app.screen())
                and "what c is for" in "\n".join(app.screen()),
                "the field of z",
            )
            app.inject({"key": "tab"}, {"text": "typed"})
            await _until(lambda: "typed" in "\n".join(app.screen()), "what is typed")
            app.inject({"key": "backtab"}, {"key": "left"})
            await _until(
                lambda: "Only with z" not in "\n".join(app.screen()), "without it"
            )
            app.inject({"key": "tab"}, {"key": "enter"})
            assert await asyncio.wait_for(form, 30) == {"a": "x", "b": "y"}
            # the Settings page: every value on the left, the section's rows beside it
            secret = "sk-proj-0123456789abcdefghij"
            save_api_key("openai", secret)

            async def says(*words: str) -> None:
                await _until(
                    lambda: all(w in "\n".join(app.screen()) for w in words), words[0]
                )

            async def find(words: str, then: str) -> None:
                app.inject({"key": "/"})
                await says("Find a setting")
                app.inject({"text": words})
                await says(f"› {words}")
                app.inject({"key": "enter"})
                await _until(
                    lambda: "Find a setting" not in "\n".join(app.screen())
                    and then in "\n".join(app.screen()),
                    then,
                )

            # a plugin with a number to set, shown as one that a user wrote would be
            helper.agent.plugins.get_plugin("repeat_guard").listed = True
            app.inject({"key": "alt+5"})
            await says("Your KT", "Model for helper", "1 of ", "openai · all")
            # what still arrives would change the page like a tab does
            source = shell.chrome.pages.settings.source
            await _until(
                lambda: "reading its list" not in "\n".join(app.screen())
                and source.packages is not None,
                "the lists",
            )
            await tab_shows("settings", 3)
            # what a creature used that left is still part of the cost
            await find("Cost", "late left")
            await says("price unknown for 1.2k tokens")
            await find("repeat_guard", "Plugins for helper")
            plugins = helper.agent.plugins
            assert plugins.is_enabled("repeat_guard")
            app.inject({"key": "space"})
            await _until(
                lambda: not plugins.is_enabled("repeat_guard"), "the plugin off"
            )
            await says("[ ] repeat_guard")
            # its options: a value that is not taken stays in the form, with the reason
            guard = plugins.get_plugin("repeat_guard")
            options = guard.get_options()
            app.inject({"key": "enter"})
            await says("repeat_guard · options for helper")
            app.inject({"text": "x w/ "}, {"key": "tab"}, {"key": "enter"})
            await says("takes a whole number")
            assert guard.get_options() == options, "nothing was set"
            app.inject(
                {"key": "ctrl+u"}, {"text": "7"}, {"key": "tab"}, {"key": "enter"}
            )
            await _until(
                lambda: guard.get_options()["repeat_failures"] == 7, "the number set"
            )
            await says("Plugins for helper")
            await find("theme", "Appearance")
            theme = shell.config.theme
            app.inject({"key": "right"})
            await _until(lambda: KtuiConfig.load().theme != theme, "the theme saved")
            app.inject({"key": "left"})
            await _until(lambda: KtuiConfig.load().theme == theme, "the theme back")
            await find("Providers/openai", "Where models come from")
            await says("sk-p…ghij")
            assert secret[4:20] not in _seen(app) + "".join(app.screen()), "masked"
            # a key of another page does nothing here
            shell.act("work_new_goal")
            assert not shell.forms.is_open
            app.inject({"key": "alt+1"})
            await _until(lambda: shell.chrome.page == "chat", "the chat")
            app.inject({"key": "alt+5"})
            await _until(lambda: shell.chrome.page == "settings", "the Settings page")

            async def pick(words: str) -> None:
                app.inject({"key": "ctrl+k"})
                await _until(lambda: "/new" in "\n".join(app.screen()), "the list")
                app.inject({"text": words})
                await _until(lambda: f"> {words}" in "\n".join(app.screen()), words)
                app.inject({"key": "enter"})

            # ctrl+k on a page: esc gives the keys back to the control that had them
            await says("Your KT", "Plugins", "Providers")
            await asyncio.sleep(0.2)
            # Many notices below it leave the list less room, until they go.
            await _until(
                lambda: "more · ctrl+end" not in _page_text(app), "the whole list"
            )
            before = _page(app)
            app.inject({"key": "ctrl+k"})
            await _until(lambda: "/new" in "\n".join(app.screen()), "the palette")
            app.inject({"text": "#"})
            await asyncio.sleep(0.2)
            assert "#helper" not in "\n".join(app.screen()), "nor here"
            app.inject({"key": "esc"})
            try:
                await _until(lambda: _page(app) == before, "the page as it was")
            except AssertionError as error:
                differ = [
                    rows for rows in zip(before, _page(app)) if rows[0] != rows[1]
                ]
                raise AssertionError(f"{error}\nbefore and now: {differ}") from None
            # a page picked in it: esc comes back here, not to the chat
            await pick("graph")
            await _until(lambda: shell.chrome.page == "graph", "the Graph page")
            app.inject({"key": "esc"})
            await _until(lambda: shell.chrome.page == "settings", "Settings again")
            # over a form: what is picked closes it unsaved
            form = asyncio.create_task(shell.forms.ask("A form", fields))
            await _until(lambda: "A form" in "\n".join(app.screen()), "the form")
            await pick("debug")
            assert await asyncio.wait_for(form, 30) is None
            await _until(lambda: shell.chrome.page == "debug", "the Debug page")
            for _ in range(2):
                app.inject({"key": "right"})
            await says("the whole prompt", "helper")
            app.inject({"key": "w"})
            await _until(lambda: "helper" not in _left(app), "another creature's")
            assert "root" in _left(app)
            app.inject({"key": "alt+5"})
            await _until(lambda: shell.chrome.page == "settings", "the page once more")

            # esc leaves the page whichever control has the keys, one step at a time; only in
            # the conversation two of them interrupt
            stops = []
            with monkeypatch.context() as busy:
                busy.setattr(shell, "is_busy", lambda entry: True)
                busy.setattr(helper.agent, "interrupt", lambda: stops.append(1))
                app.inject({"key": "esc"})
                await _until(lambda: shell.chrome.page == "chat", "esc leaves the page")
                shell.focused.output.on_activity_with_metadata(
                    "subagent_start",
                    "[explore] look",
                    {"job_id": "sa-9", "task": "look", "background": True},
                )
                # a sub-agent chosen in the side panel: read on the Work page, esc returns
                shell.chrome.choose("trace:helper:sa-9")
                await _until(
                    lambda: "sub-agent · background" in "\n".join(app.screen()),
                    "the trace",
                )
                app.inject({"key": "esc"})
                await _until(lambda: shell.chrome.page == "chat", "the chat again")
                # chosen from another page: esc goes back to that page first
                app.inject({"key": "alt+2"})
                await _until(lambda: shell.chrome.page == "graph", "the Graph page")
                shell.chrome.choose("trace:helper:sa-9")
                await _until(lambda: shell.chrome.page == "work", "the trace again")
                app.inject({"key": "esc"})
                await _until(lambda: shell.chrome.page == "graph", "Graph again")
                app.inject({"key": "esc"})
                await _until(lambda: shell.chrome.page == "chat", "the chat again")
                shell.focused.output.on_activity_with_metadata(
                    "subagent_done", "[explore] found", {"job_id": "sa-9"}
                )
                # a channel's chat has no creature to stop; the creature's own has
                app.inject({"key": "esc"}, {"key": "esc"})
                await asyncio.sleep(0.2)
                assert not stops and "esc esc stop" not in "\n".join(app.screen())
                shell.focus("helper")
                app.inject({"key": "esc"})
                await _until(
                    lambda: "esc again stops helper" in "\n".join(app.screen()),
                    "the warning",
                )
                assert not stops
                app.inject({"key": "esc"})
                await _until(lambda: stops, "the interrupt")
                app.inject({"key": "ctrl+c"})
                await _until(lambda: len(stops) == 2, "ctrl+c stops at once")
            # the Graph page: who sends and who listens, changed where the picture shows it
            other = _creature(monkeypatch, tmp_path, [], "other")
            await engine.add_creature(other, graph=helper.graph_id)
            await engine.enroll_members(helper.graph_id)
            await _until(lambda: "other" in shell.entries, "another creature")
            graph = engine.get_graph(helper.graph_id)
            app.inject({"key": "alt+2"})
            await says("Session", "x remove   enter open", "esc back", "◯ other")
            app.inject({"key": "down"})
            await says("helper is not on #review.")
            app.inject({"key": "s"})
            await says("helper sends to #review")
            assert graph.send_edges["helper"] >= {"review"}
            app.inject({"key": "right"}, {"key": "l"})
            await says("other listens to #review")
            assert "review" in graph.listen_edges["other"]
            # what is typed is a channel's name there, whatever the letters do on the page
            app.inject({"key": "n"})
            await says("enter create")
            app.inject({"text": "sum"}, {"key": "enter"})
            await says("other sends to and listens to #sum.")
            everybody = set(graph.creature_ids)
            for edges in (graph.send_edges, graph.listen_edges):
                assert {cid for cid in edges if "sum" in edges[cid]} == everybody
            for _ in range(3):
                app.inject({"key": "u"})
            await _until(
                lambda: "sum" not in graph.channels
                and "review" not in graph.listen_edges.get("other", ())
                and "review" not in graph.send_edges.get("helper", ()),
                "all three undone",
            )
            # stopped and started again where its name is
            app.inject({"key": "up"}, {"key": "up"})
            await says("t stop")
            app.inject({"key": "t"})
            await says("t start", "● other", "stopped")
            assert not other.is_running
            app.inject({"key": "t"})
            await says("t stop", "◯ other")
            assert other.is_running
            # how far its team may grow, and a channel: changed in a form in the picture's place
            await says("created by", "you or the recipe", "below it")
            app.inject({"key": "e"})
            await says("What other may spawn", "First generation", "Save")
            app.inject({"key": "right"}, *[{"key": "tab"}] * 2, {"key": "enter"})
            await says("other: limits changed")
            await says("new ones", "at most 32 below each")
            app.inject({"key": "down"}, {"key": "left"}, {"key": "left"})
            await says("x remove   e edit", "# review")
            app.inject({"key": "e"})
            await says("Channel #review", "Members")
            # after the members: when a message is read, in five fields
            to_save = ["tab"] * 6
            app.inject(*({"key": k} for k in ("tab", "right", *to_save, "enter")))
            await says("#review is changed")
            assert graph.channels["review"].closed
            app.inject({"key": "u"})
            await _until(lambda: not graph.channels["review"].closed, "open again")
            # one that created another: what becomes of that one is asked
            kid = _creature(monkeypatch, tmp_path, [], "kid")
            await engine.add_creature(
                kid, graph=helper.graph_id, parent_creature_id="other"
            )
            await _until(lambda: "kid" in shell.entries, "the child")
            assert spawn_limit(engine.get_creature("kid")) == 32
            app.inject({"key": "right"}, {"key": "right"}, {"key": "up"})
            await says("1 alive, no limit")
            app.inject({"key": "x"})
            await says("do not remove other", "remove everything below it too (1)")
            app.inject({"key": "enter"})
            await _until(lambda: "do not remove" not in "\n".join(app.screen()), "kept")
            assert {"other", "kid"} <= set(graph.creature_ids)
            await engine.remove_creature("kid", split=False)
            await _until(lambda: "kid" not in shell.entries, "the child gone")
            # a creature is removed after a question; the picture moves on to its neighbour
            app.inject({"key": "x"})
            await says("Remove other?")
            app.inject({"key": "n"})
            await _until(lambda: "Remove other?" not in "\n".join(app.screen()), "kept")
            assert "other" in graph.creature_ids
            app.inject({"key": "x"})
            await says("Remove other?")
            app.inject({"key": "y"})
            await _until(lambda: "other" not in shell.entries, "other removed")
            await _until(
                lambda: "◯ other" not in "\n".join(app.screen()), "its column gone"
            )
            app.inject({"key": "esc"})
            await _until(lambda: shell.chrome.page == "chat", "back in the chat")
            shell.chrome.show_channel("review")

            # a page replaces the chat, its panels and its input; alt+1 is the chat again
            app.inject({"key": "alt+3"})
            await _until(lambda: "finished" in "\n".join(app.screen()), "the Work page")
            await _until(
                lambda: "/ commands" not in "\n".join(app.screen()), "no chat input"
            )
            app.inject({"key": "alt+1"})
            await _until(lambda: "› # review" in "\n".join(app.screen()), "chat again")
            assert "say something on #review" in "\n".join(app.screen())
            # the creature picked in the rail: its chat; the composer talks to it again
            # (tall: the notices of the steps before leave room for the chat)
            app.inject({"resize": (100, 60)})
            await _until(lambda: shell.size == (100, 60), "60 rows")
            click("helper")
            await _until(lambda: "helper reply" in "\n".join(app.screen()), "back")
            app.inject({"resize": (100, 30)})
            await _until(lambda: shell.size == (100, 30), "30 rows")
            # the rail divider dragged: the width is remembered
            divider = app.screen()[1].index("│")
            app.inject({"drag": (divider, 4, divider + 6)})
            await _until(
                lambda: saved.exists() and '"rail"' in saved.read_text(), "saved panes"
            )
            assert KtuiConfig.load(saved).panes["rail"]["width"] == divider + 6

            await _read_a_running_job(shell, app, "helper")
            await _change_a_note(shell, app)
            # a call whose output is not there yet says so, and shows it once it ended;
            # too short for the list, it stays there while it is read
            monkeypatch.setattr(ktui_view, "WORTH_LISTING", 600)
            await _type(app, "work quietly")
            await _until(lambda: shell.focused.view.jobs, "the quiet call")
            app.inject({"key": "alt+3"})
            await _until(
                lambda: "output appears when it ends" in "\n".join(app.screen()),
                "the sentence",
            )
            gate.gate.set()
            await _until(lambda: "gate opened" in "\n".join(app.screen()), "its output")
            assert "output appears" not in "\n".join(app.screen())
            # narrow: the list or the entry, never both; esc goes out one at a time
            app.inject({"resize": (80, 24)})
            await _until(lambda: "enter read" in app.screen()[-1], "the list alone")
            assert "gate opened" not in "\n".join(app.screen())
            app.inject({"key": "enter"})
            await _until(
                lambda: "gate opened" in "\n".join(app.screen()), "the entry alone"
            )
            assert "› ✓ gate" not in "\n".join(app.screen())
            app.inject({"key": "esc"})
            await _until(
                lambda: "› ✓ gate" in "\n".join(app.screen()), "the list on it still"
            )
            # left, it is gone
            app.inject({"key": "down"})
            await _until(lambda: "✓ gate" not in "\n".join(app.screen()), "gone")
            app.inject({"key": "esc"})
            await _until(lambda: shell.chrome.page == "chat", "the chat again")
            app.inject({"resize": (100, 30)})

            # engine commands work on the creatures of this process
            await _type(app, "/channels")
            await _until(
                lambda: "helper: no channels" in "\n".join(app.screen()), "/channels"
            )
            kept = _kept_output(engine, "helper")
            assert kept.exists()
            await _type(app, "/stop")
            await _until(lambda: not helper.is_running, "helper stopped")
            await _until(lambda: not kept.exists(), "what its stopped call wrote gone")
            # narrow, a dot tells how a creature is only by its colour: without, a mark does
            app.inject({"resize": (80, 30)})
            await _until(lambda: "● helper" in "\n".join(app.screen()), "the tabs")
            with monkeypatch.context() as plain:
                plain.setenv("NO_COLOR", "1")
                shell.refresh()
                await _until(
                    lambda: all(one in screen() for one in ("◯ root", "● helper")),
                    "the marks, and helper stopped",
                )
            app.inject({"resize": (100, 30)})
            await _until(lambda: "creatures" in "\n".join(app.screen()), "the rail")
            await _type(app, "/start")
            await _until(lambda: helper.is_running, "helper started again")

            # a long conversation in full screen: going inline writes its recent part under
            # a mark that says where the rest is, and leaving full screen writes nothing
            view = shell.focused.view
            view.saved = True
            for i in range(100):
                view.render("user_message", f"question {i}.")
                view.render("text", f"answer {i}.")
                view.render("assistant_end")
            await _until(
                lambda: "answer 99." in "\n".join(app.screen()), "the last turn"
            )
            app.inject({"key": "ctrl+t"})
            await _until(
                lambda: "older turns not shown" in _seen(app), "the recent part inline"
            )
            written = _seen(app)
            assert "/older" in written and "answer 99." in written
            assert "question 98." in written and "question 50." not in written
            app.inject({"key": "ctrl+t"})
            await _until(lambda: shell.mode == "fullscreen", "full screen again")
            view.render("user_message", "only in full screen")
            await _until(
                lambda: "only in full screen" in "\n".join(app.screen()), "it drawn"
            )

            await _same_place_whatever_runs(shell, app)
            await _one_area_has_the_keys(shell, app)
            await _speak_another_language(shell, app)

            # /new lists what is installed; esc leaves everything as it is
            (tmp_path / "empty").mkdir()
            monkeypatch.chdir(tmp_path / "empty")
            await _type(app, "/new")
            await _until(
                lambda: "nothing is installed" in "\n".join(app.screen()), "the list"
            )
            app.inject({"key": "esc"})
            await _until(lambda: not shell.palette.covers, "the chat again")
            assert not run.done() and shell.next_creature is None

            # /resume: a session is found by what was said in the middle of it, and shows
            # where; one that another terminal has open says so, else it takes this one's place
            sessions = tmp_path / "sessions"
            monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
            held = {}
            for name, place in (("earlier", "window.py"), ("open", "a walrus")):
                store = SessionStore(sessions / f"{name}.kohakutr", writer_lock=True)
                store.init_meta(name, "agent", "x", str(tmp_path), ["coder"])
                talk = [f"the {name} limiter", f"it is in {place}", "thanks", "gladly"]
                roles = ["user", "assistant"] * 2
                store.save_conversation(
                    "coder", [dict(role=r, content=c) for r, c in zip(roles, talk)]
                )
                for role, content in zip(roles, talk):
                    kind = "user_input" if role == "user" else "text"
                    store.append_event("coder", kind, {"content": content})
                held[name] = store
            held["earlier"].close()
            await _type(app, "/resume")
            await _until(
                lambda: "the earlier limiter" in "\n".join(app.screen()),
                "the saved session",
            )
            app.inject({"text": "walrus"})
            await _until(
                lambda: "it is in a walrus" in "\n".join(app.screen()), "the place"
            )
            assert "the earlier limiter" not in "\n".join(app.screen())
            app.inject({"key": "enter"})
            await _until(
                lambda: "open in another window" in "\n".join(app.screen()), "why not"
            )
            assert not run.done() and shell.next_session is None
            held["open"].close()
            await _type(app, "/resume")
            await _until(
                lambda: "the earlier limiter" in "\n".join(app.screen()), "the list"
            )
            app.inject({"text": "window"})
            await _until(
                lambda: "it is in window.py" in "\n".join(app.screen()), "the place"
            )
            app.inject({"key": "enter"})
            await asyncio.wait_for(run, 30)
            assert shell.next_session == str(sessions / "earlier.kohakutr")
            assert "only in full screen" not in _seen(app)

            # the next run starts with what was typed in this one
            again = App(
                backend="test", size=(100, 30), interrupt="event", report_keys=True
            )
            shell = KtuiShell(engine, "root", KtuiConfig(renderer="inline"), app=again)
            shell.attach(root)
            run = asyncio.create_task(shell.run())
            await _until(lambda: shell.composer is not None, "the composer again")
            again.inject({"key": "up"})
            await _until(
                lambda: any("> /resume" in line for line in again.screen()),
                "the last prompt of the run before",
            )
            again.inject({"key": "ctrl+u"})
            # and a creature found here takes its place
            made = tmp_path / "place" / "creatures" / "olm"
            made.mkdir(parents=True)
            (made / "config.yaml").write_text("name: olm\n", encoding="utf-8")
            monkeypatch.chdir(tmp_path / "place")
            await _type(again, "/new")
            await _until(lambda: "● olm" in "\n".join(again.screen()), "the creature")
            await _type(again, "olm")
            await asyncio.wait_for(run, 30)
            assert Path(shell.next_creature).resolve() == made

    @pytest.mark.timeout(120)
    def test_attached_to_a_session_in_a_server(self, monkeypatch, tmp_path):
        """``kt attach``: a session running in a KT server, over its REST routes and chat
        socket. A reply, a tool, a remote command, a question answered here, then a dropped
        connection: reconnected, what was said meanwhile is drawn and talk goes on.
        """
        monkeypatch.setattr(output_page, "EVERY", 0.1)
        monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
        monkeypatch.setattr(guests, "LOOKS_EVERY", 0.2)
        # what the server tells is what is shown; ktui does not look by itself
        monkeypatch.setattr(ktui_remote, "POLL_SECONDS", 60)
        slow = ScriptEntry("one moment " * 12, delay_per_chunk=0.3)
        ending = ScriptEntry("nearly " * 24, match="ends soon", delay_per_chunk=0.3)
        script = [
            ScriptEntry("served answer", match="hello"),
            ScriptEntry("served again"),
            ScriptEntry(
                "[/ask]\n@@title=Favourite colour?\n@@wait=true\n[ask/]", match="ask"
            ),
            ScriptEntry("you said blue"),
            slow,
            ScriptEntry("all of it"),
            ScriptEntry("under way " * 24, "big job", 0.3),
            ScriptEntry("the second first", match="and lastly"),
            ScriptEntry("then the first", match="and firstly"),
            ScriptEntry(_handed_in(tmp_path), match="mend it"),
            ScriptEntry("mended, and I go on"),
            ScriptEntry("then I leave it out", match="without the lamp"),
            ScriptEntry("bob is greeted", match="Say hello to bob."),
            ScriptEntry("said while away", match="meanwhile"),
            ending,
            between := ScriptEntry("word by word " * 12, "slowly now", 0.3),
            still := ScriptEntry("still at it " * 12, "take long", 0.3),
            ScriptEntry(
                "[/ask]\n@@title=Left or right?\n@@wait=true\n[ask/]", match="show bob"
            ),
            ScriptEntry("back again", match="again"),
            ScriptEntry(_printer(tmp_path), match="print please"),
            ScriptEntry("", match="nobody there", breaks=True),
            ScriptEntry("it was stopped"),
        ]
        llm = ScriptedLLM(script)
        monkeypatch.setattr(
            _bootstrap_llm_mod, "create_llm_provider", lambda *a, **k: llm
        )
        monkeypatch.setattr(_agent_init_mod, "create_llm_provider", lambda *a, **k: llm)
        monkeypatch.setattr(
            KtuiConfig, "default_path", staticmethod(lambda: tmp_path / "ktui.json")
        )
        sessions = tmp_path / "sessions"
        sessions.mkdir()
        monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
        creature = tmp_path / "alice"
        creature.mkdir()
        (creature / "config.yaml").write_text(
            "name: alice\nsystem_prompt: test\ntool_format: bracket\n"
            "input:\n  type: none\noutput:\n  type: stdout\n"
            "compact:\n  keep_recent_turn: 8\n"
            "tools:\n  - name: ask\n    type: builtin\n"
            "  - name: bash\n    type: builtin\n"
            "plugins:\n  - name: watch\n    type: custom\n"
            "    module: ./watch.py\n    class: Watch\n",
            encoding="utf-8",
        )
        (creature / "watch.py").write_text(WATCH, encoding="utf-8")
        skill = creature / "prompts" / "skills" / "greet" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(
            "---\nname: greet\ndescription: Greet somebody\n"
            "disable-model-invocation: true\n---\nSay hello to $0.\n",
            encoding="utf-8",
        )
        provider = LocalHTTPServer(("127.0.0.1", 0), _ModelList)
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        save_backend(
            LLMBackend(
                name="acme",
                backend_type="openai",
                base_url=f"http://127.0.0.1:{provider.server_port}/v1",
            )
        )
        save_api_key("acme", "test-key")
        with _served(sessions) as url:
            created = httpx.post(
                f"{url}/api/sessions/active/agents",
                json={"config_path": str(creature)},
                timeout=30,
            ).json()
            slow = (slow, still, between)
            story = self._attached(
                url, created["session_id"], tmp_path, slow, ending, monkeypatch
            )
            asyncio.run(story)
        provider.shutdown()

    async def _attached(
        self,
        url: str,
        session_id: str,
        tmp_path: Path,
        slow: tuple,
        ending: ScriptEntry,
        monkeypatch,
    ) -> None:
        slow, still, between = slow
        app = App(
            backend="test",
            size=(100, 30),
            interrupt="event",
            mode="fullscreen",
            report_keys=True,
        )
        session = RemoteSession(url, session_id)
        await session.open()
        focus = next(iter(session.creatures.values()))
        shell = KtuiShell(
            session.engine,
            focus.creature_id,
            KtuiConfig(renderer="fullscreen"),
            app=app,
        )
        shell.attach(focus)
        show_in(shell, session)
        redrawn = []

        async def reconnected() -> None:
            await draw(session, shell)
            redrawn.append(True)

        session.on_connect = reconnected
        link = asyncio.create_task(session.run())
        run = asyncio.create_task(shell.run())
        screen = lambda: "\n".join(app.screen())  # noqa: E731
        await _until(lambda: shell.composer is not None and bool(redrawn), "the link")
        redrawn.clear()
        await _until(lambda: "keep_recent_turns" in screen(), "the slip in its config")

        await _type(app, "hello")
        await _until(lambda: "served answer" in screen(), "the served reply")

        def said() -> list[str]:
            shown = shell.focused.view.messages.values()
            return [m.text for m in shown if m.kind == "user"]

        # a re-run made in the server: the transcript shows the new version
        def replies() -> list[int]:
            shown = shell.focused.view.messages.items()
            return [i for i, m in shown if m.kind == "assistant"]

        await _until(lambda: bool(replies()), "the reply complete")
        app.inject({"key": "ctrl+up"})
        app.inject({"key": "up"})
        await _until(lambda: "e edit" in screen(), "the keys of what was just sent")
        app.inject({"key": "esc"})
        shell.messages.handle("msg:retry", replies()[-1])
        await _until(lambda: "served answer" not in screen(), "the old reply gone")
        assert said() == ["hello"]
        await _until(lambda: "served again" in screen(), "the re-run")
        await _until(lambda: "version 2/2" in screen(), "the version mark")
        # /branch typed by hand: the transcript shows the chosen version
        await _type(app, "/branch 1 1")
        await _until(lambda: "version 1/2" in screen(), "the first version")
        assert "served answer" in screen() and "served again" not in screen()

        await _type(app, "ask me")
        # the question is only announced; F2 opens it and the draft waits meanwhile
        await _until(lambda: "F2 to answer" in screen(), "the question")
        app.inject({"text": "red then"})
        await _until(lambda: "red then" in screen(), "the draft")
        await _settled()
        app.inject({"key": "f2"})
        assert "waiting for your answer" in screen(), "its call says so too"
        await _until(lambda: "answer below" in screen(), "the question's dialog")
        await _until(lambda: "red then" not in screen(), "docked at the input")
        app.inject({"text": "blue"}, {"key": "enter"})
        await _until(lambda: "you said blue" in screen(), "the answer taken")
        assert "red then" in screen() and "F2 to answer" not in screen()
        app.inject(*[{"key": "backspace"}] * 8)

        # what is sent into a reply waits for its end; the same words three times stand
        # there three times
        await _type(app, "hurry please")
        await _until(lambda: "one moment" in screen(), "the first taken")
        await _type(app, "hurry please")
        await _type(app, "hurry please")
        both = lambda: screen().count("queued · hurry please") == 2  # noqa: E731
        await _until(both, "the two that wait")
        slow.delay_per_chunk = 0
        await _until(lambda: "all of it" in screen(), "the reply to the others")
        assert said().count("hurry please") == screen().count("hurry please") == 3
        assert "queued" not in screen()

        # ctrl+s in the empty input sends the last of them alone, the other goes on waiting
        await _type(app, "a big job")
        await _until(lambda: "under way" in screen(), "the big job begun")
        await _type(app, "and firstly")
        await _type(app, "and lastly")
        await _until(lambda: "ctrl+s send now" in screen(), "the key for it")
        await _settled()
        app.inject({"key": "ctrl+s"})
        await _until(lambda: "then the first" in screen(), "the reply to the other")
        assert said()[-3:] == ["a big job", "and lastly", "and firstly"]
        assert "the second first" in screen() and "queued" not in screen()
        await _work_handed_in(shell, app, tmp_path, url)

        await _type(app, "/help")
        await _until(lambda: "F1 lists every key" in screen(), "ktui's own help")
        await _type(app, "/jobs")
        await _until(lambda: "No running jobs" in screen(), "one run in the server")
        # a skill of the creature is in the list, and the server puts in its instructions
        app.inject({"key": "ctrl+k"})
        await _until(lambda: shell.palette.covers, "the palette")
        app.inject({"text": "/greet"})
        await _until(
            lambda: [e.name for e in shell.palette.shown[:1]] == ["/greet"], "the skill"
        )
        app.inject({"key": "esc"})
        await _until(lambda: not shell.palette.covers, "the chat below it")
        # a page opens by its name among the commands, and the input is empty again
        app.inject({"text": "/graph"})
        await _until(lambda: "/graph  " in screen(), "the Graph page in the list")
        app.inject({"key": "enter"})
        await _until(lambda: shell.chrome.page == "graph", "the Graph page")
        app.inject({"key": "alt+1"})
        await _until(lambda: shell.chrome.chatting, "the chat again")
        await _until(lambda: "/graph" not in screen(), "an empty input")
        await _type(app, "/greet bob")
        await _until(lambda: "bob is greeted" in screen(), "the skill at work")
        assert screen().count("/greet bob") == 1 and "Say hello" not in screen()

        # /export writes the whole conversation, read from the server: the chosen version
        saved = tmp_path / "attached.md"
        await _type(app, f"/export md {saved}")
        await _until(saved.exists, "the exported file")
        body = saved.read_text(encoding="utf-8")
        assert "served answer" in body and "you said blue" in body
        assert "served again" not in body
        # without a path it goes into the folder ktui was started in
        monkeypatch.chdir(tmp_path)
        await _type(app, "/export jsonl")
        await _until(lambda: list(tmp_path.glob("*.jsonl")), "the file beside it")

        # what another client says while the connection is gone is all that is drawn after it
        shown = shell.focused.view.doc
        await _drop(session)
        chat = f"/api/sessions/{session_id}/creatures/{focus.creature_id}/chat"
        await session.post(chat, {"message": "meanwhile"}, timeout=30)
        await _until(lambda: bool(redrawn) and session.connected, "the reconnect")
        await _until(lambda: "said while away" in screen(), "what it missed")
        # nothing below is said while the link is away: it may come back at once
        monkeypatch.setattr(ktui_remote, "RETRY_PAUSES", (0.05, 1.0))
        once = [said().count(w) for w in ("ask me", "meanwhile", "hurry please")]
        assert once == [1, 1, 3]
        assert shell.focused.view.doc is shown and "served again" not in screen()

        # a turn that ends after the list was read and before the link is open is over here
        await _type(app, "this ends soon")
        await _until(lambda: "nearly" in screen(), "the reply begun")
        members = f"/api/sessions/active/{session_id}/creatures"
        connect = ktui_remote.ws_connect

        @contextlib.asynccontextmanager
        async def late(*args, **kwargs):
            ending.delay_per_chunk = 0
            while (await session.get(members))[0]["turn"]["state"] == "running":
                await asyncio.sleep(0.05)
            async with connect(*args, **kwargs) as ws:
                yield ws

        monkeypatch.setattr(ktui_remote, "ws_connect", late)
        redrawn.clear()
        await _drop(session)
        await _until(lambda: bool(redrawn) and session.connected, "the late link")
        monkeypatch.setattr(ktui_remote, "ws_connect", connect)
        await _until(lambda: not shell.is_busy(shell.focused), "the end of the turn")

        # a reply that ends after the link is up and before its history is read stands there
        # once
        history = session.history

        async def late_history(*args, **kwargs):
            between.delay_per_chunk = 0
            while (await session.get(members))[0]["turn"]["state"] == "running":
                await asyncio.sleep(0.05)
            return await history(*args, **kwargs)

        await _type(app, "slowly now")
        await _until(lambda: "word by word" in screen(), "the first words")
        monkeypatch.setattr(session, "history", late_history)
        redrawn.clear()
        await _drop(session)
        await _until(lambda: bool(redrawn), "the history read late")
        monkeypatch.setattr(session, "history", history)
        await _until(lambda: not shell.is_busy(shell.focused), "the end of that turn")
        texts = [m.text for m in shell.focused.view.messages.values()]
        assert sum(text.count("word by word") for text in texts) == 12

        # nor is anything drawn twice when a creature joins while another one works; what it
        # asks shows at once. One that is gone cannot be written to, and what was typed stands
        # in the input box again
        bob = tmp_path / "bob"
        bob.mkdir()
        alone = (tmp_path / "alice" / "config.yaml").read_text(encoding="utf-8")
        (bob / "config.yaml").write_text(
            alone.partition("plugins:")[0].replace("alice", "bob"), encoding="utf-8"
        )
        await _type(app, "take long")
        await _until(lambda: "still at it" in screen(), "alice at work")
        await session.post(members, {"name": "bob", "config_path": str(bob)})
        (gone,) = [
            one["creature_id"]
            for one in await session.get(members)
            if one["name"] == "bob"
        ]
        chat = f"/api/sessions/{session_id}/creatures/{gone}/input"
        await session.post(chat, {"content": "show bob", "event_id": "to-bob"})
        await _until(lambda: "Left or right?" in screen(), "what bob asks")
        await _until(lambda: "? bob" in _left(app), "his mark in the list")
        assert shell.is_busy(shell.focused)
        assert shell.focused.view.doc is shown
        # who works is not stopped without a question
        await _type(app, "/stop")
        await _until(lambda: "A creature is still working" in screen(), "the question")
        app.inject({"key": "esc"})
        await _until(lambda: "A creature is still" not in screen(), "it goes on")
        still.delay_per_chunk = 0
        await _until(lambda: not shell.is_busy(shell.focused), "alice is done")
        await session.delete(f"{members}/{gone}")
        await _type(app, "@bob are you there")
        await _until(lambda: "not found in this session" in screen(), "the refusal")
        await _until(lambda: "> @bob are you there" in screen(), "it in the input box")
        await _until(lambda: len(shell.entries) == 1, "bob left")
        app.inject({"key": "ctrl+u"})
        assert await session.engine.adding.add(str(bob), None) == "bob"
        [replacement] = [c for c, one in session.creatures.items() if one.name == "bob"]
        assert replacement != gone
        await _until(lambda: replacement in shell.entries, "a new bob joined")
        await _type(app, "/focus bob")
        await _until(lambda: shell.focus_id == replacement, "the new bob is shown")
        assert said() == [] and replies() == []
        events = await session.history(shell.focused.creature)
        assert not any(e["type"] == "user_input" for e in events)
        await session.engine.remove_creature(replacement)
        await _until(lambda: shell.focus_id == focus.creature_id, "alice is shown")
        # the server logs into this process too: its lines would fill the log page
        shell.chrome.logs.lines.clear()
        await _type(app, "here again")
        await _until(lambda: "back again" in screen(), "talk after the reconnect")

        await _read_a_running_job(shell, app, "alice")
        await _change_a_note(shell, app)
        await _read_records(shell, app)

        # the Graph page changes the graph in the server, and a dropped connection leaves it shown
        def wired() -> tuple[set, set]:
            url_ = f"{url}/api/sessions/active/{session_id}/creatures"
            (alice,) = httpx.get(url_, timeout=10).json()
            return set(alice["send_channels"]), set(alice["listen_channels"])

        app.inject({"key": "alt+2"})
        await _until(lambda: "m model" in screen(), "the Graph page")
        app.inject({"key": "n"})
        await _until(lambda: "enter create" in screen(), "the field for a name")
        app.inject({"text": "ops"}, {"key": "enter"})
        both = "alice sends to and listens to #ops."
        await _until(lambda: both in screen(), "the new channel, everybody on it")
        app.inject({"key": "l"})
        await _until(lambda: "ops" not in wired()[1], "alice is deaf in the server")
        assert "ops" in wired()[0]
        await _until(lambda: "alice sends to #ops" in screen(), "and here")
        redrawn.clear()
        await _drop(session)
        await _until(lambda: bool(redrawn) and session.connected, "reconnected again")
        assert "# ops" in _left(app) and "back again" not in screen(), "the page stays"
        engine, cid = session.engine, focus.creature_id
        await engine.update_channel(
            session_id, "ops", description="on call", closed=True
        )
        ops = engine.get_graph(session_id).channels["ops"]
        assert (ops.description, ops.closed, ops.creator) == ("on call", True, None)
        await engine.set_spawn_budget(cid, first=5, ratio=0.25)
        assert growth(engine.get_creature(cid)) == Growth(True, None, 5, 5, 0.25)
        await _until(lambda: "at most 5 below each" in screen(), "the limits there")
        app.inject({"key": "u"})
        await _until(lambda: "ops" in wired()[1], "undone in the server")
        app.inject({"key": "u"})
        await _until(lambda: "ops" not in wired()[0], "the channel taken back")
        await _invite_an_outside_agent(shell, app, url)
        app.inject({"key": "alt+1"})
        await _until(lambda: shell.chrome.page == "chat", "the conversation")
        lines = _Lines(shell, app, tmp_path, monkeypatch)
        await lines.one_after_the_other()

        # the server's model is away, which the server tells; alt+x stops the trying there
        await _type(app, "nobody there?")
        await _until(lambda: "(1 of 20)" in screen(), "the wait in the server")
        app.inject({"key": "alt+x"})
        await _until(lambda: not shell.is_busy(shell.focused), "the turn given up")
        await _until(lambda: "(1 of 20)" not in screen(), "the line gone")
        await _until(
            lambda: "ScriptedLLM does not answer" in screen(), "what was wrong"
        )

        # /plugin without a name opens the Settings page there; what it sets is set in the server
        await _type(app, "/plugin")
        await _until(lambda: "[ ] budget" in screen(), "the plugins")
        # one with nothing for a user to decide is not shown, and works
        assert "repeat_guard" not in screen()
        listed = await session.engine.remote_service.list_modules(focus.creature_id)
        assert next(m for m in listed if m["name"] == "repeat_guard")["enabled"]
        # two plugins are one entry there: its name, a switch for each and what each does
        rows = shell.chrome.pages.settings.modules.rows(shell.focused, ("plugin",))
        at = next(i for i, row in enumerate(rows) if row.action == "page:computer")
        assert [row.action for row in rows[at + 1 : at + 3]] == [
            "module:plugin:computer",
            "module:plugin:browser",
        ]
        assert rows[at].on is None and rows[at].label in screen()
        assert rows[at + 1].detail.startswith("No computer to work at is turned on.")
        app.inject({"key": "/"})
        await _until(lambda: "Find a setting" in screen(), "the finder")
        app.inject({"text": "budget"})
        await _until(lambda: "› budget" in screen(), "the words")
        app.inject({"key": "enter"})
        # the finder is gone a moment before the page takes the keys again
        await _until(lambda: "› [ ] budget" in screen(), "the row")
        app.inject({"key": "space"})
        await _until(lambda: "[✓] budget" in screen(), "the plugin on")
        # a connection lost while a page is shown: its transcript is redrawn behind the page
        redrawn.clear()
        await _drop(session)
        await _until(lambda: bool(redrawn) and session.connected, "reconnected again")
        await asyncio.sleep(0.3)
        assert "[✓] budget" in screen() and "back again" not in screen()
        listed = await session.engine.remote_service.list_modules(focus.creature_id)
        assert next(m for m in listed if m["name"] == "budget")["enabled"]
        # an MCP server given to the creature there, then to its session, and taken away
        remote = session.engine.remote_service
        servers = remote.servers_of(focus.creature_id)
        assert (await servers.choices())["for_whom"][:2] == ["creature", "session"]
        notes = {"name": "my notes", "command": "no-such-program"}
        for change, whence in (
            (servers.put([notes], "creature"), ["creature"]),
            (servers.move("my notes", "creature", "session"), ["session"]),
            (servers.take("my notes", "session"), []),
        ):
            await change
            listed = await remote.list_modules(focus.creature_id)
            assert [m["source"] for m in listed if m["type"] == "mcp"] == whence
        # what holds for the whole KT is read and saved there too
        page = shell.chrome.pages.settings
        for name, values in KEPT_IN_SERVER.items():
            assert shell.kept.now(name), name
            await shell.kept.save(name, values)
            assert values.items() <= shell.kept.now(name).items()
        assert not shell.kept.elsewhere
        before = focus.agent.pwd
        await _until(lambda: not shell.is_busy(shell.focused), "the turn over")
        why = await page._set_folder(shell.focused, str(tmp_path / "nope"))
        assert "exist" in why, why
        assert focus.agent.pwd == before
        assert await page._set_folder(shell.focused, str(tmp_path)) == ""
        assert Path(focus.agent.pwd) == tmp_path
        app.inject({"key": "alt+1"})
        await _until(lambda: shell.chrome.page == "chat", "the chat again")
        # /model: the server's presets, and what a provider itself lists; ctrl+k has such a
        # model too: choosing it saves it in the server and the creature uses it at once
        await _type(app, "/model")
        await _until(lambda: shell.chrome.page == "settings", "the model settings")
        await _until(
            lambda: "acme · all" in screen() and "64k context" in screen(),
            "the provider's list",
        )
        app.inject({"key": "esc"}, {"key": "alt+1"})
        await _until(lambda: shell.chrome.page == "chat", "the chat once more")
        app.inject({"key": "ctrl+k"})
        await _until(lambda: shell.palette.covers, "the palette")
        app.inject({"text": "fresh"})
        await _until(
            lambda: [e.name for e in shell.palette.shown[:1]] == ["fresh-model"],
            "the listed model",
        )
        app.inject({"key": "enter"})
        await _until(
            lambda: "Model switched to acme/fresh-model" in screen(), "the switch"
        )
        assert load_presets()[("acme", "fresh-model")].max_context == 64000
        (info,) = await session.get(f"/api/sessions/active/{session_id}/creatures")
        assert info["llm_name"] == "acme/fresh-model"

        # another session joined to this one, and its line taken off: ktui says where it
        # went, and undo brings it back
        config = tmp_path / "alice"
        other = await session.post(
            "/api/sessions/active/agents", {"config_path": str(config), "name": "bob"}
        )
        base = f"/api/sessions/topology/{session_id}"
        await session.post(f"{base}/merge/{other['session_id']}?channel=tips")
        await _until(lambda: len(shell.entries) == 2, "both in one session", 20)
        (bob,) = [cid for cid in shell.entries if cid != focus.creature_id]
        edits = shell.chrome.pages.graph.edits
        for again in (False, True):
            edits.start(edits.toggle(bob, "tips", "listen"))
            await _until(lambda: bob not in shell.entries, "the other gone", 20)
            await _until(lambda: "of its own" in screen(), "where the other went", 20)
            if not again:
                edits.start(edits.undo())
                await _until(
                    lambda: bob in shell.entries
                    and session.creatures[bob].listen_channels == ["tips"],
                    "the other back on its line",
                    20,
                )
        assert len(shell.entries) == 1
        ((_, there),) = session.moved.items()
        assert there.session_id not in ("", session_id)
        await _go_on_there(url, there.session_id)
        await _begins_with_the_leader(url, tmp_path)
        await _a_team_from_inside(url, session_id, tmp_path)

        # leaving ends a line that still runs, as a stop does
        left = await lines.left_by("stay")
        # /stop: nobody works, so the session stops in the server at once (it stays saved)
        # and ktui leaves; /exit would have left it running
        await _type(app, "/stop")
        await asyncio.wait_for(run, 30)
        await lines.ended(left)
        assert not [
            s for s in await running_sessions(url) if s["session_id"] == session_id
        ]
        link.cancel()
        await session.close()


async def test_a_message_typed_during_a_turn_outlives_a_killed_ktui(tmp_path):
    root = Path(__file__).resolve().parents[3]
    child = subprocess.Popen(
        [sys.executable, "-m", "tests.helpers.terminal.ktui_child", str(tmp_path)],
        cwd=root,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        said = await asyncio.wait_for(asyncio.to_thread(child.stdout.readline), 60)
        assert said == "typed\n"
    finally:
        child.kill()
        child.wait()
        child.stdout.close()
    session = tmp_path / "alone.kohakutr"
    left = await asyncio.to_thread(read_waiting_inputs, session)
    assert "And the pears?" in [one["content"] for one in left.get("alone", [])]


async def _up_to(app: App, mark: str) -> list[int]:
    """Pages up until ``mark`` is there; the questions on the way, each in its place."""
    seen: set[int] = set()

    def look() -> str:
        screen = "\n".join(app.screen())
        shown = [int(n) for n in re.findall(r"Question (\d+)\.", screen)]
        assert shown == sorted(set(shown)), shown
        seen.update(shown)
        return screen

    for _ in range(300):
        screen = look()
        if mark in screen:
            # the question on top stands over the row below it until the top is reached
            app.inject({"key": "ctrl+home"})
            app.sync()
            look()
            return sorted(seen)
        # Notices come and go meanwhile: only the terminal knows that the page has moved.
        app.inject({"key": "pageup"})
        assert app.sync(20)
        await asyncio.sleep(0)
    raise AssertionError(mark)


async def _load_older(app: App, shell: KtuiShell) -> None:
    """Loads older turns from the mark on the screen; the reader stays in place."""
    shown = shell.focused.view.turns_shown
    first = re.findall(r"Question \d+\.", "\n".join(app.screen()))[0]
    messages = shell.focused.view.messages
    mark = next(i for i, m in messages.items() if m.kind == "older")
    shell.messages.handle("msg:older", mark)
    await _until(lambda: shell.focused.view.turns_shown > shown, "older turns")
    await _until(lambda: first in "\n".join(app.screen()), "the same place")


async def _edit(app: App, shell: KtuiShell, asked: str, more: str) -> None:
    """The message ``asked`` is asked again with ``more`` behind it."""
    await _until(lambda: not shell.is_busy(shell.focused), "the end of the turn")
    messages = shell.focused.view.messages
    node = next(i for i, m in messages.items() if m.text == asked)
    shell.messages.handle("msg:edit", node)
    await _type(app, more)
    again = f"{asked}{more}"
    await _until(lambda: again in "\n".join(app.screen()), again)


# What the model reads of the message that is answered.
TOLD = 'your message: "Back at the end.", written after "Are you there?"'


async def _answer_the_last(app: App, shell: KtuiShell) -> None:
    """The last reply is picked and answered; the answer keeps the quote when it is edited."""
    await _until(lambda: not shell.is_busy(shell.focused), "the end of the turn")
    screen = lambda: "\n".join(app.screen())  # noqa: E731
    for taken_off in (True, False):
        app.inject({"key": "ctrl+up"}, {"key": "a"})
        await _until(lambda: "solo ↳ Back at the end." in screen(), "what is answered")
        if taken_off:
            app.inject({"key": "esc"})
            await _until(lambda: "↳" not in screen(), "nothing answered")
    await _type(app, "Really?")
    await _until(lambda: "Yes, really." in screen(), "the reply to the answer")
    assert "↳ solo: Back at the end." in screen() and "solo ↳" not in screen()
    await _edit(app, shell, "Really?", " Truly?")
    await _until(lambda: "Truly so." in screen(), "the reply to the edited answer")
    assert "↳ solo: Back at the end." in screen()


async def _fill_channel(engine: Terrarium, graph_id: str) -> None:
    await engine.add_channel(graph_id, "news")
    for n in range(30):
        said = ChannelMessage("kimi", f"Question {n}.")
        await engine.channel(graph_id, "news").send(said)


async def _read_channel_back(app: App, shell: KtuiShell) -> None:
    """A channel of a session that was resumed: its end, and in steps all before it."""

    def screen() -> str:
        return "\n".join(app.screen())

    shell.chrome.show_channel("news")
    await _until(lambda: "Question 29." in screen(), "the end of the channel")
    mark = "older messages not shown"
    assert await _up_to(app, mark) == list(range(18, 30))
    await _type(app, "/older")
    await _until(lambda: mark not in screen(), "the mark further up")
    assert (await _up_to(app, mark))[0] == 6
    rows = app.screen()
    y = next(i for i, row in enumerate(rows) if mark in row)
    app.inject({"click": (rows[y].index(mark), y)}, {"key": "l"})
    await _until(lambda: mark not in screen(), "the last of them")
    assert (await _up_to(app, "Question 0."))[0] == 0
    app.inject({"key": "ctrl+end"})
    await _until(lambda: "Question 29." in screen(), "the end again")
    assert await _up_to(app, "Question 0.") == list(range(30))
    assert mark not in screen()
    await _type(app, "Now I know.")
    await _until(lambda: "› Now I know." in screen(), "a message sent there")
    # what was decided in it, and what was said, is found again
    app.inject({"key": "ctrl+up"}, {"key": "d"})
    await _until(lambda: "✓ decision" in screen(), "the mark")
    app.inject({"key": "esc"})
    await _type(app, "/find")
    await _until(lambda: "✓ you" in screen(), "the decision on the list")
    app.inject({"text": "kimi 13."})
    await _until(lambda: "✓ you" not in screen() and "Question 13." in screen(), "it")
    app.inject({"key": "enter"})
    await _until(
        lambda: "Question 13." in screen() and "Now I know." not in screen(),
        "the place of the message",
    )
    app.inject({"key": "ctrl+end"})
    await _until(lambda: "Now I know." in screen(), "the end once more")


async def _hear_a_word_for_the_user(app: App, shell: KtuiShell) -> None:
    """While another chat is read, what speaks to the user is counted apart, and stands out
    in its channel."""

    def screen() -> str:
        return "\n".join(app.screen())

    graph = shell.focused.creature.graph_id
    channel = shell.engine.channel(graph, "news")
    shell.focus(shell.focus_id)
    await channel.send(ChannelMessage("kimi", "On my way.", sender_id="kimi_1"))
    await _until(lambda: re.search(r"# news +1\b", screen()), "a new message")
    await channel.send(ChannelMessage("kimi", "@human red or blue?", sender_id="k_1"))
    await _until(lambda: re.search(r"# news +@1\b", screen()), "one for the user")
    shell.chrome.show_channel("news")
    await _until(lambda: "red or blue?" in screen(), "it in its channel")

    def marks(text: str) -> set[str]:
        """The colours of the bullet of the message with ``text``, and of its head."""
        rows = app.screen_cells()
        at = next(i for i, row in enumerate(rows) if text in "".join(r[0] for r in row))
        head = next(
            row for row in rows[at::-1] if "kimi ·" in "".join(r[0] for r in row)
        )
        return {fg for _text, fg, *_ in head if fg}

    assert marks("red or blue?") != marks("On my way.")


async def test_a_long_session_opens_at_its_end_and_loads_what_is_older(
    monkeypatch, tmp_path
):
    """A session of 170 turns, resumed in full screen: its end is there, older turns come
    above it in steps or all at once, also while a turn runs, and nothing on the screen is lost by it. An
    old message is edited, and the session goes on from there. A channel is read back too.
    """
    script: list[ScriptEntry] = []
    monkeypatch.setattr(
        _bootstrap_llm_mod, "create_llm_provider", lambda *a, **k: ScriptedLLM(script)
    )
    monkeypatch.setattr(
        _agent_init_mod, "create_llm_provider", lambda *a, **k: ScriptedLLM(script)
    )
    folder, path = tmp_path / "solo", tmp_path / "long.kohakutr"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: solo\nsystem_prompt: test\ntool_format: bracket\n", encoding="utf-8"
    )
    script[:] = [ScriptEntry(f"Answer {n}.") for n in range(170)]
    script[-1].usage = {"prompt_tokens": 40_000, "completion_tokens": 5}
    async with Terrarium() as engine:
        solo = await engine.add_creature(str(folder), session=str(path))
        for n in range(170):
            await solo.agent.run(f"Question {n}.")
        await _fill_channel(engine, solo.graph_id)

    monkeypatch.setattr(ktui_channels, "PAGE", 12)
    script[:] = [
        ScriptEntry("[/gate]\n[gate/]", match="Wait"),
        ScriptEntry("Through the gate."),
        ScriptEntry("Another way."),
        ScriptEntry("Back at the end."),
        ScriptEntry("Yes, really.", match=TOLD),
        ScriptEntry("Truly so.", match=TOLD),
    ]
    engine = await Terrarium.resume(path)
    (solo,) = engine.list_creatures()
    gate = _GateTool()
    solo.agent.add_tool(gate)
    whole: list[str] = []
    read = solo.agent.session_store.get_events
    monkeypatch.setattr(
        solo.agent.session_store,
        "get_events",
        lambda name, **k: whole.append(name) or read(name, **k),
    )
    store, written_down = solo.agent.session_store, asyncio.Event()
    on_disk = store.run

    async def slow_disk(act, *args, **options):
        if act is typed_inputs.settle:
            await written_down.wait()
        return await on_disk(act, *args, **options)

    monkeypatch.setattr(store, "run", slow_disk)
    app = App(
        backend="test",
        size=(100, 30),
        interrupt="event",
        report_keys=True,
        mode="fullscreen",
    )
    shells: list[KtuiShell] = []

    class Shell(KtuiShell):
        def __init__(self, *what, **how):
            super().__init__(*what, app=app, **how)
            shells.append(self)

    monkeypatch.setattr(ktui_launch, "KtuiShell", Shell)

    def screen() -> str:
        return "\n".join(app.screen())

    run = asyncio.create_task(
        run_engine_with_ktui(engine, solo.creature_id, None, "fullscreen")
    )
    try:
        await _until(lambda: "Answer 169." in screen(), "the end of the session")
        await _until(lambda: re.search(r"solo.* \d+%", screen()), "how full it is")
        shell = shells[0]
        await _type(app, "/channels")
        await _until(lambda: "no channels" in screen(), "what a command says")
        await _type(app, "Wait here")
        await _until(lambda: shell.is_busy(shell.focused), "a turn that runs")

        for step in range(2):
            first = (await _up_to(app, "older turns not shown"))[0]
            assert f"{first} older turns not shown" in screen()
            if not step:
                await _load_older(app, shell)
        await _type(app, "/older all")
        await _until(lambda: shell.focused.view.turns_shown >= 170, "all of them")
        assert (await _up_to(app, "Question 0."))[0] == 0
        assert "older turns" not in screen()
        assert not whole, "the whole history was read"

        gate.gate.set()
        app.inject({"key": "ctrl+end"})
        await _until(lambda: "Through the gate." in screen(), "the turn's end")
        assert "no channels" in screen(), "it was loaded away"
        assert await _up_to(app, "Question 0.") == list(range(170))

        # The answer is there, but that its message had a turn is not written down yet.
        await _edit(app, shell, "Question 60.", " Or not?")
        written_down.set()
        await _until(lambda: "Another way." in screen(), "the new answer")
        await _until(lambda: "version 2/2" in screen(), "the mark of the new version")
        assert "Question 60. Or not?" in screen() and "Question 61." not in screen()
        assert await _up_to(app, "20 older turns not shown") == list(range(20, 61))
        assert not whole, "the whole history was read"
        # what is sent from further up is shown, with its answer
        await _type(app, "Are you there?")
        await _until(lambda: "Back at the end." in screen(), "the end after sending")
        await _answer_the_last(app, shell)
        await _read_channel_back(app, shell)
        await _hear_a_word_for_the_user(app, shell)

        # Inline the scrollback gets the last messages, and on /older all of them.
        def written() -> list[int]:
            told = "\n".join(app.history()).rpartition("── #news ──")[2]
            return [int(n) for n in re.findall(r"Question (\d+)\.", told)]

        shell.set_mode("inline")
        await _until(
            lambda: "older messages not shown" in "\n".join(app.history())
            and written()[-1:] == [29],
            "the end in the scrollback",
        )
        assert written() == list(range(30 - len(written()), 30))
        assert len(written()) < 30
        await _type(app, "/older")
        await _until(lambda: written() == list(range(30)), "all of it")
    finally:
        for shell in shells:
            shell.exit()
        await asyncio.wait_for(run, 30)
        await engine.shutdown()


def test_a_long_session_in_a_server_is_read_back_to_its_beginning(
    monkeypatch, tmp_path
):
    """The same through ``kt attach``: the history comes in pages, past the turns an edit
    left behind. Older turns load up to the first one, a lost connection draws nothing
    twice, and an edit goes on from an old message. So does a channel, with what was said
    in it while the connection was away."""
    script = [ScriptEntry(f"Answer {n}.") for n in range(130)]
    script += [
        ScriptEntry("Another way."),
        ScriptEntry(PEARL),
        ScriptEntry("Brief it is."),
    ]
    script += [ScriptEntry("A third way.")]
    llm = ScriptedLLM(script)
    monkeypatch.setattr(_bootstrap_llm_mod, "create_llm_provider", lambda *a, **k: llm)
    monkeypatch.setattr(_agent_init_mod, "create_llm_provider", lambda *a, **k: llm)
    monkeypatch.setattr(ktui_remote, "HISTORY_LIMIT", 50)
    monkeypatch.setattr(ktui_channels, "PAGE", 12)
    folder, sessions = tmp_path / "solo", tmp_path / "sessions"
    folder.mkdir()
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    (folder / "config.yaml").write_text(
        "name: solo\nsystem_prompt: test\ntool_format: bracket\ntools: [{name: canvas}]\n",
        encoding="utf-8",
    )

    async def talk() -> None:
        async with Terrarium() as engine:
            path = str(sessions / "long.kohakutr")
            solo = await engine.add_creature(str(folder), session=path)
            for n in range(130):
                await solo.agent.run(f"Question {n}.")
            await solo.agent.edit_and_rerun(0, "Question 60. Or not?", turn_index=61)
            await _fill_channel(engine, solo.graph_id)
            path = str(sessions / "brief.kohakutr")
            brief = await engine.add_creature(str(folder), session=path)
            await brief.agent.run("Is this brief?")

    asyncio.run(talk())
    with _served(sessions) as url:
        resumed = httpx.post(f"{url}/api/sessions/long/resume", timeout=60)
        assert resumed.status_code == 200, resumed.text
        session_id = resumed.json()["session"]["session_id"]
        with monkeypatch.context() as patch:
            asyncio.run(_read_back(url, session_id, patch))
        asyncio.run(_goes_on_with_another(url, session_id))


async def _goes_on_with_another(url: str, session_id: str) -> None:
    """``/resume`` attached to a server: the server resumes it, and it is shown."""
    with _terminals() as apps:
        run = asyncio.create_task(attach_ktui(url, session_id, renderer="fullscreen"))
        await _until(
            lambda: apps and "message solo" in "\n".join(apps[0].screen()), "the chat"
        )
        await _type(apps[0], "/resume")
        await _until(
            lambda: "Is this brief?" in "\n".join(apps[0].screen()), "the other one"
        )
        await _type(apps[0], "brief")
        await _until(
            lambda: len(apps) > 1 and "Brief it is." in "\n".join(apps[1].screen()),
            "the other conversation",
            30,
        )
        await _what_all_sessions_have(apps[1])
        await _type(apps[1], "/exit")
        assert await asyncio.wait_for(run, 30) == 0


async def _what_all_sessions_have(app: App) -> None:
    """A call that made a pearl names ``/pearls``, where its text is read; ``/sessions`` pins
    the other session, and says so."""
    screen = lambda: "\n".join(app.screen())  # noqa: E731
    assert "to see it: /pearls" in screen()
    await _type(app, "/pearls")
    await _until(lambda: "Kelp" in _picked_from(app), "the pearl in the list")
    app.inject({"key": "enter"})
    await _until(lambda: "b open in the browser" in screen(), "the pearl")
    app.inject({"key": "esc"})
    await _until(lambda: "b open in the browser" not in screen(), "it closed")
    await _type(app, "/sessions")
    await _until(
        lambda: "enter: rename, pin, archive" in screen(), "the saved sessions"
    )
    await _until(lambda: "Question 0." in _picked_from(app), "the other session")
    assert "Is this brief?" not in _picked_from(app), "the one that is open is left out"
    app.inject({"key": "enter"})
    await _until(lambda: "‹ back" in screen(), "what can be done with it")
    await _type(app, "pin")
    await _until(lambda: "pinned ·" in _picked_from(app), "that it is pinned")
    app.inject({"key": "esc"})
    await _until(lambda: "enter: rename" not in screen(), "the list closed")


def _picked_from(app: App) -> str:
    """The rows of the list over the input."""
    return "\n".join(app.screen()).rpartition("╰")[2]


def _every_frame(monkeypatch, app: App) -> list[str]:
    """The screen after every single thing drawn into a transcript, as a slow machine
    shows it."""
    frames: list[str] = []
    render = ktui_view.CreatureView.render

    def seen(view, method, *args) -> None:
        render(view, method, *args)
        app.sync()
        frames.append("\n".join(app.screen()))

    monkeypatch.setattr(ktui_view.CreatureView, "render", seen)
    return frames


async def _read_back(url: str, session_id: str, monkeypatch) -> None:
    app = App(
        backend="test",
        size=(100, 30),
        interrupt="event",
        mode="fullscreen",
        report_keys=True,
    )
    session = RemoteSession(url, session_id)
    await session.open()
    (solo,) = session.creatures.values()
    config = KtuiConfig(renderer="fullscreen")
    shell = KtuiShell(session.engine, solo.creature_id, config, app=app)
    shell.attach(solo)
    show_in(shell, session)
    drawn = []

    async def connected() -> None:
        await draw(session, shell)
        drawn.append(shell.focused.view.doc)

    session.on_connect = connected
    link = asyncio.create_task(session.run())
    run = asyncio.create_task(shell.run())

    def screen() -> str:
        return "\n".join(app.screen())

    try:
        await _until(lambda: "Another way." in screen(), "the end of the session")
        first = (await _up_to(app, "older turns not shown"))[0]
        assert first > 0
        await _drop(session)
        await _until(lambda: "reconnected" in screen(), "that the link is back")
        assert "connection lost" not in screen()
        await _until(lambda: len(drawn) == 2, "the link again")
        while "older turns not shown" in screen():
            await _load_older(app, shell)
            await _up_to(
                app,
                "older turns not shown" if shell.focused.view.begins else "Question 0.",
            )
        app.inject({"key": "ctrl+end"})
        await _until(lambda: "Another way." in screen(), "the end")
        assert await _up_to(app, "Question 0.") == list(range(61))

        await _drop(session)
        await _until(lambda: len(drawn) == 3, "the link once more")
        assert drawn[0] is drawn[1] is drawn[2], "it was drawn anew"
        app.inject({"key": "ctrl+end"})
        await _until(lambda: "Another way." in screen(), "the end")
        assert await _up_to(app, "Question 0.") == list(range(61))

        app.inject({"key": "ctrl+end"})
        app.sync()
        # What ktui does with the answer waits until the reader has gone up from it.
        read, asked = solo.agent.refresh_events, asyncio.Event()

        async def later() -> None:
            app.sync()
            if "A third way." in screen():
                asked.set()
                await gone_up.wait()
            await read()

        gone_up = asyncio.Event()
        monkeypatch.setattr(solo.agent, "refresh_events", later)
        frames = _every_frame(monkeypatch, app)
        await _edit(app, shell, "Question 30.", " Why?")
        await _until(lambda: "A third way." in screen(), "the new answer")
        assert not any("Question 0." in one for one in frames), "drawn bit by bit"
        await asyncio.wait_for(asked.wait(), 30)
        for _ in range(3):
            app.inject({"key": "pageup"})
        app.sync()

        def said() -> list[tuple[int, str]]:
            """Each message on screen with its row."""
            texts = [re.search(r"(?:Question|Answer) \d+\.", r) for r in app.screen()]
            return [(row, text[0]) for row, text in enumerate(texts) if text]

        place = said()
        assert place and "Question 30." not in dict(place).values()
        gone_up.set()
        versions = lambda: shell.focused.view.versions  # noqa: E731
        await _until(lambda: 31 in versions(), "the end of the edit")
        app.sync()
        # A notice below that has run out leaves its row to the text that follows.
        assert said()[: len(place)] == place, "the reader was moved"
        app.inject({"key": "ctrl+end"})
        await _until(lambda: "version 2/2" in screen(), "the mark of the new version")
        assert await _up_to(app, "Question 0.") == list(range(31))

        await _read_channel_back(app, shell)
        send = f"/api/sessions/topology/{session_id}/channels/news/send"
        links = len(drawn)
        await _drop(session)
        await session.post(send, {"content": "Said while away.", "sender": "human"})
        await _until(lambda: len(drawn) > links, "the link after that")
        await session.post(send, {"content": "And back.", "sender": "human"})
        await _until(lambda: "And back." in screen(), "what is said after it")
        said = ("Now I know.", "Said while away.", "And back.")
        found = re.findall("|".join(map(re.escape, said)), screen())
        assert tuple(found) == said
    finally:
        shell.exit()
        await asyncio.wait_for(run, 30)
        link.cancel()
        await session.close()


async def test_a_voice_message_nothing_here_opens(monkeypatch, tmp_path):
    """ktui says before and after that the creature does not hear it, and how: one key
    downloads what opens it, and the next turn has it."""
    voice = sounding(tmp_path / "voice.opus", "libopus")
    creature = _creature(monkeypatch, tmp_path, ["not heard", "heard it"])
    creature.agent.llm.takes = ("image", "audio")
    app = App(backend="test", size=(110, 30), interrupt="event", report_keys=True)

    def played() -> bool:
        said = json.dumps(creature.agent.llm.last_messages)
        return '"input_audio"' in said and "data:audio" in said

    with nothing_opens(monkeypatch) as index:
        async with Terrarium() as engine:
            await engine.add_creature(creature)
            shell = KtuiShell(engine, "solo", KtuiConfig(renderer="inline"), app=app)
            shell.attach(creature)
            run = asyncio.create_task(shell.run())
            await _until(lambda: shell.composer is not None, "the composer")
            await _type(app, f"/attach {voice}")
            await _until(lambda: "alt+g" in _key_line(app), "the key at the file")
            await _type(app, "listen to this")
            await _until(lambda: "not heard" in _seen(app), "the first answer")
            await _until(lambda: "voice.opus" in _seen(app), "what was not played")
            assert not played()

            index.is_up = False
            app.inject({"key": "alt+g"})
            screen = lambda: "\n".join(app.screen())  # noqa: E731
            await _until(lambda: "Not downloaded" in screen(), "what went wrong")
            index.is_up = True
            app.inject({"key": "alt+g"})
            await _until(lambda: "are opened now" in screen(), "that it is there")
            assert "alt+g" not in _key_line(app)
            await _type(app, "and now?")
            await _until(lambda: "heard it" in _seen(app), "the second answer")
            assert played()
            await _type(app, "/exit")
            await asyncio.wait_for(run, 30)
