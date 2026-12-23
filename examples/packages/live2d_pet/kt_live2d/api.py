"""Authenticated UI binding and bounded action delivery for a local companion."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from kohakuterrarium.api.ext import current_service, package_node, require_user
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id

from .model_api import router as model_router

router = APIRouter(dependencies=[Depends(require_user)])
router.include_router(model_router)


class ControllerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client: str = Field(min_length=1, max_length=80)
    operation: Literal["claim", "renew", "release", "takeover"]
    token: str = Field(default="", max_length=80)


@router.get("/controller")
async def controller(node=Depends(package_node)):
    return await node.call("controller")


@router.post("/controller")
async def update_controller(req: ControllerRequest, node=Depends(package_node)):
    answer = await node.call("update_controller", **req.model_dump())
    if refused := answer.pop("refused", None):
        raise HTTPException(409, {"message": refused, **answer})
    return answer


@router.get("/companions")
async def companions(node=Depends(package_node)):
    return await node.call("companions")


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lease: str = Field(min_length=1, max_length=80)
    sessionId: str = ""
    creatureId: str = ""
    enabled: bool = False
    renew: bool = False
    model: str = Field(default="dragon", max_length=64)
    waiting: bool = False
    mode: Literal["expression", "agent"] = "expression"
    actionSet: dict | None = None
    controller: str = Field(default="", max_length=80)


@router.post("/binding")
async def bind(
    req: Binding, node=Depends(package_node), service=Depends(current_service)
):
    page = {"lease": req.lease, "controller": req.controller}
    if not req.enabled:
        return await node.call("unbind", **page)
    if not req.sessionId or not req.creatureId:
        raise HTTPException(400, "Select a live conversation and creature first.")
    return await node.call(
        "bind",
        **page,
        creature=await resolve_creature_id(service, req.creatureId, req.sessionId),
        model=req.model,
        mode=req.mode,
        renewal=req.renew,
        waiting=req.waiting,
        actions=req.actionSet,
    )


@router.get("/events")
async def events(lease: str, node=Depends(package_node)):
    return await node.call("next_command", lease=lease)
