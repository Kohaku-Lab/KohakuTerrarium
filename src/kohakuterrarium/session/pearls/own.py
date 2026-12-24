"""The versions that a user makes of a pearl, before they are recorded."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
)
from kohakuterrarium.session.pearls.book import KeptVersion
from kohakuterrarium.session.pearls.read import find_version, version_content
from kohakuterrarium.session.pearls.record import PICTURES, new_version
from kohakuterrarium.session.pearls.texts import keep_text


@dataclass(frozen=True)
class OwnVersion:
    """The record of a new version by the user, with its content."""

    record: dict[str, Any]
    content: bytes


def changed_version(
    store: Any,
    agent: str,
    newest: KeptVersion | None,
    based_on: str,
    content: str | None = None,
    title: str | None = None,
) -> OwnVersion | None:
    """The user's own text or title after ``newest`` (requires blocking).

    None when they changed nothing. ``based_on`` is the version they started from:
    when a newer one exists it is a :class:`ConflictError`.
    """
    if newest is None or newest.creature != agent:
        raise NotFoundError("This pearl is not in the session.")
    if based_on not in newest.ids:
        raise ConflictError("There is a newer version of this pearl.")
    if content is not None and newest.kind in PICTURES:
        raise InvalidRequestError("This pearl has no text to change.")
    if content is not None and not content.strip():
        raise InvalidRequestError("A pearl cannot be empty.")
    text = newest.text if content is None else content
    named = (title or "").strip() or newest.title
    if named == newest.title and content in (None, newest.text):
        return None
    raw, artifact = newest.content, newest.artifact
    if newest.kind not in PICTURES:
        raw, artifact = text.encode("utf-8"), keep_text(store, newest.kind, text)
        if not artifact:
            raise OSError("The new version could not be written to the session.")
    page = {}
    if newest.kind == "page":
        page = {
            "data": newest.data,
            "allowed_hosts": list(newest.allowed_hosts),
            "surface": newest.surface,
        }
    record = new_version(
        newest.pearl_id,
        newest.kind,
        named,
        artifact,
        media_type=newest.media_type,
        size=len(raw),
        made_by="user",
        change={"kind": "renamed" if text == newest.text else "edited"},
        **page,
    )
    return OwnVersion(record, raw)


def restored_version(
    store: Any,
    agent: str,
    newest: KeptVersion | None,
    pearl_id: str,
    version_id: str,
) -> OwnVersion:
    """An earlier version as the newest one (requires blocking)."""
    _, version = find_version(store, agent, pearl_id, version_id)
    content = version_content(store, version)
    if newest is not None and version_id in newest.ids:
        raise ConflictError("This is already the latest version.")
    page = {}
    if version["kind"] == "page":
        page = {
            "data": version.get("data"),
            "allowed_hosts": version.get("allowed_hosts") or [],
        }
    record = new_version(
        pearl_id,
        version["kind"],
        version["title"],
        version["artifact"],
        media_type=version["media_type"],
        size=version.get("size"),
        made_by="user",
        change={"kind": "restored", "from": version["version_id"]},
        **page,
    )
    return OwnVersion(record, content)


__all__ = ["OwnVersion", "changed_version", "restored_version"]
