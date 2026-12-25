"""What one Symbiont asks the user; its timeline is the record of it."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.desk import OpenQuestion
from kohakuterrarium.modules.output.questions.model import (
    answer_message,
    named,
    read_answer,
    split_version_id,
)
from kohakuterrarium.studio.symbionts.record import SymbiontFolder

#: Kinds of entries: it asks, the user answers, or it ends without an answer.
ASKED, ANSWERED, CLOSED = "question", "answered", "closed"


class SymbiontDesk:
    """Its questions, each version an entry of the timeline until another one ends it."""

    def __init__(
        self,
        symbiont_id: str,
        folder: SymbiontFolder,
        add: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._id = symbiont_id
        self._folder = folder
        self._add = add
        # Whether its last question came back to it, to be asked better.
        self.sent_back = False
        self._open: dict[str, dict[str, Any]] = {}
        for entry in folder.timeline.after(0):
            if entry["kind"] == ASKED:
                self._open[entry["id"]] = entry
            elif entry["kind"] in (ANSWERED, CLOSED):
                self._open.pop(entry["question"], None)

    def open(self) -> list[dict[str, Any]]:
        """The entries of those that wait for the user, oldest first."""
        return list(self._open.values())

    def the_only_one(self) -> str:
        """The one question that words of the user may answer, "" without or with several."""
        if len(self._open) != 1:
            return ""
        [entry] = self._open.values()
        return named(entry["id"], entry["spec"])

    async def put(self, event: OutputEvent) -> None:
        self._open[event.id] = self._add(
            {
                "kind": ASKED,
                "id": event.id,
                "type": event.type,
                "spec": dict(event.payload),
            }
        )

    async def last(self, any_id: str) -> OpenQuestion | None:
        """The newest version of a question, open or not, by either of its ids."""
        question_id = (split_version_id(any_id) or (any_id,))[0]
        for entry in reversed(self._folder.timeline.after(0)):
            if entry["kind"] == ASKED and entry["spec"]["question_id"] == question_id:
                return OpenQuestion(entry["id"], entry["spec"], entry["type"])
        return None

    def settle(self, question: OpenQuestion, said: str) -> None:
        self._close(question.id, "settled", said)

    def replaced(self, question: OpenQuestion) -> None:
        self._close(question.id, "replaced")

    def cancel_all(self) -> None:
        """End what is open: nobody is left who would read an answer."""
        for version in list(self._open):
            self._close(version, "cancelled")

    def _close(self, version: str, reason: str, said: str = "") -> None:
        if self._open.pop(version, None) is not None:
            entry = {"kind": CLOSED, "question": version, "reason": reason}
            self._add({**entry, "text": said})

    def answer(
        self, version: str, action: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        """Take the answer of the user to one that is open; returns its entry."""
        asked = self._open.get(version)
        if asked is None:
            raise ConflictError("This has been answered or replaced already.")
        said = read_answer(asked["spec"], action, values)
        del self._open[version]
        return self._add(
            {
                "kind": ANSWERED,
                "wake": True,
                "question": version,
                "action": action,
                "values": values,
                "text": answer_message(version, asked["spec"], said),
                "reply_to": asked["spec"]["question_id"],
            }
        )

    def keep(self, relative: str, data: bytes) -> str:
        """Keep a copy of what it shows; returns its address (requires blocking)."""
        path = shown_folder(self._folder) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"/api/symbionts/{quote(self._id, safe='')}/files/{quote(relative)}"


def shown_folder(folder: SymbiontFolder) -> Path:
    """Where the copies of what a Symbiont showed lie."""
    return folder.path / "shown"


__all__ = ["ANSWERED", "ASKED", "CLOSED", "SymbiontDesk", "shown_folder"]
