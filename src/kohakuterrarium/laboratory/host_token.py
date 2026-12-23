"""The token a host asks its workers for when the operator gives none."""

import secrets
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.private import write_private_text

TOKEN_FILE = "host-token"


def host_token_path() -> Path:
    """Where the host keeps the token it made."""
    return config_dir() / TOKEN_FILE


def save_host_token(token: str) -> None:
    """Keep ``token`` for the next start of the host."""
    write_private_text(host_token_path(), token + "\n")


def load_or_make_host_token() -> str:
    """The token this host made before, or a new one, kept for the next start."""
    path = host_token_path()
    token = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    if not token:
        token = secrets.token_urlsafe(24)
        save_host_token(token)
    return token


__all__ = [
    "TOKEN_FILE",
    "host_token_path",
    "load_or_make_host_token",
    "save_host_token",
]
