"""The creatures' memory on the Work page: one note, and editing or deleting it."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Picker, Prompt, Text

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.pages.work.detail import Detail, when
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.core.memory.model import KEPT, SESSION, TEAM, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.terrarium.creature.memory import agent_change_memory, agent_memory
from kohakuterrarium.utils.secrets import MASKED

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell


# How the list calls a note of the session, one of the team and a kept one.
NOTE_KINDS = ("note", TEAM, KEPT)

# Where a note can go: what the menu says, and what is said when it is there.
MOVES = {
    TEAM: ("share it with the team", "note shared with the team"),
    KEPT: ("keep it for later sessions", "note kept for later sessions"),
}


def memory_in(entry: "Entry") -> dict[str, Any]:
    """The memory of a creature here or in a server, as ``agent_memory`` gives it."""
    remote = getattr(entry.agent, "remote_memory", None)
    return remote if remote is not None else agent_memory(entry.agent)


def notes_in(entry: "Entry") -> list[dict[str, Any]]:
    """The notes of a creature, the newest first."""
    return memory_in(entry)["notes"]


def _who(note: dict[str, Any]) -> str:
    """Who wrote it, for the person at the terminal; empty for the creature."""
    if note["by"] == USER:
        return say("you")
    kind, _, name = note["by"].partition(":")
    if kind == "subagent":
        return say("sub-agent {name}", name=name)
    return say(author_name(note["by"]))


def _changed(note: dict[str, Any]) -> str:
    """That a note was changed during the edit, by whom, and what it says."""
    text = one_line(note["text"], 200)
    if note["by"] == USER:
        return say("you changed it elsewhere meanwhile: {text}", text=text)
    who = _who(note) or say("the creature")
    return say("{who} changed it meanwhile: {text}", who=who, text=text)


class Memory:
    """The calls behind the keys of a note; every one says how it went."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    def find(self, cid: str, name: str, kind: str = "note") -> dict[str, Any] | None:
        entry = self.shell.entries.get(cid)
        notes = notes_in(entry) if entry is not None else []
        where = SESSION if kind == "note" else kind
        same = (n for n in notes if n["name"] == name and n["where"] == where)
        return next(same, None)

    async def menu(self, cid: str, name: str, kind: str = "note") -> None:
        items = [
            {"label": say("edit"), "value": "edit"},
            *(
                {"label": say(label), "value": place}
                for place, (label, _) in MOVES.items()
                if place != kind and memory_in(self.shell.entries[cid])[place]
            ),
            {"label": say("delete"), "value": "delete"},
        ]
        picked = await self.shell.panel(Picker(items=items, title=one_line(name, 60)))
        if picked == "edit":
            await self.edit(cid, name, kind)
        elif picked and (note := self.find(cid, name, kind)) is not None:
            gone = picked == "delete"
            text, where = (None, note["where"]) if gone else (note["text"], picked)
            await self._write(cid, note, text, where)

    async def edit(self, cid: str, name: str, kind: str = "note") -> None:
        note = self.find(cid, name, kind)
        if note is None:
            return
        text = await self.shell.panel(
            Prompt(
                question=say("Note {name}", name=name),
                value=note["text"],
                multiline=True,
            )
        )
        text = str(text or "")
        if text.strip() and text != note["text"]:
            await self._write(cid, note, text, note["where"])

    async def _write(
        self, cid: str, seen: dict[str, Any] | None, text: str | None, where: str
    ) -> None:
        """Save ``text``, or delete the note; a newer one is shown and asked about."""
        notify = self.shell.app.notify
        note_place = seen["where"] if seen is not None else where
        while seen is not None:
            change = {"name": seen["name"], "text": text, "base": seen["change_id"]}
            newer = await self._change(cid, {**change, "where": where})
            if newer is None:
                done = say("note saved") if where == note_place else MOVES[where][1]
                notify(say(say("note deleted") if text is None else done), "success")
                return
            question = _changed(newer)
            mine = say("delete it anyway") if text is None else say("save mine")
            items = [
                {"label": say("keep the newer one"), "value": "theirs"},
                {"label": mine, "value": "mine"},
            ]
            picked = await self.shell.panel(Picker(items=items, title=question))
            seen = newer if picked == "mine" else None

    async def _change(self, cid: str, change: dict[str, Any]) -> dict | None:
        agent = self.shell.entries[cid].agent
        if getattr(agent, "remote_memory", None) is not None:
            return await agent.change_note(change)
        return (await agent_change_memory(agent, **change))["conflict"]


class NoteDetail(Detail):
    """A note word for word, and who wrote it when."""

    def __init__(
        self,
        shell: "KtuiShell",
        memory: Memory,
        cid: str,
        name: str,
        kind: str = "note",
    ):
        super().__init__(shell)
        self._memory, self._cid, self._name = memory, cid, name
        self._kind = kind
        self._note: dict[str, Any] = {}
        self._text: Node | None = None
        self.refresh()

    def refresh(self) -> None:
        note = self._memory.find(self._cid, self._name, self._kind)
        if note is None or note == self._note:
            return
        self._note = note
        if self._text is None:
            self._text = self.doc.add(Text(note["text"]))
        else:
            self._text.update(value=note["text"])

    def facts(self) -> str:
        note = self._note
        entry = self.shell.entries.get(self._cid)
        if not note or entry is None:
            return ""
        places = {TEAM: say("shared with the team"), KEPT: "kept"}
        place = places.get(note["where"], say("memory of {name}"))
        parts = [say(place, name=entry.view.name)]
        who = _who(note)
        said = say("changed by {who} {when}") if who else say("written {when}")
        at = when(datetime.fromtimestamp(note["at"]))
        parts.append(say(said, who=who, when=at))
        if note["secret"]:
            masked = note["secret"] == MASKED
            parts.append(
                say("a key was masked") if masked else say("may contain a key")
            )
        if note["after_web"]:
            parts.append(say("written after reading web pages"))
        if note["where"] == KEPT and (kept := memory_in(entry)["kept"]):
            parts.append(
                say(
                    "a file in {path}, yours to open, copy or delete", path=kept["path"]
                )
            )
        return " · ".join(parts)
