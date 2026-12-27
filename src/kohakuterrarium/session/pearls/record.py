"""Build and publish the event that records one pearl version."""

import hashlib
import secrets
from collections.abc import Iterable
from typing import Any, Literal

from kohakuterrarium.modules.output.event import OutputEvent

EVENT_TYPE = "pearl_version"
PAGE_RENDERER = "kt.app"

IMAGE_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
    "svg": "image/svg+xml",
}

Kind = Literal["page", "doc", "code", "image", "video"]
Maker = Literal["creature", "user"]
# Kinds whose content is looked at, not read as text.
PICTURES = frozenset(("image", "video"))

DELETED = "deleted"
RETURNED = "returned"

# Folders of a session's artifacts that hold nothing but pearls.
_OWN_FOLDERS = ("apps/docs/", "pearls/", "canvas_images/")


def image_pearl_id(file_path: str) -> str:
    """The pearl an image file belongs to: one per path, whatever its content."""
    return f"i_{hashlib.sha256(file_path.encode('utf-8')).hexdigest()[:16]}"


def new_pearl_id() -> str:
    """The id of a new document or code pearl."""
    return f"p_{secrets.token_hex(6)}"


def new_version_id() -> str:
    """The id of a new record."""
    return f"v_{secrets.token_hex(8)}"


def new_version(
    pearl_id: str,
    kind: Kind,
    title: str,
    artifact: str,
    *,
    media_type: str,
    size: int | None = None,
    made_by: Maker = "creature",
    by: str = "",
    change: dict[str, Any] | None = None,
    data: Any = None,
    allowed_hosts: list[str] | None = None,
    surface: str = "canvas",
    job_id: str = "",
) -> dict[str, Any]:
    """The record of one version; ``artifact`` is relative to the session's artifacts.

    ``by`` names the creature that made it when that is not the maker of the pearl, or
    the person when it is not the user whose session this is. ``job_id`` is the tool call
    that made it.
    """
    version = {
        "pearl_id": pearl_id,
        "version_id": new_version_id(),
        "kind": kind,
        "title": title,
        "artifact": artifact,
        "media_type": media_type,
        "size": size,
        "made_by": made_by,
        "change": dict(change or {"kind": "made"}),
    }
    if by:
        version["by"] = by
    if job_id:
        version["job_id"] = job_id
    if kind == "page":
        version["data"] = data
        version["allowed_hosts"] = list(allowed_hosts or [])
    if kind == "page" or surface != "canvas":
        version["surface"] = surface
    return version


def own_file(artifact: str) -> bool:
    """Whether a pearl's file is its own, not a picture of a message in the chat."""
    return artifact.startswith(_OWN_FOLDERS)


def deletion_of(
    pearl_id: str,
    kind: Kind,
    title: str,
    artifacts: Iterable[str],
    version_id: str = "",
) -> dict[str, Any]:
    """The record of the user deleting a pearl: a version without content.

    ``artifacts`` are the contents that its versions had on any branch. Every copy of
    a session records one deletion under one ``version_id``.
    """
    record = new_version(
        pearl_id,
        kind,
        title,
        "",
        media_type="",
        made_by="user",
        change={"kind": DELETED},
    )
    record["version_id"] = version_id or record["version_id"]
    return {**record, "artifacts": sorted(artifacts)}


def return_of(pearl_id: str, kind: Kind, title: str) -> dict[str, Any]:
    """The record of the user taking back the deletion of a pearl, without content."""
    change = {"kind": RETURNED}
    return new_version(
        pearl_id, kind, title, "", media_type="", made_by="user", change=change
    )


def is_deletion(event: dict[str, Any]) -> bool:
    """Whether a session event records that the user deleted a pearl."""
    return _change_in(event) == DELETED


def is_return(event: dict[str, Any]) -> bool:
    """Whether a session event records that the user took back such a deletion."""
    return _change_in(event) == RETURNED


def counts_everywhere(event: dict[str, Any]) -> bool:
    """Whether a pearl's record belongs to no turn, so that every branch has it."""
    return _change_in(event) in (DELETED, RETURNED)


def _change_in(event: dict[str, Any]) -> str:
    change = event.get("change")
    if event.get("type", EVENT_TYPE) != EVENT_TYPE or not isinstance(change, dict):
        return ""
    return change.get("kind") or ""


def is_by_others(event: dict[str, Any]) -> bool:
    """Whether a session event records a change of a pearl by another than its maker."""
    return event.get("type") == EVENT_TYPE and (
        event.get("made_by") == "user" or bool(event.get("by"))
    )


async def publish_version(agent: Any, version: dict[str, Any]) -> None:
    """Send ``version`` to the agent's outputs, whose session output records it.

    Without a session there is nothing to keep versions in, so nothing is sent.
    """
    router = getattr(agent, "output_router", None)
    if router is None or getattr(agent, "session_store", None) is None:
        return
    await router.emit_widget(
        OutputEvent(type=EVENT_TYPE, id=version["version_id"], payload=dict(version))
    )
