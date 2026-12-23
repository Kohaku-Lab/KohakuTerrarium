"""The rights of an account for a message that waited since it was typed."""

from typing import Any

from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.host_paths import user_paths
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.api.work_folders import WorkFolders
from kohakuterrarium.terrarium.creature.authority import CommandAuthority


def rights_now(
    app: Any, user_id: int | None, typed_with: CommandAuthority
) -> CommandAuthority | None:
    """What the account may do now; ``None`` when it is gone or switched off.

    Never more than ``typed_with``, apart from folders opened meanwhile. Reads the
    account database (requires blocking).
    """
    if user_id is None:
        return CommandAuthority("user:anonymous", False)
    with connection() as conn:
        user = get_user_by_id(conn, user_id)
    if user is None or not user.is_active:
        return None
    return CommandAuthority(
        f"user:{user.id}",
        typed_with.is_operator and user.role == "admin",
        WorkFolders(user_paths(app, user), user).by_machine(),
    )


__all__ = ["rights_now"]
