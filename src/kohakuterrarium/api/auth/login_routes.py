"""Routes for the ways into one's own account: its password, and where it is logged in."""

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

import kohakuterrarium.api.auth.accounts.users as users_db
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import (
    asking_of,
    get_auth_config,
    get_current_user,
)
from kohakuterrarium.api.auth.logins import (
    Asking,
    end_login,
    end_other_browsers,
    list_logins,
)
from kohakuterrarium.api.auth.nodes.open_sockets import open_sockets
from kohakuterrarium.api.auth.routes import PasswordChangeRequest

router = APIRouter()


@router.post("/me/password")
def change_my_password(
    req: PasswordChangeRequest,
    conn_info: HTTPConnection,
    asking: Asking = Depends(asking_of),
    user: User = Depends(get_current_user),
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Set a new password, which ends every other login with a browser.

    ``ended`` says how many. ``left`` are the other ways into the account, programs and
    API tokens, which stay until somebody ends them.
    """
    with connection() as conn:
        # Possession of the current credential is required before replacement.
        verified = users_db.verify_user_password(
            conn, user.username, req.current_password
        )
        if verified is None:
            raise HTTPException(401, {"error": "invalid_credentials"})
        users_db.set_password(
            conn, user.id, req.new_password, bcrypt_rounds=auth_config.bcrypt_rounds
        )
        ended = end_other_browsers(conn, user.id, asking)
        left = [one for one in list_logins(conn, user.id, asking) if not one.this]
    open_sockets(conn_info.app).end(user.id, but=asking.login)
    return {
        "status": "ok",
        "ended": ended,
        "left": [one.as_dict() for one in left],
    }


@router.get("/logins")
def list_my_logins(
    asking: Asking = Depends(asking_of),
    user: User = Depends(get_current_user),
    auth_config: AuthConfig = Depends(get_auth_config),
) -> dict[str, object]:
    """Where the account is logged in, and its API tokens, the last used first."""
    idle = auth_config.session_idle_minutes
    with connection() as conn:
        found = list_logins(conn, user.id, asking, idle_minutes=idle)
    return {"logins": [one.as_dict() for one in found]}


@router.delete("/logins/{login_id}")
def end_my_login(
    login_id: str,
    conn_info: HTTPConnection,
    asking: Asking = Depends(asking_of),
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    """End one of them, also what it has open."""
    with connection() as conn:
        ended = end_login(conn, user.id, login_id)
        here = any(one.this for one in list_logins(conn, user.id, asking))
    if not ended:
        raise HTTPException(404, {"error": "login_not_found"})
    open_sockets(conn_info.app).end(user.id, but=asking.login if here else "")
    return {"status": "ended", "id": login_id}


__all__ = ["router"]
