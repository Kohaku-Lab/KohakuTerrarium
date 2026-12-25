"""Give the controller's copies the channel messages they were made without."""

import asyncio
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.files import newest_sessions, normalize_session_stem
from kohakuterrarium.session.mirror.channel_sync import message_mark
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.resume.staged import STAGING_FOLDER, sent_name
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.sync.ask import held_channels, send_channel_message
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Per channel, its messages with the number each has in the copy.
Channels = dict[str, list[tuple[int, dict[str, Any]]]]

# How long a file may take that somebody here is still opening.
_OPENING_SECONDS = 30.0


async def fill_channels(
    node: LabNode, folder: Path, done: Path, *, runs: Callable[[str], bool]
) -> None:
    """Send the channel messages of the sessions in ``folder`` that copies lack.

    ``done`` is written afterwards, and nothing is read once it exists. A controller
    that takes no channel messages is asked again at the next start. Sessions that
    ``runs`` names send their own.
    """
    if await asyncio.to_thread(done.exists):
        return
    places = (folder, config_dir() / STAGING_FOLDER)
    found = await asyncio.to_thread(files_with, "channels", places)
    for session_id, paths in found.items():
        if runs(session_id):
            continue
        ends, marks = await held_channels(node, session_id)
        if ends is None:
            continue
        if marks is None:
            return
        try:
            channels, was_renamed = await asyncio.to_thread(_channels_of, paths)
        except Exception as exc:
            logger.warning(
                "channel messages not read", session=session_id, error=str(exc)
            )
            continue
        # The numbers of a renamed channel are those of one file.
        if was_renamed and marks:
            continue
        lacking = {
            name: rows
            for name, rows in channels.items()
            if not _is_whole(rows, marks.get(name))
        }
        for name, rows in lacking.items():
            for seq, message in rows:
                if runs(session_id):
                    break
                await send_channel_message(node, session_id, name, seq, message)
        if lacking and not runs(session_id):
            ends, marks = await held_channels(node, session_id)
            if ends is None:
                continue
            if not all(
                _is_whole(rows, marks.get(name)) for name, rows in lacking.items()
            ):
                raise ConnectionError(f"messages of {session_id!r} did not arrive")
    await asyncio.to_thread(done.touch)


def files_with(table: str, places: Iterable[Path]) -> dict[str, list[Path]]:
    """Per session, its files with rows in ``table``; every resume left one."""
    found: dict[str, list[Path]] = {}
    for place in places:
        if not place.is_dir():
            continue
        folders = [place, *(one for one in place.iterdir() if one.is_dir())]
        for folder in folders if place.name == STAGING_FOLDER else [place]:
            for path in newest_sessions(folder):
                if _has_rows(path, table):
                    session_id = normalize_session_stem(Path(sent_name(path)))
                    found.setdefault(session_id, []).append(path)
    return found


def _has_rows(path: Path, table: str) -> bool:
    """Whether the session at ``path`` has anything in ``table``; no if unreadable.

    A file that is still being opened here is waited for. Requires blocking.
    """
    until = time.monotonic() + _OPENING_SECONDS
    while True:
        try:
            with SessionReadView(path) as view:
                return view.has_rows(table)
        except SessionNotReadyError:
            if time.monotonic() > until:
                raise
            time.sleep(0.05)
        except Exception as exc:
            logger.warning("session file not read", path=str(path), error=str(exc))
            return False


def _channels_of(paths: Iterable[Path]) -> tuple[Channels, bool]:
    """All messages of a session's channels in order, and whether one was renamed."""
    told: dict[str, dict[Any, dict]] = {}
    starts: dict[str, int] = {}
    for path in paths:
        store = SessionStore.open_readonly(path)
        try:
            renames = store.load_meta().get("channel_renames") or ()
            for one in renames:
                old, upto = one["old"], one["upto"]
                starts[old] = max(starts.get(old, 0), upto)
            for name in {*store.channel_ends(), *(one["new"] for one in renames)}:
                messages = told.setdefault(name, {})
                for row in store.get_channel_messages(name):
                    key = row.get("message_id") or (row.get("ts"), str(row))
                    messages.setdefault(key, row)
        finally:
            store.close(update_status=False)
    channels = {
        name: list(
            enumerate(
                sorted(messages.values(), key=lambda row: row.get("ts") or 0),
                starts.get(name, 0),
            )
        )
        for name, messages in told.items()
        if messages
    }
    return channels, bool(starts)


def _is_whole(
    rows: list[tuple[int, Mapping[str, Any]]], mark: list[Any] | None
) -> bool:
    """Whether a copy with this ``mark`` has these messages, or ones not known here."""
    if mark is None:
        return False
    end, *last = mark
    known = [message_mark(message) for _, message in rows]
    if last not in known or end > rows[-1][0] + 1:
        return True
    return end == rows[-1][0] + 1 and last == known[-1]


__all__ = ["files_with", "fill_channels"]
