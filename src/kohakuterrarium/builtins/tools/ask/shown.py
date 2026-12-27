"""What the user looks at with a question, as it was when the creature asked."""

import asyncio
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.errors import KTError
from kohakuterrarium.modules.tool.base import ToolContext, resolve_tool_path
from kohakuterrarium.session.pearls.book import pearl_book
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

whole_diff = deferred("kohakuterrarium.utils.gitview:whole_diff")

# A larger file is only named.
MAX_COPIED = 50 * 1024 * 1024
_LINK = re.compile(r"https?://\S+", re.IGNORECASE)
_GIT_DIFF = re.compile(r"git diff(?: ([^\s.-][^\s]*?)(?:\.\.\.?([^\s.-]\S*)?)?)?")
_PATCH = re.compile(r"\.(?:diff|patch)$", re.IGNORECASE)
_CHANGED = re.compile(rb"^diff --git |^--- [^\n]*\n\+\+\+ ", re.MULTILINE)
_NUMBERED = re.compile(r"(.+?)(?: version |@)(\d+)")


@dataclass(frozen=True)
class SentFile:
    """A file from outside KT: its bytes, or only its name when it was too large."""

    name: str
    size: int
    data: bytes | None = None


@dataclass(frozen=True)
class Shelf:
    """Who asks, and where a copy of what is shown goes."""

    # A creature of a session, whose pearls can be shown.
    agent: Any = None
    # The call that asks; without one a path is not a path of this machine.
    context: ToolContext | None = None
    # Keeps a copy under a relative name and gives its address (requires blocking).
    keep: Callable[[str, bytes], str] | None = None


def shelf_of(agent: Any, context: ToolContext | None = None) -> Shelf:
    """The shelf of a creature, whose session keeps the copies."""
    store = getattr(agent, "session_store", None)

    def keep(relative: str, data: bytes) -> str:
        written = store.write_artifact(relative, data)
        return artifact_served_url(store, relative, written)

    return Shelf(agent, context, keep if hasattr(store, "write_artifact") else None)


async def shown_items(
    entries: list[Any], shelf: Shelf, question_id: str
) -> list[dict[str, Any]]:
    """Every entry of ``show`` pinned to what it is now.

    ``git diff main`` is what this folder's branch holds that ``main`` does not.
    Raises ``ValueError`` for one that is no link, diff, file or pearl.
    """
    found = []
    for one in entries:
        if isinstance(one, SentFile):
            found.append(await _sent(one, shelf, question_id))
        elif text := str(one).strip():
            found.append(await _item(text, shelf, question_id))
    return found


def is_diff(entry: Any) -> bool:
    """Whether an entry of ``show`` is a change KT reads from Git."""
    return isinstance(entry, str) and entry.strip().startswith("git diff")


def path_of(entry: Any, context: ToolContext | None) -> str:
    """The file an entry of ``show`` names, or the folder of a diff; "" for neither."""
    text = str(entry).strip()
    if context is None or not isinstance(entry, str) or _LINK.fullmatch(text):
        return ""
    if is_diff(text):
        return str(context.working_dir)
    try:
        path = resolve_tool_path(text, context)
        return str(path) if path.is_file() else ""
    except (OSError, ValueError):
        return ""


async def _item(text: str, shelf: Shelf, question_id: str) -> dict[str, Any]:
    if _LINK.fullmatch(text):
        return {"kind": "link", "url": text}
    if is_diff(text) and shelf.context is not None:
        return await _diff(text, shelf, question_id)
    if shelf.agent is not None and (pearl := await _pearl(shelf.agent, text)):
        return pearl
    context, found = shelf.context, False
    if (hands := hands_of(context)) is not None:
        return await _of_there(hands, text, shelf, question_id)
    if context is not None:
        try:
            path = resolve_tool_path(text, context)
            found = await asyncio.to_thread(path.is_file)
        except (OSError, ValueError):
            pass
    if not found:
        folder = str(getattr(context, "working_dir", None) or "")
        begins = f". Paths, those of commands too, begin in {folder}" if folder else ""
        raise ValueError(
            f"`show` has no file, pearl or link {text!r}{begins}. A branch is shown by "
            "`git diff main`"
        )
    guard = getattr(context, "path_guard", None)
    if guard is not None and (refused := guard.check(str(path))):
        raise ValueError(refused)
    folder = getattr(context, "working_dir", None)
    inside = folder is not None and path.is_relative_to(folder)
    name = path.relative_to(folder).as_posix() if inside else str(path)
    item = {"kind": "file", "path": str(path), "name": name}
    size = (await asyncio.to_thread(path.stat)).st_size
    if size > MAX_COPIED:
        return item | {"size": size}
    data = await asyncio.to_thread(path.read_bytes)
    return item | await _copy(item, data, shelf, question_id)


async def _of_there(
    hands: Any, text: str, shelf: Shelf, question_id: str
) -> dict[str, Any]:
    """A file of the other computer that the creature works on."""
    path = await hands.resolved(text, shelf.context)
    facts = await hands.facts(path)
    if not facts.get("is_file"):
        raise ValueError(
            f"`show` has no file, pearl or link {text!r}. Paths, those of commands too, "
            f"begin in {hands.folder}. A branch is shown by `git diff main`"
        )
    name = path.removeprefix(f"{hands.folder.rstrip('/')}/")
    item = {"kind": "file", "path": path, "name": name, "works_at": hands.place.text}
    if facts["size"] > MAX_COPIED:
        return item | {"size": facts["size"]}
    return item | await _copy(item, await hands.fetch(path), shelf, question_id)


async def _pearl(agent: Any, text: str) -> dict[str, Any] | None:
    named = _NUMBERED.fullmatch(text)
    pearl_id, number = (named[1], int(named[2])) if named else (text, None)
    version = await pearl_book(agent).version(pearl_id, number)
    if version is None:
        return None
    return {
        "kind": "pearl",
        "pearl_id": version.pearl_id,
        "version_id": version.ids[-1],
        "number": version.number,
        "title": version.title,
        "pearl_kind": version.kind,
        "creature": version.creature,
    }


async def _diff(text: str, shelf: Shelf, question_id: str) -> dict[str, Any]:
    if (asked := _GIT_DIFF.fullmatch(text)) is None:
        raise ValueError("`show` takes `git diff`, `git diff main` or `git diff A...B`")
    folder = str(getattr(shelf.context, "working_dir", None) or Path.cwd())
    hands = hands_of(shelf.context)
    try:
        if hands is not None:
            folder = hands.folder
            branch, data = await hands.diff(asked[1] or "", asked[2] or "")
        else:
            branch, data = await asyncio.to_thread(
                whole_diff, folder, asked[1] or "", asked[2] or ""
            )
    except KTError as error:
        raise ValueError(f"`{text}` cannot be shown: {error}") from error
    if not data:
        raise ValueError(f"`{text}` is empty: nothing differs in {folder}")
    git = {
        "command": text,
        "folder": folder,
        "branch": branch,
        # Changes that are not committed enter the branch they are on.
        "against": asked[1] or branch,
    }
    if hands is not None:
        git["works_at"] = hands.place.text
    item = {"kind": "file", "name": f"{branch or 'changes'}.diff", "git": git}
    return item | await _copy(item, data, shelf, question_id)


async def _sent(one: SentFile, shelf: Shelf, question_id: str) -> dict[str, Any]:
    item = {"kind": "file", "path": one.name, "name": one.name}
    if one.data is None:
        return item | {"size": one.size}
    return item | await _copy(item, one.data, shelf, question_id)


def kept_as(item: dict[str, Any], question_id: str) -> str:
    """The name under which a session keeps the copy of a shown file."""
    # The name of a branch is no path: its slashes are part of it.
    parts = [item["name"]] if item.get("git") else re.split(r"[\\/]", item["name"])
    safe = re.sub(r"[^\w.-]", "_", parts[-1]) or "file"
    return f"questions/{question_id}/{item['sha256'][:16]}/{safe}"


def _files_in(patch: bytes) -> int:
    """How many files a patch changes."""
    heads = [found[0] for found in _CHANGED.finditer(patch)]
    # Git writes a line of its own above the two names, which others leave out.
    return heads.count(b"diff --git ") or len(heads)


async def _copy(
    item: dict[str, Any], data: bytes, shelf: Shelf, question_id: str
) -> dict[str, Any]:
    """What tells a content from another one, and the address of the copy made of it."""
    digest = hashlib.sha256(data).hexdigest()
    about: dict[str, Any] = {"size": len(data), "sha256": digest}
    if _PATCH.search(item["name"]):
        about["files"] = _files_in(data)
    if shelf.keep is None:
        return about
    relative = kept_as(item | about, question_id)
    try:
        about["url"] = await asyncio.to_thread(shelf.keep, relative, data)
    except Exception as error:
        logger.warning("A shown file was not copied", error=str(error))
    return about


__all__ = [
    "SentFile",
    "Shelf",
    "is_diff",
    "kept_as",
    "path_of",
    "shelf_of",
    "shown_items",
]
