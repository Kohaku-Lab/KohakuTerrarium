"""Read and update what the user chose for the page.

With accounts each has their own, without them all callers share them. What belongs to a
device, such as the theme and the sizes, is read and kept for the device that asks.
"""

from typing import Any, Literal

from fastapi import Depends, Request, Response
from pydantic import BaseModel, Field

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.gates.known_device import known_device
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.identity.ui_prefs import (
    load_for,
    names_of_the_device,
    save_for,
)

router = Router()

Screen = Literal["desktop", "tablet", "phone"]


class UIPrefsUpdateRequest(BaseModel):
    """Preferences by name; ``told``: what the browser has, not what was chosen now."""

    values: dict[str, Any] = Field(default_factory=dict)
    told: bool = False
    screen: Screen = "desktop"


@router.get("/ui-prefs")
async def get_ui_prefs(
    request: Request,
    response: Response,
    known: bool = False,
    screen: Screen = "desktop",
    user: User | None = Depends(get_optional_user),
):
    """Return the preferences as the device that asks has them.

    ``known`` says that this browser showed KT when all devices had one look in common.
    ``is_new``: nothing is kept for the device, so the page tells what it has of
    ``of_the_device``, names of which one with a dot at its end is a beginning.
    """
    names = known_device(request, response, screen)
    look = await run_in_io_executor(
        load_for, names, user.id if user else None, is_known=known
    )
    return {
        "values": look.values,
        "is_new": look.is_new,
        "of_the_device": names_of_the_device(),
    }


@router.post("/ui-prefs")
async def update_ui_prefs(
    req: UIPrefsUpdateRequest,
    request: Request,
    response: Response,
    user: User | None = Depends(get_optional_user),
):
    """Keep preferences, those of a device for the device that asks."""
    names = known_device(request, response, req.screen)
    return {
        "values": await run_in_io_executor(
            save_for,
            names,
            req.values or {},
            user.id if user else None,
            told=req.told,
        )
    }
