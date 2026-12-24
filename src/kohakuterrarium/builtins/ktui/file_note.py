"""The line of a note that a session has about its own file."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.builtins.ktui.words import many, say

ENTRIES = ("{n} entry of the history", "{n} entries of the history")
OTHERS = ("{n} other record", "{n} other records")


def file_note_line(note: Mapping[str, Any]) -> str:
    """What a ``file_note`` says, as the web page says it."""
    match note.get("kind"):
        case "went_on":
            said = [
                say(
                    "An older version of KT went on in the old file of this session. "
                    "That part is now the session “{session}”.",
                    session=note.get("session") or "",
                )
            ]
        case "damaged" if note.get("from_old"):
            said = [
                say(
                    "The file of this session was damaged. "
                    "What could still be read, and what the older file has, is here."
                )
            ]
        case "damaged":
            said = [
                say(
                    "The file of this session was damaged. "
                    "Everything that could still be read is here."
                )
            ]
        case "not_saved":
            said = [
                say(
                    "This session could not be saved: {error}. KT keeps trying by "
                    "itself. If the session or KT is closed before that works, the "
                    "latest messages are lost.",
                    error=note.get("error") or "",
                )
            ]
        case _:
            parts = [
                many(note[key], *words)
                for key, words in (("entries", ENTRIES), ("others", OTHERS))
                if note.get(key)
            ]
            if note.get("conversation"):
                parts.append(
                    say("the saved conversation, put together again from the history")
                )
            said = [say("Part of this session could not be read:")]
            said += [f"· {part}" for part in parts]
    if note.get("file"):
        said.append(say("Untouched file: {file}", file=note["file"]))
    return "\n".join(said)
