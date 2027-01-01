"""Whether permgate asks at all: one choice for the whole KT.

``approvals.json`` in the config directory holds it. The creatures of an
ordinary account answer to a file of that account first, so its "never ask
again" is about its own creatures only. On a worker of a laboratory what the
host said holds instead. What the user chose for one creature (``own_word``) goes first.
A "never ask again" said on a question keeps what held before it, until something else
is chosen: ``go_back`` restores that.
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
from kohakuterrarium.core.host_resources import (
    engine_of,
    host_resources_allowed,
    settings_of_host,
)
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import read_all, replace_file
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# what a file can say: settled by KT for a new install, chosen by the user, or
# left to the options of each permgate
DEFAULT, ASK, FREE, OWN = "default", "ask", "free", "own"

# in the values of an answer that nobody gave: an earlier one counts for this too
LET_THROUGH = "let_through"
# whose creatures that answer is about: all of this KT, or those of one account
ALL, MINE = "all", "mine"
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


def reach_of(source: Any) -> str:
    """Whose creatures stop asking with that answer to one of the creature ``source``."""
    if (told := settings_of_host(source)) is not None:
        return ALL if told.for_all else MINE
    return reach_in(file_for(source))


def reach_in(file: Path | None) -> str:
    """Whose creatures answer to ``file``."""
    return ALL if file == host_file() else MINE


def is_never_again(event_id: Any, action: Any) -> bool:
    """Whether an answer to the question ``event_id`` ends all asking."""
    return action == NEVER_ASK and str(event_id).startswith(EVENT_PREFIX)


def load(file: Path) -> str:
    """The stored choice, or an empty string when there is none."""
    return _stored(file)[0]


def _stored(file: Path) -> tuple[str, str]:
    """The choice and the name of the decision that made it."""
    told = _read(file)
    return str(told.get("choice", "")), str(told.get("decision", ""))


def _read(file: Path) -> dict[str, Any]:
    try:
        told = json.loads(read_all(file, encoding="utf-8"))
        return {**told, "choice": told["choice"]}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as e:
        logger.warning("The choice about approvals is unreadable", error=str(e))
        return {}


def save(file: Path, choice: str) -> None:
    """Store ``choice`` as a decision of its own, also when it is the same again."""
    _write(file, {"choice": choice, "decision": uuid4().hex})


def _write(file: Path, told: dict[str, Any]) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, staging = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(told, stream)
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
    return never and not (word == ASK and _is_since(said_under, decision))


def _is_since(said_under: str, decision: str) -> bool:
    """Whether a word said under one decision is newer than another ``decision``: said
    under that very one, or under one that followed it and was taken back."""
    return said_under == decision or said_under.startswith(f"{decision}/")


def everyone_is_free(source: Any) -> bool:
    """Whether "never ask" was said for all, whatever this one creature does."""
    return _for_all(source)[0]


def say_for_one(source: Any, word: str) -> None:
    """The user has the creature behind ``source`` ask, or go ahead, by itself."""
    own_word.keep(source, word, _for_all(source)[1])
    let_through()


def never_ask_again(source: Any, file: Path, question: str) -> None:
    """The user said so on a ``question`` of the creature behind ``source``.

    The host of a laboratory hears that answer itself.
    """
    if (told := settings_of_host(source)) is None:
        end_with(file, question)
        return
    engine_of(source).settings_of_host = replace(
        told, never_asks=True, decision=_following(told.decision)
    )
    let_through()


def turn_off(file: Path) -> None:
    """Never ask again, and let through what is being asked right now."""
    save(file, FREE)
    let_through()


def end_with(file: Path, question: str) -> None:
    """Like :func:`turn_off`, said on ``question``, and kept so that it can be taken back."""
    told = _read(file)
    if told.get("question") != question:
        before = {key: told[key] for key in ("choice", "decision") if key in told}
        decision = _following(_in_force(file)[1])
        _write(
            file,
            {
                "choice": FREE,
                "decision": decision,
                "question": question,
                "before": before,
            },
        )
    let_through()


def _following(decision: str) -> str:
    """The name of a decision after which ``decision`` can hold again."""
    return f"{decision}/{uuid4().hex}"


def ended_with(file: Path | None) -> str:
    """The question on which the user said what ``file`` holds; empty for another choice."""
    return str(_read(file).get("question", "")) if file is not None else ""


def go_back(file: Path | None, question: str) -> bool:
    """Take back what was said on ``question``: what was asked before is asked again.
    False when something else was chosen since."""
    if not question or file is None or ended_with(file) != question:
        return False
    if before := _read(file).get("before"):
        _write(file, before)
    else:
        file.unlink(missing_ok=True)
    return True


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
    "ALL",
    "ASK",
    "DEFAULT",
    "EVENT_PREFIX",
    "FREE",
    "LET_THROUGH",
    "MINE",
    "NEVER_ASK",
    "OWN",
    "account_file",
    "decision_in",
    "end_with",
    "ended_with",
    "everyone_is_free",
    "file_for",
    "go_back",
    "host_file",
    "is_never_again",
    "is_off",
    "let_through",
    "load",
    "never_ask_again",
    "never_asks",
    "on_screen",
    "reach_in",
    "reach_of",
    "save",
    "say_for_one",
    "turn_off",
]
