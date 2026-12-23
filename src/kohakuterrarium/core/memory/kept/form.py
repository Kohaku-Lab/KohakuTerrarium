"""How a kept note is written in its file, and how the file is called."""

import hashlib
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.core.memory.model import KEPT, OUTSIDE, NoteChange, check_name
from kohakuterrarium.utils.secrets import MASKED, find_secret

SUFFIX = ".md"
_HEAD_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_PLAIN_RE = re.compile(r"\w(?:[\w .-]*[\w-])?", re.ASCII)
_UNSAFE_RE = re.compile(r"[^\w-]+", re.ASCII)
_PLAIN_LENGTH = 80
GONE = "gone-"
# Names Windows gives to devices, with any extension.
_DEVICE_RE = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", re.IGNORECASE)


def text_sum(text: str) -> str:
    """What tells one text of a note from another."""
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:12]


def new_id(name: str) -> str:
    """The id of a change of the kept note ``name`` made now."""
    return f"{KEPT}:{uuid.uuid4().hex[:12]}:{name}"


def split_id(change_id: str) -> tuple[str, str]:
    """The mark and the name in the id of a kept note, both empty for another id."""
    place, _, rest = change_id.partition(":")
    found, _, name = rest.partition(":")
    return (found, name) if place == KEPT else ("", "")


def gone_id(change_id: str) -> str:
    """The id of the deletion of the note that ``change_id`` left."""
    found, name = split_id(change_id)
    return f"{KEPT}:{GONE}{found}:{name}"


def hashed_file(name: str) -> str:
    """A file name any system takes, for a note whose own name cannot be one."""
    words = _UNSAFE_RE.sub("-", name).strip("-")[:40]
    return f"{words or 'note'}-{text_sum(name)[:8]}{SUFFIX}"


def plain_file(name: str) -> str:
    """The note's name as a file name; empty when it cannot be one."""
    fits = len(name) <= _PLAIN_LENGTH and _PLAIN_RE.fullmatch(name)
    return f"{name}{SUFFIX}" if fits and not _DEVICE_RE.fullmatch(name) else ""


def to_file(change: NoteChange, path: Path) -> bytes:
    """The content of the file ``path`` that keeps ``change``."""
    text = change.text or ""
    head: dict[str, Any] = {}
    if path.stem != change.name:
        head["name"] = change.name
    head["by"] = change.by
    head["changed"] = datetime.fromtimestamp(change.at).astimezone().isoformat()
    if change.after_web:
        head["after_web"] = True
    if change.secret == MASKED:
        head["masked"] = True
    head["id"] = split_id(change.id)[0]
    # Tells an edit of the text by hand from the text KT wrote.
    head["sum"] = text_sum(text)
    lines = yaml.safe_dump(head, allow_unicode=True, sort_keys=False)
    return f"---\n{lines}---\n{text}\n".encode("utf-8", "replace")


def from_file(data: bytes, path: Path, label: str, at: float) -> NoteChange:
    """The note in a file; ``label`` names it and ``at`` dates it unless the file does.

    Raises ``ValueError`` when the file holds no text or its name cannot be one.
    """
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    head, text = _split(text)
    text = text.rstrip("\n")
    name = label
    own = head.get("name")
    if isinstance(own, str) and path.name == hashed_file(own):
        name = own
    by, secret, after_web = OUTSIDE, find_secret(text), False
    mark = text_sum(f"{at}\n{text}")
    if head and head["sum"] == text_sum(text):
        by = str(head.get("by") or OUTSIDE)
        mark = str(head.get("id") or mark)
        at = _timestamp(head.get("changed"), at)
        after_web = bool(head.get("after_web"))
        secret = MASKED if head.get("masked") else secret
    name = check_name(name)
    return NoteChange(
        name=name, text=text, by=by, where=KEPT, secret=secret,
        after_web=after_web, at=at, id=f"{KEPT}:{mark}:{name}",
    )  # fmt: skip


def _split(text: str) -> tuple[dict[str, Any], str]:
    """The head KT wrote and the text behind it; another head belongs to the text."""
    found = _HEAD_RE.match(text)
    if found is None:
        return {}, text
    try:
        head = yaml.safe_load(found.group(1))
    except yaml.YAMLError:
        return {}, text
    if not isinstance(head, dict) or not {"sum", "changed"} <= head.keys():
        return {}, text
    return head, text[found.end() :]


def _timestamp(value: Any, default: float) -> float:
    try:
        moment = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        return moment.timestamp()
    except (TypeError, ValueError, OSError, OverflowError):
        return default
