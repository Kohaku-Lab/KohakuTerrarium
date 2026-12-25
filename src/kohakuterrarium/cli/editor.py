"""A file opened in the text editor of the user, from a command."""

from pathlib import Path

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.utils.editor import chosen_editor, open_file, usual_editor


def edit_file(path: Path) -> int:
    """Open ``path``; says why, and where the file is, when that is not possible."""
    command = chosen_editor() or usual_editor()
    if not command:
        print(say("No text editor found: set $EDITOR."))
        print(path)
        return 1
    try:
        return open_file(path, command)
    except OSError as exc:
        failed = "The editor {name} could not be started: {why}"
        print(say(failed, name=command[0], why=reason(exc)))
        print(path)
        return 1


__all__ = ["edit_file"]
