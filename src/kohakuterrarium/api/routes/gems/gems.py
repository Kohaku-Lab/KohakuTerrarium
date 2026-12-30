"""The Gems of the caller's account: set up, look, wake, rest, and their lists."""

from typing import Any

from fastapi import Depends, Query
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import (
    get_optional_user,
    may_change_host,
    refuse_anonymous,
)
from kohakuterrarium.api.managers.answers import AnswerBody
from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.deferred import deferred_module

installs = deferred_module("kohakuterrarium.studio.setup.installs")

router = Router()


class GemBody(BaseModel):
    name: str | None = None
    creature: str | None = None
    model: str | None = None
    look: str | None = None
    purpose: str | None = None
    looks_after: list[str] | None = None
    settings: dict[str, Any] | None = None


class NewGemBody(GemBody):
    """``page_zone``: the time zone of who sets it up, for settings that name none."""

    page_zone: str = ""


class RestBody(BaseModel):
    """``until`` left out: the next morning. ``end``: stop resting."""

    until: float | None = None
    end: bool = False


class WorkBody(BaseModel):
    what: str | None = None
    state: str | None = None
    note: str | None = None
    wake: str | None = None


async def get_gems(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> AccountManagers:
    """Dependency: the Gems of the caller's account."""
    refuse_anonymous(conn_info, user)
    return conn_info.app.state.gem_keeper.of(user)


@router.get("")
async def list_gems(gems: AccountManagers = Depends(get_gems)) -> list[dict[str, Any]]:
    return await gems.ask("list")


@router.post("")
async def create_gem(
    body: NewGemBody,
    gems: AccountManagers = Depends(get_gems),
    may_install: bool = Depends(may_change_host),
) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    zone = values.pop("page_zone")
    made = await gems.ask("create", values=values, zone=zone)
    await _bring_memory(values, may_install)
    return made


async def _bring_memory(values: dict[str, Any], may_install: bool) -> None:
    """Install what a Gems needs to remember earlier things, when that was just chosen by
    somebody who may install; it begins as soon as that is here."""
    if may_install and (values.get("settings") or {}).get("remembers"):
        await installs.need(installs.STARTER)


@router.get("/options")
async def gem_options(gems: AccountManagers = Depends(get_gems)) -> dict[str, Any]:
    return await gems.ask("options")


@router.get("/options/month")
async def gem_month(
    model: str = "", gem: str = "", gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    """By rhythm, about what a month uses: tokens, and money where it is paid by use.

    ``model`` left out: the one the Gems ``gem`` has, or a new one gets.
    """
    return await gems.ask("month", model=model, gem_id=gem)


@router.get("/options/memory-model")
async def gem_memory_model(
    model: str = "", gem: str = "", gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    """The model that remembers earlier things beside `model`, and `why`: `chosen` by the
    user, a `small` one of the same service, or its `own`."""
    return await gems.ask("memory_model", model=model, gem_id=gem)


@router.get("/{gem_id}")
async def show_gem(
    gem_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    return await gems.ask("show", gem_id=gem_id)


@router.patch("/{gem_id}")
async def change_gem(
    gem_id: str,
    body: GemBody,
    gems: AccountManagers = Depends(get_gems),
    may_install: bool = Depends(may_change_host),
) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    changed = await gems.ask("change", gem_id=gem_id, values=values)
    await _bring_memory(values, may_install)
    return changed


@router.delete("/{gem_id}")
async def remove_gem(gem_id: str, gems: AccountManagers = Depends(get_gems)) -> dict:
    await gems.ask("remove", gem_id=gem_id)
    return {"status": "removed"}


@router.post("/{gem_id}/open")
async def open_gem(
    gem_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, str]:
    """The session to talk to it in, loaded if needed."""
    return await gems.ask("open", gem_id=gem_id)


@router.post("/{gem_id}/wake")
async def wake_gem(
    gem_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    return await gems.ask("wake", gem_id=gem_id)


@router.post("/{gem_id}/rest")
async def rest_gem(
    gem_id: str, body: RestBody | None = None, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    body = body or RestBody()
    return await gems.ask("rest", gem_id=gem_id, until=body.until, end=body.end)


@router.get("/{gem_id}/diary")
async def gem_diary(
    gem_id: str,
    limit: int = Query(30, ge=1, le=500),
    before: int | None = None,
    gems: AccountManagers = Depends(get_gems),
) -> dict[str, Any]:
    return await gems.ask("diary", gem_id=gem_id, limit=limit, before=before)


@router.get("/{gem_id}/used")
async def gem_used(
    gem_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    """Tokens and money of the last ``days``, with the sessions it started."""
    return await gems.ask("used", gem_id=gem_id)


@router.get("/{gem_id}/work")
async def gem_work(
    gem_id: str, gems: AccountManagers = Depends(get_gems)
) -> list[dict[str, Any]]:
    return await gems.ask("work", gem_id=gem_id)


@router.post("/{gem_id}/work")
async def add_work(
    gem_id: str, body: WorkBody, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    return await gems.ask("set_work", gem_id=gem_id, item_id=None, values=values)


@router.patch("/{gem_id}/work/{item_id}")
async def change_work(
    gem_id: str, item_id: str, body: WorkBody, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    values = body.model_dump(exclude_none=True)
    return await gems.ask("set_work", gem_id=gem_id, item_id=item_id, values=values)


@router.delete("/{gem_id}/work/{item_id}")
async def remove_work(
    gem_id: str, item_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict:
    await gems.ask("remove_work", gem_id=gem_id, item_id=item_id)
    return {"status": "removed"}


@router.post("/{gem_id}/questions/{question}")
async def answer_gem(
    gem_id: str,
    question: str,
    body: AnswerBody,
    gems: AccountManagers = Depends(get_gems),
) -> dict[str, Any]:
    """The answer of the user to one version of a question it put."""
    return await gems.ask(
        "user_answers",
        gem_id=gem_id,
        question=question,
        action=body.action,
        values=body.values,
    )


@router.get("/{gem_id}/results")
async def gem_results(
    gem_id: str,
    limit: int = Query(50, ge=1, le=500),
    gems: AccountManagers = Depends(get_gems),
) -> list[dict[str, Any]]:
    return await gems.ask("results", gem_id=gem_id, limit=limit)


@router.post("/{gem_id}/results/{result_id}/opened")
async def open_result(
    gem_id: str, result_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    return await gems.ask("result_opened", gem_id=gem_id, result_id=result_id)
