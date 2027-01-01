"""ktui attached to a KT server on another computer, over a line that goes and comes back.

The keys go in through ``App.inject`` and the screen is read, as in ``test_ktui.py``; the
server is a real one behind a port that can stop passing things on.
"""

import asyncio
import os
import subprocess
import sys
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
import pytest
from kohakutui import App

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.bootstrap import agent_init, llm
from kohakuterrarium.cli.entry import daemon, ui
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terminal.ktui.asked import interactions
from kohakuterrarium.terminal.ktui.remote import line as remote_line
from kohakuterrarium.terminal.ktui.remote import parts as remote_parts
from kohakuterrarium.terminal.ktui.remote import session as remote
from kohakuterrarium.terminal.ktui.remote import shell as remote_shell
from kohakuterrarium.terminal.ktui.remote.server_login import sign_in
from kohakuterrarium.terminal.ktui.remote.servers import keep, kept_servers, let_in
from kohakuterrarium.terminal.ktui.shell import shell
from kohakuterrarium.terminal.launch import ktui_remote
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.network.local_server import serving
from tests.helpers.network.road import Road, road_to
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


TWO_CONFIG = """name: alice
system_prompt: test
tool_format: bracket
input: {type: none}
output: {type: stdout}
tools:
  - {name: vote, type: custom, module: ./tools.py, class: Vote}
  - {name: slow, type: custom, module: ./tools.py, class: Slow}
  - {name: ask}
compact: {keep_recent_turns: 1}
"""
TOOLS = """import asyncio
from pathlib import Path

from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Vote(BaseTool):
    needs_context = True
    tool_name = "vote"
    description = "Ask with buttons. Use it to vote."

    async def _execute(self, args, **kwargs):
        buttons = [
            {"type": "button", "label": name.title(), "send": name}
            for name in ("noodles", "rice")
        ]
        spec = {"root": {"type": "stack", "children": buttons}}
        widgets = kwargs["context"].widgets
        got = await widgets.ask("kt.ui", spec, names=None, timeout_s=60, title="lunch")
        return ToolResult(output=f"chosen: {got and got.name}")


class Slow(BaseTool):
    needs_context = True
    tool_name = "slow"
    description = "Wait for a file. Use it when time does not matter."

    async def _execute(self, args, **kwargs):
        go = Path(kwargs["context"].working_dir) / args["file"]
        while not go.exists():
            await asyncio.sleep(0.02)
        return ToolResult(output="the slow thing is over")
"""
# a program that notes each run of it, and ends when there is a file "go"
WORK = """import time
from pathlib import Path

with open("runs", "a") as runs:
    runs.write("x")
print("begun in", Path.cwd().name, flush=True)
while not Path("go").exists():
    time.sleep(0.02)
print("ended " + "well", flush=True)
"""


def _writes(name: str) -> str:
    return f"[/write]\n@@path={name}\nwritten from afar\n[write/]"


def _slow(file: str) -> str:
    return f"[/slow]\n@@file={file}\n[slow/]"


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

    async def lists(self, *rows: str) -> None:
        """Waits until ``rows`` stand below each other in the column on the left."""

        def left() -> list[str]:
            column = [line[:20].strip(" ›") for line in self._app.screen()]
            return [line for line in column if line in rows]

        await self._once(lambda: left() == [*rows], f"{rows} in the list")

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


async def _until(read: Callable[[str, str], list], url: str, sid: str, count: int):
    """What ``read`` gives once it is ``count`` things. The terminal runs in this loop, so
    the server is asked beside it."""
    for _ in range(150):
        found = await asyncio.to_thread(read, url, sid)
        if len(found) >= count:
            break
        await asyncio.sleep(0.2)
    return found


def _posted(url: str, session_id: str) -> list[str]:
    response = httpx.get(
        f"{url}/api/sessions/{session_id}/creatures/ch:notes/history",
        headers={"X-KT-Host-Token": TOKEN},
        timeout=30,
    )
    return [m["content"] for m in response.json()["messages"]]


class _Other:
    """Another client in the same session, as the page is: it has a line of its own."""

    def __init__(self, url: str, session_id: str) -> None:
        self._url, self.id = url, session_id
        self.name = "alice"

    async def asks(self, method: str, path: str, body: Any = None) -> Any:
        ask = partial(httpx.request, method, f"{self._url}{path}", json=body)
        headers = {"X-KT-Host-Token": TOKEN}
        response = await asyncio.to_thread(partial(ask, headers=headers, timeout=30))
        assert response.status_code < 400, response.text
        return response.json()

    async def does(self, what: str, **body: Any) -> Any:
        path = f"/api/sessions/{self.id}/creatures/{quote(self.name, safe='')}/{what}"
        return await self.asks("POST", path, body)

    async def history(self) -> dict:
        path = f"/api/sessions/{self.id}/creatures/{quote(self.name, safe='')}/history"
        return await self.asks("GET", path)

    async def sees(self, seen: Callable[[dict], Any], what: str) -> Any:
        """What ``seen`` finds in the history once it finds something."""
        for _ in range(600):
            if found := seen(await self.history()):
                return found
            await asyncio.sleep(0.05)
        raise AssertionError(f"not seen: {what}")

    async def rests(self, said: str) -> None:
        """Waits until the turn that answered ``said`` is over."""
        await self.sees(
            lambda h: said in str(h["events"]) and not h["is_processing"], said
        )

    async def title(self) -> str:
        (row,) = await self.asks("GET", "/api/sessions/open")
        return row["title"]

    async def names_it(self, title: str) -> None:
        await self.asks("PUT", f"/api/sessions/{self.id}/title", {"title": title})


@contextmanager
def _server(
    monkeypatch, tmp_path: Path, config: str, script: list
) -> Iterator[tuple[Road, str, str, Path, Path]]:
    """A server with one creature, and the road to it: the road, the address behind it, the
    session, the folder here and the folder there."""
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    monkeypatch.setenv("KT_AUTH_HOST_TOKEN", TOKEN)
    monkeypatch.setenv("KT_AUTH_LOOPBACK_BYPASS", "0")
    sessions, here, there = (tmp_path / name for name in ("sessions", "here", "there"))
    for folder in (sessions, here, there):
        folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.chdir(here)
    (there / "config.yaml").write_text(config, encoding="utf-8")
    (there / "tools.py").write_text(TOOLS, encoding="utf-8")
    # a line that is gone is noticed at once
    monkeypatch.setattr(remote, "ASK_AFTER", 0.3)
    monkeypatch.setattr(remote, "GIVE_UP_AFTER", 1.0)
    monkeypatch.setattr(remote, "RETRY_PAUSES", (0.1,))
    monkeypatch.setattr(remote, "TRY_SECONDS", 1.0)
    monkeypatch.setattr(remote_parts, "TRY_SECONDS", 1.0)
    monkeypatch.setattr(remote_shell, "TRY_SECONDS", 1.0)
    monkeypatch.setattr(remote_shell, "PAUSE_SECONDS", 0.1)
    monkeypatch.setattr(remote_line, "LOOK_SECONDS", 0.05)
    monkeypatch.setattr(remote_line, "SILENT_AFTER", 0.5)
    monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
    monkeypatch.setattr(ktui_remote, "LEAVE_SECONDS", 0.2)
    approvals.choose(True)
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
            yield road, url, session_id, here, there
    finally:
        set_service(None)


@contextmanager
def _line_kept() -> Iterator[None]:
    """A silent server is not given up meanwhile, so what is typed still goes to it."""
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(remote, "GIVE_UP_AFTER", 60.0)
        yield


@contextmanager
def _order_is_slow_once() -> Iterator[None]:
    """The first answer about the order of the lists takes longer than one attempt to
    connect again may."""
    get, waits = remote.RemoteSession.get, [2 * remote.TRY_SECONDS]

    async def late(self, path: str, **given: Any) -> Any:
        if path.endswith("/order") and waits:
            await asyncio.sleep(waits.pop())
        return await get(self, path, **given)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(remote.RemoteSession, "get", late)
        yield


def _versions(history: dict) -> set[int]:
    """The versions of the newest turn of a history."""
    turns = [e for e in history["events"] if e.get("turn_index")]
    newest = max(e["turn_index"] for e in turns)
    return {e.get("branch_id") for e in turns if e["turn_index"] == newest}


def _what_attach_says(*args: str) -> str:
    """What ``kt attach`` says in a process without a terminal."""
    command = [sys.executable, "-m", "kohakuterrarium", "attach", *args]
    ended = subprocess.run(
        command, capture_output=True, stdin=subprocess.DEVNULL, timeout=60
    )
    return (ended.stdout + ended.stderr).decode()


def _first_connects_late(patched: pytest.MonkeyPatch, seconds: float) -> None:
    """The first connection of this process comes about as on a computer that is busy."""
    waits = [seconds]
    kinds = ("SelectorEventLoop", "ProactorEventLoop")
    for loop in filter(None, (getattr(asyncio, kind, None) for kind in kinds)):
        connect = loop.sock_connect

        async def late(self, sock, address, connect=connect):
            await asyncio.sleep(waits.pop() if waits else 0)
            return await connect(self, sock, address)

        patched.setattr(loop, "sock_connect", late)


@pytest.mark.timeout(180)
def test_a_line_that_goes_loses_nothing_and_sends_nothing_twice(
    monkeypatch, tmp_path, capsys
):
    """Signing in for this run and the next ones, an approval and messages given while the
    server hears them and its answers are lost, more of them while nothing gets through, an
    edit then, files of this computer and of the other one, and leaving with something
    unsent."""
    monkeypatch.delenv("KT_HOST_TOKEN", raising=False)
    script = ["good day", _writes("one.txt"), _writes("two.txt"), *["noted"] * 30]
    with _server(monkeypatch, tmp_path, CONFIG, script) as (road, url, sid, *folders):
        asks = "asks for its host token"
        assert asks in _what_attach_says("nothing", "--url", road.url)
        shown = []
        monkeypatch.setattr(daemon, "attach_cli", lambda *a: shown.append(a) or 0)
        beside = ["--daemon", "--url", road.url, str(folders[1])]
        with monkeypatch.context() as busy:
            _first_connects_late(busy, 0.7)
            assert ui.main(beside) == 1 and not shown
        assert asks in capsys.readouterr().err
        let_in(road.url, token="a token of before")
        assert keep(road.url)
        asyncio.run(_sign_in(road.url))
        assert kept_servers() == [road.url]
        assert asks not in _what_attach_says("nothing", "--url", road.url)
        assert ui.main(beside) == 0 and shown[0][1] == road.url
        story = partial(_story, url=url, session_id=sid)
        asyncio.run(_from_afar(story, road, sid, *folders, monkeypatch))
        left = capsys.readouterr().err
        _what_attach_says("--forget", "--url", road.url)
        assert kept_servers() == []
    assert "last words" in left


@pytest.mark.timeout(180)
def test_two_in_one_session_see_what_the_other_does(monkeypatch, tmp_path):
    """A command of the user, a choice in a widget, typed answers to questions and a call
    that goes to the background while the line is gone; then another client writes, has a
    message answered again, names the session, stops a turn and clears, and the terminal
    shows it."""
    monkeypatch.setenv("KT_HOST_TOKEN", TOKEN)
    script = [
        "good day",
        "[/vote]\n[vote/]",
        "thanks for the vote",
        "[/ask]\n@@title=Which colour?\n@@wait=true\n[ask/]",
        "amber it is",
        "[/ask]\n@@title=Which size?\n@@wait=true\n[ask/]",
        "small it is",
        _slow("one") + "\n" + _slow("two"),
        "it goes on without me",
        "now it is done",
        *[ScriptEntry("heard: {found}", find="(.+)")] * 4,
        "yes, it is me",
        "",
        _slow("never"),
        "well then",
    ]
    with _server(monkeypatch, tmp_path, TWO_CONFIG, script) as (road, url, sid, *of):
        story = partial(_together, other=_Other(url, sid))
        asyncio.run(_from_afar(story, road, sid, *of, monkeypatch))


def test_a_line_that_goes_while_it_is_opened_is_opened_again(monkeypatch, tmp_path):
    """It goes while the conversation is read, and after ktui closed it by itself."""
    monkeypatch.setenv("KT_HOST_TOKEN", TOKEN)
    with _server(monkeypatch, tmp_path, CONFIG, ["good day"]) as (road, _, sid, *_):
        asyncio.run(_cut_at_bad_times(road, sid))


async def _cut_at_bad_times(road: Road, session_id: str) -> None:
    session = remote.RemoteSession(road.url, session_id)
    said: list[str] = []
    read: list[bool] = []

    async def reads() -> None:
        read.append(True)
        if len(read) == 1:
            road.cut()
        await session.history(next(iter(session.creatures.values())))
        read.append(False)

    async def closes() -> None:
        road.cut()
        await close()

    close = session.drop
    session.on_connect = reads
    session.on_link = lambda level, text: said.append(text)
    await session.open()
    road.cut()
    run = asyncio.create_task(session.run())
    try:
        await _hears(said, "connection lost", since=0)
        before = len(said)
        road.mend()
        await _hears(said, "connection lost", since=before)
        road.mend()
        await _hears(said, "reconnected", since=before)
        await wait_until(lambda: False in read, what="the conversation")
        session.drop = closes
        before = len(said)
        session.read_again()
        await _hears(said, "connection lost", since=before)
        road.mend()
        await _hears(said, "reconnected", since=before)
        await _comes_and_goes(road, session, said)
    finally:
        road.mend()
        run.cancel()
        session.drop = close
        await session.close()


async def _comes_and_goes(
    road: Road, session: remote.RemoteSession, said: list[str]
) -> None:
    """The line is there for a moment, in which only the news get through; what changes
    once it is back is known at once."""
    members = session.refresh_creatures

    async def not_now(announce: bool = True) -> None:
        raise remote.RemoteError("too short")

    session.refresh_creatures, before = not_now, len(said)
    road.cut()
    await _hears(said, "connection lost", since=before)
    road.mend()
    await wait_until(lambda: session.hears, timeout=20, what="the news")
    road.cut()
    session.refresh_creatures, before = members, len(said)
    road.mend()
    await _hears(said, "reconnected", since=before)
    await wait_until(lambda: session.hears, timeout=20, what="the news again")
    path = f"{road.url}/api/sessions/topology/{session.session_id}/channels"
    post = partial(httpx.post, path, headers={"X-KT-Host-Token": TOKEN})
    await asyncio.to_thread(partial(post, json={"name": "later"}))
    there = lambda: "later" in {one["name"] for one in session.channels}  # noqa: E731
    await wait_until(there, timeout=15, what="the new channel")


async def _hears(said: list[str], what: str, since: int) -> None:
    heard = lambda: any(what in text for text in said[since:])  # noqa: E731
    await wait_until(heard, what=what)


async def _sign_in(url: str) -> None:
    app = App(backend="test", size=(100, 12), interrupt="event")
    app.start()
    terminal = _Terminal(app)
    try:
        asked = asyncio.create_task(sign_in(url, app))
        await terminal.shows(
            "no longer accepts the earlier host token", "Host token of"
        )
        terminal.line("something else")
        await terminal.shows("this is not its host token", "Host token of")
        terminal.line(TOKEN)
        assert await asyncio.wait_for(asked, 30) == ""
        assert TOKEN not in terminal.screen
    finally:
        app.stop()


async def _from_afar(
    story: Callable[..., Awaitable[None]],
    road: Road,
    session_id: str,
    here: Path,
    there: Path,
    monkeypatch,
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
        await story(_Terminal(apps[0]), road, here, there)
        assert await asyncio.wait_for(run, 30) == 0
    finally:
        for app in apps:
            app.stop()
        run.cancel()


async def _story(
    terminal: _Terminal, road: Road, here: Path, there: Path, url: str, session_id: str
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
    assert await _until(_said, url, session_id, 4) == said

    road.cut()
    terminal.line("third words")
    await terminal.shows("not sent yet · third words")
    await terminal.goes_to("notes")
    await terminal.shows("#notes ─")
    terminal.line("posted once")
    await terminal.shows("connection lost")
    road.mend()
    assert await _until(_posted, url, session_id, 1) == ["posted once"]
    await terminal.hides("not sent yet")
    await terminal.goes_to("alice")
    await terminal.shows("› third words")
    said.append("third words")
    assert _said(url, session_id) == said
    assert _posted(url, session_id) == ["posted once"]

    # an edit that cannot go out is in the input again
    def answered() -> bool:
        reply = terminal.screen.rpartition("› third words")[2]
        return "● noted" in reply and "kohakUwUing" not in reply

    await wait_until(answered, what="the reply")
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
    *before_it, parts = await _until(_said, url, session_id, 6)
    assert before_it == said
    await terminal.shows("› compare with @two.txt", "⎘ report.pdf")
    paths = [
        p["file"]["path"]
        for p in parts
        if p["type"] == "file" and p["file"].get("path")
    ]
    assert "two.txt" in str(parts[1:])
    (report,) = [Path(p) for p in paths if p.endswith("report.pdf")]
    kept = httpx.get(f"{url}{report.as_posix()}", headers={"X-KT-Host-Token": TOKEN})
    assert kept.content == b"%PDF-1.4 from here"
    assert any(p["type"] == "image_url" for p in parts)
    assert road.brought - before < len(picture), "the picture came back over the line"

    road.cut()
    terminal.line("last words")
    terminal.line("/exit")


def _two_that_run(history: dict) -> list[tuple[str, str]]:
    """Both slow calls with the file each waits for, once both run."""
    running = history["live_job_ids"]
    if len(running) < 2:
        return []
    called = [e for e in history["events"] if e["type"] == "tool_call"]
    return [
        (e["call_id"], e["args"]["file"]) for e in called if e["call_id"] in running
    ]


async def _together(
    terminal: _Terminal, road: Road, here: Path, there: Path, other: _Other
) -> None:
    await terminal.shows("message alice")
    terminal.line("hello")
    await terminal.shows("good day")
    go = there / "go"

    # a command of the user runs there, once, and is followed over a gap
    (there / "work.py").write_text(WORK, encoding="utf-8")
    road.cut(answers_only=True)
    terminal.line(f'!"{Path(sys.executable).as_posix()}" work.py')
    await wait_until((there / "runs").exists, what="the run of the command")
    await terminal.shows("connection lost")
    road.mend()
    await terminal.shows("begun in there")
    go.touch()
    await terminal.shows("ended well")
    assert (there / "runs").read_text() == "x"
    go.unlink()

    # a choice in a widget is taken once, and known to be
    terminal.line("let us vote")
    await terminal.shows("[ Rice ]")
    with _line_kept():
        road.cut(answers_only=True)
        terminal.keys("tab")
        await terminal.shows("enter press")
        terminal.keys("down", "enter")
        await other.rests("chosen: rice")
    await terminal.shows("connection lost", "not sent yet: ")
    road.mend()
    await terminal.shows("thanks for the vote")
    await terminal.hides("not sent yet")
    assert "not taken" not in terminal.screen
    terminal.keys("esc")

    # a question that a typed message answers is not said to be answered by somebody else
    terminal.line("ask me")
    await terminal.shows("Which colour?", "F2")
    with _line_kept():
        road.cut(answers_only=True)
        terminal.line("the amber one")
        await other.rests("amber it is")
    await terminal.shows("connection lost")
    road.mend()
    await terminal.shows("amber it is", "Which colour? · the amber one")
    assert "answered elsewhere" not in terminal.screen
    # nor does it stand as queued when the question itself was lost with the line
    with _line_kept():
        road.cut(answers_only=True)
        terminal.line("ask me more")
        asked = lambda h: "Which size?" in str(h["events"])  # noqa: E731
        await other.sees(asked, "the second question")
        terminal.line("the small one")
        await other.rests("small it is")
    await terminal.shows("connection lost")
    road.mend()
    await terminal.shows("small it is")
    await terminal.hides("queued · the small one")

    # one of two calls goes to the background while nothing gets through, and then the turn
    # ends without it
    terminal.line("the slow things")
    calls = await other.sees(_two_that_run, "the slow calls")
    await terminal.shows("one", "two")
    road.cut()
    beside, file = calls[0]
    await other.does(f"promote/{beside}")
    await terminal.shows("connection lost")
    road.mend()
    await terminal.shows("moved to the background")
    road.cut()
    (there / calls[1][1]).touch()
    await other.rests("it goes on without me")
    road.mend()
    await terminal.shows("it goes on without me", "moved to the background")
    assert "no result" not in terminal.screen
    (there / file).touch()
    await terminal.shows("now it is done")

    # what the server does not have yet does not stand between the words of others
    with _line_kept():
        road.cut(words_only=True)
        terminal.line("my words")
        await terminal.shows("not sent yet · my words")
        await other.does("input", content="your words", event_id="the-words-of-others")
        await terminal.shows("heard: your words")
    assert "› my words" not in terminal.screen
    road.mend()
    await terminal.shows("heard: my words")
    order = ["› your words", "heard: your words", "› my words", "heard: my words"]
    places = [terminal.screen.index(text) for text in order]
    assert places == sorted(places)

    # a message answered again elsewhere has its new answer in the place of the old one, also
    # when that happens in a gap and the answer says the same
    await other.rests("heard: my words")
    road.cut()
    await other.does("regenerate")
    await other.sees(lambda h: _versions(h) == {1, 2}, "the second answer")
    await other.rests("heard: my words")
    await terminal.shows("connection lost")
    road.mend()
    await terminal.shows("version 2/2", "heard: my words")
    await other.does("regenerate")
    await terminal.shows("version 3/3")
    await other.rests("heard: my words")
    await terminal.shows("heard: my words")
    assert terminal.screen.count("heard: my words") == 1
    assert terminal.screen.count("› my words") == 1

    # each finds the name that the other gave
    terminal.line("/rename named here")
    await terminal.shows("session renamed: named here")
    assert await other.title() == "named here"
    await other.names_it("named there")
    terminal.line("/rename")
    await terminal.shows("named there")

    # a creature and a channel that is on screen get other names there
    await terminal.goes_to("notes")
    await terminal.shows("say something on #notes")
    team = f"/api/sessions/topology/{other.id}"
    post = f"{team}/channels/{{}}/send"
    await other.asks("POST", post.format("notes"), {"content": "a first note"})
    await terminal.shows("a first note")
    with _order_is_slow_once():
        road.cut()
        await terminal.shows("connection lost")
        await other.asks("POST", f"{team}/channels/notes/rename", {"name": "memo"})
        road.mend()
        await terminal.shows("say something on #memo", "a first note")
    await other.asks("POST", f"{team}/channels/memo/rename", {"name": "log"})
    await terminal.shows("say something on #log", "a first note")
    await other.asks("POST", post.format("log"), {"content": "a second note"})
    await terminal.shows("a second note")
    # and stand where the other one puts them, a new channel behind them
    for name in ("aside", "zoo"):
        await other.asks("POST", f"{team}/channels", {"name": name})
    await terminal.lists("# aside", "# log", "# zoo")
    await other.asks("PUT", f"{team}/order", {"channels": ["zoo", "log"]})
    await terminal.lists("# zoo", "# log", "# aside")
    creatures = f"/api/sessions/active/{other.id}/creatures"
    [alice] = await other.asks("GET", creatures)
    await other.asks(
        "POST", f"{creatures}/{alice['creature_id']}/rename", {"name": "anna #1/2?"}
    )
    other.name = "anna #1/2?"
    await terminal.shows("◯ anna #1/2?")
    await terminal.goes_to("anna")
    await terminal.shows("message anna #1/2?")
    terminal.line("is it you")
    await terminal.shows("yes, it is me")

    # a summary that comes to nothing is told once, in the words of the user
    terminal.line("/compact")
    await terminal.shows("could not be compacted", "The model answered with")
    await terminal.hides("compacting context")
    assert "skipped" not in terminal.screen

    # the other one stops a turn, and clears while nothing gets through
    terminal.line("once more")
    await other.sees(lambda h: h["live_job_ids"], "the second slow call")
    await other.does("interrupt")
    await terminal.shows("Stopped by you")
    await other.sees(lambda h: not h["is_processing"], "the end of the turn")
    road.cut()
    await terminal.shows("connection lost")
    await other.does("command", command="clear", args="--force")
    road.mend()
    await terminal.shows("context cleared")
    terminal.line("/exit")
