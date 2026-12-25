"""Computer use: where creatures work at a screen, and the desks that are kept.

Everything takes ``node`` for a connected machine; without it this one is meant.
"""

from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import InvalidRequestError, KTError, NotFoundError
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router(dependencies=[Depends(verify_admin_token)])


async def _ask(service: TerrariumService, node: str, name: str, /, **args: Any) -> Any:
    try:
        return await service.node_call(
            f"computer.{name}", args, node=node or service.node_id
        )
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except InvalidRequestError as exc:
        raise HTTPException(400, str(exc)) from exc
    except KTError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/computer")
async def get_computer(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """The choices, and under ``known`` every place with its state."""
    return await _ask(service, node, "settings")


@router.put("/computer")
async def put_computer(
    body: dict[str, Any],
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Store ``places``, ``network`` and ``project_folder``, or some of them."""
    values = {
        key: body[key] for key in ("places", "network", "project_folder") if key in body
    }
    return await _ask(service, node, "save", values=values)


class SetUpBody(BaseModel):
    """``accepted``: fingerprints of the licences the user accepted."""

    accepted: list[str] = []


@router.get("/computer/places/{place}/licences")
async def get_licences(
    place: str, node: str = "", service: TerrariumService = Depends(get_service)
) -> list[dict[str, str]]:
    """The licences of others that have to be accepted before the place is set up."""
    return await _ask(service, node, "licences", place=place)


@router.post("/computer/places/{place}/set-up")
async def set_up_place(
    place: str,
    body: SetUpBody | None = None,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Begin to set a place up; ``GET`` tells its stage and how it ended."""
    more = {"accepted": body.accepted} if body is not None and body.accepted else {}
    return await _ask(service, node, "set_up", place=place, **more)


class ControlBody(BaseModel):
    """One control of a place, by the name it has under ``controls``."""

    name: str
    value: Any


@router.post("/computer/places/{place}/control")
async def control_place(
    place: str,
    body: ControlBody,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Use a control that only this place has."""
    return await _ask(service, node, "control", place=place, **body.model_dump())


@router.delete("/computer/places/{place}")
async def clear_place(
    place: str, node: str = "", service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Delete all desks of a place and what was set up for it."""
    return await _ask(service, node, "clear", place=place)


@router.get("/computer/desks")
async def get_desks(
    node: str = "", service: TerrariumService = Depends(get_service)
) -> list[dict[str, Any]]:
    return await _ask(service, node, "desks")


@router.delete("/computer/desks/{place}/{desk}")
async def delete_desk(
    place: str,
    desk: str,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, bool]:
    await _ask(service, node, "delete_desk", place=place, desk=desk)
    return {"deleted": True}
