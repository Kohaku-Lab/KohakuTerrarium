"""The notes of a session that nobody watches, for who ran the task."""

import sys

from kohakuterrarium.builtins.outputs.none import NoneOutput
from kohakuterrarium.session.file_note import FILE_NOTE


class TaskNotes(NoneOutput):
    """Prints on stderr what a session says about itself: not saved, a server missing."""

    def on_activity_with_metadata(
        self, activity_type: str, detail: str, metadata: dict
    ) -> None:
        if activity_type == FILE_NOTE:
            print(detail, file=sys.stderr)


__all__ = ["TaskNotes"]
