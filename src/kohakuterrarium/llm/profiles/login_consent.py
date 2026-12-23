"""Which logins of other applications KT may read.

The Codex CLI, the Grok CLI and OpenCode keep their own login files. KT reads
one once the user chose it, or a model it is for; ``login_consents.json`` in the
config directory holds the choices. Until then the loaders act as if the file did
not exist, and :func:`found` only says that it does.
"""

import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.saved_sessions import any_saved_session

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


_model_choice_counts = True


def count_model_choices(counts: bool) -> None:
    """Whether choosing a model also chooses the login for it.

    A server with user accounts turns this off: its users are not the owner of
    the logins on the computer.
    """
    global _model_choice_counts
    _model_choice_counts = counts


def login_path(source: str) -> Path:
    """Where the application behind ``source`` keeps its login."""
    match source:
        case "codex-cli":
            home = os.environ.get("CODEX_HOME") or "~/.codex"
            path = Path(home) / "auth.json"
        case "grok-cli":
            path = Path(os.environ.get("GROK_HOME", "~/.grok")) / "auth.json"
        case _:
            override = os.environ.get("OPENCODE_AUTH_FILE")
            path = Path(override or "~/.local/share/opencode/auth.json")
    return path.expanduser()


def found(source: str) -> bool:
    """Whether the login file of ``source`` exists. The file is not opened."""
    try:
        return login_path(source).is_file()
    except OSError:
        return False


def shown_path(source: str) -> str:
    """Where the login of ``source`` is, with the home folder as ``~``."""
    path = login_path(source)
    try:
        return f"~/{path.relative_to(Path.home()).as_posix()}"
    except ValueError:
        return str(path)


def allowed(source: str) -> bool:
    """Whether KT may read the login of ``source``."""
    return source in _trial.get() or source in _load()


def allow(source: str) -> None:
    """Remember that the user chose ``source``."""
    _check(source)
    _store({**_load(), source: _now()}, _withdrawn() - {source})


def model_chosen(provider: str) -> None:
    """Take a choice of a model of ``provider`` as the choice of the logins for it.

    A login the user withdrew stays unread until they choose it by name.
    """
    if not _model_choice_counts:
        return
    for source, name in SOURCES.items():
        if name != provider or not found(source):
            continue
        if not allowed(source) and source not in _withdrawn():
            allow(source)
            logger.info("A login is used, its model was chosen", source=source)


def withdraw(source: str) -> None:
    """Stop reading ``source``."""
    _check(source)
    kept = {name: date for name, date in _load().items() if name != source}
    _store(kept, _withdrawn() | {source})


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
    """A sentence for an error of ``provider`` when a login is there unread."""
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


def _withdrawn() -> set[str]:
    """The sources taken back; every one of them while the file is unreadable."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return set(data.get("withdrawn", ()))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, TypeError, AttributeError):
        return set(SOURCES)


def _store(answers: dict[str, str], withdrawn: set[str] = frozenset()) -> None:
    path = _file()
    data = {"version": 1, "allowed": answers, "withdrawn": sorted(withdrawn)}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, staging = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2)
            os.replace(staging, path)
        finally:
            Path(staging).unlink(missing_ok=True)
    except OSError as e:
        logger.warning("Login consents could not be saved", error=str(e))


def _in_use_before() -> list[str]:
    """Sources an install from before this question keeps: all of them once it has
    a session, else those of its default model."""
    if any_saved_session():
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


__all__ = [
    "CODEX_CLI",
    "GROK_CLI",
    "OPENCODE",
    "SOURCES",
    "allow",
    "allowed",
    "count_model_choices",
    "ensure_recorded",
    "found",
    "login_path",
    "model_chosen",
    "shown_path",
    "trial",
    "unread_hint",
    "withdraw",
]
