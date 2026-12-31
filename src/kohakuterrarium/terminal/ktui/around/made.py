"""Creatures of the user's own (``/studio``): start one, change one by talking with the
keeper, raise a new one from a sentence."""

from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kohakutui.ui import Picker, Prompt

from kohakuterrarium.errors import KTError
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terminal.ktui.around.from_you import ask_for, needs_line
from kohakuterrarium.terminal.ktui.around.kt import named
from kohakuterrarium.terminal.ktui.around.reading import read
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.view.signs import ASKS
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

STUDIO = "/api/studio"
RAISE = f"{STUDIO}/raise"
OPEN, MINE = f"{STUDIO}/workspace/open", {"path": "@", "unless_open": True}
NEW, KEEP, PAGE = "new:", "keep:", "page:"
SECONDS = 120
STAYED = "A config has no place for these, so they stayed behind: {what}"
# What a config has no place for, by the kind that the answer names.
_OFF = "{name} (turned off)"
BEHIND = {
    "tool": _OFF,
    "subagent": _OFF,
    "plugin": _OFF,
    "skill": _OFF,
    "options": "the options of {name}",
    "server": "the switch of the MCP server {name}",
    "wake": "what wakes it: {name}",
    "prompt": "the prompt that was replaced as a whole",
    "key": "the chosen key {name}",
}
# the folder of a creature and its reference in what a row does
BETWEEN = "\t"


def _row(one: dict[str, Any], mark: str) -> Entry:
    """``mark``: ``asks`` when it waits for the user, ``busy`` when it is at work."""
    about = one.get("description") or say("Nothing said about it yet.")
    if one.get("error"):
        about = say("Its files cannot be read.")
    kind = {"asks": "waiting for you", "busy": "working"}.get(mark, "creature")
    return Entry(
        name=one["name"],
        about=about,
        kind=say(kind),
        action=one["folder"] + BETWEEN + one["ref"],
        icon=ASKS if mark == "asks" else "!" if one.get("error") else "●",
    )


class Made:
    """``KtuiShell.made``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    async def open(self) -> None:
        """The list of them, and ways to a new one."""
        shell = self.shell
        try:
            picked = await shell.palette.pick(
                say("your own creatures · start one, change one, raise one"),
                say("reading…"),
                self._listed,
            )
            match picked:
                case None:
                    return
                case "new:":
                    await self._raise()
                case "keep:":
                    await self._keep()
                case "page:":
                    await shell.kt.open_page("studio")
                case _:
                    await self._one(*picked.split(BETWEEN))
        except RemoteError as exc:
            shell.kt.refused(exc)

    async def _listed(self) -> list[Entry]:
        kt = self.shell.kt
        opened = await kt.post(OPEN, MINE)
        marks = await kt.get(f"{RAISE}/creatures")
        rows = [_row(one, marks.get(one["folder"], "")) for one in opened["creatures"]]
        rows.append(
            Entry(
                say("Raise a creature"),
                say("say what it shall do"),
                action=NEW,
                icon="+",
            )
        )
        here = getattr(self.shell.focused.creature, "home", HOST_NODE) == HOST_NODE
        if here and not await self._is_kept():
            name = self.shell.focused.view.name
            keep = say("Make a creature of your own out of {name}", name=name)
            about = say("with what was said here as its beginning")
            rows.append(Entry(keep, about, action=KEEP, icon="+"))
        there = say("Studio on the web page")
        about = say("its parts, its files, teams, tools and plugins")
        return [*rows, Entry(there, about, action=PAGE, icon="↗")]

    async def _is_kept(self) -> bool:
        """Whether this session belongs to Studio or a Gems, and not to the user's own work."""
        if self.shell.kt.session is None:
            return False
        mine = self.shell.kt.session.session_id
        rows = await self.shell.kt.get("/api/sessions/open")
        return any(row.get("kept_by") for row in rows if row.get("runtime_id") == mine)

    async def _one(self, folder: str, ref: str) -> None:
        """What can be done with one; one that cannot be read can only be mended."""
        shell = self.shell
        fault = await self._fault(folder)
        if fault:
            told = f"{say('Its files cannot be read.')}\n\n{fault}"
            keys = {"m": "let the keeper mend it"}
            if await read(shell, folder, told, keys) == "m":
                text = say("It does not start any more. Please mend it.")
                await self._talk(folder, "keeper", f"{text}\n\n{fault}")
            return
        raised = await shell.kt.get(f"{RAISE}/creatures/{named(folder)}")
        needs = raised.get("needs") or []
        rows = [
            ("start", "Start it", "in a session of its own"),
            (
                "keeper",
                "Change it by talking",
                "say what shall be different; its files are changed for you",
            ),
            ("trial", "Try it", "a session that takes over every change"),
            ("name", "Give it another name", ""),
        ]
        items = [
            {"value": value, "label": say(label), "detail": say(about) or None}
            for value, label, about in rows
        ]
        if needs:
            theirs = {"value": "needs", "label": say("From you")}
            lacks = any(not one["given"] for one in needs)
            at = 0 if lacks else len(items)
            items.insert(at, {**theirs, "detail": needs_line(needs)})
        match await shell.panel(Picker(items=items, title=folder)):
            case "start":
                await shell.starting.start(f"creature:{ref}")
            case "keeper" | "trial" as kind:
                await self._talk(folder, str(kind))
            case "needs":
                await ask_for(shell, folder, needs)
            case "name":
                asked = Prompt(question=say("Its name"), value=folder, marked=True)
                name = str(await shell.panel(asked) or "").strip()
                if name and name != folder:
                    at = f"{RAISE}/creatures/{named(folder)}/name"
                    given = await shell.kt.post(at, {"name": name})
                    said = say("It is called {name} now.", name=given["name"])
                    shell.app.notify(said, "success")

    async def _fault(self, folder: str) -> str:
        """Why the files of a creature cannot be read; empty when they can."""
        try:
            await self.shell.kt.get(f"{STUDIO}/creatures/{named(folder)}")
        except RemoteError as exc:
            if exc.status is None or exc.status == 404:
                raise
            return exc.detail
        return ""

    async def _raise(self) -> None:
        """A new one: what is said here is the first the keeper hears."""
        shell = self.shell
        example = say("Read my mail every morning and tell me what needs an answer.")
        asked = Prompt(question=say("What shall it do?"), placeholder=example)
        wish = str(await shell.panel(asked) or "").strip()
        if not wish:
            return
        made = await shell.kt.post(f"{RAISE}/creatures")
        text = say("Build a creature that does this: {wish}", wish=wish)
        await self._talk(made["name"], "keeper", text)

    async def _keep(self) -> None:
        shell, session = self.shell, self.shell.kt.session
        creature = shell.focused.creature
        which = {"creature_id": creature.creature_id}
        if session is not None:
            at = f"{RAISE}/sessions/{named(session.session_id)}/creature"
            made = await shell.kt.post(at, which, SECONDS)
        else:
            opened = await shell.kt.post(OPEN, MINE)
            which |= {"session_id": creature.graph_id, "workspace": opened["root"]}
            try:
                made = await shell.kt.engine().node_call("raising.creature_from", which)
            except (KTError, OSError, LookupError) as exc:
                raise RemoteError(str(exc)) from exc
        said = say("{name} is one of your own creatures now.", name=made["name"])
        shell.app.notify(said, "success")
        if left := made.get("left"):
            behind = [say(BEHIND[one["kind"]], name=one["name"]) for one in left]
            shell.app.notify(say(STAYED, what=", ".join(behind)), "warning")
        for row in await self._listed():
            if row.action.startswith(made["name"] + BETWEEN):
                await self._one(*row.action.split(BETWEEN))

    async def _talk(self, name: str, kind: str, text: str = "") -> None:
        """Goes on in the conversation with the keeper of ``name``, or with itself, and says
        ``text`` there."""
        shell, kt = self.shell, self.shell.kt
        shell.app.notify(say("opening its conversation…"), "info")
        at = f"{RAISE}/creatures/{named(name)}/open"
        opened = (await kt.post(at, {"kind": kind}, SECONDS))[kind]
        if text:
            await self._say(opened, text)
        await kt.attach(opened["session_id"])

    async def _say(self, opened: dict[str, Any], text: str) -> None:
        where = (
            f"{named(opened['session_id'])}/creatures/{named(opened['creature_id'])}"
        )
        body = {"content": text, "event_id": uuid4().hex}
        await self.shell.kt.post(f"/api/sessions/{where}/input", body)


__all__ = ["Made"]
