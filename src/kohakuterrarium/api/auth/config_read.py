"""The ``[auth]`` table of ``config.toml``, also while nobody can read that file.

What it held when it was read as a whole last is kept beside it, in a private file. Every
function here blocks.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_all, read_json
from kohakuterrarium.utils.file.private import restrict_to_owner, write_private_text
from kohakuterrarium.utils.file.text.toml import tomllib
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

KEPT_FILE = "auth-kept.json"


@dataclass(frozen=True)
class AuthSection:
    """The table that counts now. ``fault`` says why the file could not be read; the table
    is the kept one then, and not ``known`` when nothing was kept."""

    values: dict[str, Any] = field(default_factory=dict, repr=False)
    fault: str = ""
    known: bool = True


def read_auth_section() -> AuthSection:
    """The table as the file has it, else as it was kept."""
    path = config_dir() / "config.toml"
    restrict_to_owner(path)
    try:
        found = tomllib.loads(read_all(path, encoding="utf-8")).get("auth", {})
        if not isinstance(found, dict):
            raise ValueError("auth is not a section")
    except FileNotFoundError:
        return AuthSection()
    except OSError as exc:
        fault = exc.strerror or type(exc).__name__
    except ValueError as exc:
        fault = str(exc)
    else:
        keep_section(found)
        return AuthSection(found)
    kept = kept_section()
    logger.warning(
        "config.toml cannot be read",
        path=str(path),
        error=fault,
        counts="what it said before" if kept is not None else "nothing",
    )
    return AuthSection(kept or {}, fault, known=kept is not None)


def kept_section() -> dict[str, Any] | None:
    """The table as it was read last; None when it never was."""
    kept = read_json(config_dir() / KEPT_FILE)
    return kept if isinstance(kept, dict) else None


def keep_section(section: dict[str, Any]) -> None:
    """Keep what ``config.toml`` says now, for a time when it cannot be read."""
    text = json.dumps(section, indent=2, default=str)
    if json.loads(text) == kept_section():
        return
    try:
        write_private_text(config_dir() / KEPT_FILE, text)
    except OSError as exc:
        logger.warning("The login settings are not kept", error=str(exc))


__all__ = [
    "KEPT_FILE",
    "AuthSection",
    "keep_section",
    "kept_section",
    "read_auth_section",
]
