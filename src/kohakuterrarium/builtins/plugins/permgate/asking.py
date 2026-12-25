"""Whether permgate asks at all: one choice for the whole KT.

``approvals.json`` in the config directory holds it. The creatures of an
ordinary account answer to a file of that account first, so its "never ask
again" is about its own creatures only. On a worker of a laboratory what the
host said holds instead. What the user chose for one creature (``own_word``) goes first.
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
from uuid import uuid4

import kohakuterrarium.builtins.plugins.permgate.own_word as own_word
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
    return _stored(file)[0]


def _stored(file: Path) -> tuple[str, str]:
    """The choice and the name of the decision that made it."""
    try:
        told = json.loads(file.read_text(encoding="utf-8"))
        return str(told["choice"]), str(told.get("decision", ""))
    except FileNotFoundError:
        return "", ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        logger.warning("The choice about approvals is unreadable", error=str(e))
        return "", ""


def save(file: Path, choice: str) -> None:
    """Store ``choice`` as a decision of its own, also when it is the same again."""
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"choice": choice, "decision": uuid4().hex}, stream)
        replace_file(staging, file)
    finally:
        Path(staging).unlink(missing_ok=True)


def is_off(file: Path | None) -> bool:
    """Whether creatures that answer to ``file`` work without asking."""
    return _in_force(file)[0] == FREE


def decision_in(file: Path | None) -> str:
    """The name of the decision that creatures which answer to ``file`` follow."""
    return _in_force(file)[1]


def _in_force(file: Path | None) -> tuple[str, str]:
    own = _stored(file) if file is not None else ("", "")
    return own if own[0] else _stored(host_file())


def _for_all(source: Any) -> tuple[bool, str]:
    """Whether "never ask" holds where ``source`` runs, and by which decision."""
    if (told := settings_of_host(source)) is not None:
        return told.never_asks, told.decision
    choice, decision = _in_force(file_for(source))
    return choice == FREE, decision


def never_asks(source: Any) -> bool:
    """Whether the creature behind ``source`` works without asking."""
    word, said_under = own_word.read(source)
    if word == FREE:
        return True
    never, decision = _for_all(source)
    return never and (word, said_under) != (ASK, decision)


def everyone_is_free(source: Any) -> bool:
    """Whether "never ask" was said for all, whatever this one creature does."""
    return _for_all(source)[0]


def say_for_one(source: Any, word: str) -> None:
    """The user has the creature behind ``source`` ask, or go ahead, by itself."""
    own_word.keep(source, word, _for_all(source)[1])
    let_through()


def never_ask_again(source: Any, file: Path) -> None:
    """The user said so on a question of the creature behind ``source``.

    The host of a laboratory hears that answer itself.
    """
    if (told := settings_of_host(source)) is None:
        turn_off(file)
        return
    engine_of(source).settings_of_host = replace(
        told, never_asks=True, decision=uuid4().hex
    )
    let_through()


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
    "decision_in",
    "everyone_is_free",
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
    "say_for_one",
    "turn_off",
]
