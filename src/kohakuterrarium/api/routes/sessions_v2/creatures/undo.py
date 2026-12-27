"""Take back what a creature changed in files, or make it again."""

from collections.abc import Callable
from typing import Any

from fastapi import Depends
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.attach.workspace import scoped
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class Place(BaseModel):
    """Lines a tool replaced: ``new`` stands at line ``at`` where ``old`` was."""

    at: int
    old: str
    new: str
    above: str = ""
    below: str = ""


class MadeFile(BaseModel):
    """A file that was new; making it again needs its ``text``."""

    digest: str
    lines: int = 0
    text: str | None = None


class Change(BaseModel):
    """The ``change`` of a tool result; ``only`` names some of its places by number."""

    id: str = Field(min_length=1, max_length=64)
    path: str = Field(min_length=1)
    hunks: list[Place] | None = None
    made: MadeFile | None = None
    lost: str | None = None
    only: list[int] | None = None
    by: str = Field("", max_length=200)
    # The other computer it was made on.
    at: str = Field("", max_length=500)


class Undo(BaseModel):
    """``changes`` oldest first; ``texts`` are unsaved texts of an editor by path."""

    changes: list[Change] = Field(min_length=1)
    again: bool = False
    texts: dict[str, str] = Field(default_factory=dict)


def _sent(change: Change) -> dict[str, Any]:
    sent = change.model_dump(exclude_none=True)
    if not {"hunks", "made", "lost"} & sent.keys():
        sent["lost"] = "size"
    return sent


@router.post("/{session_id}/creatures/{creature_id}/undo")
async def undo_changes(
    session_id: str,
    creature_id: str,
    req: Undo,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    paths: HostPaths = Depends(get_host_paths),
):
    """Put back the lines a creature changed, where its own lines still stand.

    The answer lists the places that were ``done`` and those ``refused`` with the
    ``reason``: ``changed`` (the lines are others by now), ``unclear`` (they stand
    there more than once), ``unsaved`` (the unsaved text differs there), ``missing``,
    ``exists``, ``denied`` or ``lost`` (the change was not kept). The creature reads
    of it with its next message.
    """
    return await scoped.undo_changes(
        service(),
        session_id,
        creature_id,
        [_sent(change) for change in req.changes],
        again=req.again,
        texts=req.texts,
        private_closed=not paths.everything,
        here=paths.places(),
    )


@router.get("/{session_id}/creatures/{creature_id}/undone")
async def list_undone(
    session_id: str,
    creature_id: str,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
):
    """The places of the creature's changes that are taken back now."""
    return {"undone": await scoped.undone_places(service(), session_id, creature_id)}
