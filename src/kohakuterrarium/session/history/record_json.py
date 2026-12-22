"""JSON text of event records whose branch paths are encoded once per list."""

import json
from typing import Any

PATH_FIELD = "parent_branch_path"


class RecordEncoder:
    """Encode records exactly as ``json.dumps`` does with the same options.

    A branch path holds one pair per earlier turn and most neighbouring events
    share one path list, so its text is kept until another list comes along.
    """

    def __init__(self, **options: Any) -> None:
        self._encoder = json.JSONEncoder(**options)
        self._ordered = bool(options.get("sort_keys"))
        self._path: Any = None
        self._path_text = ""

    def encode(self, record: Any) -> str:
        """``json.dumps(record, **options)``."""
        path = record.get(PATH_FIELD) if isinstance(record, dict) else None
        if type(path) is not list or any(type(key) is not str for key in record):
            return self._encoder.encode(record)
        keys = list(record)
        if self._ordered:
            keys.sort()
        at = keys.index(PATH_FIELD)
        if path is not self._path:
            self._path_text = self._encoder.encode({PATH_FIELD: path})[1:-1]
            self._path = path
        parts = [
            self._encoder.encode({key: record[key] for key in side})[1:-1]
            for side in (keys[:at], keys[at + 1 :])
        ]
        fields = [text for text in (parts[0], self._path_text, parts[1]) if text]
        return "{" + self._encoder.item_separator.join(fields) + "}"
