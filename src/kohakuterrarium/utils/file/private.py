"""Files that hold secrets: readable and writable by their owner only.

POSIX permission bits carry the rule. Windows files keep the access list of the
user's profile folder, so nothing is changed there.
"""

import os
import stat
from pathlib import Path

from kohakuterrarium.utils.file.atomic import read_all, write_atomic
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PRIVATE_MODE = 0o600
# In the config folder, what holds keys, tokens, passwords or logins: the one list of them.
SECRET_PLACES = (
    "api_keys.yaml",
    "at-login/start.json",
    "auth-kept.json",
    "auth.db",
    "browser",
    "client.yaml",
    "codex-auth.json",
    "config.toml",
    "host-token",
    "host.yaml",
    "hypha/callers.json",
    "joined-before.json",
    "joined.json",
    "link.db",
    "mcp-serve",
    "mcp_servers.yaml",
    "own_sessions.json",
    "plugins",
    "push",
    "remote-access",
    "run/web.json",
    "server-at-login/start.json",
    "users",
)
_SHARED_BITS = stat.S_IRWXG | stat.S_IRWXO
_reported: set[Path] = set()


def restrict_to_owner(path: Path) -> None:
    """Take group and other access away from an existing secret file."""
    if os.name != "posix":
        return
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & _SHARED_BITS:
            path.chmod(mode & ~_SHARED_BITS)
    except FileNotFoundError:
        return
    except OSError as e:
        if path not in _reported:
            _reported.add(path)
            logger.warning(
                "Secret file stays readable by other users",
                path=str(path),
                error=str(e),
            )


def ensure_private_file(path: Path) -> None:
    """Create ``path`` empty when it is missing, and restrict it to its owner."""
    if not path.exists():
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT, PRIVATE_MODE))
    restrict_to_owner(path)


def write_private_text(path: Path, text: str) -> None:
    """Replace a secret file's text as a whole; other users can at no point read it.

    A link stays one: the file that it names is replaced.
    """
    write_atomic(real_path(path), text.encode("utf-8"))


def read_private_text(path: Path) -> str:
    """What a secret file holds, without the space around it; empty when there is none.

    Raises ``OSError`` for one that is there and cannot be read: whoever makes a secret
    that is missing must not put a new one in its place.
    """
    try:
        return read_all(path, encoding="utf-8").strip()
    except FileNotFoundError:
        return ""
