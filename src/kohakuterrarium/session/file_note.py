"""Lines in a session about its own file: what is missing and where the rest lies.

A note is an event of type ``file_note`` in the log of one creature. Every view of
the history shows it as a line; the model never reads it.
"""

FILE_NOTE = "file_note"
# Part of the file could not be read: ``entries`` of the log, the ``conversation``,
# ``others`` such as settings or messages of a channel.
UNREADABLE = "unreadable"
# An older version of KT went on in the old file; that is the session ``session``.
WENT_ON = "went_on"
# The whole file was damaged and was made anew, ``from_old`` with the older file.
DAMAGED = "damaged"
# Writing to the file failed with ``error`` while the session ran.
NOT_SAVED = "not_saved"

# What a running session sends once its file takes writes again. It is not recorded.
SAVED_AGAIN = "session_saved"


def is_over(event: dict, unsaved_since: float | None) -> bool:
    """Whether an event tells of a write that failed and was made up for. Rows wait for
    the file since ``unsaved_since``; None when all are in it."""
    if event.get("type") != FILE_NOTE or event.get("kind") != NOT_SAVED:
        return False
    return unsaved_since is None or event.get("ts", 0) < unsaved_since


def file_note_text(note: dict) -> str:
    """The line of a note, in English."""
    file = str(note.get("file") or "")
    match note.get("kind"):
        case "went_on":
            return (
                "An older version of KT went on in the old file of this session. "
                f'That part is in the session "{note.get("session") or ""}".'
            )
        case "damaged":
            older = " and in the older file" if note.get("from_old") else ""
            return (
                "The file of this session was damaged. What could be read in it"
                f"{older} is here. The damaged file: {file}"
            )
        case "not_saved":
            return (
                f"This session could not be saved: {note.get('error') or ''}. KT keeps "
                "trying by itself. If the session or KT is closed before that works, the latest "
                "messages are lost."
            )
    entries = note.get("entries") or 0
    parts = [f"{entries} entries of the history"] if entries else []
    if note.get("others"):
        parts.append(f"{note['others']} other records")
    if note.get("conversation"):
        parts.append("the saved conversation, put together again from the history")
    line = f"Part of this session could not be read: {', '.join(parts)}."
    return f"{line} The file as it was: {file}" if file else line
