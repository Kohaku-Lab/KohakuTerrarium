"""The creatures' memory on the Work page: one note, and editing or deleting it."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Picker, Prompt, Text

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.pages.work.detail import Detail, when
from kohakuterrarium.core.memory.model import USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.terrarium.creature.memory import agent_change_memory, agent_memory
from kohakuterrarium.utils.secrets import MASKED

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell


def notes_in(entry: "Entry") -> list[dict[str, Any]]:
    """The notes of a creature here or in a server, the newest first."""
    remote = getattr(entry.agent, "remote_notes", None)
    return remote if remote is not None else agent_memory(entry.agent)["notes"]


def _who(note: dict[str, Any]) -> str:
    """Who wrote it, for the person at the terminal; empty for the creature."""
    return "you" if note["by"] == USER else author_name(note["by"])


class Memory:
    """The calls behind the keys of a note; every one says how it went."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    def find(self, cid: str, name: str) -> dict[str, Any] | None:
        entry = self.shell.entries.get(cid)
        notes = notes_in(entry) if entry is not None else []
        return next((note for note in notes if note["name"] == name), None)

    async def menu(self, cid: str, name: str) -> None:
        items = [
            {"label": "edit", "value": "edit"},
            {"label": "delete", "value": "delete"},
        ]
        picked = await self.shell.panel(Picker(items=items, title=one_line(name, 60)))
        if picked == "edit":
            await self.edit(cid, name)
        elif picked == "delete":
            await self._write(cid, name, None)

    async def edit(self, cid: str, name: str) -> None:
        note = self.find(cid, name)
        if note is None:
            return
        text = await self.shell.panel(
            Prompt(question=f"Note {name}", value=note["text"], multiline=True)
        )
        text = str(text or "")
        if text.strip() and text != note["text"]:
            await self._write(cid, name, text, note)

    async def _write(
        self, cid: str, name: str, text: str | None, seen: dict | None = None
    ) -> None:
        """Save ``text``, or delete the note; a newer one is shown and asked about."""
        notify = self.shell.app.notify
        seen = seen or self.find(cid, name)
        while seen is not None:
            newer = await self._change(cid, name, text, seen["change_id"])
            if newer is None:
                notify(f"note {'deleted' if text is None else 'saved'}", "success")
                return
            who = _who(newer) or "the creature"
            question = f"{who} changed it meanwhile: {one_line(newer['text'], 200)}"
            mine = "delete it anyway" if text is None else "save mine"
            items = [
                {"label": "keep the newer one", "value": "theirs"},
                {"label": mine, "value": "mine"},
            ]
            picked = await self.shell.panel(Picker(items=items, title=question))
            seen = newer if picked == "mine" else None

    async def _change(
        self, cid: str, name: str, text: str | None, base: str
    ) -> dict | None:
        agent = self.shell.entries[cid].agent
        if getattr(agent, "remote_notes", None) is not None:
            return await agent.change_note(name, text, base)
        return agent_change_memory(agent, name, text, base)["conflict"]


class NoteDetail(Detail):
    """A note word for word, and who wrote it when."""

    def __init__(self, shell: "KtuiShell", memory: Memory, cid: str, name: str):
        super().__init__(shell)
        self._memory, self._cid, self._name = memory, cid, name
        self._note: dict[str, Any] = {}
        self._text: Node | None = None
        self.refresh()

    def refresh(self) -> None:
        note = self._memory.find(self._cid, self._name)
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
        parts = [f"memory of {entry.view.name}"]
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
