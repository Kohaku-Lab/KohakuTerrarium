"""Turn accounts on and off while the server runs, for whoever runs it."""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Request, Response
from pydantic import Field

import kohakuterrarium.api.auth.accounts.users as users_db
from kohakuterrarium.api.account_mode import AccountMode, AlreadySoError
from kohakuterrarium.api.auth.accounts.first_admin import active_users
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import (
    SESSION_COOKIE_NAME,
    get_auth_config,
    verify_admin_token,
)
from kohakuterrarium.api.auth.routes import (
    LoginRequest,
    change_auth,
    name_refused,
    start_session,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils import switches
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = Router(dependencies=[Depends(verify_admin_token)])

REQUIRED = "required"
OFF = "off"


class AdministratorRequest(LoginRequest):
    """The administrator: a new account, or one from an earlier time with accounts."""

    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=1)


def _is_given() -> bool:
    """Whether the environment of the server says if there are accounts."""
    return switches.ACCOUNTS.read() is not None


def _changeable() -> None:
    """Dependency: 409 where a change would be gone with the next start."""
    if _is_given():
        detail = {
            "error": "accounts_given",
            "message": f"{switches.ACCOUNTS.name} was set when this server was started",
        }
        raise HTTPException(409, detail)


def _earlier(conn: Any, req: AdministratorRequest) -> User | None:
    """The administrator from before that ``req`` names; ``None`` for a new name."""
    user = users_db.get_user_by_username(conn, req.username.strip())
    if user is None:
        return None
    if user.role != "admin" or not user.is_active:
        taken = users_db.UsernameInUseError("the name is of another account")
        raise name_refused(taken, req.username)
    if users_db.verify_user_password(conn, req.username, req.password) is None:
        detail = {"error": "wrong_password", "message": "the password is not right"}
        raise HTTPException(400, detail)
    return user


def _made(conn: Any, req: AdministratorRequest, config: AuthConfig) -> User:
    try:
        return users_db.create_user(
            conn,
            req.username,
            req.password,
            role="admin",
            bcrypt_rounds=config.bcrypt_rounds,
        )
    except (users_db.UsernameInUseError, users_db.InvalidUsernameError) as exc:
        raise name_refused(exc, req.username) from exc


async def _turn(request: Request, on: bool, save: Any) -> Any:
    mode: AccountMode = request.app.state.account_mode
    try:
        return await mode.turn(on, save)
    except AlreadySoError as exc:
        detail = {"error": "accounts_already", "message": "somebody was faster"}
        raise HTTPException(409, detail) from exc


@router.get("")
async def read_accounts(config: AuthConfig = Depends(get_auth_config)) -> dict:
    """Whether people have accounts here, and the administrators, the oldest first.

    ``given``: the server was started with it, so it cannot be changed here.
    """
    users = await asyncio.to_thread(active_users)
    return {
        "on": config.multi_user_enabled,
        "given": _is_given(),
        "administrators": [user.username for user in users if user.role == "admin"],
    }


@router.post("/on", dependencies=[Depends(_changeable)])
async def turn_on(
    req: AdministratorRequest,
    request: Request,
    response: Response,
    config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Have everybody log in from now on, and log the administrator in.

    The administrator is made when the name is new. What ran goes on with the first
    administrator; everybody else has to log in.
    """

    def save() -> dict[str, object]:
        with connection() as conn:
            earlier = _earlier(conn, req)
            user = earlier or _made(conn, req, config)
            try:
                change_auth(request.app, multi_user=REQUIRED)
            except Exception:
                if earlier is None:
                    users_db.delete_user(conn, user.id)
                raise
            return start_session(conn, request, response, user, req.client_kind, config)

    return await _turn(request, True, save)


@router.post("/off", dependencies=[Depends(_changeable)])
async def turn_off(request: Request, response: Response) -> dict[str, bool]:
    """Have nobody log in any more. The accounts and their sessions stay saved."""
    await _turn(request, False, lambda: change_auth(request.app, multi_user=OFF))
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"on": False}


__all__ = ["router"]
