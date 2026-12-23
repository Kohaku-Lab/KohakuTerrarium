"""Build and publish the event that records one pearl version."""

import hashlib
import secrets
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
}

Kind = Literal["page", "doc", "code", "image"]
Maker = Literal["creature", "user"]


def image_pearl_id(file_path: str) -> str:
    """The pearl an image file belongs to: one per path, whatever its content."""
    return f"i_{hashlib.sha256(file_path.encode('utf-8')).hexdigest()[:16]}"


def new_pearl_id() -> str:
    """The id of a new document or code pearl."""
    return f"p_{secrets.token_hex(6)}"


def new_version(
    pearl_id: str,
    kind: Kind,
    title: str,
    artifact: str,
    *,
    media_type: str,
    size: int | None = None,
    made_by: Maker = "creature",
    change: dict[str, Any] | None = None,
    data: Any = None,
    allowed_hosts: list[str] | None = None,
    surface: str = "canvas",
) -> dict[str, Any]:
    """The record of one version; ``artifact`` is relative to the session's artifacts."""
    version = {
        "pearl_id": pearl_id,
        "version_id": f"v_{secrets.token_hex(8)}",
        "kind": kind,
        "title": title,
        "artifact": artifact,
        "media_type": media_type,
        "size": size,
        "made_by": made_by,
        "change": dict(change or {"kind": "made"}),
    }
    if kind == "page":
        version["data"] = data
        version["allowed_hosts"] = list(allowed_hosts or [])
    if kind == "page" or surface != "canvas":
        version["surface"] = surface
    return version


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
