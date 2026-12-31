"""The whole KT around a session, used from inside ktui: its Gems, the user's own creatures,
what was used, the disk, the machines, the picture of a creature.

A real server; the keys go in through ``App.inject`` and the screen is read.
"""

import asyncio
import re
from pathlib import Path

import httpx
from kohakutui import App

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terminal.ktui.asked import interactions
from kohakuterrarium.terminal.ktui.remote.servers import running_everywhere
from kohakuterrarium.terminal.ktui.shell import shell
from kohakuterrarium.terminal.ktui.start import launcher
from kohakuterrarium.terminal.launch.ktui_remote import attach_ktui
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.managers.gem_life import CREATURE, Mind, Minds
from tests.helpers.terminal.ktui_terminal import Terminal
from tests.helpers.network.local_server import serving
from tests.helpers.waiting import wait_until


def test_the_kt_around_a_session_is_used_from_ktui(monkeypatch, tmp_path):
    """Each is found by a word of the user and used to its end: a Gems gets something to do
    and rests, what was used and what the disk holds are read, no machine is there yet, the
    creature gets another picture. Then a creature of the user's own that cannot be read
    says why, and its keeper is asked to mend it.
    """
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
    minds = Minds()
    install_llm_seam(monkeypatch, lambda: Mind(minds))
    for name in ("alice", "jewel"):
        (tmp_path / name).mkdir()
        config = CREATURE.format(name=name)
        (tmp_path / name / "config.yaml").write_text(config, encoding="utf-8")
    approvals.choose(True)
    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    try:
        with serving(create_app()) as url:
            asyncio.run(_story(url, tmp_path, monkeypatch))
    finally:
        set_service(None)


def test_kt_opened_in_a_project_shows_the_sessions_of_the_project_first(
    monkeypatch, tmp_path
):
    """Two run and two are saved, one of each in the project "ours", which the page has.
    From a folder in it they come first, in the list of this computer, in that of the
    server and in that of ``kt attach``; from a folder of no project nothing is first.
    """
    sessions = tmp_path / "sessions"
    for name in ("sessions", "alice", "ours/src", "theirs", "nowhere"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "alice" / "config.yaml").write_text(
        CREATURE.format(name="alice"), encoding="utf-8"
    )
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setattr(launcher, "_runnable_items", list)
    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    try:
        with serving(create_app()) as url:
            monkeypatch.setenv("KT_SERVER_URL", url)
            asyncio.run(_from_a_folder(url, tmp_path, monkeypatch))
    finally:
        set_service(None)


async def _from_a_folder(url: str, folder: Path, monkeypatch) -> None:
    active = "/api/sessions/active"
    async with httpx.AsyncClient(base_url=url, timeout=60) as http:

        async def begun(title: str, at: str) -> str:
            body = {"config_path": str(folder / "alice"), "pwd": str(folder / at)}
            made = await http.post(f"{active}/creature", json=body)
            session = made.json()["session_id"]
            named = f"/api/sessions/{session}/title"
            (await http.put(named, json={"title": title})).raise_for_status()
            return session

        saved = await http.post("/api/projects", json={"path": str(folder / "ours")})
        saved.raise_for_status()
        for title, at in (("Parser tests", "ours/src"), ("Trip", "theirs")):
            session = await begun(title, at)
            (await http.delete(f"{active}/{session}")).raise_for_status()
        limiter = await begun("Rate limiter", "ours")
        shopping = await begun("Shopping", "theirs")

    async def chosen(opening, *keys: str, shows: set[str]) -> tuple[str, str] | None:
        """What ``keys`` choose in the list, which opens with the sessions ``shows``."""
        app = App(backend="test", size=(120, 30), interrupt="event")
        choosing = asyncio.create_task(opening(app))
        try:
            terminal = Terminal(app)
            await wait_until(lambda: app.running, what="the list")
            await terminal.shows(*shows)
            titles = {"Parser tests", "Trip", "Rate limiter", "Shopping"}
            assert {one for one in titles if one in terminal.screen} == shows
            terminal.keys(*keys)
            return await asyncio.wait_for(choosing, 60)
        finally:
            app.stop()
            choosing.cancel()

    def here(app: App):
        return launcher.launch(None, app)

    def there(app: App):
        return launcher.launch(url, app)

    async def attached(app: App):
        return await launcher.pick_running(url, await running_everywhere(url), app)

    ours = {"Rate limiter", "Parser tests"}
    monkeypatch.chdir(folder / "ours" / "src")
    first = ("attach", f"{url}|{limiter}")
    assert await chosen(here, "enter", shows=ours) == first
    verb, path = await chosen(here, "down", "enter", shows=ours)
    assert (verb, Path(path).parent) == ("resume", folder / "sessions")
    assert await chosen(there, "enter", shows=ours) == first
    away = await chosen(here, "left", "down", "enter", "enter", shows=ours)
    assert away == ("attach", f"{url}|{shopping}"), "the others are one group further"
    assert await chosen(attached, "enter", shows={"Rate limiter"}) == (url, limiter)

    monkeypatch.chdir(folder / "nowhere")
    running = {"Rate limiter", "Shopping"}
    for opening in (here, there, attached):
        assert await chosen(opening, "esc", shows=running) is None

    # The server goes on with a saved one of the project itself.
    monkeypatch.chdir(folder / "ours")
    verb, value = await chosen(there, "down", "enter", shows=ours)
    assert verb == "attach" and value not in (first[1], away[1])


async def _story(url: str, folder: Path, monkeypatch) -> None:
    async with httpx.AsyncClient(base_url=url, timeout=60) as http:
        body = {"config_path": str(folder / "alice"), "pwd": str(folder)}
        made = await http.post("/api/sessions/active/creature", json=body)
        here = made.json()["session_id"]
        ruby = {"name": "Ruby", "creature": str(folder / "jewel")}
        ruby["settings"] = {"compact_at": 150_000}
        assert (await http.post("/api/gems", json=ruby)).status_code == 200
        apps: list[App] = []

        def opened(**given) -> App:
            apps.append(App(backend="test", size=(120, 40), **given))
            return apps[-1]

        monkeypatch.setattr(shell, "App", opened)
        run = asyncio.create_task(attach_ktui(url, here, renderer="fullscreen"))
        try:
            await wait_until(lambda: apps or run.done(), what="the terminal")
            terminal = Terminal(apps[0])
            await terminal.shows("message alice")
            await _a_gems(terminal, http)
            await _figures(terminal)
            await _a_picture(terminal, http, here)
            await _one_that_is_broken(terminal, http)
            await wait_until(lambda: len(apps) > 1 or run.done(), what="the keeper")
            keeper = Terminal(apps[1])
            await keeper.shows("It does not start any more", "not valid YAML at line 2")
            await keeper.line("/exit")
            assert await asyncio.wait_for(run, 30) == 0
        finally:
            for app in apps:
                app.stop()
            run.cancel()


async def _found(terminal: Terminal, word: str, command: str) -> None:
    """Opens in the palette what ``word`` finds first, typed right behind ctrl+k."""
    terminal.keys("ctrl+k")
    terminal.text(word)
    await terminal.shows(f"›   {command} ")
    terminal.keys("enter")


async def _a_gems(terminal: Terminal, http: httpx.AsyncClient) -> None:
    await _found(terminal, "discord", "/gems")
    await terminal.shows("Gems · which one?", "◆ Ruby")
    terminal.keys("enter")
    await terminal.shows("Rest today", "Let it go")
    await terminal.line("List")
    await terminal.shows("The list of Ruby")
    terminal.keys("enter")
    await terminal.shows("What shall it do?")
    await terminal.line("sweep the shed")
    await terminal.shows("Not started · from you")
    [gem] = (await http.get("/api/gems")).json()
    [item] = (await http.get(f"/api/gems/{gem['id']}/work")).json()
    assert item["what"] == "sweep the shed"
    terminal.keys("esc")
    await terminal.shows("Rest today")
    await terminal.line("Rest today")
    await terminal.shows("End the rest")
    [gem] = (await http.get("/api/gems")).json()
    assert gem["rest_until"]
    # its length is one of those offered, beside the one that was set elsewhere
    await terminal.line("Settings")
    await terminal.shows("Settings of Ruby")
    await terminal.line("Length of its")
    await terminal.shows("every wake reads it again")
    offered = re.findall(r"Up to (\d+)K|(As long as) the model", terminal.screen)
    sizes = ["150", "200", "400", "600", "As long as"]
    assert [size or whole for size, whole in offered] == sizes
    await terminal.line("600K")
    await terminal.shows("Settings of Ruby", "Up to 600K tokens")
    gem = (await http.get(f"/api/gems/{gem['id']}")).json()
    assert gem["settings"]["compact_at"] == 600_000
    terminal.keys("esc")
    await terminal.shows("End the rest")
    terminal.keys("esc")
    await terminal.hides("End the rest")


async def _figures(terminal: Terminal) -> None:
    for word, command, seen in (
        ("subscriptions", "/usage", "Usage · 7 days"),
        ("rubbish", "/space", "Disk space used"),
        ("other computers", "/machines", "Machines"),
    ):
        await _found(terminal, word, command)
        await terminal.shows(seen, "esc close")
        terminal.keys("esc")
        await terminal.hides("esc close")


async def _a_picture(terminal: Terminal, http: httpx.AsyncClient, here: str) -> None:
    await _found(terminal, "avatar", "/look")
    await terminal.shows("Look of alice")
    await terminal.line("Onyx")
    await terminal.shows("use this one")
    terminal.text("u")
    await terminal.shows("alice looks different now")
    [alice] = (await http.get(f"/api/sessions/active/{here}")).json()["creatures"]
    assert alice["look"] == "onyx"


async def _one_that_is_broken(terminal: Terminal, http: httpx.AsyncClient) -> None:
    opened = await http.post("/api/studio/workspace/open", json={"path": "@"})
    own = Path(opened.json()["root"]) / "creatures"
    for name, written in (("gull", "name: gull\n  - oops: ["), ("wren", "name: wren")):
        (own / name).mkdir(parents=True)
        (own / name / "config.yaml").write_text(written, encoding="utf-8")
    await _found(terminal, "raise", "/studio")
    await terminal.shows("● wren")
    await terminal.line("wren")
    await terminal.shows("Give it another name")
    await terminal.line("Give it another name")
    await terminal.shows("Its name", "› wren")
    await terminal.line("finch")
    await terminal.shows("It is called finch now.")
    assert (own / "finch").is_dir() and not (own / "wren").exists()
    # what it needs from its user is given there, and is in no file of it
    config = own / "finch" / "config.yaml"
    config.write_text(
        "name: finch\nsystem_prompt: Read the mail of ${POST_USER} with ${POST_PASSWORD}.",
        encoding="utf-8",
    )
    await _found(terminal, "raise", "/studio")
    await terminal.shows("● finch")
    await terminal.line("finch")
    await terminal.shows("Not given yet: POST_USER, POST_PASSWORD")
    terminal.keys("enter")
    await terminal.shows("What finch needs from you")
    await terminal.line("POST_USER")
    await terminal.shows("Kept on this computer")
    await terminal.line("me@example.org")
    await terminal.shows("POST_USER  given", "POST_PASSWORD  not given yet")
    await terminal.line("POST_PASSWORD")
    await terminal.shows("Kept on this computer")
    terminal.text("tide and moon")
    await terminal.shows("•••")
    assert "tide and moon" not in terminal.screen
    terminal.keys("enter")
    await terminal.shows("It has everything it needs from you.")
    given = (await http.get("/api/studio/raise/creatures/finch")).json()["needs"]
    assert [one["given"] for one in given] == ["kt", "kt"]
    await _found(terminal, "raise", "/studio")
    await terminal.shows("! gull", "Its files cannot be read.")
    await terminal.line("gull")
    await terminal.shows("let the keeper mend it")
    terminal.text("m")
