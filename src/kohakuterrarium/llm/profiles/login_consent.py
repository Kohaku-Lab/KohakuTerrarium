"""Which logins of other applications KT may read.

The Codex CLI, the Grok CLI and OpenCode keep their own login files. KT reads
one only after the user agreed; ``login_consents.json`` in the config directory
holds the answers. Until then the loaders act as if the file did not exist, and
:func:`found` only says that it does.
"""

import json
import os
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CODEX_CLI = "codex-cli"
GROK_CLI = "grok-cli"
OPENCODE = "opencode"

# Each source with the provider that uses it.
SOURCES: dict[str, str] = {
    CODEX_CLI: "codex",
    GROK_CLI: "grok-subscription",
    OPENCODE: "grok-subscription",
}

_trial: ContextVar[frozenset[str]] = ContextVar(
    "login_consent_trial", default=frozenset()
)
_paths: dict[str, Callable[[], Path]] = {}


def register_path(source: str, path: Callable[[], Path]) -> None:
    """Name the function that returns where ``source`` keeps its login."""
    _paths[source] = path


def found(source: str) -> bool:
    """Whether the login file of ``source`` exists. The file is not opened."""
    path = _paths.get(source)
    try:
        return path is not None and path().is_file()
    except OSError:
        return False


def allowed(source: str) -> bool:
    """Whether KT may read the login of ``source``."""
    return source in _trial.get() or source in _load()


def allow(source: str) -> None:
    """Remember that the user agreed to have ``source`` read."""
    _check(source)
    _store({**_load(), source: _now()})


def withdraw(source: str) -> None:
    """Stop reading ``source``."""
    _check(source)
    _store({name: date for name, date in _load().items() if name != source})


@contextmanager
def trial(source: str) -> Iterator[None]:
    """Allow ``source`` inside the block only, without remembering it."""
    _check(source)
    token = _trial.set(_trial.get() | {source})
    try:
        yield
    finally:
        _trial.reset(token)


def unread_hint(provider: str) -> str:
    """A sentence for an error of ``provider`` when a login waits for consent."""
    names = [s for s, p in SOURCES.items() if p == provider]
    if any(found(name) and not allowed(name) for name in names):
        return " A login of another application is on this computer; `kt setup` can use it."
    return ""


def ensure_recorded() -> None:
    """Settle, before the first session is created, what an existing install keeps."""
    _load()


def _check(source: str) -> None:
    if source not in SOURCES:
        raise ValueError(f"Unknown login source: {source}")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _file() -> Path:
    return config_path() / "login_consents.json"


def _load() -> dict[str, str]:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        answers = data["allowed"]
        return {str(k): str(v) for k, v in answers.items() if k in SOURCES}
    except FileNotFoundError:
        answers = dict.fromkeys(_in_use_before(), _now())
        _store(answers)
        return answers
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        logger.warning("Login consents are unreadable", error=str(e))
        return {}


def _store(answers: dict[str, str]) -> None:
    path = _file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, staging = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"version": 1, "allowed": answers}, stream, indent=2)
            os.replace(staging, path)
        finally:
            Path(staging).unlink(missing_ok=True)
    except OSError as e:
        logger.warning("Login consents could not be saved", error=str(e))


def _in_use_before() -> list[str]:
    """Sources an install from before this question keeps: all of them once it has
    a session, else those of its default model."""
    if _has_sessions():
        return list(SOURCES)
    try:
        stored = yaml.safe_load(
            (config_path() / "llm_profiles.yaml").read_text(encoding="utf-8")
        )
    except (OSError, yaml.YAMLError):
        return []
    model: Any = stored.get("default_model") if isinstance(stored, dict) else None
    provider = str(model or "").partition("/")[0]
    return [source for source, name in SOURCES.items() if name == provider]


def _has_sessions() -> bool:
    explicit = os.environ.get("KT_SESSION_DIR")
    root = config_path()
    folders = [Path(explicit).expanduser() if explicit else root / "sessions"]
    try:
        folders += [user / "sessions" for user in (root / "users").iterdir()]
    except OSError:
        pass
    return any(next(folder.glob("*.kohakutr*"), None) is not None for folder in folders)


__all__ = [
    "CODEX_CLI",
    "GROK_CLI",
    "OPENCODE",
    "SOURCES",
    "allow",
    "allowed",
    "ensure_recorded",
    "found",
    "register_path",
    "trial",
    "unread_hint",
    "withdraw",
]
