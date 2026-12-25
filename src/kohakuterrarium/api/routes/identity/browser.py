"""Browser use: whether creatures have a browser, its program, and its logins.

Everything takes ``node`` for a connected machine; without it this one is meant.
"""

from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router(dependencies=[Depends(verify_admin_token)])


async def _ask(service: TerrariumService, node: str, name: str, **args: Any) -> Any:
    try:
        return await service.node_call(
            f"browser.{name}", args, node=node or service.node_id
        )
    except KTError as exc:
        raise HTTPException(409, str(exc)) from exc


class BrowserBody(BaseModel):
    """``open``: every creature has the browser."""

    open: bool


class BrowserProgramBody(BaseModel):
    """``program``: one of the browsers that ``GET`` lists as ``there``."""

    program: str


class BrowserSetUpBody(BaseModel):
    """``chromium``: fetch Chromium too, not only what an installed browser needs."""

    chromium: bool = True


@router.get("/browser")
async def get_browser(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """The switch, the state of the program, and what is kept of logins."""
    return await _ask(service, node, "settings")


@router.put("/browser")
async def put_browser(
    body: BrowserBody,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Open the browser for every creature, or close it."""
    return await _ask(service, node, "save", open=body.open)


@router.post("/browser/set-up")
async def set_up_browser(
    body: BrowserSetUpBody | None = None,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Begin to fetch what is missing; ``GET`` tells the stage and how it ended."""
    chromium = body is None or body.chromium
    return await _ask(service, node, "set_up", chromium=chromium)


@router.put("/browser/program")
async def use_browser(
    body: BrowserProgramBody,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Take another browser from now on; logins of one are not in another."""
    return await _ask(service, node, "use", program=body.program)


@router.delete("/browser/program")
async def remove_browser(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Delete the Chromium that was fetched."""
    return await _ask(service, node, "remove")


@router.post("/browser/sign-in")
async def sign_in_to_websites(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Open a window with the kept logins on the screen of that machine."""
    return await _ask(service, node, "sign_in")


@router.delete("/browser/sign-in")
async def close_sign_in(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Close that window."""
    return await _ask(service, node, "signed_in")


@router.delete("/browser/logins")
async def empty_browser(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Forget every login that is kept."""
    return await _ask(service, node, "empty")
