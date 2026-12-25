"""The creatures' memory on the Work page: one note, and editing or deleting it."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node, Picker, Prompt, Text

from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.pages.work.detail import Detail, when
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.core.memory.model import KEPT, SESSION, TEAM, USER
from kohakuterrarium.core.memory.render import author_name
from kohakuterrarium.terrarium.creature.memory import (
    agent_change_memory,
    agent_earlier,
    agent_memory,
)
from kohakuterrarium.utils.secrets import MASKED

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell


# How the list calls a note of the session, one of the team and a kept one.
NOTE_KINDS = ("note", TEAM, KEPT)

# Where a note can go: what the menu says, and what is said when it is there.
MOVES = {
    TEAM: ("share it with the team", "note shared with the team"),
    KEPT: ("keep it for later sessions", "note kept for later sessions"),
    SESSION: ("have it in this session only", "note is now in this session only"),
}


def memory_in(entry: "Entry") -> dict[str, Any]:
    """The memory of a creature here or in a server, as ``agent_memory`` gives it."""
    remote = getattr(entry.agent, "remote_memory", None)
    return remote if remote is not None else agent_memory(entry.agent)


def notes_in(entry: "Entry") -> list[dict[str, Any]]:
    """The notes of a creature, the newest first."""
    return memory_in(entry)["notes"]


def day_of(note: dict[str, Any]) -> str:
    """The day of a note's last change; empty for today and when nobody knows it."""
    at = datetime.fromtimestamp(note["at"])
    return f"{at:%m-%d}" if note["at"] and at.date() != datetime.now().date() else ""


def _who(note: dict[str, Any]) -> str:
    """Who wrote it, for the person at the terminal; empty for the creature."""
    if note["by"] == USER:
        return say("you")
    kind, _, name = note["by"].partition(":")
    if kind == "subagent":
        return say("sub-agent {name}", name=name)
    return say(author_name(note["by"]))


def _said_when(note: dict[str, Any]) -> str:
    """When a former text was written, and by whom if not by the creature."""
    at = when(datetime.fromtimestamp(note["at"])) if note["at"] else ""
    return " ".join(filter(None, (at, _who(note))))


def _differs(text: str, now: str) -> str:
    """In one line, the lines of a former text that the note ``now`` does not have."""
    left = set(now.splitlines())
    lines = [line for line in text.splitlines() if line.strip() and line not in left]
    return one_line(" / ".join(lines) or text, 100)


def still_said(stale: list[dict[str, Any]]) -> str:
    """Which other notes still say what a change replaced."""
    first = stale[0]["words"]
    names = [one["name"] for one in stale if one["words"] == first]
    return say(
        "'{words}' still stands in: {notes}", words=first, notes=", ".join(names)
    )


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

    def _can_go(self, cid: str, name: str, kind: str, place: str) -> bool:
        """Whether a note may move to ``place``."""
        if place == SESSION:
            return kind != "note" and self.find(cid, name) is None
        return bool(memory_in(self.shell.entries[cid])[place])

    async def menu(self, cid: str, name: str, kind: str = "note") -> None:
        items = [
            {"label": say("edit"), "value": "edit"},
            *(
                [{"label": say("what it said before"), "value": "earlier"}]
                if (self.find(cid, name, kind) or {}).get("earlier")
                else []
            ),
            *(
                {"label": say(label), "value": place}
                for place, (label, _) in MOVES.items()
                if place != kind and self._can_go(cid, name, kind, place)
            ),
            {"label": say("delete"), "value": "delete"},
        ]
        picked = await self.shell.panel(Picker(items=items, title=one_line(name, 60)))
        if picked == "edit":
            await self.edit(cid, name, kind)
        elif picked == "earlier":
            await self.earlier(cid, name, kind)
        elif picked and (note := self.find(cid, name, kind)) is not None:
            gone = picked == "delete"
            text, where = (None, note["where"]) if gone else (note["text"], picked)
            await self._write(cid, note, text, where)

    async def earlier(self, cid: str, name: str, kind: str = "note") -> None:
        """Choose a former text of a note, to look at and to save again."""
        agent = self.shell.entries[cid].agent
        where = SESSION if kind == "note" else kind
        if getattr(agent, "remote_memory", None) is not None:
            texts = await agent.earlier_texts(name, where)
        else:
            texts = await agent_earlier(agent, name, where)
        now = (self.find(cid, name, kind) or {"text": ""})["text"]
        items = [
            {"label": f"{_said_when(one)}  {_differs(one['text'], now)}", "value": n}
            for n, one in enumerate(texts)
        ]
        if not items:
            said = say("nothing is known of what it said before")
            self.shell.app.notify(said, "info")
            return
        title = say("what {name} said before", name=one_line(name, 60))
        picked = await self.shell.panel(Picker(items=items, title=title))
        if picked is not None:
            await self.edit(cid, name, kind, texts[picked]["text"])

    async def edit(
        self, cid: str, name: str, kind: str = "note", draft: str | None = None
    ) -> None:
        note = self.find(cid, name, kind)
        if note is None:
            return
        text = await self.shell.panel(
            Prompt(
                question=say("Note {name}", name=name),
                value=note["text"] if draft is None else draft,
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
            answer = await self._change(cid, {**change, "where": where})
            if (newer := answer.get("conflict")) is None:
                done = say("note saved") if where == note_place else MOVES[where][1]
                notify(say(say("note deleted") if text is None else done), "success")
                if stale := answer.get("stale"):
                    notify(still_said(stale), "info")
                return
            question = _changed(newer)
            mine = say("delete it anyway") if text is None else say("save mine")
            items = [
                {"label": say("keep the newer one"), "value": "theirs"},
                {"label": mine, "value": "mine"},
            ]
            picked = await self.shell.panel(Picker(items=items, title=question))
            seen = newer if picked == "mine" else None

    async def _change(self, cid: str, change: dict[str, Any]) -> dict[str, Any]:
        agent = self.shell.entries[cid].agent
        if getattr(agent, "remote_memory", None) is not None:
            return await agent.change_note(change)
        return await agent_change_memory(agent, **change)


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
