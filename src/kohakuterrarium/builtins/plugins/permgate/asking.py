"""Whether permgate asks at all: one choice for the whole KT.

``approvals.json`` in the config directory holds it. The creatures of an
ordinary account answer to a file of that account first, so its "never ask
again" is about its own creatures only. On a worker of a laboratory what the
host said holds instead.
"""

import json
import os
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.terrarium.creature.host_resources import (
    engine_of,
    host_resources_allowed,
)
from kohakuterrarium.terrarium.creature.host_settings import settings_of_host
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# what a file can say: settled by KT for a new install, chosen by the user, or
# left to the options of each permgate
DEFAULT, ASK, FREE, OWN = "default", "ask", "free", "own"

# in the values of an answer that nobody gave: an earlier one counts for this too
LET_THROUGH = "let_through"
# the answer that ends all asking, and what the id of every question begins with
NEVER_ASK = "never_ask"
EVENT_PREFIX = "permgate_"
_NAME = "approvals.json"
# questions on screen: event id -> (whether it still needs an answer, its output router)
_open: dict[str, tuple[Callable[[], bool], Any]] = {}


def host_file() -> Path:
    """The choice of whoever runs this KT."""
    return config_path() / _NAME


def file_for(source: Any) -> Path | None:
    """The file that a user of the creature behind ``source`` may change."""
    if host_resources_allowed(source):
        return host_file()
    sessions = engine_of(source).session_dir
    return account_file(sessions) if sessions else None


def account_file(session_dir: str | Path) -> Path:
    """The choice of the account whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / _NAME


def is_never_again(event_id: Any, action: Any) -> bool:
    """Whether an answer to the question ``event_id`` ends all asking."""
    return action == NEVER_ASK and str(event_id).startswith(EVENT_PREFIX)


def load(file: Path) -> str:
    """The stored choice, or an empty string when there is none."""
    try:
        return str(json.loads(file.read_text(encoding="utf-8"))["choice"])
    except FileNotFoundError:
        return ""
    except (OSError, ValueError, KeyError, TypeError) as e:
        logger.warning("The choice about approvals is unreadable", error=str(e))
        return ""


def save(file: Path, choice: str) -> None:
    """Store ``choice``."""
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"choice": choice}, stream)
        replace_file(staging, file)
    finally:
        Path(staging).unlink(missing_ok=True)


def is_off(file: Path | None) -> bool:
    """Whether creatures that answer to ``file`` work without asking."""
    own = load(file) if file is not None else ""
    return (own or load(host_file())) == FREE


def never_asks(source: Any) -> bool:
    """Whether the creature behind ``source`` works without asking."""
    told = settings_of_host(source)
    return is_off(file_for(source)) if told is None else told.never_asks


def never_ask_again(source: Any, file: Path) -> None:
    """The user said so on a question of the creature behind ``source``.

    The host of a laboratory hears that answer itself.
    """
    if (told := settings_of_host(source)) is None:
        turn_off(file)
        return
    engine_of(source).settings_of_host = replace(told, never_asks=True)
    let_through()


def ask_again(source: Any) -> None:
    """Somebody switched the permgate of the creature behind ``source`` on."""
    if (told := settings_of_host(source)) is None:
        turned_on_by_hand(file_for(source))
        return
    if told.never_asks:
        engine = engine_of(source)
        engine.settings_of_host = replace(told, never_asks=False)
        engine.host_link.ask_again()


def turn_off(file: Path) -> None:
    """Never ask again, and let through what is being asked right now."""
    save(file, FREE)
    let_through()


def let_through() -> None:
    """Allow what is being asked in this process and needs no answer any more."""
    for event_id, (still_asks, router) in list(_open.items()):
        if not still_asks():
            router.submit_reply(
                UIReply(
                    event_id=event_id,
                    action_id="allow_once",
                    values={LET_THROUGH: True},
                    timestamp=time.time(),
                )
            )


def turned_on_by_hand(file: Path | None) -> None:
    """Somebody switched one permgate on: gates that are on ask again."""
    if file is not None and is_off(file):
        save(file, OWN)


@contextmanager
def on_screen(
    event_id: str, still_asks: Callable[[], bool], router: Any
) -> Iterator[None]:
    """A question that :func:`let_through` answers once ``still_asks`` is false."""
    _open[event_id] = (still_asks, router)
    try:
        yield
    finally:
        _open.pop(event_id, None)


__all__ = [
    "ASK",
    "DEFAULT",
    "EVENT_PREFIX",
    "FREE",
    "LET_THROUGH",
    "NEVER_ASK",
    "OWN",
    "account_file",
    "ask_again",
    "file_for",
    "host_file",
    "is_never_again",
    "is_off",
    "let_through",
    "load",
    "never_ask_again",
    "never_asks",
    "on_screen",
    "save",
    "turn_off",
    "turned_on_by_hand",
]
