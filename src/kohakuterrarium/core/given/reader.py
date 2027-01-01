"""What the model gets of what is given: worked out once, then the same."""

import asyncio
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Sequence
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.given.files import PICTURES, keep_given, own_copy
from kohakuterrarium.core.given.long_text import (
    FILE_NAME,
    fit,
    longest_message,
    may_be_long,
)
from kohakuterrarium.core.given.played.recording import NotPlayable, may_be_played
from kohakuterrarium.core.given.share import (
    Share,
    cut_parts,
    files_of,
    pictures_of,
    shares_of,
)
from kohakuterrarium.core.given.shelf import (
    called,
    inline_bytes,
    keep_file,
    picture_bytes,
    picture_name,
)
from kohakuterrarium.core.given.unseen import picture_place, picture_text
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.core.incoming.pointing import is_pointing, pointing_text
from kohakuterrarium.errors import ArtifactDeletedError, KTError
from kohakuterrarium.llm.media.played import kind_of
from kohakuterrarium.llm.message import (
    ContentPart,
    FilePart,
    ImagePart,
    Message,
    changed,
    content_part_from_dict,
    content_parts_to_dicts,
)
from kohakuterrarium.llm.room import Room, RoundRoom, enter_room, room_of
from kohakuterrarium.llm.senses import senses_of
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ToolContext,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.media_types import media_type
from kohakuterrarium.utils.wording.carried import fault_text

if TYPE_CHECKING:
    from kohakuterrarium.core.controller.controller import Controller

given_part = deferred_module("kohakuterrarium.core.given.part")
described = deferred("kohakuterrarium.core.given.played.parts:described")
filled = deferred("kohakuterrarium.core.given.played.parts:filled")
is_too_long = deferred("kohakuterrarium.core.given.played.parts:is_too_long")
lacks = deferred("kohakuterrarium.core.given.played.parts:lacks")
waits = deferred("kohakuterrarium.core.given.played.parts:waits")

logger = get_logger(__name__)

# Of a folder, so many names.
_FOLDER_NAMES = 50
_REFERENCE = re.compile(r"\[\[file:(?P<ref>[^\]]+)\]\]")
_NO_ROOM = "It is not shown here: your context has no room for more pictures."
_LOCAL_ADDRESSES = ("/api/sessions/", "file://")

Parts = list[dict[str, Any]]


class _Shelf:
    """Files of an agent without a session, in a folder that goes away with it."""

    def __init__(self) -> None:
        self.artifacts_dir = Path(tempfile.mkdtemp(prefix="kohakuterrarium-given-"))

    def write_artifact(self, name: str, data: bytes) -> Path:
        path = self.artifacts_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


def _take(
    conversation: Conversation, message: Message, content: list[ContentPart]
) -> Message:
    """Give ``message`` in the conversation this ``content``, if it is another."""
    if all(new is old for new, old in zip(content, message.content)):
        return message
    return conversation.change(message, content=content)


def _text(said: str) -> dict[str, Any]:
    return {"type": "text", "text": said}


def _size(count: int) -> str:
    if count < 1024 * 1024:
        return f"{max(count // 1024, 1)} KB"
    return f"{count / (1024 * 1024):.0f} MB"


def _only_named(path: Path) -> str:
    """What stands for the content of a file that is not read into a message (blocking)."""
    if path.is_dir():
        names = sorted(
            f"{one.name}/" if one.is_dir() else one.name for one in path.iterdir()
        )
        more = f", and {len(names) - _FOLDER_NAMES} more" * (len(names) > _FOLDER_NAMES)
        listed = ", ".join(names[:_FOLDER_NAMES]) or "nothing"
        return f"A folder with {listed}{more}"
    size = path.stat().st_size
    kind = media_type(path).partition("/")[0]
    if kind in ("video", "audio"):
        heard = (
            "neither its picture nor its sound is" if kind == "video" else "it is not"
        )
        return f"{kind.capitalize()}, {_size(size)}; {heard} played to you"
    if size > given_part.READ_BYTES and not given_part.is_picture(path):
        return f"Size: {_size(size)}, not shown here; read the parts you need"
    return ""


def _recorded(path: Path, part: FilePart) -> Parts:
    """What a sound or a video is; nothing for any other file (blocking)."""
    if not may_be_played(path):
        return []
    try:
        return described(path, part.start or 0, part.seconds or 0)
    except NotPlayable as exc:
        logger.debug("Not played", path=str(path), error=str(exc))
        return []


class GivenFiles:
    """The files in the conversation of one controller."""

    def __init__(self, controller: "Controller") -> None:
        self._controller = controller
        self._shelf: _Shelf | None = None
        self._allowed: set[str] = set()
        # Where each given picture is, by its address and the place told before.
        self._pictures: dict[tuple[str, str | None], str] = {}
        # Called with the tokens of a new message that the model does not get whole.
        self.tell_long: Callable[[int], None] | None = None
        # The names of recordings that wait for a converter, until they are told.
        self._waiting: list[str] = []

    async def settle(self, conversation: Conversation) -> None:
        """Keep with each file, picture and long text what the model gets of it from now on."""
        messages = conversation.get_messages()
        for message, share in zip(messages, self._shares(messages)):
            if isinstance(message.content, list):
                content = [await self._settled(one, share) for one in message.content]
                _take(conversation, message, content)
        await self.fit(conversation)

    async def _settled(self, part: ContentPart, share: Share) -> ContentPart:
        if isinstance(part, FilePart) and not is_pointing(part):
            return (await self.shown(part, share.tokens))[0]
        if isinstance(part, ImagePart) and _is_given_picture(part.url or ""):
            place = await self._find(part) or None
            return part if place == part.place else changed(part, place=place)
        return part

    async def fit(self, conversation: Conversation) -> bool:
        """Cut what the context of the present model has no room for: texts, pictures,
        files and recordings. What was cut for a smaller one is whole again.

        Returns whether something is cut that was not before.
        """
        llm, messages = self._controller.llm, conversation.get_messages()
        most, is_new, is_cut = longest_message(llm), True, False
        shares = self._shares(messages)
        for message, share in zip(reversed(messages), reversed(shares)):
            is_new = is_new and message.role != "assistant"
            if message.fitted is None and isinstance(message.content, str):
                if not may_be_long(message, most):
                    continue
            if files_of(message):
                content = []
                for part in message.content:
                    if isinstance(part, FilePart) and not is_pointing(part):
                        part, less = await self._fit_file(part, share.tokens)
                        is_cut = less or is_cut
                    content.append(part)
                message = _take(conversation, message, content)
            unseen = await self._unseen(message, share.pictures)
            before, fitted, size = message.fitted, None, 0
            if unseen or may_be_long(message, most):
                fitted, size = await asyncio.to_thread(
                    fit, message, llm, self._keep_text, unseen
                )
            if fitted is not before:
                conversation.change(message, fitted=fitted)
            left_out = set(fitted.texts) if fitted else set()
            is_cut = is_cut or bool(left_out - set(before.texts if before else ()))
            if size and is_new and before is None and self.tell_long is not None:
                self.tell_long(size)
        return is_cut

    def _shares(self, messages: Sequence[Message]) -> list[Share]:
        llm = self._controller.llm
        return shares_of(messages, room_of(llm), senses_of(llm).pictures)

    async def _unseen(self, message: Message, most: int | None) -> dict[int, str]:
        """What is told of the pictures behind the first ``most``, by their place."""
        if most is None:
            return {}
        said = {}
        for at, picture in pictures_of(message)[most:]:
            if place := await self._find(picture):
                self._allow(place)
                name, more = picture_text(picture, place), " The read tool shows it."
            else:
                name, more = f"Picture: {picture.source_name or 'without a name'}", ""
            said[at] = f"{name}\n[{_NO_ROOM}{more}]"
        return said

    async def _fit_file(self, part: FilePart, most: int) -> tuple[FilePart, bool]:
        """``part`` with at most ``most`` tokens for the model, 0 for all of it, and
        whether that is less than before."""
        if (shown := part.shown) is None:
            return part, False
        senses = senses_of(self._controller.llm)
        if any(map(kind_of, shown["parts"])):
            is_cut = most > 0 and is_too_long(shown["parts"], senses, most)
            return await self._play(part, most), is_cut
        much = [most, senses.pictures] if most else None
        if shown.get("much") == much:
            return part, False
        whole = shown.get("whole") or shown["parts"]
        cut = whole
        if most:
            cut = await asyncio.to_thread(
                cut_parts, whole, most, senses.pictures, self._keep_text
            )
        now = {key: shown[key] for key in ("path", "at", "copy") if key in shown}
        now["parts"] = cut
        if much:
            now["much"] = much
        if cut is not whole:
            now["whole"] = whole
        return changed(part, shown=now), cut is not whole and "whole" not in shown

    def _keep_text(self, text: str) -> str:
        """Write a text into a file that the creature may open; its path (blocking)."""
        shelf = self._controller.session_store or self._own_shelf()
        path = str(keep_file(text.encode("utf-8", "replace"), FILE_NAME, shelf)[1])
        if (hands := self._hands()) is not None:
            try:
                return hands.given_now(Path(path))
            except (KTError, OSError):
                return path
        self._allow(path)
        return path

    async def resolved(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """``messages`` with what the model gets in the place of each file part, and the
        place of each given picture before it."""
        return [
            (
                {**message, "content": await self._in_place(message["content"])}
                if isinstance(message.get("content"), list)
                and _has_given(message["content"])
                else message
            )
            for message in messages
        ]

    async def shown(
        self, part: FilePart, most: int | None = None
    ) -> tuple[FilePart, Parts]:
        """What the model gets of a file, and ``part`` with that answer in it.

        ``most`` are the tokens it may take, 0 for any number and None for what it has.
        """
        if is_pointing(part):
            return part, [_text(pointing_text(part.content))]
        known = part.shown
        label = part.name or Path(part.path or "file").name
        if (hands := self._hands()) is not None:
            part = await self._shown_there(hands, part, label, most)
            if part.shown is None:
                return part, [_text(f"[File could not be read: {label}]")]
            head = _text(f"Attached file: {label}\nPath: {part.shown['path']}")
            return part, [head, *deepcopy(part.shown["parts"])]
        try:
            path = known["path"] if known and os.path.exists(known["path"]) else None
            path = path or await asyncio.to_thread(self._place, part)
        except ArtifactDeletedError:
            return part, [_text(f"[The user deleted this file: {label}]")]
        except Exception as exc:
            if known is None:
                fault = fault_text(exc)
                return part, [_text(f"[File could not be read: {label}: {fault}]")]
            path = known["path"]
        if not path:
            return part, [_text(f"[File without a path or content: {label}]")]
        if not part.path or part.path.startswith(_LOCAL_ADDRESSES):
            self._allow(path)
        if known is None:
            read = await self._read(path, part, most or 0)
            part = changed(part, shown={"path": path, "parts": read})
        elif known["path"] != path or "at" in known:
            kept = {key: known[key] for key in known if key not in ("at", "copy")}
            part = changed(part, shown={**kept, "path": path})
        part = await self._play(part, most)
        head = _text(f"Attached file: {label}\nPath: {path}")
        return part, [head, *deepcopy(part.shown["parts"])]

    def _hands(self) -> Any:
        """What works at another place for the creature; None for one that works here."""
        return hands_of(self._controller.executor)

    async def _shown_there(
        self, hands: Any, part: FilePart, label: str, most: int | None
    ) -> FilePart:
        """``part`` with its content, and its path at the place of the creature: a file
        that the session keeps is put there, one that is named by its path is of there.
        """
        known = part.shown
        if known is not None and known.get("at") == hands.place.base:
            return await self._play(part, most)
        try:
            if part.path and not part.path.startswith(_LOCAL_ADDRESSES):
                there = await hands.resolved(part.path)
                copy = str(await hands.brought(there))
            else:
                copy = await asyncio.to_thread(self._place, part)
                there = await hands.put_given(Path(copy))
        except (KTError, OSError, ValueError) as error:
            parts = [_text(f"Not shown here: {fault_text(error)}")]
            told = known or {"path": part.path or label, "parts": parts}
            return changed(part, shown=told)
        parts = known["parts"] if known else await self._read(copy, part, most or 0)
        shown = {"path": there, "parts": parts, "at": hands.place.base, "copy": copy}
        return await self._play(changed(part, shown=shown), most)

    async def _play(self, part: FilePart, most: int | None) -> FilePart:
        """A sound or a video with what the present model gets of it."""
        controller, shown = self._controller, part.shown
        senses = senses_of(controller.llm)
        if not lacks(shown["parts"], senses, most):
            return part
        parts = deepcopy(shown["parts"])
        waited = waits(parts)
        await asyncio.to_thread(filled, _opened(shown), parts, senses, most)
        if waits(parts) and not waited:
            self._waiting.append(part.name or _opened(shown).name)
        parts = await keep_given(parts, controller.session_store)
        return changed(part, shown={**shown, "parts": parts})

    def take_waiting(self) -> list[str]:
        """The names of recordings that the model did without since the last call, as
        this machine has nothing that opens them."""
        names, self._waiting = list(dict.fromkeys(self._waiting)), []
        return names

    async def _placed(self, part: ImagePart) -> Parts:
        """The name and place of a given picture; nothing for any other."""
        if not _is_given_picture(part.url):
            return []
        if not (place := await self._find(part)):
            return []
        self._allow(place)
        return [_text(picture_text(part, place))]

    async def _find(self, part: ImagePart) -> str:
        """The place told for a picture, as long as it is there; else where it is now."""
        key = (part.url, part.place)
        if (place := self._pictures.get(key)) is None:
            store = self._controller.session_store
            place = await asyncio.to_thread(picture_place, part, store)
            if place and (hands := self._hands()) is not None:
                try:
                    place = await hands.put_given(Path(place))
                except (KTError, OSError):
                    return part.place or ""
            self._pictures[key] = place
        return place

    def named(self, part: FilePart | ImagePart) -> str:
        """A file or a picture by its name and place, for one that opens it itself
        (blocking)."""
        return self.placed(part)[0]

    def placed(self, part: FilePart | ImagePart) -> tuple[str, str]:
        """:meth:`named`, and the place, which is empty without one (blocking)."""
        if isinstance(part, ImagePart):
            return self._placed_picture(part)
        if is_pointing(part):
            return pointing_text(part.content), ""
        label = part.name or Path(part.path or "file").name
        try:
            path = self._place(part)
        except ArtifactDeletedError:
            return f"[The user deleted this file: {label}]", ""
        except Exception as exc:
            return f"[File could not be read: {label}: {fault_text(exc)}]", ""
        if not path:
            return f"[file: {label}]", ""
        where = Path(path)
        about = [one["text"] for one in _recorded(where, part) if "text" in one]
        return "\n".join([f"Attached file: {label}", f"Path: {path}", *about]), path

    def _placed_picture(self, part: ImagePart) -> tuple[str, str]:
        store = self._controller.session_store
        place = picture_place(part, store)
        if not place and (raw := picture_bytes(part)) is not None:
            shelf = store or self._own_shelf()
            place = str(keep_file(raw, picture_name(part), shelf)[1])
        if place:
            return picture_text(part, place), place
        return f"[A picture that is not there any more: {part.source_name or ''}]", ""

    def cleanup(self) -> None:
        """Take back the paths that were opened, and the files without a session."""
        guard = self._guard()
        if guard is not None:
            for path in self._allowed:
                guard.revoke_session_path(path)
        self._allowed.clear()
        if self._shelf is not None:
            shutil.rmtree(self._shelf.artifacts_dir, ignore_errors=True)
            self._shelf = None

    def _guard(self) -> Any:
        return getattr(self._controller.executor, "_path_guard", None)

    def _allow(self, path: str) -> None:
        guard = self._guard()
        # What the creature opened before stays open when a fork of it ends.
        if guard is not None and path not in self._allowed:
            if guard.allow_session_path(path):
                self._allowed.add(path)

    def _place(self, part: FilePart) -> str | None:
        """The path of a file on this machine (blocking)."""
        store = self._controller.session_store
        if part.path and store is not None and part.path.startswith(_LOCAL_ADDRESSES):
            return str(own_copy(part.path, Path(store.path), unchanged=True))
        if part.path:
            return part.path
        if (raw := inline_bytes(part)) is None:
            return None
        return str(keep_file(raw, called(part), store or self._own_shelf())[1])

    def _own_shelf(self) -> _Shelf:
        if self._shelf is None:
            self._shelf = _Shelf()
        return self._shelf

    async def _read(self, path: str, part: FilePart, most: int) -> Parts:
        """The content of a file as the ``read`` tool gives it, or why it is not here."""
        controller = self._controller
        executor = controller.executor
        context = executor._build_tool_context() if executor else None
        guard = getattr(context, "path_guard", None)
        try:
            where = resolve_tool_path(path, context)
            said = guard.check(str(where)) if guard is not None else None
            if not said and (played := await asyncio.to_thread(_recorded, where, part)):
                return played
            said = said or await asyncio.to_thread(_only_named, where)
            smaller = (
                None
                if said
                else await asyncio.to_thread(given_part.smaller_picture, where)
            )
        except OSError as exc:
            said, smaller = f"Not shown here: {fault_text(exc)}", None
        if said:
            return [_text(said)]
        if smaller is not None:
            return await keep_given([smaller.to_dict()], controller.session_store)
        tool = controller.registry.get_tool("read") if controller.registry else None
        if tool is None and controller.make_file_reader is not None:
            tool = controller.make_file_reader()
        if tool is None or context is None:
            return []
        room = room_of(controller.llm)
        room = Room(room.tokens, RoundRoom(most)) if most else Room()
        # The room is that of the task, so this one is a task of its own.
        result = await asyncio.create_task(_read_in(room, tool, path, context))
        if result.error:
            return [_text(f"Not shown here: {result.error}")]
        if isinstance(result.output, str):
            return [_text(result.output)]
        parts = content_parts_to_dicts(result.output)
        return await keep_given(parts, controller.session_store)

    async def _in_place(self, content: list[Any]) -> Parts:
        """The parts of one message; a ``[[file:name]]`` gets the file it names."""
        parts = [one if isinstance(one, dict) else one.to_dict() for one in content]
        files = [content_part_from_dict(one) for one in parts if one["type"] == "file"]
        shown = [(await self.shown(one))[1] for one in files]
        named: set[int] = set()
        out: list[Any] = []
        for part in parts:
            if part["type"] == "image_url":
                out += await self._placed(content_part_from_dict(part))
                part = _without_place(part)
            if part["type"] != "text":
                out.append(part)
                continue
            text, end = part.get("text") or "", 0
            for match in _REFERENCE.finditer(text):
                if (hit := _named_file(match["ref"], files)) is None:
                    continue
                named.add(hit)
                if before := text[end : match.start()]:
                    out.append({**part, "text": before})
                out += shown[hit]
                end = match.end()
            if not end or text[end:]:
                out.append({**part, "text": text[end:]})
        left = iter(enumerate(shown))
        placed: Parts = []
        for part in out:
            # What stands for a file has no ``file`` in it, so only the parts themselves do.
            if part["type"] != "file":
                placed.append(deepcopy(part))
                continue
            index, instead = next(left)
            placed += [] if index in named else instead
        return placed


def _opened(shown: dict[str, Any]) -> Path:
    """The file of here that is read for what is shown."""
    return Path(shown.get("copy") or shown["path"])


async def _read_in(
    room: Room, tool: BaseTool, path: str, context: ToolContext
) -> ToolResult:
    enter_room(room)
    return await tool.execute({"path": path}, context=context)


def _without_place(part: dict[str, Any]) -> dict[str, Any]:
    """A picture as the model gets it; its place is told in words."""
    if not (part.get("meta") or {}).get("place"):
        return part
    meta = {key: said for key, said in part["meta"].items() if key != "place"}
    rest = {key: value for key, value in part.items() if key != "meta"}
    return {**rest, "meta": meta} if meta else rest


def _is_given_picture(address: str) -> bool:
    is_kept = address.startswith(_LOCAL_ADDRESSES[0])
    return is_kept and f"/artifacts/{PICTURES}/" in address


def _has_given(content: list[Any]) -> bool:
    typed = (
        content_part_from_dict(one) if isinstance(one, dict) else one for one in content
    )
    return any(
        isinstance(one, FilePart)
        or (isinstance(one, ImagePart) and _is_given_picture(one.url or ""))
        for one in typed
    )


def _named_file(ref: str, files: list[FilePart]) -> int | None:
    """Which file a reference names: its number, or a name or path only it has."""
    if ref.isdecimal():
        digits = "".join(str(int(digit)) for digit in ref).lstrip("0") or "0"
        fits = len(digits) <= len(str(len(files))) and int(digits) < len(files)
        return int(digits) if fits else None
    hits = [i for i, one in enumerate(files) if ref in (one.name, one.path)]
    return hits[0] if len(hits) == 1 else None


__all__ = ["GivenFiles"]
