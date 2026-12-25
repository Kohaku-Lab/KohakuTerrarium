"""A copy of one pearl for another person: its newest version, and what a page keeps.

It is kept in a small session file that holds nothing else, see ``session.given``.
"""

import asyncio
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from kohakuterrarium.builtins.tools.canvas.page import page_spec
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.given import GIVEN_KEY, given_by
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
from kohakuterrarium.session.written_by import named_event
from kohakuterrarium.studio.persistence.artifact_source import artifact_source
from kohakuterrarium.studio.persistence.giving.copies import (
    Copy,
    addresses_in,
    being_made,
    put_into,
)
from kohakuterrarium.studio.persistence.giving.files import data_with_places
from kohakuterrarium.studio.sessions.giving.along import Taken
from kohakuterrarium.studio.sessions.giving.reach import Reach
from kohakuterrarium.studio.sessions.pearls.reading import bytes_of, source_of

# Where the picture of a message goes that is a pearl by itself now.
_PICTURES = "canvas_images"


async def give_pearl(
    service: Any,
    path: Path,
    creature: str,
    pearl_id: str,
    folder: Path,
    by: str,
    reach: Reach,
) -> Copy:
    """Copy a pearl of the session at ``path`` into ``folder``.

    The pictures that its text shows come along: those of a session, and those of the
    folder its creature worked in, as far as ``reach`` lets the giver read them.
    """
    found, pearl, version = await asyncio.to_thread(_newest, path, creature, pearl_id)
    content = await bytes_of(await source_of(service, path, version))
    names, files, taken = set(), {}, Taken(service, path, reach)
    data = version.get("data")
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
        content = await taken.pearl(found["creature"], pearl["kind"], content, data)
        if places := taken.along.places.get(found["creature"]):
            data = data_with_places(data, places)
    artifact = version["artifact"]
    if not own_file(artifact):
        artifact = f"{_PICTURES}/{PurePosixPath(artifact).name}"
    files |= taken.along.files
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
        data=data,
        allowed_hosts=version.get("allowed_hosts"),
        surface=pearl["surface"],
    )
    name = await asyncio.to_thread(
        _write, folder, found["creature"], record, files, found["state"], by, names
    )
    return Copy(
        name,
        record["title"],
        pictures=tuple(taken.along.missing),
        away=taken.along.away,
        creature=found["creature"],
        pearl=pearl_id,
    )


async def outside_of_pearl(
    service: Any, path: Path, creature: str, pearl_id: str, reach: Reach
) -> list[str]:
    """The pictures that :func:`give_pearl` takes from outside the creature's folder."""
    found, pearl, version = await asyncio.to_thread(_newest, path, creature, pearl_id)
    if pearl["kind"] in PICTURES:
        return []
    content = await bytes_of(await source_of(service, path, version))
    taken = Taken(service, path, reach, only_look=True)
    said = pearl["kind"], content, version.get("data")
    await taken.pearl(found["creature"], *said)
    return taken.along.outside


def _newest(
    path: Path, creature: str, pearl_id: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """``(found, pearl, version)``: where the pearl is, and its newest version (blocking)."""
    found = pearl_of_file(path, creature, pearl_id)
    newest = found["pearl"]["versions"][-1]["version_id"]
    return found, *version_of_file(path, found["creature"], pearl_id, newest)


def _write(
    folder: Path,
    creature: str,
    record: dict[str, Any],
    files: dict[str, bytes | Path],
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
                if isinstance(content, Path):
                    content = content.read_bytes()
                store.write_artifact(artifact, content)
            if record["kind"] == "page":
                html = files[record["artifact"]].decode("utf-8")
                page = _page(store, record, html, state)
                store.append_event(creature, "widget", page)
            told = named_event({"type": EVENT_TYPE, **record}, by)
            told.pop("type")
            store.append_event(creature, EVENT_TYPE, told)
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


__all__ = ["give_pearl", "outside_of_pearl"]
