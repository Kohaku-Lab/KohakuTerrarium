"""A copy of one pearl for another person: its newest version, and what a page keeps.

It is kept in a small session file that holds nothing else, see ``session.given``.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from kohakuterrarium.builtins.tools.canvas.page import page_spec
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.given import FOLDER_FILES, GIVEN_KEY, given_by
from kohakuterrarium.session.pearls.record import (
    EVENT_TYPE,
    PAGE_RENDERER,
    PICTURES,
    new_version,
    own_file,
)
from kohakuterrarium.session.pearls.shelf import pearl_of_file, version_of_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.attach.workspace.source import FileSource
from kohakuterrarium.studio.persistence.artifact_source import artifact_source
from kohakuterrarium.studio.persistence.giving.copies import (
    Copy,
    addresses_in,
    being_made,
    put_into,
)
from kohakuterrarium.studio.persistence.giving.pictures import (
    pictures_named,
    place_within,
)
from kohakuterrarium.studio.sessions.pearls.reading import bytes_of, source_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Where the picture of a message goes that is a pearl by itself now.
_PICTURES = "canvas_images"


async def give_pearl(
    service: Any,
    path: Path,
    creature: str,
    pearl_id: str,
    folder: Path,
    by: str,
    in_folder: Callable[[str], Awaitable[FileSource | None]],
) -> Copy:
    """Copy a pearl of the session at ``path`` into ``folder``.

    The pictures that its text shows come along: those of a session, and those of the
    working folder, which ``in_folder`` finds by the names the text has for them.
    """
    found = await asyncio.to_thread(pearl_of_file, path, creature, pearl_id)
    newest = found["pearl"]["versions"][-1]["version_id"]
    asked = path, found["creature"], pearl_id, newest
    pearl, version = await asyncio.to_thread(version_of_file, *asked)
    content = await bytes_of(await source_of(service, path, version))
    names, files, missing = set(), {}, []
    if pearl["kind"] not in PICTURES:
        text = content.decode("utf-8", "ignore")
        for name, artifact in addresses_in(text):
            names.add(name)
            try:
                source = await artifact_source(service, path, artifact)
            except NotFoundError:
                # The user deleted it.
                source = None
            if source is not None:
                files[artifact] = await bytes_of(source)
        for name in pictures_named(text, version.get("data")):
            within = place_within(name)
            picture = await _picture(in_folder, name)
            if within is None or picture is None:
                missing.append(name)
            else:
                files[f"{FOLDER_FILES}/{within}"] = picture
    artifact = version["artifact"]
    if not own_file(artifact):
        artifact = f"{_PICTURES}/{PurePosixPath(artifact).name}"
    files[artifact] = content
    record = new_version(
        pearl_id,
        pearl["kind"],
        pearl["title"],
        artifact,
        media_type=version["media_type"],
        size=len(content),
        made_by=version["made_by"],
        by=version.get("by") or "",
        data=version.get("data"),
        allowed_hosts=version.get("allowed_hosts"),
        surface=pearl["surface"],
    )
    name = await asyncio.to_thread(
        _write, folder, found["creature"], record, files, found["state"], by, names
    )
    return Copy(
        name,
        record["title"],
        pictures=tuple(missing),
        creature=found["creature"],
        pearl=pearl_id,
    )


async def _picture(in_folder: Callable, name: str) -> bytes | None:
    """A picture of the working folder, if there is one that the giver may read."""
    try:
        found = await in_folder(name)
        return found and await bytes_of(found)
    except Exception as exc:  # noqa: BLE001 - the giver is told what is missing
        logger.debug("A picture of a pearl was not read", path=name, error=str(exc))
        return None


def _write(
    folder: Path,
    creature: str,
    record: dict[str, Any],
    files: dict[str, bytes],
    state: dict[str, Any],
    by: str,
    names: set[str],
) -> str:
    """Make the file of the pearl ``record`` in ``folder`` (blocking)."""
    name = f"pearl_{uuid4().hex[:8]}"
    with being_made(folder, name) as made:
        store = SessionStore(str(made))
        try:
            store.init_meta(name, "agent", "", "", [creature])
            for artifact, content in files.items():
                store.write_artifact(artifact, content)
            if record["kind"] == "page":
                html = files[record["artifact"]].decode("utf-8")
                page = _page(store, record, html, state)
                store.append_event(creature, "widget", page)
            store.append_event(creature, EVENT_TYPE, record)
            names.add(artifacts_folder(made).name.removesuffix(".artifacts"))
            store.meta["name"] = record["title"]
            store.meta["conversation_open"] = False
            store.meta[GIVEN_KEY] = given_by(by, "pearl", names)
            store.update_status("paused")
            store.flush()
        finally:
            store.close(update_status=False)
        return put_into(folder, made, name)


def _page(
    store: SessionStore, record: dict[str, Any], html: str, state: dict[str, Any]
) -> dict[str, Any]:
    """The event that makes a page, with what it keeps."""
    artifact, hosts = record["artifact"], tuple(record["allowed_hosts"])
    return {
        "widget_id": record["pearl_id"],
        "renderer": PAGE_RENDERER,
        "title": record["title"],
        "surface": record["surface"],
        "spec": page_spec(html, store, artifact, record["data"], hosts),
        "state": state,
    }


__all__ = ["give_pearl"]
