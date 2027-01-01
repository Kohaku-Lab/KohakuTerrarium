"""Crash-tolerant run records: what each creature was doing, per process boot.

``state["run:<agent>"]`` = {state, turn_id, started_at, last_beat, ended_at, boot_id,
boot_at, left_to_user?, cut_by?, stands?, failed?, service_failed?, paused?, owes_answer?,
failure_told?, answer_heard?, waits_with?}; ``state`` is
``started`` / ``active`` (beat every :data:`BEAT_INTERVAL` s) / ``idle`` / ``stopped``. It
is in the file with the events around it, that of a stopped creature at once, so the last
record survives a killed process. ``meta["lifecycle"]`` = {live, stop_reason, boot_id,
updated_at, hosted_at, left_alone?, owed?} is the session's own record; ``owed`` names the
process before this one until its creatures were told what became of their work, and
``left_alone`` says that nobody told that process to end. A graceful shutdown
:func:`freeze`\\ s the store before its creatures stop, so records keep what was happening
at shutdown rather than the teardown's ``idle`` / ``stopped``.
"""

import time
import uuid
from collections.abc import Callable, Mapping
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import REMOVED_KEY, runs_again
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

BOOT_ID = uuid.uuid4().hex[:16]
# When this process began.
BOOT_AT = time.time()
# The boots of the node processes that this process started.
_node_boots: set[str] = set()
# Those of them whose process has not ended.
_running_node_boots: set[str] = set()
# Identity of the hosting server (``port:<requested port>``); None outside
# a web server. Several servers can share one config dir and live list.
SERVER_KEY: str | None = None
BEAT_INTERVAL = 5.0
# What a new turn leaves in a run record: see :func:`set_paused`, :func:`set_first_task`.
FIRST_TASK = ("owes_answer", "failure_told", "answer_heard")
# The turn after which it waits for the word of others; its next turn ends that.
WAITS_WITH = "waits_with"
LASTING = ("paused", *FIRST_TASK)
RUN_PREFIX = "run:"
LIFECYCLE_KEY = "lifecycle"

STARTED = "started"
ACTIVE = "active"
IDLE = "idle"
STOPPED = "stopped"

STOP_USER = "user"
STOP_SHUTDOWN = "shutdown"
STOP_CRASH = "crash"
STOP_AWAY = "away"
# It ran when the server went down, and the server is bringing it back.
STOP_COMING = "coming"
# Another KT process has it open.
STOP_ELSEWHERE = "elsewhere"

_frozen: set[str] = set()
# Whether the program that kept this process went without a word.
_left_alone = False


def begin_boot() -> None:
    """Begin anew in a process whose last server has ended (the Android app)."""
    global BOOT_ID, BOOT_AT, _left_alone
    BOOT_ID, BOOT_AT, _left_alone = uuid.uuid4().hex[:16], time.time(), False
    _frozen.clear()


def leave_alone() -> None:
    """Note that this process ends because the program that kept it is gone, and that
    nobody told it to: it still closes its sessions, and no turn goes on by itself."""
    global _left_alone
    _left_alone = True


def is_left_alone() -> bool:
    return _left_alone


def new_node_boot() -> str:
    """A boot id for a node process of this one."""
    boot_id = uuid.uuid4().hex[:16]
    _node_boots.add(boot_id)
    _running_node_boots.add(boot_id)
    return boot_id


def end_node_boot(boot_id: str) -> None:
    """Note that the node process of ``boot_id`` runs no more."""
    _running_node_boots.discard(boot_id)


def is_this_boot(boot_id: Any) -> bool:
    """Whether ``boot_id`` is of this process or of a node process it started."""
    return boot_id == BOOT_ID or boot_id in _node_boots


def _store_key(store: Any) -> str:
    path = getattr(store, "path", None) or getattr(store, "_path", None)
    if path is None:
        return f"id:{id(store)}"
    try:
        return str(Path(path).resolve(strict=False)).lower()
    except (OSError, RuntimeError, ValueError):
        return str(path).lower()


def freeze(store: Any) -> None:
    """Stop this process from changing ``store``'s run records."""
    _frozen.add(_store_key(store))


def thaw(store: Any) -> None:
    """Let this process write ``store``'s run records again (a resume reopens it)."""
    _frozen.discard(_store_key(store))


def is_frozen(store: Any) -> bool:
    return bool(_frozen) and _store_key(store) in _frozen


def read_run(store: Any, agent: str) -> dict | None:
    try:
        value = store.state.get(f"{RUN_PREFIX}{agent}")
    except Exception:  # noqa: BLE001 - a missing or unreadable record is "none"
        return None
    return value if isinstance(value, dict) else None


def read_runs(store: Any, agents: list[str]) -> dict[str, dict | None]:
    return {name: read_run(store, name) for name in agents}


def write_run(
    store: Any,
    agent: str,
    state: str,
    *,
    turn_id: Any = None,
    failed: bool | None = None,
    service_failed: bool = False,
    now: float | None = None,
) -> dict | None:
    """Write ``agent``'s run record; returns it, or None while frozen.

    ``failed`` says whether the turn ended with an error, ``service_failed`` whether the
    service of its model gave it; without ``failed`` what is known of both is kept.
    """
    if is_frozen(store):
        return None
    return _write_run(
        store,
        agent,
        state,
        turn_id=turn_id,
        failed=failed,
        service_failed=service_failed,
        now=now,
    )


def _write_run(
    store: Any,
    agent: str,
    state: str,
    *,
    turn_id: Any = None,
    failed: bool | None = None,
    service_failed: bool = False,
    now: float | None = None,
) -> dict:
    now = time.time() if now is None else now
    prev = read_run(store, agent) or {}
    turn_started = state == STARTED
    record = {
        "state": state,
        "turn_id": turn_id if turn_started else prev.get("turn_id"),
        "started_at": now if turn_started else prev.get("started_at"),
        "last_beat": now,
        "ended_at": now if state in (IDLE, STOPPED) else None,
        "boot_id": BOOT_ID,
        "boot_at": BOOT_AT,
    }
    known = {"failed": failed, "service_failed": failed and service_failed}
    if failed is None:
        known = {} if turn_started else prev
    for name in ("failed", "service_failed"):
        if known.get(name):
            record[name] = True
    lasting = LASTING if turn_started else (*LASTING, WAITS_WITH)
    record.update({name: prev[name] for name in lasting if name in prev})
    store.state[f"{RUN_PREFIX}{agent}"] = record
    return record


def leave_to_user(store: Any, agent: str, cut_by: dict[str, Any] | None = None) -> None:
    """Note that the turn of ``agent`` that was cut off goes on only when asked to.

    ``cut_by`` = {id, at} names the restart that did it, if the user is to hear of it, with
    ``crashed`` when only the process of the creatures ended and ``unexpected`` when all of
    KT ended without being told to.
    The next turn starts a new record without the note.
    """
    if is_frozen(store):
        return
    record = read_run(store, agent) or {"state": IDLE}
    record.pop("cut_by", None)
    known = {"cut_by": cut_by} if cut_by else {}
    store.state[f"{RUN_PREFIX}{agent}"] = {**record, "left_to_user": True, **known}


def restart_of(lifecycle: Mapping[str, Any]) -> str:
    """The boot that ended while it ran a session; "" for a session that was stopped."""
    # A worker marks what ended with its process so once it is back.
    went_down = lifecycle.get("stop_reason") in (STOP_SHUTDOWN, STOP_CRASH)
    ran = lifecycle.get("live") or went_down
    return str(lifecycle.get("boot_id") or "") if ran else ""


def ended_in_order(lifecycle: Mapping[str, Any]) -> bool:
    """Whether whoever ran a session closed it as it ended, as for a restart; False after
    a crash, a power cut or an end by force."""
    return lifecycle.get("stop_reason") == STOP_SHUTDOWN


def told_to_end(lifecycle: Mapping[str, Any]) -> bool:
    """Whether whoever ran a session was told to end, and closed it. Only then does a turn
    that this cut off go on by itself."""
    return ended_in_order(lifecycle) and not lifecycle.get("left_alone")


def cut_off_in(record: Any, lifecycle: Mapping[str, Any]) -> dict[str, Any] | None:
    """What cut off the turn of a saved run ``record``: {id, at, noted}, ``crashed`` and
    ``unexpected`` as :func:`leave_to_user` notes them.

    ``noted`` when it is known to wait for the user; else whoever brings the session back
    decides that.
    """
    restart = restart_of(lifecycle)
    if not restart or not isinstance(record, dict):
        return None
    if noted := record.get("cut_by"):
        return {**noted, "noted": True}
    if not is_open(record) or record.get("left_to_user"):
        return None
    how = {} if told_to_end(lifecycle) else {"unexpected": True}
    return {"id": restart, "at": record.get("last_beat"), "noted": False, **how}


def leave_standing(store: Any, agent: str) -> None:
    """End the turn of ``agent`` that was cut off while it stood still for the user's answer.

    The next turn starts a new record without the note.
    """
    record = write_run(store, agent, IDLE)
    if record is not None:
        store.state[f"{RUN_PREFIX}{agent}"] = {**record, "stands": True}


def set_paused(store: Any, agent: str, paused: bool) -> None:
    """Note that ``agent`` takes no turns, or takes them again."""
    if not is_frozen(store):
        _set_paused(store, agent, paused)


def _set_paused(store: Any, agent: str, paused: bool) -> None:
    record = read_run(store, agent) or {}
    if bool(record.get("paused")) == paused:
        return
    store.state[f"{RUN_PREFIX}{agent}"] = {**record, "paused": paused}


def set_first_task(store: Any, agent: str, known: dict[str, Any]) -> None:
    """Note what :data:`FIRST_TASK` names of ``agent``: whether it owes the creature that
    spawned it an answer to its first task, whether that one was told that it got stuck,
    and whether it heard it on a channel; and with which turn it waits for others.
    """
    if not is_frozen(store):
        _set_first_task(store, agent, known)


def _set_first_task(store: Any, agent: str, known: dict[str, Any]) -> None:
    record = read_run(store, agent) or {"state": IDLE}
    told = {name: known[name] for name in (*FIRST_TASK, WAITS_WITH)}
    store.state[f"{RUN_PREFIX}{agent}"] = {**record, **told}


def is_open(record: Any) -> bool:
    """Whether a run record says that a turn is under way."""
    return isinstance(record, dict) and record.get("state") in (STARTED, ACTIVE)


def note_cut_off(store: Any, agent: str) -> bool:
    """Whether the turn of ``agent`` was cut off and nobody noted it; it is noted now."""
    record = read_run(store, agent)
    if classify(record) != "interrupted" or record.get("noted") or is_frozen(store):
        return False
    store.state[f"{RUN_PREFIX}{agent}"] = {**record, "noted": True}
    return True


def classify(record: dict | None, boot_id: str | None = None) -> str:
    """``idle`` | ``stopped`` | ``interrupted`` for a record left by an earlier boot.

    A turn still ``started`` / ``active`` under another boot never ended:
    the process went down mid-turn. No record means the creature never ran
    a turn, which resumes like ``idle``.
    """
    if not record:
        return IDLE
    state = record.get("state")
    if state == STOPPED:
        return STOPPED
    if is_open(record) and record.get("boot_id") != (boot_id or BOOT_ID):
        return "interrupted"
    return IDLE


def read_lifecycle(store_or_meta: Any) -> dict:
    meta = getattr(store_or_meta, "meta", store_or_meta)
    try:
        value = meta.get(LIFECYCLE_KEY)
    except Exception:  # noqa: BLE001
        return {}
    return value if isinstance(value, dict) else {}


def set_lifecycle(store: Any, *, live: bool, stop_reason: str | None = None) -> dict:
    """Write the lifecycle record; ``hosted_at`` is when this boot began hosting."""
    if live:
        runs_again(store.meta)
    now = time.time()
    prev = read_lifecycle(store)
    same_boot = prev.get("boot_id") == BOOT_ID and prev.get("hosted_at")
    owed = prev.get("owed")
    if not same_boot and prev.get("hosted_at") and not owed:
        shut = prev.get("stop_reason") == STOP_SHUTDOWN
        owed = {
            "hosted_at": prev["hosted_at"],
            "shutdown_at": prev.get("updated_at") if shut else None,
        }
    record = {
        "live": bool(live),
        "stop_reason": stop_reason,
        "boot_id": BOOT_ID,
        "updated_at": now,
        "hosted_at": prev["hosted_at"] if same_boot else now,
        **(
            {"left_alone": True} if stop_reason == STOP_SHUTDOWN and _left_alone else {}
        ),
        **({"owed": owed} if owed else {}),
    }
    store.meta[LIFECYCLE_KEY] = record
    return record


def settle_owed(store: Any) -> None:
    """The creatures know, or will be told, what the process before this one left."""
    record = read_lifecycle(store)
    if record.pop("owed", None):
        store.meta[LIFECYCLE_KEY] = record


def _running_boots() -> set[str]:
    return {BOOT_ID, *_running_node_boots}


def stop_reason(lifecycle: dict, boot_id: str | None = None) -> str | None:
    """Why a session is not running now: ``user`` / ``shutdown`` / ``crash`` / None (live).

    It is live in the boot ``boot_id``, else in this process or a node process of it.
    """
    if not lifecycle:
        return None
    if not lifecycle.get("live"):
        return lifecycle.get("stop_reason") or STOP_USER
    if ended_in_order(lifecycle):
        return STOP_SHUTDOWN if told_to_end(lifecycle) else STOP_CRASH
    if lifecycle.get("boot_id") not in ({boot_id} if boot_id else _running_boots()):
        return STOP_CRASH
    return None


# What tells of a row, or in the metadata of a session, that it does not run any more.
_OVER = ("merged_into", "resume_successor", "removed_from", REMOVED_KEY)


def saved_stop_reason(row: Mapping[str, Any]) -> str | None:
    """:func:`stop_reason` for a listed session (``lifecycle``, ``status``, ``node_id``).

    One last known to run on another machine is ``away``: only that machine can
    tell what became of it. One that went into another session ended there, and one
    whose last creature was removed is over, whatever its machine tells.
    """
    if any(row.get(key) for key in _OVER):
        return STOP_USER
    lifecycle = row.get("lifecycle") or {}
    reason = stop_reason(lifecycle)
    of_worker = row.get("node_id") not in (None, "", "_host")
    if reason != STOP_CRASH or not lifecycle.get("live") or not of_worker:
        return reason
    return STOP_USER if row.get("status") == "completed" else STOP_AWAY


def mark_shutdown(store: Any) -> None:
    """Record a graceful server shutdown and freeze the run records (requires blocking)."""
    try:
        if read_lifecycle(store).get("live"):
            set_lifecycle(store, live=True, stop_reason=STOP_SHUTDOWN)
    except Exception as exc:  # noqa: BLE001 - shutdown must continue
        logger.warning("lifecycle shutdown mark failed", error=str(exc))
    freeze(store)


def clear_stopped(store: Any, agent: str) -> dict | None:
    """Turn ``agent``'s ``stopped`` record back to ``idle``; a start ends a pause too."""
    return None if is_frozen(store) else _clear_stopped(store, agent)


def _clear_stopped(store: Any, agent: str) -> dict | None:
    _set_paused(store, agent, False)
    if (read_run(store, agent) or {}).get("state") != STOPPED:
        return None
    return _write_run(store, agent, IDLE)


def _at_once(store: Any, write: Callable[..., Any], *args: Any) -> Any:
    """Have what the user did to a creature in the file when this returns."""
    with getattr(store, "at_once", nullcontext)():
        return write(store, *args)


class RunTracker:
    """Per-agent writer used by the session output sink.

    ``turn_started`` / ``turn_ended`` bracket a turn, ``touch`` is called on
    every recorded event and writes an ``active`` beat at most every
    :data:`BEAT_INTERVAL` seconds while a turn is open, ``stopped`` marks a
    stopped creature. ``submit`` runs the write (the store's affinity thread). What was
    told before :func:`freeze` is written also when its turn there comes later.
    """

    def __init__(self, store: Any, agent: str, submit) -> None:
        self._store = store
        self._agent = agent
        self._submit = submit
        self._in_turn = False
        self._failed = False
        self._service_failed = False
        self._last_beat = 0.0

    def rebind(self, store: Any, agent: str) -> None:
        """Write later records to ``store`` as ``agent``'s."""
        self._store = store
        self._agent = agent

    def _tell(self, write: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        if not is_frozen(self._store):
            self._submit(write, *args, **kwargs)

    def _write(self, state: str, **kwargs: Any) -> None:
        self._tell(_write_run, self._store, self._agent, state, **kwargs)

    def turn_started(self, turn_id: Any = None) -> None:
        self._in_turn = True
        self._failed = False
        self._service_failed = False
        self._last_beat = time.monotonic()
        self._write(STARTED, turn_id=turn_id)

    def touch(self) -> None:
        if not self._in_turn:
            return
        now = time.monotonic()
        if now - self._last_beat < BEAT_INTERVAL:
            return
        self._last_beat = now
        self._write(ACTIVE)

    def turn_failed(self, by_service: bool = False) -> None:
        """An error came up in the open turn, ``by_service`` when its model's service gave it."""
        self._failed = self._in_turn
        self._service_failed = self._in_turn and by_service

    def turn_ended(self) -> None:
        self._in_turn = False
        self._write(IDLE, failed=self._failed, service_failed=self._service_failed)

    def stopped(self) -> None:
        self._in_turn = False
        self._tell(_at_once, self._store, _write_run, self._agent, STOPPED)

    def paused(self, paused: bool) -> None:
        self._tell(_at_once, self._store, _set_paused, self._agent, paused)

    def first_task(self, known: dict[str, Any]) -> None:
        self._tell(_set_first_task, self._store, self._agent, known)

    def started(self) -> None:
        """The creature runs again: it no longer counts as stopped."""
        self._tell(_at_once, self._store, _clear_stopped, self._agent)
