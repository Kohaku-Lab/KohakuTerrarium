"""Whoever lives in ktui and what those who manage KT, and agents outside it, want of them.

A real server with a session, a Gems, a guest and a Symbiont that run ``kt-link``; the keys
go in through ``App.inject`` and the screen is read.
"""

import asyncio
import re
from collections.abc import Callable
from pathlib import Path

import httpx
from kohakutui import App

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.builtins.ktui import interactions, shell
from kohakuterrarium.studio.setup import approvals
from kohakuterrarium.terrarium.drive.goal import build_goal_spec
from kohakuterrarium.terrarium.engine.cli.ktui_remote import attach_ktui
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam
from tests.helpers.gem_life import CREATURE, Mind, Minds, call
from tests.helpers.local_server import serving
from tests.helpers.outside_agent import Machine
from tests.helpers.waiting import wait_until

LAMP = (
    "--- a/lamp\n+++ b/lamp\n@@ -1,2 +1,2 @@\n old wall\n-dim light\n+{light} light\n"
)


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

    async def line(self, text: str) -> None:
        self.text(text)
        await asyncio.sleep(0.2)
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

    async def answers(self, label: str) -> None:
        """Opens what waits and presses the number of ``label``."""
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        self.keys("f2")
        await self.presses(label)

    async def presses(self, label: str) -> None:
        offered = re.compile(rf"(\d) {re.escape(label)}")
        await self._once(lambda: bool(offered.search(self.screen)), label)
        self.text(offered.search(self.screen)[1])

    async def says(self, words: str) -> None:
        """Answers what waits, a question with nothing to choose, in words."""
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        self.keys("f2")
        await self.shows("answer below")
        if "In my own words" in self.screen:
            await self.presses("In my own words")
            await self.hides("In my own words")
        await self.line(words)


async def _invited(http: httpx.AsyncClient, folder: Path, name: str, path: str):
    """A machine whose agent took the invitation given out at ``path``."""
    agent = Machine(folder)
    made = await http.post(path, json={"at": str(http.base_url).rstrip("/")})
    [join] = re.findall(r"kt-link (join .*)", made.json()["text"])
    code, said = await agent.run(*join.split(), "--name", name)
    assert code == 0, said
    return agent


async def _started(http: httpx.AsyncClient, folder: Path, title: str = "") -> str:
    body = {
        "config_path": str(folder),
        "pwd": str(folder),
        "name": title or folder.name,
    }
    made = await http.post("/api/sessions/active/creature", json=body)
    return made.json()["session_id"]


def test_who_manages_kt_is_seen_and_answered_in_ktui(monkeypatch, tmp_path):
    """The cards of a guest, a Symbiont and a Gems in one queue; a remark on a line, the next
    version with what is new in it; the list of agents outside KT: what each did last, in
    every session, a message to one, and taking one out. Then what waits in another session:
    counted here as everywhere, and F2 goes on there with that question open; a drive that
    stopped is counted and led to in the same way.
    """
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
    minds = Minds()
    install_llm_seam(monkeypatch, lambda: Mind(minds))
    for name in ("alice", "bob", "jewel"):
        (tmp_path / name).mkdir()
        config = CREATURE.format(name=name)
        (tmp_path / name / "config.yaml").write_text(config, encoding="utf-8")
    approvals.choose(True)
    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    try:
        with serving(create_app()) as url:
            asyncio.run(_story(url, tmp_path, minds, monkeypatch))
    finally:
        set_service(None)


async def _story(url: str, folder: Path, minds: Minds, monkeypatch) -> None:
    async with httpx.AsyncClient(base_url=url, timeout=30) as http:
        here = await _started(http, folder / "alice")
        there = await _started(http, folder / "bob", "painter")
        guests = "/api/sessions/{}/guests/invitations"
        guest = await _invited(http, folder / "g", "Codex", guests.format(here))
        far = await _invited(http, folder / "f", "Claude", guests.format(there))
        boss = await _invited(http, folder / "m", "Boss", "/api/symbionts/invitations")
        # The user calls it by its config; its session has a title of its own.
        code, said = await far.run("send", "bob", "look at the wall")
        assert code == 0 and "Sent to painter" in said
        apps: list[App] = []

        def opened(**given) -> App:
            apps.append(App(backend="test", size=(120, 40), **given))
            return apps[-1]

        monkeypatch.setattr(shell, "App", opened)
        run = asyncio.create_task(attach_ktui(url, here, renderer="fullscreen"))
        try:
            await wait_until(lambda: apps or run.done(), what="the terminal")
            terminal = _Terminal(apps[0])
            await terminal.shows("message alice")
            await _versions(terminal, boss)
            await _a_part_left_out(terminal, boss)
            await _a_remark_of_a_manager(terminal, guest, boss)
            await _a_gems(terminal, http, minds, folder / "jewel")
            await _the_list(terminal, boss)
            await _in_another_session(terminal, http, boss)
            await wait_until(lambda: len(apps) > 1, what="the other session")
            await _answered_there(_Terminal(apps[1]), http, there)
            await wait_until(lambda: len(apps) > 2, what="the first session again")
            back = _Terminal(apps[2])
            await back.shows("message alice")
            await back.line("/exit")
            assert await asyncio.wait_for(run, 20) == 0
        finally:
            for app in apps:
                app.stop()
            run.cancel()


async def _versions(terminal: _Terminal, boss: Machine) -> None:
    lamp = boss.folder / "lamp.diff"
    lamp.write_text(LAMP.format(light="bright"), encoding="utf-8")
    code, said = await boss.run("ask", "user", "Take the lamp?", "--yes", "I hang it",
                                "--show", "lamp.diff")  # fmt: skip
    assert code == 0, said
    question = re.search(r"q_[0-9a-f]{6}", said)[0]
    await terminal.shows("Take the lamp?", "Boss", "lamp.diff")
    await terminal.answers("Comment on a line")
    await terminal.shows("Which line?", "+bright light")
    terminal.text("bright")
    await asyncio.sleep(0.2)
    terminal.keys("enter")
    await terminal.shows("lamp.diff lamp:2")
    await terminal.line("warm, not bright")
    await terminal.presses("Send the 1 remark")
    _, heard = await boss.run("wait", "--for", "20")
    assert "- lamp.diff lamp:2 `+bright light`: warm, not bright" in heard

    lamp.write_text(LAMP.format(light="warm"), encoding="utf-8")
    code, said = await boss.run("ask", "user", "Take this one?", "--yes", "I hang it",
                                "--show", "lamp.diff", "--id", question,
                                "--then", "hang the-lamp")  # fmt: skip
    assert code == 0, said
    await terminal.shows("Take this one?")
    terminal.keys("alt+3")
    await terminal.shows("You said to version 1", "warm, not bright")
    await terminal.shows("New since version 1:", "warm light", "version 2")
    await terminal.shows("After a yes, in its own program:", "hang the-lamp")
    await terminal.answers("Yes")
    heard = (await boss.run("wait", "--for", "20"))[1]
    assert "yes. Now run the commands you listed" in heard
    await terminal.hides("Take this one?")

    # A version that a newer one takes the place of is not "answered".
    _, said = await boss.run("ask", "user", "Shall I go on?")
    question = re.search(r"q_[0-9a-f]{6}", said)[0]
    await terminal.shows("Shall I go on?")
    terminal.keys("alt+1")
    await boss.run("ask", "user", "Or stop here?", "--id", question)
    await terminal.shows(
        "Shall I go on? · replaced by a newer version", "Or stop here?"
    )
    await terminal.says("go on")
    assert "go on" in (await boss.run("wait", "--for", "20"))[1]


async def _a_part_left_out(terminal: _Terminal, boss: Machine) -> None:
    (boss.folder / "wall.md").write_text("White walls", encoding="utf-8")
    both = ("--show", "lamp.diff", "--show", "wall.md")
    await boss.run("ask", "user", "Take both?", "--yes", "I do it", *both)
    await terminal.shows("Take both?", "wall.md")
    await terminal.answers("Leave a part out")
    await terminal.shows("Which part to leave out?")
    terminal.text("wall")
    await asyncio.sleep(0.2)
    terminal.keys("enter")
    # The first remark moves no answer to another key.
    await terminal.shows("1 Yes, with the 1 remark", "3 No, or not now")
    await terminal.shows("↗ lamp.diff", "✗ wall.md")
    await terminal.presses("Yes, with the 1 remark")
    heard = (await boss.run("wait", "--for", "20"))[1]
    assert "yes" in heard and "- wall.md: Leave this out" in heard
    await terminal.hides("Take both?")


async def _a_remark_of_a_manager(terminal, guest: Machine, boss: Machine) -> None:
    await guest.run("ask", "user", "Is the login fine?", "--yes", "I merge it",
                    "--then", "git merge login")  # fmt: skip
    await terminal.shows("Is the login fine?", "Codex")
    _, seen = await boss.run("call", "kt_look", "at=waiting")
    [asked] = set(re.findall(r"q_[0-9a-f]{6}-1", seen))
    # What it has not read says so below the conversation, until it was read.
    await terminal.line("@Codex ")
    await terminal.shows("message Codex")
    await terminal.line("and the logout?")
    await terminal.shows("Codex has not been listening since")
    # Nobody knows here what it does with that.
    await terminal.hides("Codex finished")
    assert "logout" in (await guest.run("wait", "--for", "20"))[1]
    await terminal.hides("Codex has not been listening since")
    await terminal.line("@alice ")
    await terminal.shows("message alice")
    await guest.run("send", "user", "That works too")
    await terminal.shows("Codex writes to you")
    await boss.run("call", "kt_send", f"to={asked}", "text=Fine by me")
    await terminal.shows("Boss says: Fine by me")
    await terminal.answers("Yes")
    assert "yes" in (await guest.run("wait", "--for", "20"))[1]


async def _a_gems(terminal, http: httpx.AsyncClient, minds: Minds, jewel: Path) -> None:
    minds.gem = [call("ask", title="Which tests first?", wait="false"), "I go on."]
    ruby = {"name": "Ruby", "creature": str(jewel), "purpose": "keep it tidy"}
    assert (await http.post("/api/gems", json=ruby)).status_code == 200
    await terminal.shows("Which tests first?", "Ruby")
    await terminal.says("the slow ones")
    await wait_until(
        lambda: any("the slow ones" in read for read in minds.read), what="its answer"
    )
    [row] = (await http.get("/api/gems")).json()
    assert row["questions"] == []
    await terminal.line("/gems")
    await terminal.shows("Ruby: About 17M tokens")
    terminal.keys("enter")


async def _the_list(terminal: _Terminal, boss: Machine) -> None:
    await boss.run("send", "user", "All lamps are up")
    await terminal.shows("Boss writes to you: All lamps are up")
    await terminal.line("/invite")
    await terminal.shows("◇ Codex", "wrote to you: That works too")
    await terminal.shows("◇ Claude", "in painter", "wrote to painter:")
    await terminal.shows("◇ Boss", "manages KT", "wrote to you: All lamps are up")
    terminal.text("Boss")
    await asyncio.sleep(0.2)
    terminal.keys("enter")
    await terminal.shows("Write to it", "you: Or stop here? → go on")
    await terminal.shows("wrote to alice: Fine by me")
    terminal.keys("enter")
    await terminal.shows("Write to Boss")
    await terminal.line("thank you")
    await terminal.shows("Boss has not been listening since")
    assert "thank you" in (await boss.run("wait", "--for", "20"))[1]

    await terminal.line("/invite")
    await terminal.shows("◇ Claude")
    terminal.text("Claude")
    await asyncio.sleep(0.2)
    terminal.keys("enter")
    await terminal.shows("Take it out")
    terminal.keys("enter")
    await terminal.shows("removed Claude")


def _creature_of(session: httpx.Response) -> str:
    [creature] = session.json()["creatures"]
    return creature["creature_id"]


async def _to_decide(http: httpx.AsyncClient) -> dict[str, int]:
    """By session, how much waits for the user as the server counts it."""
    rows = (await http.get("/api/sessions/open")).json()
    return {row["title"]: row["to_decide"] for row in rows if row["to_decide"]}


async def _in_another_session(
    terminal: _Terminal, http: httpx.AsyncClient, boss: Machine
) -> None:
    for text in ("hand it in", "ask first"):
        words = f"text=[direct from Boss] {text}"
        code, said = await boss.run("call", "kt_send", "to=painter", words)
        assert code == 0, said
        await terminal.shows("F2 answer · ")
    await terminal.shows("F2 answer · 2 in other sessions")
    assert await _to_decide(http) == {"painter": 2}
    terminal.keys("alt+3")
    await terminal.shows("needs you in other sessions", "Blue or red?", "Take it in?")
    terminal.keys("alt+1", "f2")
    await terminal.shows("› ! painter  Blue or red?", "? painter  Take it in?")
    await asyncio.sleep(0.2)
    terminal.keys("enter")


async def _answered_there(
    terminal: _Terminal, http: httpx.AsyncClient, session_id: str
) -> None:
    await terminal.shows("Blue or red?", "answer below")
    await terminal.line("blue")
    await terminal.shows("All done.")
    assert await _to_decide(http) == {"painter": 1}
    await terminal.hides("in other sessions")

    # A drive that stopped waits for the user too.
    goal = {
        "kind": "goal",
        "title": "Watch the wall",
        "assignee_creature_id": _creature_of(
            await http.get(f"/api/sessions/active/{session_id}")
        ),
        "spec": build_goal_spec(
            "watch the wall",
            autonomy="continue_when_ready",
            completion_policy="user_confirm",
            budgets={"max_turns": 1},
        ),
    }
    made = await http.post(f"/api/sessions/{session_id}/drives", json=goal)
    assert made.status_code == 200, made.text
    for _ in range(40):
        if (counted := await _to_decide(http)) == {"painter": 2}:
            break
        await asyncio.sleep(0.2)
    else:
        rows = (await http.get(f"/api/sessions/{session_id}/drives")).text
        raise AssertionError(f"{counted}\n{rows}\n{terminal.screen}")
    await terminal.says("take it")
    await terminal.shows("F2 answer")
    terminal.keys("f2")
    await terminal.shows("Watch the wall", "stopped: 1 of 1 runs used")
    terminal.keys("alt+1")
    await terminal.shows("message painter")
    terminal.keys("ctrl+k")
    await asyncio.sleep(0.2)
    terminal.text("back to")
    await terminal.shows("Back to alice")
    await asyncio.sleep(0.2)
    terminal.keys("enter")


def test_a_question_from_studio_is_answered_where_the_user_is(monkeypatch, tmp_path):
    """The keeper of a creature asks for a folder: ktui counts it, lists it by what the user
    wished for, asks it beside the conversation that is open, and the keeper hears the path.
    """
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(sessions))
    monkeypatch.setattr(interactions, "SETTLE_SECONDS", 0.1)
    ask = ("ask", {"question": "Which folder?", "folder": True, "wait": True})
    script = [ScriptEntry(calls=[ask]), ScriptEntry("Built.")]
    install_llm_seam(monkeypatch, lambda: ScriptedLLM(list(script)))
    (tmp_path / "alice").mkdir()
    config = CREATURE.format(name="alice")
    (tmp_path / "alice" / "config.yaml").write_text(config, encoding="utf-8")
    set_service(LocalTerrariumService(Terrarium(session_dir=str(sessions))))
    try:
        with serving(create_app()) as url:
            asyncio.run(_asked_by_studio(url, tmp_path, monkeypatch))
    finally:
        set_service(None)


async def _asked_by_studio(url: str, folder: Path, monkeypatch) -> None:
    async with httpx.AsyncClient(base_url=url, timeout=30) as http:

        async def post(path: str, **body) -> dict:
            answer = await http.post(path, json=body)
            assert answer.is_success, answer.text
            return answer.json()

        here = await _started(http, folder / "alice")
        await post("/api/studio/workspace/open", path=str(folder))
        wish = "Something with tea"
        name = (await post("/api/studio/raise/creatures", wish=wish))["name"]
        opened = f"/api/studio/raise/creatures/{name}/open"
        keeper = (await post(opened, kind="keeper"))["keeper"]
        at = f"/api/sessions/{keeper['session_id']}/creatures/{keeper['creature_id']}"
        await post(f"{at}/input", content=wish, event_id="1")

        app = App(backend="test", size=(120, 40))
        monkeypatch.setattr(shell, "App", lambda **_given: app)
        run = asyncio.create_task(attach_ktui(url, here, renderer="fullscreen"))
        try:
            terminal = _Terminal(app)
            await terminal.shows("message alice", "1 in another session")
            terminal.keys("alt+3")
            await terminal.shows(wish, "the rest of the making is on the page")
            terminal.keys("alt+1")
            await terminal.says(str(folder))
            await terminal.hides("in another session")
            for _ in range(40):
                heard = (await http.get(f"{at}/history")).text
                if "Built." in heard:
                    break
                await asyncio.sleep(0.2)
            assert "Built." in heard and folder.name in heard
        finally:
            app.stop()
            run.cancel()
