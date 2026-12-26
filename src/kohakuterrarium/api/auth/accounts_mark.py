"""What the pages about accounts show, for who asks whether it changed.

Left out is what every request moves on: when a login was last used.
"""

from typing import Any

from fastapi.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.first_admin import active_users
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import asking_of, get_auth_config
from kohakuterrarium.api.auth.logins import list_logins
from kohakuterrarium.api.auth.routes import (
    admin_list_invitations,
    admin_list_users,
    admin_token_status,
)


def accounts_mark(conn_info: HTTPConnection, user: User | None) -> Any:
    """What ``user`` can see of accounts, logins and invitations now (blocking)."""
    config = get_auth_config(conn_info)
    administrators = [one.username for one in active_users() if one.role == "admin"]
    shown: list[Any] = [config.multi_user_enabled, administrators]
    if user is None:
        return shown
    idle = config.session_idle_minutes
    with connection() as conn:
        logins = list_logins(conn, user.id, asking_of(conn_info), idle_minutes=idle)
    shown.append(sorted((one.id, one.name) for one in logins))
    if user.role == "admin":
        shown += [
            admin_list_users(user),
            admin_list_invitations(user),
            admin_token_status(user, config),
        ]
    return shown


__all__ = ["accounts_mark"]
