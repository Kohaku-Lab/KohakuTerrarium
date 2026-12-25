"""The work folder every account has on this server."""

from pathlib import Path

from fastapi import Depends
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def account_folder(user_id: int) -> Path | None:
    """The folder of an account, made on first use; ``None`` when that fails."""
    folder = config_dir() / "users" / str(int(user_id)) / "work"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning(
            "The work folder of an account could not be made",
            folder=str(folder),
            error=str(exc),
        )
        return None
    return folder


def get_account_folder(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> Path | None:
    """Dependency: the caller's folder; ``None`` without accounts or a login."""
    if user is None or not get_auth_config(conn_info).multi_user_enabled:
        return None
    return account_folder(user.id)


def start_folder(chosen: str | None, node: str | None, own: Path | None) -> str | None:
    """Where a new session works: the chosen folder, else on this server ``own``."""
    if chosen or own is None or (node or HOST_NODE) != HOST_NODE:
        return chosen
    return str(own)


__all__ = ["account_folder", "get_account_folder", "start_folder"]
