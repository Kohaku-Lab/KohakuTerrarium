"""Resolve authentication policy from environment, secret files, and TOML.

Each load returns a fresh immutable snapshot. Field precedence is environment,
secret file, TOML, then default; an explicitly empty token disables its gate and
must not fall through to a lower-precedence secret. A value nobody knows counts as
not given.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.utils import switches
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.private import restrict_to_owner
from kohakuterrarium.utils.file.text.toml import tomllib
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import Unread, unread

logger = get_logger(__name__)

# Every field of the policy that is no secret, by its name in config.toml.
_SWITCHES = {
    "multi_user": switches.ACCOUNTS,
    "registration": switches.REGISTRATION,
    "loopback_bypass": switches.LOOPBACK_BYPASS,
    "refuse_public_without_login": switches.REFUSE_PUBLIC,
    "session_expire_hours": switches.SESSION_EXPIRE_HOURS,
    "session_idle_minutes": switches.SESSION_IDLE_MINUTES,
    "bcrypt_rounds": switches.BCRYPT_ROUNDS,
}

# The variable of each secret, and the one that names a file with it.
_HOST_TOKEN = ("KT_AUTH_HOST_TOKEN", "KT_AUTH_HOST_TOKEN_FILE")
_ADMIN_TOKEN = ("KT_AUTH_ADMIN_TOKEN", "KT_AUTH_ADMIN_TOKEN_FILE")
_SECRETS = (_HOST_TOKEN, _ADMIN_TOKEN)


@dataclass(frozen=True)
class AuthConfig:
    """Immutable authentication policy shared throughout one request or app."""

    host_token: str = ""
    """L2 — bearer token gating every ``/api/*`` and ``/ws/*`` request.  Empty = off."""

    admin_token: str = ""
    """L3 — ``X-Admin-Token`` header gating config-mutation routes.  Empty = off."""

    multi_user: str = "off"
    """User-isolation mode: ``off``, ``optional``, or ``required``.

    Required mode closes every ``/api/*`` and ``/ws/*`` path to anonymous callers
    except the few needed before login. Every user has sessions and workers of
    their own.
    """

    registration: str = "admin_only"
    """Registration policy used only when user isolation is enabled.

    Open registration accepts self-service sign-up, invite-only requires a valid
    invitation, and admin-only disables the public registration path.
    """

    loopback_bypass: bool = True
    """Allow loopback requests to bypass only the host-token gate.

    Administrative and user-identity checks still apply on loopback because local
    processes must not gain configuration or user-data privileges implicitly.
    """

    refuse_public_without_login: bool = True
    """Refuse requests from the internet while neither a host token nor required
    accounts protect the server, e.g. through a tunnel somebody opened to its port."""

    app_names: tuple[str, ...] = ()
    """The names under which the desktop app answers through a proxy of the user,
    without a login. ``kt serve`` does not look at them."""

    session_expire_hours: int = 24 * 90
    """How long an unused L4 login lasts; every use starts it again."""

    session_idle_minutes: int = 0
    """L4 idle expiry (last_seen).  ``0`` = no idle expiry."""

    contact: str = ""
    """Whom to ask, as an administrator wrote it; everybody who opens the page reads it."""

    bcrypt_rounds: int = 12
    """Password hash work factor.  12 is bcrypt's modern recommendation."""

    @property
    def host_token_enabled(self) -> bool:
        return bool(self.host_token)

    @property
    def admin_token_enabled(self) -> bool:
        return bool(self.admin_token)

    @property
    def multi_user_enabled(self) -> bool:
        return self.multi_user != "off"

    @property
    def guards_every_request(self) -> bool:
        """Whether nobody gets past the page without a token or a login."""
        return self.host_token_enabled or self.multi_user == "required"

    def as_capabilities_dict(self) -> dict[str, object]:
        """Return non-secret policy metadata for frontend authentication prompts."""
        return {
            "host_token": {
                "enabled": self.host_token_enabled,
                "loopback_bypass": self.loopback_bypass,
            },
            "admin_token": {"enabled": self.admin_token_enabled},
            "multi_user": {
                "enabled": self.multi_user_enabled,
                "mode": self.multi_user,
                "registration": self.registration,
            },
            "contact": self.contact,
        }


# Configuration source readers.


def _read_secret_file(path_str: str) -> str:
    """Return the first non-empty secret line, or disable the gate on read error.

    Deployment tooling commonly adds surrounding whitespace, which is stripped.
    Optional secret-file failures are logged rather than preventing server startup.
    """
    if not path_str:
        return ""
    try:
        text = read_all(Path(path_str), encoding="utf-8")
    except OSError as e:
        logger.warning(
            "auth: secret file unreadable, treating as unset",
            path=path_str,
            error=str(e),
        )
        return ""
    # Credential files may include blank framing lines; the first value is authoritative.
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _read_toml_auth_section() -> dict[str, object]:
    """Read the ``[auth]`` table from ``<config_dir>/config.toml``."""
    path = config_dir() / "config.toml"
    if not path.is_file():
        return {}
    restrict_to_owner(path)
    try:
        data = tomllib.loads(read_all(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        logger.warning(
            "auth: config.toml unreadable / malformed; ignoring",
            path=str(path),
            error=str(e),
        )
        return {}
    section = data.get("auth")
    if not isinstance(section, dict):
        return {}
    return section


def _resolve_secret(*, env_var: str, env_file_var: str, toml_value: object) -> str:
    """Resolve a secret while preserving explicit empty environment values.

    Presence and truthiness are intentionally distinct: an empty environment value
    disables the gate instead of reviving a file or TOML secret.
    """
    if env_var in os.environ:
        return os.environ[env_var].strip()
    file_path = os.environ.get(env_file_var, "")
    if file_path:
        return _read_secret_file(file_path)
    return str(toml_value or "").strip()


def load_auth_config() -> AuthConfig:
    """Load and validate an immutable authentication configuration snapshot."""
    toml_section = _read_toml_auth_section()
    defaults = AuthConfig()

    # Token precedence is environment presence, secret file, TOML, then disabled.
    # Empty environment values are authoritative because they intentionally turn gates off.
    host_token = _resolve_secret(
        env_var=_HOST_TOKEN[0],
        env_file_var=_HOST_TOKEN[1],
        toml_value=toml_section.get("host_token", ""),
    )
    admin_token = _resolve_secret(
        env_var=_ADMIN_TOKEN[0],
        env_file_var=_ADMIN_TOKEN[1],
        toml_value=toml_section.get("admin_token", ""),
    )

    chosen = {
        field: switch.read(getattr(defaults, field), toml_section.get(field))
        for field, switch in _SWITCHES.items()
    }
    contact = str(toml_section.get("contact") or "").strip()
    names = toml_section.get("app_names")
    app_names = (
        tuple(str(one).lower() for one in names) if isinstance(names, list) else ()
    )
    return AuthConfig(
        host_token=host_token,
        admin_token=admin_token,
        contact=contact,
        app_names=app_names,
        **chosen,
    )


def _unread_secret_files() -> list[Unread]:
    """The files of secrets that count and cannot be read."""
    named = {
        file_var: os.environ.get(file_var, "")
        for var, file_var in _SECRETS
        if var not in os.environ
    }
    takes = "a file that KT can read"
    return [
        Unread(f"{file_var}={path}", takes)
        for file_var, path in named.items()
        if path and not os.access(path, os.R_OK)
    ]


def unread_settings() -> list[Unread]:
    """What the environment and ``config.toml`` say that nobody knows or can read."""
    section = _read_toml_auth_section()
    stored = {f"config.toml: {field}": value for field, value in section.items()}
    named = [(f"config.toml: {field}", one) for field, one in _SWITCHES.items()]
    return [*_unread_secret_files(), *unread(), *unread(stored, named)]


__all__ = ["AuthConfig", "load_auth_config", "unread_settings"]
