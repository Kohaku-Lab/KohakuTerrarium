"""What other accounts of the server gave the caller, and whom they can give something to.

Mounted at ``/api/given``; giving itself is under the address of the session or pearl.
"""

from typing import Any

from fastapi import Depends, Request
from pydantic import BaseModel

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.given.inbox import given_to, mark_seen
from kohakuterrarium.api.given.receiver import others
from kohakuterrarium.api.routing import Router

router = Router()


class Seen(BaseModel):
    ids: list[str]


def _account(
    user: User | None = Depends(get_optional_user),
    config: AuthConfig = Depends(get_auth_config),
) -> User | None:
    """The caller's account; ``None`` on a server without accounts."""
    return user if config.multi_user_enabled else None


@router.get("")
async def list_given(user: User | None = Depends(_account)) -> dict[str, Any]:
    """The copies the caller was given, the last first, each with ``by`` and ``seen``."""
    if user is None:
        return {"given": []}
    return {"given": await run_in_io_executor(given_to, user.id)}


@router.post("/seen", status_code=204)
async def see(
    body: Seen, request: Request, user: User | None = Depends(_account)
) -> None:
    """The caller has seen that it was given these."""
    if user is not None and body.ids:
        await run_in_io_executor(mark_seen, user.id, set(body.ids))
        # Its notifications go from the other devices.
        request.app.state.push.wake(user.id)


@router.get("/people")
async def list_people(user: User | None = Depends(_account)) -> dict[str, list[str]]:
    """The user names of those the caller can give something to."""
    found = [] if user is None else await run_in_io_executor(others, user.id)
    return {"people": found}


__all__ = ["router"]
