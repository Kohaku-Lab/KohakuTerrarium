"""The Gems of the caller's account: set up, look, wake, rest, and their lists."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.dependencies import get_optional_user, refuse_anonymous
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.gems import view
from kohakuterrarium.studio.gems.host.gem import LivingGem
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.gems.rhythm.times import parse_wake, zone_of

router = APIRouter()


class GemBody(BaseModel):
    name: str | None = None
    creature: str | None = None
    model: str | None = None
    color: str | None = None
    purpose: str | None = None
    looks_after: list[str] | None = None
    settings: dict[str, Any] | None = None


class RestBody(BaseModel):
    """``until`` left out: the next morning. ``end``: stop resting."""

    until: float | None = None
    end: bool = False


class WorkBody(BaseModel):
    what: str | None = None
    state: str | None = None
    note: str | None = None
    wake: str | None = None


async def get_gem_host(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> GemHost:
    """Dependency: the Gems of the caller's account."""
    refuse_anonymous(conn_info, user)
    keeper = getattr(conn_info.app.state, "gem_keeper", None)
    if keeper is None:
        raise HTTPException(
            409, "Gems live in a KT server of its own, not in a laboratory host"
        )
    return await keeper.host(user)


def get_gem(gem_id: str, host: GemHost = Depends(get_gem_host)) -> LivingGem:
    """Dependency: one living Gem of the caller."""
    return host.get(gem_id)


@router.get("")
async def list_gems(host: GemHost = Depends(get_gem_host)) -> list[dict[str, Any]]:
    rows = [view.row(gem) for gem in host.living()]
    return rows + [view.elsewhere_row(gem) for gem in host.elsewhere()]


@router.post("")
async def create_gem(
    body: GemBody, host: GemHost = Depends(get_gem_host)
) -> dict[str, Any]:
    return view.whole(await host.create(body.model_dump(exclude_none=True)))


@router.get("/options")
async def gem_options() -> dict[str, Any]:
    return view.options()


@router.get("/{gem_id}")
async def show_gem(gem: LivingGem = Depends(get_gem)) -> dict[str, Any]:
    return view.whole(gem)


@router.patch("/{gem_id}")
async def change_gem(
    gem_id: str, body: GemBody, host: GemHost = Depends(get_gem_host)
) -> dict[str, Any]:
    return view.whole(host.change(gem_id, body.model_dump(exclude_none=True)))


@router.delete("/{gem_id}")
async def remove_gem(gem_id: str, host: GemHost = Depends(get_gem_host)) -> dict:
    await host.remove(gem_id)
    return {"status": "removed"}


@router.post("/{gem_id}/open")
async def open_gem(gem: LivingGem = Depends(get_gem)) -> dict[str, str]:
    """The session to talk to it in, loaded if needed."""
    creature = await gem.session.ready()
    return {"session_id": gem.session.id, "creature_id": creature.creature_id}


@router.post("/{gem_id}/wake")
async def wake_gem(gem: LivingGem = Depends(get_gem)) -> dict[str, Any]:
    gem.wake_now()
    return view.row(gem)


@router.post("/{gem_id}/rest")
async def rest_gem(
    body: RestBody | None = None, gem: LivingGem = Depends(get_gem)
) -> dict[str, Any]:
    body = body or RestBody()
    await gem.rest(body.until, end=body.end)
    return view.row(gem)


@router.get("/{gem_id}/diary")
async def gem_diary(
    limit: int = Query(30, ge=1, le=500),
    before: int | None = None,
    gem: LivingGem = Depends(get_gem),
) -> dict[str, Any]:
    entries = gem.folder.diary.page(limit, before)
    more = bool(entries) and bool(gem.folder.diary.page(1, entries[-1]["seq"]))
    return {"entries": [view.diary_entry(e) for e in entries], "more": more}


@router.get("/{gem_id}/work")
async def gem_work(gem: LivingGem = Depends(get_gem)) -> list[dict[str, Any]]:
    return [view.entry(item, gem.gem.settings) for item in gem.folder.work]


@router.post("/{gem_id}/work")
async def add_work(body: WorkBody, gem: LivingGem = Depends(get_gem)) -> dict[str, Any]:
    values = _work_values(body, gem)
    item = await gem.set_work(None, values)
    return view.entry(item, gem.gem.settings)


@router.patch("/{gem_id}/work/{item_id}")
async def change_work(
    item_id: str, body: WorkBody, gem: LivingGem = Depends(get_gem)
) -> dict[str, Any]:
    item = await gem.set_work(item_id, _work_values(body, gem))
    return view.entry(item, gem.gem.settings)


@router.delete("/{gem_id}/work/{item_id}")
async def remove_work(item_id: str, gem: LivingGem = Depends(get_gem)) -> dict:
    gem.change(lambda: gem.folder.work.remove(item_id))
    return {"status": "removed"}


@router.get("/{gem_id}/results")
async def gem_results(
    limit: int = Query(50, ge=1, le=500), gem: LivingGem = Depends(get_gem)
) -> list[dict[str, Any]]:
    return gem.folder.results.newest(limit)


@router.post("/{gem_id}/results/{result_id}/opened")
async def open_result(
    result_id: str, gem: LivingGem = Depends(get_gem)
) -> dict[str, Any]:
    return await asyncio.to_thread(gem.folder.results.opened, result_id, now=gem.now())


def _work_values(body: WorkBody, gem: LivingGem) -> dict[str, Any]:
    """The fields of a request as those of an entry; an empty wake ends its times."""
    values = body.model_dump(exclude_none=True)
    if "wake" not in values:
        return values
    text = values["wake"].strip()
    values["woken_until"] = gem.now()
    values["wake"] = None
    if text and text.lower() != "none":
        try:
            values["wake"] = parse_wake(
                text, gem.now(), zone_of(gem.gem.settings.timezone)
            )
        except ValueError as exc:
            raise InvalidRequestError(str(exc)) from exc
    return values
