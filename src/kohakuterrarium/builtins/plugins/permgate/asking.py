"""Whether permgate asks at all: one choice for the whole KT.

``approvals.json`` in the config directory holds it. The creatures of an
ordinary account answer to a file of that account first, so its "never ask
again" is about its own creatures only.
"""

import json
import os
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.terrarium.creature.host_resources import (
    engine_of,
    host_resources_allowed,
)
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# what a file can say: settled by KT for a new install, chosen by the user, or
# left to the options of each permgate
DEFAULT, ASK, FREE, OWN = "default", "ask", "free", "own"

# in the values of an answer that nobody gave: an earlier one counts for this too
LET_THROUGH = "let_through"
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
    return Path(sessions).parent / _NAME if sessions else None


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
    "FREE",
    "LET_THROUGH",
    "OWN",
    "file_for",
    "host_file",
    "is_off",
    "let_through",
    "load",
    "on_screen",
    "save",
    "turn_off",
    "turned_on_by_hand",
]
