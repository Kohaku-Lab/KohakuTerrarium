"""What the caller's sessions used, and what subscriptions have left, for the pages that
show it."""

import asyncio
from datetime import datetime
from typing import Any

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity.node_routing import is_host_target
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.usage import DAYS, MOST_DAYS
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.wording.sentences import speaker

plan_view = deferred("kohakuterrarium.studio.usage.plans:plan_view")
plans_left = deferred("kohakuterrarium.studio.usage.plans:plans_left")
report = deferred("kohakuterrarium.studio.usage.report:report")
spent_in = deferred("kohakuterrarium.studio.usage.spent:spent_in")
use_reset_card = deferred("kohakuterrarium.studio.usage.plans:use_reset_card")
used_since = deferred("kohakuterrarium.studio.usage.spent:used_since")
usage_words = deferred_module("kohakuterrarium.studio.usage.words")

router = Router()


@router.get("")
async def get_usage(
    since: datetime, folders: SessionFolders = Depends(get_session_folders)
):
    """Return tokens and cost since a moment, in total and by session, largest first.

    What Studio used is one of them, without a ``name``. ``unread`` counts the sessions
    that could not be read and are not in it.
    """
    now = datetime.now().astimezone()
    if since.tzinfo is None:
        since = since.astimezone()
    return await run_in_persistence_executor(
        used_since, folders.listed(), since, now, MOST_DAYS
    )


@router.get("/report")
async def get_report(
    days: int = Query(DAYS, ge=1, le=MOST_DAYS),
    language: str = "en",
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, str]:
    """The use of the last ``days`` days as ``text``, as ``kt usage`` prints it."""
    now = datetime.now().astimezone()
    found, plans = await asyncio.gather(
        run_in_persistence_executor(spent_in, folders.listed(), now, days), plans_left()
    )
    return {
        "text": report(found, plans, now, days, speaker(usage_words.WORDS, language))
    }


@router.get("/plan")
async def get_plan(
    provider: str,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """The limits of the subscription of a provider, by the machine's own sign-in.

    ``status`` is ``ok``, ``no_data`` when nothing is known, or ``unavailable``. Each of
    ``windows`` has ``name``, ``minutes``, ``used_percent``, ``resets_at`` and
    ``measured_at``, the time of the answer that told it, null when it was asked now.
    A plan with cards that refill it has ``reset_cards``, each with ``id``, ``kind``
    (``five_hour``, or ``week`` for both limits) and ``expires_at``, the next to expire
    first.
    """
    if is_host_target(node):
        return await plan_view(provider)
    try:
        return await service.node_call("plans.usage", {"provider": provider}, node=node)
    except KeyError as error:
        raise HTTPException(404, f"Unknown machine: {node}") from error
    except NodeOperationError:
        # The KT there is older and cannot tell.
        return {"status": "no_data", "windows": []}


class UseResetCardRequest(BaseModel):
    """The provider, and which of its ``reset_cards`` is used up."""

    provider: str = Field(min_length=1)
    card: str = Field(min_length=1)


@router.post("/plan/reset-card", dependencies=[Depends(verify_admin_token)])
async def post_reset_card(
    req: UseResetCardRequest,
    node: str = "",
    service: TerrariumService = Depends(get_service),
) -> dict[str, str]:
    """Use up a reset card of a subscription, which cannot be undone.

    ``outcome`` is ``used``, ``gone``, ``refused`` with a ``message``, ``unavailable``
    when the provider was not reached, or ``unknown`` when it did not say what happened.
    """
    if is_host_target(node):
        return await use_reset_card(req.provider, req.card)
    try:
        return await service.node_call(
            "plans.use_reset_card", req.model_dump(), node=node
        )
    except NodeOperationError as error:
        raise HTTPException(409, f"The KT on {node} is too old for this") from error
    except KeyError as error:
        raise HTTPException(404, f"Unknown machine: {node}") from error


__all__ = ["router"]
