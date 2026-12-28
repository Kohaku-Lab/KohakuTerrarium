"""Bring a resumed session back to what each creature was doing.

:func:`read_left_open` reads the run records, the jobs the restart killed, what was
typed and what others sent and waited for a turn, before resume starts
anything; :func:`apply_run_classes` then stops the creatures that were stopped and
tells the others what happened to their turn, jobs and messages: at once when
asked (boot restore), else with whatever their model reads next.
"""

import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.session.job_reaper as job_reaper
import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.session.typed_inputs as typed_inputs
import kohakuterrarium.session.unread_mail as unread_mail
from kohakuterrarium.core.agent.turn.inbound import INBOUND_EVENT
from kohakuterrarium.core.events import LATER
from kohakuterrarium.core.slips.saved import saved_rows
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import normalize_content_parts
from kohakuterrarium.modules.output.questions.model import named
from kohakuterrarium.session.history.inbound import JOBS_LOST
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.input_ops import put_back
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.terrarium.creature.host import CutOff
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.spawn.cut_off import go_up, tell_creator
from kohakuterrarium.terrarium.wiring.wiring import install_output_wiring_resolver
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

INTERRUPTED = "interrupted"
ASK = "ask"
# Cut off mid-turn too, but it goes on only when the user says so.
LEFT_TO_USER = "left_to_user"
CONTINUE_NUDGE = (
    "[KT, which runs you, restarted in the middle of your last turn, so "
    "that turn was cut off. Pick up where you left off and keep working on the "
    "task.]"
)
# What a creature is told that goes on after the slip about what it lost.
GO_ON = "[KT, which runs you, restarted. Go on with what is still open.]"
# The events that open a turn.
_OPENERS = frozenset({INBOUND_EVENT, "user_input"})
_CALLS = frozenset({"tool_call", "subagent_call"})
# Where an event has the words of others that a creature was given.
_READ_IN = {INBOUND_EVENT: "content", "slip": "slip_text"}
# These say that a turn is under way.
_OPENS = _OPENERS | {"processing_start", "assistant_round_start"}
# After an answer of the model, these say that its turn went on or was over.
_GOES_ON = frozenset(
    {
        *_CALLS,
        *_OPENS,
        "processing_end",
        "user_input_injected",
        "tool_result",
        "subagent_result",
        "background_result",
    }
)


def read_run_classes(path: str | Path, *, of_boot: str = "") -> dict[str, str]:
    """``agent → idle | stopped | interrupted | left_to_user`` from a session file (requires blocking).

    With ``of_boot`` only the turns of that boot count.
    """
    with _reading(path) as store:
        return _classes(store, of_boot)


@contextmanager
def _reading(path: str | Path) -> Iterator[SessionStore]:
    store = SessionStore.open_readonly(Path(path))
    try:
        yield store
    finally:
        store.close(update_status=False)


def _agents(store: SessionStore) -> list[str]:
    return list(store.meta.get("agents") or [])


def _classes(store: SessionStore, of_boot: str = "") -> dict[str, str]:
    agents = _agents(store)
    runs = run_state.read_runs(store, agents)
    shut = run_state.read_lifecycle(store).get("stop_reason")
    opened = {name for name in agents if _is_unnoted(store, name, runs[name])}
    return {
        name: _class_of(record, shut == run_state.STOP_SHUTDOWN, name in opened)
        for name, record in runs.items()
        if not of_boot or name in opened or (record or {}).get("boot_id") == of_boot
    }


def _is_unnoted(store: SessionStore, agent: str, record: dict | None) -> bool:
    """Whether a turn of ``agent`` was cut off that its run ``record`` does not know yet."""
    if record is not None and "state" not in record:
        # Another machine ends that turn.
        return False
    for event in store.iter_events_reversed(agent):
        if event.get("type") == "processing_end":
            return False
        if event.get("type") in _OPENS:
            since, _ = _last_hosted(store, agent)
            known = max(since or 0.0, (record or {}).get("ended_at") or 0.0)
            return since is not None and float(event.get("ts") or 0) >= known
    return False


def _class_of(record: dict | None, was_shut: bool, opened: bool) -> str:
    """``was_shut``: whoever hosted the session went down, in this boot or before;
    ``opened``: a turn began that the record does not know."""
    found = run_state.classify(record)
    if opened and found == run_state.IDLE:
        return INTERRUPTED
    if was_shut and run_state.is_open(record):
        found = INTERRUPTED
    left = found == INTERRUPTED and record.get("left_to_user")
    return LEFT_TO_USER if left else found


def read_last_run(path: str | Path) -> dict[str, Any]:
    """What :func:`apply_run_classes` needs of a session file (requires blocking).

    Empty when it cannot be read: every creature then resumes as it is.
    """
    try:
        return read_whole_run(path)
    except Exception as exc:  # noqa: BLE001 - the session resumes without it
        logger.warning("run records unreadable", path=str(path), error=str(exc))
        return {"classes": {}}


def read_whole_run(path: str | Path) -> dict[str, Any]:
    """:func:`read_last_run` that raises when the file cannot be read."""
    restart = read_restart(path)
    row = live_sessions().get(path) if restart else None
    crashed = bool(row and row.get("crashed") == restart)
    return {
        **read_left_open(path),
        "restart": restart,
        "crashed": crashed,
        "unexpected": bool(restart) and not crashed and not left_in_order(path),
    }


def read_left_open(path: str | Path, *, jobs: bool = True) -> dict[str, dict]:
    """What the creatures of a session file were at when it last ran: ``classes``,
    ``inputs``, ``mail``, ``words`` and, with ``jobs``, those it killed.

    The words are those of the turns cut off, whose creatures alone need them. Reads the
    file once, from its end (requires blocking).
    """
    with _reading(path) as store:
        classes = _classes(store)
        mail = _of_each_agent(store, unread_mail.left_unread)
        cut_off = {
            name
            for name, found in classes.items()
            if found in (INTERRUPTED, LEFT_TO_USER)
        }
        found = {
            "classes": classes,
            "inputs": _of_each_agent(store, typed_inputs.left_waiting),
            "mail": mail,
            "words": _words(store, mail, cut_off),
        }
        return {**found, "jobs": _of_each_agent(store, _killed)} if jobs else found


def read_restart(path: str | Path) -> str:
    """The boot that ended while it ran the session of a file, "" when it was stopped
    before (requires blocking)."""
    meta = read_session_meta(path, keys=(run_state.LIFECYCLE_KEY,))
    return run_state.restart_of(run_state.read_lifecycle(meta))


def left_in_order(path: str | Path) -> bool:
    """Whether the process that ran the session of a file last was told to end, and
    closed it.

    Only then does a turn it cut off go on by itself: whoever ended it by force may have
    wanted to stop just that turn. Requires blocking.
    """
    meta = read_session_meta(path, keys=(run_state.LIFECYCLE_KEY,))
    return run_state.told_to_end(run_state.read_lifecycle(meta))


def read_killed_jobs(path: str | Path) -> dict[str, list[dict]]:
    """``agent → jobs the last boot left unfinished`` from a session file (requires blocking).

    Only jobs started after a server began hosting the session count, or, when a
    terminal had it last, after that one began.
    """
    with _reading(path) as store:
        return _of_each_agent(store, _killed)


def _killed(store: SessionStore, agent: str) -> list[dict]:
    since, shutdown_at = _last_hosted(store, agent)
    if since is None:
        return []
    return job_reaper.killed_jobs(store, agent, float(since), shutdown_at)


def _last_hosted(store: SessionStore, agent: str) -> tuple[float | None, float | None]:
    """When the last process that ran ``agent`` began, and when it was shut down.

    It is the one before when the last one ended before it had told its creatures.
    """
    lifecycle = run_state.read_lifecycle(store)
    if owed := lifecycle.get("owed"):
        return owed["hosted_at"], owed["shutdown_at"]
    record = run_state.read_run(store, agent) or {}
    hosted_at, ended_at = lifecycle.get("hosted_at"), lifecycle.get("updated_at") or 0
    in_terminal = not lifecycle.get("live") or lifecycle.get("stop_reason")
    if not hosted_at or (in_terminal and (record.get("started_at") or 0) > ended_at):
        return record.get("boot_at") or record.get("started_at"), None
    shut = lifecycle.get("stop_reason") == run_state.STOP_SHUTDOWN
    return hosted_at, ended_at if shut else None


def read_waiting_inputs(path: str | Path) -> dict[str, list[dict]]:
    """``agent → inputs the last boot took and gave to no turn`` (requires blocking)."""
    with _reading(path) as store:
        return _of_each_agent(store, typed_inputs.left_waiting)


def _words(
    store: SessionStore, mail: Mapping[str, list[dict]], agents: set[str]
) -> dict[str, dict[str, Any]]:
    """``agent → {said, received}`` of those of ``agents`` whose turn was cut off after its
    last whole answer.

    ``received`` tells whether another creature was given it; ``mail`` is what waits.
    """
    found = {name: _last_words(store, mail, name) for name in sorted(agents)}
    return {name: said for name, said in found.items() if said}


def _last_words(
    store: SessionStore, mail: Mapping[str, list[dict]], agent: str
) -> dict[str, Any] | None:
    said, at = None, 0.0
    for event in store.iter_events_reversed(agent):
        kind = event.get("type")
        if said is None and kind == "assistant_message":
            message = event.get("message") or {}
            if message.get("tool_calls") or message.get("metadata"):
                return None
            content = message.get("content") or ""
            said = render_content_text(normalize_content_parts(content) or "").strip()
            at = float(event.get("ts") or 0)
        elif said is not None and kind == "assistant_round_start":
            received = _is_received(store, mail, agent, said, at)
            return {"said": said, "received": received}
        elif kind in (_CALLS if said is not None else _GOES_ON):
            return None
    return None


def _is_received(
    store: SessionStore,
    mail: Mapping[str, list[dict]],
    agent: str,
    said: str,
    at: float,
) -> bool:
    """Whether another creature has got what ``agent`` said ``at`` that time."""
    for other in _agents(store):
        if other == agent:
            continue
        waiting = [one["text"] for one in mail.get(other, ())]
        # Its mail went into a slip if KT ended once more before it read that.
        waiting += [str(row.get("slip_text")) for row in saved_rows(store, other)]
        if any(said in text for text in waiting):
            return True
        for event in store.iter_events_reversed(other, jobs=False):
            if float(event.get("ts") or 0) < at:
                break
            text = event.get(_READ_IN.get(event.get("type"), ""))
            if said in str(text or ""):
                return True
    return False


def _of_each_agent(
    store: SessionStore, read: Callable[[Any, str], Any]
) -> dict[str, Any]:
    found = {agent: read(store, agent) for agent in _agents(store)}
    return {agent: rows for agent, rows in found.items() if rows}


def lost_text(
    interrupted: bool, jobs: list[dict], mail: list[dict] = (), asks: str = ""
) -> str:
    """What a restored creature reads about its cut-off turn, killed jobs and unread mail.

    ``asks`` names the question to the user that it still waits for.
    """
    lead = (
        "KT, which runs you, restarted in the middle of your last turn, so "
        "that turn was cut off."
        if interrupted
        else "KT, which runs you, restarted."
    )
    parts = []
    if jobs:
        parts.append(
            "These jobs you started were killed and did not finish; their "
            f"results are lost:\n{job_reaper.describe(jobs)}\n"
            "Rerun any you still need, or carry on without them."
        )
    if mail:
        texts = "\n".join(one["text"] for one in mail)
        parts.append(
            f"These messages had come and you had not read them:\n{texts}\n"
            "Nobody waits for your answer to them any more: send one where it is due."
        )
    if asks:
        parts.append(f"Your question {asks} is still open.")
    return f"[{lead} " + "\n".join(parts) + "]"


def _still_asks(creature: Any, jobs: list[dict]) -> str:
    """The question ``creature`` stood still for when the server went, if it did."""
    if not any(job["name"] == ASK for job in jobs):
        return ""
    questions = creature.agent.output_router.widgets.questions.own()
    return named(questions[-1].id, questions[-1].spec) if questions else ""


def _is_of_a_drive(store: Any, agent: str) -> bool:
    """Whether a Drive opened the last turn of ``agent``, alone or with what was read
    beside it: it is delivered again by itself."""
    began = False
    for event in store.iter_events_reversed(agent, jobs=False):
        kind = event.get("type")
        if began and kind in ("processing_start", "processing_end"):
            return False
        if kind == "processing_start":
            began = True
        elif began and kind in _OPENERS:
            if str(event.get("event_type")).startswith("drive_"):
                return True
    return False


async def _tell(
    creature: Any, store: Any, text: str, jobs: list[dict], mail: list[dict]
) -> None:
    """Have ``creature`` read ``text`` with whatever it reads next, if it lost something."""
    if not (jobs or mail):
        return
    told = {
        job_reaper.TOLD_JOBS: [job["job_id"] for job in jobs],
        unread_mail.TOLD_MAIL: [one["id"] for one in mail],
    }
    creature.agent.add_slip(
        text, source=JOBS_LOST, lasting=True, any_branch=True, meta=told
    )
    if store is not None:
        await store.run(_mark_told, store, record_key(creature), jobs, mail)


def _mark_told(store: Any, agent: str, jobs: list[dict], mail: list[dict]) -> None:
    job_reaper.mark_reaped(store, agent, [job["job_id"] for job in jobs])
    unread_mail.settle(store, agent, {one["id"] for one in mail})


def _cut_by(
    record: dict | None, verdict: str, restart: str, how: dict[str, bool]
) -> dict[str, Any] | None:
    """The restart, {id, at}, for whose cut-off turn the user is to be asked, if any;
    with what is true of ``how``, ``crashed`` and ``unexpected`` as
    :func:`apply_run_classes` has them.

    One that was left to the user before counts only when it did then, and for the
    restart of that time, also when it only had something to read, and whoever closed the
    session since and opened it again.
    """
    known = (record or {}).get("cut_by")
    if verdict == LEFT_TO_USER or (known and verdict == run_state.IDLE):
        return known
    if not restart:
        return None
    at = (record or {}).get("last_beat") or time.time()
    return {"id": restart, "at": at, **{key: True for key in how if how[key]}}


async def apply_run_classes(
    engine: Any,
    session_id: str,
    classes: dict[str, str],
    *,
    nudge: bool,
    jobs: dict[str, list[dict]] | None = None,
    inputs: dict[str, list[dict]] | None = None,
    mail: dict[str, list[dict]] | None = None,
    words: dict[str, dict[str, Any]] | None = None,
    restart: str = "",
    crashed: bool = False,
    unexpected: bool = False,
    send_inputs: bool = True,
) -> dict[str, Any]:
    """Stop the stopped creatures of ``session_id``; with ``nudge``, wake the rest that need it.

    A creature hears of the jobs (``jobs``) the restart killed and of what others had
    sent it (``mail``) with the next thing it reads, once, however often KT restarts until
    then. With ``nudge``, and when it is paused, that comes by itself, and so does the word
    that its turn was cut off; else it waits until the user writes or has the creature go
    on. No such word goes to one that only stood still for the user's answer, which starts
    its next turn, whose Drive gives it the work again, or whose last answer was whole:
    that one goes to its receivers. Channel messages for later are read in time again with
    ``nudge``, else with the next turn. ``inputs`` are given to their creatures either way;
    without ``send_inputs``, or in a stopped creature, they wait for the user to send them.
    A creature whose last turn failed, or that asked and stood
    still, is still told so. The creator of one whose first task stands still is told
    with whatever it reads next, and so is that of one that waited for the word of another
    who will not write any more; with ``nudge`` that starts its turn. ``restart`` is the boot that ended while it ran the
    session: what it cut off and nobody goes on with waits for the user, by its name.
    ``crashed``: only the process of the creatures ended, and its server went on;
    ``unexpected``: all of KT ended, and nobody had told it to.
    """
    stopped: list[str] = []
    interrupted: list[str] = []
    killed: dict[str, list[dict]] = {}
    jobs = jobs or {}
    if engine is None:
        return {"stopped": stopped, "interrupted": interrupted, "killed": killed}
    store = getattr(engine, "_session_stores", {}).get(session_id)
    graph = next((g for g in engine.list_graphs() if g.graph_id == session_id), None)
    for creature_id in list(graph.creature_ids if graph else ()):
        creature = engine.get_creature(creature_id)
        key = record_key(creature)
        verdict = classes.get(key, run_state.IDLE)
        waiting = (inputs or {}).get(key, [])
        lost = jobs.get(key, [])
        unread = (mail or {}).get(key, [])
        if store is not None and mail is not None:
            ids = {one["id"] for one in unread}
            await store.run(unread_mail.forget_read, store, key, ids)
        # What is for later waits again since the session was opened.
        unread = [one for one in unread if not one.get(LATER)]
        if verdict == run_state.STOPPED:
            await _tell(creature, store, lost_text(False, lost, unread), lost, unread)
            await engine.stop(creature_id)
            stopped.append(creature.name)
            await put_back(creature, waiting, send=False)
            continue
        cut_off = verdict in (INTERRUPTED, LEFT_TO_USER)
        record = await store.run(run_state.read_run, store, key) if store else None
        asks = _still_asks(creature, lost)
        # The user answered what it stood still for; the answer starts its next turn.
        answered = any(one.get("waited_for") for one in waiting)
        if asks or answered:
            lost = [job for job in lost if job["name"] != ASK]
            if asks and not (lost or unread) and store is not None:
                await store.run(run_state.leave_standing, store, key)
            cut_off = cut_off and bool(lost or unread)
        # All that was cut off is the end of its turn: nothing is left to go on with.
        last = (words or {}).get(key)
        if cut_off and store is not None and last and not lost:
            if not last["received"]:
                await creature.agent.hand_on(last["said"])
            await store.run(run_state.write_run, store, key, run_state.IDLE)
            cut_off = False
        if record:
            creature.recall_turn(record, bool(asks or record.get("stands")))
        if cut_off:
            interrupted.append(creature.name)
        if lost:
            killed[creature.name] = [
                {"job_id": job["job_id"], "kind": job["kind"], "name": job["name"]}
                for job in lost
            ]
        if nudge:
            creature.agent.reads_later.go_on()
        text = lost_text(cut_off, lost, unread, asks)
        await _tell(creature, store, text, lost, unread)
        slip = creature.agent.waiting_slip(JOBS_LOST, None)
        if cut_off or slip:
            shown = slip.text if slip else ""
            told = GO_ON if slip else CONTINUE_NUDGE
            creature.cut_off = CutOff(told, shown, crashed=crashed)
            drives = engine.drives if cut_off and store else None
            comes_back = None
            if drives and await store.run(_is_of_a_drive, store, key):
                comes_back = partial(drives.delivers_to, creature)
            if creature.paused or (nudge and verdict != LEFT_TO_USER):
                creature.go_on(unless=comes_back)
            else:
                how = {"crashed": crashed, "unexpected": unexpected}
                by = _cut_by(record, verdict, restart, how)
                did = bool(by.get("crashed")) if by else crashed
                stands = replace(creature.cut_off, restart=by, crashed=did)
                if store is not None:
                    await store.run(run_state.leave_to_user, store, key, by)
                if comes_back is None:
                    creature.stand_cut_off(stands)
                else:
                    tells = partial(go_up, engine, creature, True)
                    creature.stand_unless(stands, comes_back, tells)
        await put_back(creature, waiting, send=send_inputs)
    for creature_id in list(graph.creature_ids if graph else ()):
        creature = engine._creatures.get(creature_id)
        if creature is not None and creature.cut_off is not None:
            await tell_creator(engine, creature)
    await install_output_wiring_resolver(engine).take_up(session_id, by_itself=nudge)
    if store is not None:
        await store.run(run_state.settle_owed, store)
    return {"stopped": stopped, "interrupted": interrupted, "killed": killed}
