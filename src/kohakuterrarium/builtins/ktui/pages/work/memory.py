"""The creatures' memory on the Work page: one note, and editing or deleting it."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Picker, Prompt, Text

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.pages.work.detail import Detail, when
from kohakuterrarium.core.memory.kept.notes import kept_of
from kohakuterrarium.core.memory.model import KEPT, SESSION, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.terrarium.creature.memory import agent_change_memory, agent_memory
from kohakuterrarium.utils.secrets import MASKED

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell


# How the list calls a note of the session and a kept one.
NOTE_KINDS = ("note", KEPT)


def notes_in(entry: "Entry") -> list[dict[str, Any]]:
    """The notes of a creature here or in a server, the newest first."""
    remote = getattr(entry.agent, "remote_notes", None)
    return remote if remote is not None else agent_memory(entry.agent)["notes"]


def _who(note: dict[str, Any]) -> str:
    """Who wrote it, for the person at the terminal; empty for the creature."""
    return "you" if note["by"] == USER else author_name(note["by"])


def _changed(note: dict[str, Any]) -> str:
    """That a note was changed during the edit, and by whom."""
    if note["by"] == USER:
        return "you changed it elsewhere meanwhile"
    return f"{_who(note) or 'the creature'} changed it meanwhile"


class Memory:
    """The calls behind the keys of a note; every one says how it went."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    def find(self, cid: str, name: str, kind: str = "note") -> dict[str, Any] | None:
        entry = self.shell.entries.get(cid)
        notes = notes_in(entry) if entry is not None else []
        kept = kind == KEPT
        same = (n for n in notes if n["name"] == name and (n["where"] == KEPT) == kept)
        return next(same, None)

    async def menu(self, cid: str, name: str, kind: str = "note") -> None:
        items = [
            {"label": "edit", "value": "edit"},
            {"label": "delete", "value": "delete"},
        ]
        if kind != KEPT and self._can_keep(cid):
            items.insert(1, {"label": "keep it for later sessions", "value": "keep"})
        picked = await self.shell.panel(Picker(items=items, title=one_line(name, 60)))
        if picked == "edit":
            await self.edit(cid, name, kind)
        elif picked == "keep" and (note := self.find(cid, name)) is not None:
            await self._write(cid, note, note["text"], KEPT)
        elif picked == "delete" and (note := self.find(cid, name, kind)) is not None:
            await self._write(cid, note, None, note["where"])

    def _can_keep(self, cid: str) -> bool:
        agent = self.shell.entries[cid].agent
        remote = getattr(agent, "remote_notes", None)
        return bool(agent.keeps_notes if remote is not None else kept_of(agent))

    async def edit(self, cid: str, name: str, kind: str = "note") -> None:
        note = self.find(cid, name, kind)
        if note is None:
            return
        text = await self.shell.panel(
            Prompt(question=f"Note {name}", value=note["text"], multiline=True)
        )
        text = str(text or "")
        if text.strip() and text != note["text"]:
            await self._write(cid, note, text, note["where"])

    async def _write(
        self, cid: str, seen: dict[str, Any] | None, text: str | None, where: str
    ) -> None:
        """Save ``text``, or delete the note; a newer one is shown and asked about."""
        notify = self.shell.app.notify
        while seen is not None:
            change = {"name": seen["name"], "text": text, "base": seen["change_id"]}
            newer = await self._change(cid, {**change, "where": where})
            if newer is None:
                moved = where == KEPT and seen["where"] != KEPT
                done = "kept for later sessions" if moved else "saved"
                notify(f"note {'deleted' if text is None else done}", "success")
                return
            question = f"{_changed(newer)}: {one_line(newer['text'], 200)}"
            mine = "delete it anyway" if text is None else "save mine"
            items = [
                {"label": "keep the newer one", "value": "theirs"},
                {"label": mine, "value": "mine"},
            ]
            picked = await self.shell.panel(Picker(items=items, title=question))
            seen = newer if picked == "mine" else None

    async def _change(self, cid: str, change: dict[str, Any]) -> dict | None:
        agent = self.shell.entries[cid].agent
        if getattr(agent, "remote_notes", None) is not None:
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
        kept = note["where"] != SESSION
        parts = ["kept" if kept else f"memory of {entry.view.name}"]
        who = _who(note)
        parts.append(
            f"{'changed by ' + who if who else 'written'} "
            f"{when(datetime.fromtimestamp(note['at']))}"
        )
        if note["secret"]:
            masked = note["secret"] == MASKED
            parts.append("a key was masked" if masked else "may contain a key")
        if note["after_web"]:
            parts.append("written after reading web pages")
        return " · ".join(parts)
