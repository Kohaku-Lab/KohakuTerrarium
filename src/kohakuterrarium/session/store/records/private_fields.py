"""What a provider of a package keeps on a message for itself: no copy that somebody
else gets has it.

Such a field is named ``_kt_...`` and only the provider reads it, to send the same
request again. It can hold what the service or its program knows of the user.
"""

import json
import re
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.message import (
    ADDED_TOOLS_KEY,
    ASSISTANT_STATE_KEYS,
    KT_CONTENT_KEY,
)
from kohakuterrarium.llm.openai.sanitize import INTERNAL_FIELD_PREFIX
from kohakuterrarium.llm.openai.thinking import THINKING_KEY
from kohakuterrarium.llm.responses.messages import MESSAGE_PHASES
from kohakuterrarium.llm.responses.sealed import SEALED_REASONING
from kohakuterrarium.session.store.records.conversation.key_order import (
    FIELD,
    keep_message_order,
    message_in_order,
)
from kohakuterrarium.session.vault.apart.process import connect_private
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.library import open_table

# The fields of KT's own providers: what was thought, and in which order things came.
_OF_KT = frozenset(
    {
        ADDED_TOOLS_KEY,
        *ASSISTANT_STATE_KEYS,
        FIELD,
        KT_CONTENT_KEY,
        MESSAGE_PHASES,
        SEALED_REASONING,
        THINKING_KEY,
    }
)
_TABLES = ("events", "messages", "conversation", "subagents")
_PREFIX = INTERNAL_FIELD_PREFIX.encode()
_NAME = re.compile(re.escape(_PREFIX) + rb"\w+")
_NAMES_OF_KT = frozenset(name.encode() for name in _OF_KT)


def is_private(field: Any) -> bool:
    """Whether a provider of a package keeps ``field`` of a message for itself."""
    return (
        isinstance(field, str)
        and field.startswith(INTERNAL_FIELD_PREFIX)
        and field not in _OF_KT
    )


def without_private(value: Any) -> Any:
    """``value`` with no private field on any message in it; itself when there is none."""
    if isinstance(value, (list, tuple)):
        new = [without_private(item) for item in value]
        return value if all(a is b for a, b in zip(new, value)) else new
    if not isinstance(value, dict):
        return value
    if "role" in value and any(map(is_private, value)):
        # The saved order of the keys counts the fields that go, too.
        message = message_in_order(dict(value))
        message = {key: one for key, one in message.items() if not is_private(key)}
        value = keep_message_order(message) if FIELD in value else message
    new = {key: without_private(item) for key, item in value.items()}
    return value if all(new[key] is value[key] for key in value) else new


def drop_private(path: Path) -> bool:
    """Take the private fields out of the session file ``path``, the copy that others
    get; whether it had some (blocking)."""
    found = False
    for name, keys in _rows_with_some(path):
        table = open_table(path, name)
        try:
            table.enable_auto_pack()
            for key in keys:
                row = table[key]
                if (told := _row_for_others(row)) is not row:
                    table[key] = told
                    found = True
        finally:
            dispose(table)
    return found


def _rows_with_some(path: Path) -> Iterator[tuple[str, list[bytes]]]:
    """The keys of the rows with a name that is none of KT's, for each table."""
    looks = "SELECT key, value FROM {} WHERE instr(CAST(value AS BLOB), ?) > 0"
    is_there = "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?"
    for name in _TABLES:
        with closing(connect_private(path)) as db:
            if not db.execute(is_there, (name,)).fetchone():
                continue
            keys = [
                key
                for key, value in db.execute(looks.format(name), (_PREFIX,))
                if not _NAMES_OF_KT.issuperset(_NAME.findall(_as_bytes(value)))
            ]
        if keys:
            yield name, keys


def _as_bytes(value: Any) -> bytes:
    return value if isinstance(value, bytes) else str(value).encode()


def _row_for_others(row: Any) -> Any:
    """A row of the table; an earlier format has its messages as JSON text."""
    if not isinstance(row, (str, bytes)):
        return without_private(row)
    try:
        read = json.loads(row)
    except ValueError:
        return row
    if (told := without_private(read)) is read:
        return row
    text = json.dumps(told, ensure_ascii=False)
    return text.encode() if isinstance(row, bytes) else text


__all__ = ["drop_private", "is_private", "without_private"]
