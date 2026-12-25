"""Bring a resumed session back to what each creature was doing.

:func:`read_run_classes` reads the run records, :func:`read_killed_jobs`
the jobs the restart killed, :func:`read_waiting_inputs` what was typed and
:func:`read_unread_mail` what others sent and waited for a turn, before resume starts
anything; :func:`apply_run_classes` then stops the creatures that were stopped and
tells the others what happened to their turn, jobs and messages: at once when
asked (boot restore), else with whatever their model reads next.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.session.job_reaper as job_reaper
import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.session.typed_inputs as typed_inputs
import kohakuterrarium.session.unread_mail as unread_mail
from kohakuterrarium.core.agent.turn.inbound import INBOUND_EVENT
from kohakuterrarium.modules.output.questions.model import named
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.input_ops import put_back
from kohakuterrarium.terrarium.creature.host import CutOff
from kohakuterrarium.terrarium.creature.naming import record_key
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
JOBS_LOST = "restart"
# The events that open a turn.
_OPENERS = frozenset({INBOUND_EVENT, "user_input"})


def read_run_classes(path: str | Path, *, of_boot: str = "") -> dict[str, str]:
    """``agent → idle | stopped | interrupted | left_to_user`` from a session file (requires blocking).

    With ``of_boot`` only the turns of that boot count.
    """
    store = SessionStore.open_readonly(Path(path))
    try:
        agents = list(store.meta.get("agents") or [])
        runs = run_state.read_runs(store, agents)
        shut = run_state.read_lifecycle(store).get("stop_reason")
    finally:
        store.close(update_status=False)
    return {
        name: _class_of(record, shut == run_state.STOP_SHUTDOWN)
        for name, record in runs.items()
        if not of_boot or (record or {}).get("boot_id") == of_boot
    }


def _class_of(record: dict | None, was_shut: bool) -> str:
    """``was_shut``: whoever hosted the session went down, in this boot or before."""
    found = run_state.classify(record)
    if was_shut and run_state.is_open(record):
        found = INTERRUPTED
    left = found == INTERRUPTED and record.get("left_to_user")
    return LEFT_TO_USER if left else found


def read_last_run(path: str | Path) -> dict[str, dict[str, Any]]:
    """What :func:`apply_run_classes` needs of a session file (requires blocking).

    Empty when it cannot be read: every creature then resumes as it is.
    """
    try:
        return read_whole_run(path)
    except Exception as exc:  # noqa: BLE001 - the session resumes without it
        logger.warning("run records unreadable", path=str(path), error=str(exc))
        return {"classes": {}}


def read_whole_run(path: str | Path) -> dict[str, dict[str, Any]]:
    """:func:`read_last_run` that raises when the file cannot be read."""
    return {
        "classes": read_run_classes(path),
        "jobs": read_killed_jobs(path),
        "inputs": read_waiting_inputs(path),
        "mail": read_unread_mail(path),
    }


def read_killed_jobs(path: str | Path) -> dict[str, list[dict]]:
    """``agent → jobs the last boot left unfinished`` from a session file (requires blocking).

    Only jobs started after a server began hosting the session count, or, when a
    terminal had it last, after that one began.
    """
    store = SessionStore.open_readonly(Path(path))
    try:
        agents = list(store.meta.get("agents") or [])
        out: dict[str, list[dict]] = {}
        for agent in agents:
            since, shutdown_at = _last_hosted(store, agent)
            if since is None:
                continue
            jobs = job_reaper.killed_jobs(store, agent, float(since), shutdown_at)
            if jobs:
                out[agent] = jobs
    finally:
        store.close(update_status=False)
    return out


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
    return _of_each_agent(path, typed_inputs.left_waiting)


def read_unread_mail(path: str | Path) -> dict[str, list[dict]]:
    """``agent → what others sent and no turn has taken`` (requires blocking)."""
    return _of_each_agent(path, unread_mail.left_unread)


def _of_each_agent(
    path: str | Path, read: Callable[[Any, str], list[dict]]
) -> dict[str, list[dict]]:
    store = SessionStore.open_readonly(Path(path))
    try:
        found = {agent: read(store, agent) for agent in store.meta.get("agents") or []}
    finally:
        store.close(update_status=False)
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
    """Whether a Drive opened the last turn of ``agent``: it is delivered again by itself."""
    began = False
    for event in store.iter_events_reversed(agent):
        if event.get("type") == "processing_start":
            began = True
        elif began and event.get("type") in _OPENERS:
            return str(event.get("event_type")).startswith("drive_")
    return False


async def _tell(
    creature: Any, store: Any, text: str, jobs: list[dict], mail: list[dict]
) -> None:
    """Have ``creature`` read ``text`` with whatever it reads next, if it lost something."""
    if not (jobs or mail):
        return
    creature.agent.add_slip(text, source=JOBS_LOST, lasting=True, any_branch=True)
    if store is not None:
        await store.run(_mark_told, store, record_key(creature), jobs, mail)


def _mark_told(store: Any, agent: str, jobs: list[dict], mail: list[dict]) -> None:
    job_reaper.mark_reaped(store, agent, [job["job_id"] for job in jobs])
    unread_mail.settle(store, agent, {one["id"] for one in mail})


async def apply_run_classes(
    engine: Any,
    session_id: str,
    classes: dict[str, str],
    *,
    nudge: bool,
    jobs: dict[str, list[dict]] | None = None,
    inputs: dict[str, list[dict]] | None = None,
    mail: dict[str, list[dict]] | None = None,
    send_inputs: bool = True,
) -> dict[str, Any]:
    """Stop the stopped creatures of ``session_id``; with ``nudge``, wake the rest that need it.

    A creature hears of the jobs (``jobs``) the restart killed and of what others had
    sent it (``mail``) with the next thing it reads, once, however often KT restarts until
    then. With ``nudge``, and when it is paused, that comes by itself, and so does the word
    that its turn was cut off; else it waits until the user writes or has the creature go
    on. No such word goes to one that only stood still for the user's answer, which starts
    its next turn, or whose Drive gives it the work again. ``inputs`` are given to their
    creatures either way; without ``send_inputs``, or in a stopped creature, they wait for
    the user to send them. A creature whose last turn failed, or that asked and stood
    still, is still told so.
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
        lost, unread = jobs.get(key, []), (mail or {}).get(key, [])
        if verdict == run_state.STOPPED:
            await _tell(creature, store, lost_text(False, lost, unread), lost, unread)
            await engine.stop(creature_id)
            stopped.append(creature.name)
            put_back(creature, waiting, send=False)
            continue
        cut_off = verdict in (INTERRUPTED, LEFT_TO_USER)
        record = await store.run(run_state.read_run, store, key) if store else None
        if asks := _still_asks(creature, lost):
            lost = [job for job in lost if job["name"] != ASK]
            if not (lost or unread) and store is not None:
                await store.run(run_state.leave_standing, store, key)
            cut_off = cut_off and bool(lost or unread)
        if record:
            creature.recall_turn(record, bool(asks or record.get("stands")))
        if cut_off:
            interrupted.append(creature.name)
        if lost:
            killed[creature.name] = [
                {"job_id": job["job_id"], "kind": job["kind"], "name": job["name"]}
                for job in lost
            ]
        text = lost_text(cut_off, lost, unread, asks)
        await _tell(creature, store, text, lost, unread)
        slip = creature.agent.waiting_slip(JOBS_LOST, None)
        if cut_off or slip:
            shown = slip.text if slip else ""
            creature.cut_off = CutOff(GO_ON if slip else CONTINUE_NUDGE, shown)
            if creature.paused or (nudge and verdict != LEFT_TO_USER):
                drives = engine.drives if cut_off and store else None
                if drives and await store.run(_is_of_a_drive, store, key):
                    creature.go_on(unless=partial(drives.delivers_to, creature))
                else:
                    creature.go_on()
            elif verdict == INTERRUPTED and store is not None:
                await store.run(run_state.leave_to_user, store, key)
        put_back(creature, waiting, send=send_inputs)
    if store is not None:
        await store.run(run_state.settle_owed, store)
    return {"stopped": stopped, "interrupted": interrupted, "killed": killed}
