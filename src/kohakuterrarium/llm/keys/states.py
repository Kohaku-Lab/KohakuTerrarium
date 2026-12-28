"""What is known of a key that was refused: that it rests, is spent or is wrong.

Every process of this computer reads and writes it in ``key-states.json``, which names a
key by its id and holds a mark of its text, so that a changed key begins anew.
"""

import hashlib
import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.llm.profiles.secret_store import ApiKey
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LIMITED, SPENT, WRONG = KINDS = ("limited", "spent", "wrong")
# After so long a key is asked again whose service named no time.
_ASKED_AGAIN_S = {LIMITED: 60.0, SPENT: 3600.0, WRONG: 24 * 3600.0}
_PATIENCE_S = 2.0

_file = ParsedFile(json.loads)
_changing = threading.Lock()
# Hears of each change here: the provider, the key, and its state or None.
_followers: list[Callable[[str, ApiKey, "KeyState | None"], None]] = []


@dataclass(frozen=True)
class KeyState:
    """Why a key is passed over, since ``at`` and until ``until``.

    ``told`` says that the service named that time; otherwise the key is only tried
    again then.
    """

    kind: str
    until: float
    at: float
    told: bool = False

    def to_dict(self) -> dict[str, Any]:
        """As pages and other machines get it: with the seconds left, not a time."""
        left = max(0.0, self.until - time.time())
        return {"kind": self.kind, "left_s": round(left, 1), "told": self.told}

    @classmethod
    def of_dict(cls, given: Any) -> "KeyState | None":
        if not isinstance(given, dict) or given.get("kind") not in KINDS:
            return None
        now, left = time.time(), given.get("left_s")
        if not isinstance(left, (int, float)):
            return None
        return cls(given["kind"], now + left, now, given.get("told") is True)


def states_path() -> Path:
    return config_path() / "key-states.json"


def follow(told: Callable[[str, ApiKey, KeyState | None], None]) -> None:
    """Call ``told`` with every state that is written or cleared in this process."""
    _followers.append(told)


def unfollow(told: Callable[[str, ApiKey, KeyState | None], None]) -> None:
    if told in _followers:
        _followers.remove(told)


def state_of(provider: str, key: ApiKey, now: float | None = None) -> KeyState | None:
    """Why ``key`` is passed over now; None for one that may be asked."""
    now = time.time() if now is None else now
    row = (_read().get(provider) or {}).get(key.id)
    if isinstance(row, dict) and row.get("mark") == _mark(key):
        try:
            found = KeyState(
                str(row["kind"]),
                float(row["until"]),
                float(row["at"]),
                bool(row["told"]),
            )
        except (KeyError, TypeError, ValueError):
            found = None
        if found is not None and found.until > now:
            return found
    known = key.known
    return known if known is not None and known.until > now else None


def note_refused(
    provider: str, key: ApiKey, kind: str, until: float | None = None
) -> KeyState | None:
    """Remember for everybody that ``key`` was refused (requires blocking)."""
    if not key.id:
        return None
    now = time.time()
    told = until is not None and until > now
    state = KeyState(kind, until if told else now + _ASKED_AGAIN_S[kind], now, told)
    _change(provider, key, state)
    logger.warning(
        "A key was refused", provider=provider, key_id=key.id, kind=kind, told=told
    )
    return state


def note_works(provider: str, key: ApiKey) -> None:
    """Forget what was held against ``key`` (requires blocking)."""
    if key.id in (_read().get(provider) or {}):
        _change(provider, key, None)


def forget(provider: str) -> None:
    """Forget all that is known of the keys of a provider (requires blocking)."""
    if provider in _read():
        _write(lambda states: states.pop(provider, None))


def _change(provider: str, key: ApiKey, state: KeyState | None) -> None:
    def change(states: dict[str, Any]) -> None:
        rows = dict(states.get(provider) or {})
        rows.pop(key.id, None)
        if state is not None:
            rows[key.id] = {
                "kind": state.kind,
                "until": state.until,
                "at": state.at,
                "told": state.told,
                "mark": _mark(key),
            }
        states[provider] = rows
        if not rows:
            del states[provider]

    _write(change)
    for told in list(_followers):
        told(provider, key, state)


def _mark(key: ApiKey) -> str:
    return hashlib.blake2b(key.secret.encode(), digest_size=8).hexdigest()


def _read() -> dict[str, dict[str, Any]]:
    try:
        found = _file.read(states_path())
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict):
        return {}
    return {name: rows for name, rows in found.items() if isinstance(rows, dict)}


def _write(change: Callable[[dict[str, Any]], Any]) -> None:
    """Change the file, one process after the other; what cannot be kept is not known."""
    path = states_path()
    lock = FileLock(path.with_suffix(".json.lock"))
    until = time.monotonic() + _PATIENCE_S
    with _changing:
        try:
            while True:
                try:
                    lock.acquire()
                    break
                except FileLockBusy:
                    if time.monotonic() >= until:
                        raise
                    time.sleep(0.01)
            try:
                states = _read()
                change(states)
                write_json(path, states)
            finally:
                lock.release()
        except (OSError, FileLockBusy) as exc:
            logger.warning("What is known of a key was not kept", error=str(exc))


__all__ = [
    "KINDS",
    "KeyState",
    "LIMITED",
    "SPENT",
    "WRONG",
    "follow",
    "forget",
    "note_refused",
    "note_works",
    "state_of",
    "states_path",
    "unfollow",
]
