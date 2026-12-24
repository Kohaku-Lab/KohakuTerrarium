"""ktui attached to a KT server on another computer, over a line that goes and comes back.

The keys go in through ``App.inject`` and the screen is read, as in ``test_ktui.py``; the
server is a real one behind a port that can stop passing things on.
"""

import asyncio
import os
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from kohakutui import App

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.bootstrap import agent_init, llm
from kohakuterrarium.builtins.ktui import (
    interactions,
    remote,
    remote_line,
    remote_parts,
    shell,
)
from kohakuterrarium.builtins.ktui.server_login import sign_in
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.engine.cli import ktui_remote
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.local_server import serving
from tests.helpers.road import Road, road_to
from tests.helpers.waiting import wait_until

TOKEN = "far-away-token"
CONFIG = """name: alice
system_prompt: test
tool_format: bracket
input: {type: none}
output: {type: stdout}
tools: [{name: write}]
plugins: [{name: permgate}]
"""


def _writes(name: str) -> str:
    return f"[/write]\n@@path={name}\nwritten from afar\n[write/]"


class _Terminal:
    """The screen and the keys of an ``App``."""

    def __init__(self, app: App) -> None:
        self._app = app

    @property
    def screen(self) -> str:
        return "\n".join(self._app.screen())

    def keys(self, *names: str) -> None:
        self._app.inject(*({"key": name} for name in names))

    def text(self, text: str) -> None:
        self._app.inject({"text": text})

    def line(self, text: str) -> None:
        self.text(text)
        self.keys("enter")

    async def _once(self, seen: Callable[[], bool], what: str) -> None:
        try:
            await wait_until(seen, timeout=20, what=what)
        except AssertionError as late:
            raise AssertionError(f"{late}\n{self.screen}") from None

    async def shows(self, *texts: str) -> None:
        for text in texts:
            await self._once(lambda: text in self.screen, text)

    async def hides(self, text: str) -> None:
        await self._once(lambda: text not in self.screen, f"no {text}")

    async def goes_to(self, name: str) -> None:
        """Opens a creature or a channel by its name."""
        self.keys("ctrl+k")
        await self.shows("enter open")
        self.text(name)
        await asyncio.sleep(0.2)
        self.keys("enter")
        await self.hides("enter open")

    async def allows(self, name: str) -> None:
        """Answers the question about writing ``name`` with the first choice."""
        await self.shows("F2 to answer", name)
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        self.keys("f2")
        await self.shows("Allow once")
        self.keys("down", "enter")


def _said(url: str, session_id: str) -> list:
    """What the user said to the creature, as the session has it."""
    response = httpx.get(
        f"{url}/api/sessions/{session_id}/creatures/alice/history",
        headers={"X-KT-Host-Token": TOKEN},
        timeout=30,
    )
    events = response.json()["events"]
    kinds = ("user_message", "user_input_injected")
    return [e["content"] for e in events if e["type"] in kinds]


async def _until_said(url: str, session_id: str, count: int) -> list:
    """The same once it is ``count`` things."""
    for _ in range(100):
        said = await asyncio.to_thread(_said, url, session_id)
        if len(said) >= count:
            break
        await asyncio.sleep(0.2)
    return said


def _posted(url: str, session_id: str) -> list[str]:
    response = httpx.get(
        f"{url}/api/sessions/{session_id}/creatures/ch:notes/history",
        headers={"X-KT-Host-Token": TOKEN},
        timeout=30,
    )
    return [m["content"] for m in response.json()["messages"]]


def test_a_line_that_goes_loses_nothing_and_sends_nothing_twice(
    monkeypatch, tmp_path, capsys
):
    """Signing in, an approval and messages given while the server hears them and its
    answers are lost, more of them while nothing gets through, an edit then, files of this
    computer and of the other one, and leaving with something unsent."""
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    monkeypatch.delenv("KT_HOST_TOKEN", raising=False)
    monkeypatch.setenv("KT_AUTH_HOST_TOKEN", TOKEN)
    monkeypatch.setenv("KT_AUTH_LOOPBACK_BYPASS", "0")
    sessions, here, there = (tmp_path / name for name in ("sessions", "here", "there"))
    for folder in (sessions, here, there):
        folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.chdir(here)
    (there / "config.yaml").write_text(CONFIG, encoding="utf-8")
    # a line that is gone is noticed at once
    monkeypatch.setattr(remote, "ASK_AFTER", 0.3)
    monkeypatch.setattr(remote, "GIVE_UP_AFTER", 1.0)
    monkeypatch.setattr(remote, "RETRY_PAUSES", (0.1,))
    monkeypatch.setattr(remote, "TRY_SECONDS", 1.0)
    monkeypatch.setattr(remote_parts, "TRY_SECONDS", 1.0)
    monkeypatch.setattr(remote_line, "LOOK_SECONDS", 0.05)
    monkeypatch.setattr(remote_line, "SILENT_AFTER", 0.5)
    monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
    monkeypatch.setattr(ktui_remote, "LEAVE_SECONDS", 0.2)
    approvals.choose(True)
    script = ["good day", _writes("one.txt"), _writes("two.txt"), *["noted"] * 30]
    provider = ScriptedLLM(script)
    for module in (llm, agent_init):
        monkeypatch.setattr(module, "create_llm_provider", lambda *a, **k: provider)

    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    try:
        with serving(create_app()) as url, road_to(urlsplit(url).port) as road:
            with httpx.Client(base_url=url, headers={"X-KT-Host-Token": TOKEN}) as http:
                body = {"config_path": str(there), "pwd": str(there)}
                made = http.post("/api/sessions/active/agents", json=body, timeout=30)
                session_id = made.json()["session_id"]
                news = {"name": "notes"}
                http.post(f"/api/sessions/topology/{session_id}/channels", json=news)
            asyncio.run(_sign_in(road.url))
            asyncio.run(_from_afar(road, url, session_id, here, there, monkeypatch))
    finally:
        set_service(None)
    assert "last words" in capsys.readouterr().err


async def _sign_in(url: str) -> None:
    app = App(backend="test", size=(100, 12), interrupt="event")
    app.start()
    terminal = _Terminal(app)
    try:
        asked = asyncio.create_task(sign_in(url, app))
        await terminal.shows("Host token of")
        terminal.line("something else")
        await terminal.shows("this is not its host token", "Host token of")
        terminal.line(TOKEN)
        assert await asyncio.wait_for(asked, 20) == ""
        assert TOKEN not in terminal.screen
    finally:
        app.stop()


async def _from_afar(
    road: Road, url: str, session_id: str, here: Path, there: Path, monkeypatch
) -> None:
    apps: list[App] = []

    def opened(**given) -> App:
        apps.append(App(backend="test", size=(110, 40), **given))
        return apps[-1]

    monkeypatch.setattr(shell, "App", opened)
    run = asyncio.create_task(
        ktui_remote.attach_ktui(road.url, session_id, renderer="fullscreen")
    )
    try:
        await wait_until(lambda: apps or run.done(), what="the terminal")
        assert apps, run.result()
        await _story(_Terminal(apps[0]), road, url, session_id, here, there)
        assert await asyncio.wait_for(run, 20) == 0
    finally:
        for app in apps:
            app.stop()
        run.cancel()


async def _story(
    terminal: _Terminal, road: Road, url: str, session_id: str, here: Path, there: Path
) -> None:
    await terminal.shows("message alice")
    terminal.line("hello")
    await terminal.shows("good day")

    terminal.line("change it")
    await terminal.shows("one.txt", "F2 to answer")
    road.cut(answers_only=True)
    await terminal.allows("one.txt")
    await wait_until((there / "one.txt").exists, what="what was allowed")
    terminal.line("first words")
    terminal.line("second words")
    await terminal.shows("not sent yet · first words", "not sent yet · second words")
    await terminal.shows("connection lost", "not sent yet: ")
    road.mend()
    # asked while the line was gone
    await terminal.allows("two.txt")
    await wait_until((there / "two.txt").exists, what="what was allowed next")
    await terminal.hides("not sent yet")
    await terminal.shows("› first words", "› second words")
    assert "did not arrive" not in terminal.screen
    said = ["hello", "change it", "first words", "second words"]
    assert await _until_said(url, session_id, 4) == said

    road.cut()
    terminal.line("third words")
    await terminal.shows("not sent yet · third words")
    await terminal.goes_to("notes")
    await terminal.shows("#notes ─")
    terminal.line("posted once")
    await terminal.shows("connection lost")
    road.mend()
    await wait_until(lambda: _posted(url, session_id), what="the post")
    await terminal.hides("not sent yet")
    await terminal.goes_to("alice")
    await terminal.shows("› third words")
    said.append("third words")
    assert _said(url, session_id) == said
    assert _posted(url, session_id) == ["posted once"]

    # an edit that cannot go out is in the input again
    await wait_until(lambda: "kohakUwUing" not in terminal.screen, what="the reply")
    road.cut()
    terminal.keys("ctrl+up", "up")
    await terminal.shows("e edit")
    terminal.text("e")
    await terminal.shows("enter send again from here")
    terminal.line("?")
    await terminal.shows("the server does not answer", "> third words?")
    await terminal.shows("enter send again from here")
    road.mend()
    terminal.keys("esc")
    await terminal.hides("enter send again from here")

    # files of this computer go there, those of the other one are completed and named
    (here / "report.pdf").write_bytes(b"%PDF-1.4 from here")
    picture = b"\x89PNG\r\n\x1a\n" + os.urandom(400_000)
    (here / "noise.png").write_bytes(picture)
    await terminal.hides("connection lost")
    terminal.line("/attach report.pdf")
    await terminal.shows("report.pdf")
    terminal.line("/attach noise.png")
    await terminal.shows("noise.png")
    before = road.brought
    terminal.text("compare with @tw")
    await terminal.shows("two.txt  17 B")
    terminal.keys("tab")
    await terminal.shows("> compare with @two.txt")
    terminal.keys("enter")
    *before_it, parts = await _until_said(url, session_id, 6)
    assert before_it == said
    await terminal.shows("› compare with @two.txt")
    paths = [
        p["file"]["path"]
        for p in parts
        if p["type"] == "file" and p["file"].get("path")
    ]
    assert "two.txt" in str(parts[1:])
    (report,) = [Path(p) for p in paths if p.endswith("report.pdf")]
    assert (there / report).read_bytes() == b"%PDF-1.4 from here"
    assert any(p["type"] == "image_url" for p in parts)
    assert road.brought - before < len(picture), "the picture came back over the line"

    road.cut()
    terminal.line("last words")
    terminal.line("/exit")
