"""Bring a resumed session back to what each creature was doing.

:func:`read_run_classes` reads the run records, :func:`read_killed_jobs`
the jobs the restart killed and :func:`read_waiting_inputs` what was typed and
waited for a turn, before resume starts anything;
:func:`apply_run_classes` then stops the creatures that were stopped and tells
the ones cut off mid-turn or whose jobs were killed what happened: at once when
asked (boot restore), else with whatever their model reads next.
"""

from functools import partial
from pathlib import Path
from typing import Any

import kohakuterrarium.session.job_reaper as job_reaper
import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.session.typed_inputs as typed_inputs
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
# What a creature is told that goes on after the slip about its lost jobs.
JOBS_LOST_NUDGE = "[KT, which runs you, restarted. Go on with what is still open.]"
JOBS_LOST = "restart"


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
        return {
            "classes": read_run_classes(path),
            "jobs": read_killed_jobs(path),
            "inputs": read_waiting_inputs(path),
        }
    except Exception as exc:  # noqa: BLE001 - the session resumes without it
        logger.warning("run records unreadable", path=str(path), error=str(exc))
        return {"classes": {}}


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
    """When the last process that ran ``agent`` began, and when it was shut down."""
    lifecycle = run_state.read_lifecycle(store)
    record = run_state.read_run(store, agent) or {}
    hosted_at, ended_at = lifecycle.get("hosted_at"), lifecycle.get("updated_at") or 0
    in_terminal = not lifecycle.get("live") or lifecycle.get("stop_reason")
    if not hosted_at or (in_terminal and (record.get("started_at") or 0) > ended_at):
        return record.get("boot_at") or record.get("started_at"), None
    shut = lifecycle.get("stop_reason") == run_state.STOP_SHUTDOWN
    return hosted_at, ended_at if shut else None


def read_waiting_inputs(path: str | Path) -> dict[str, list[dict]]:
    """``agent → inputs the last boot took and gave to no turn`` (requires blocking)."""
    store = SessionStore.open_readonly(Path(path))
    try:
        found = {
            agent: typed_inputs.left_waiting(store, agent)
            for agent in store.meta.get("agents") or []
        }
    finally:
        store.close(update_status=False)
    return {agent: inputs for agent, inputs in found.items() if inputs}


def nudge_text(interrupted: bool, jobs: list[dict], asks: str = "") -> str:
    """The message a restored creature gets about its cut-off turn and killed jobs.

    ``asks`` names the question to the user that it still waits for.
    """
    if not jobs:
        return CONTINUE_NUDGE if interrupted else JOBS_LOST_NUDGE
    lead = (
        "KT, which runs you, restarted in the middle of your last turn, so "
        "that turn was cut off."
        if interrupted
        else "KT, which runs you, restarted."
    )
    return (
        f"[{lead} These jobs you started were killed and did not finish; their "
        f"results are lost:\n{job_reaper.describe(jobs)}\n"
        "Rerun any you still need, or carry on without them."
        f"{f' Your question {asks} is still open.' if asks else ''}]"
    )


def _still_asks(creature: Any, jobs: list[dict]) -> str:
    """The question ``creature`` stood still for when the server went, if it did."""
    if not any(job["name"] == ASK for job in jobs):
        return ""
    questions = creature.agent.output_router.widgets.questions.own()
    return named(questions[-1].id, questions[-1].spec) if questions else ""


async def _mark_told(store: Any, agent: str, jobs: list[dict]) -> None:
    if store is not None:
        ids = [job["job_id"] for job in jobs]
        await store.run(job_reaper.mark_reaped, store, agent, ids)


async def apply_run_classes(
    engine: Any,
    session_id: str,
    classes: dict[str, str],
    *,
    nudge: bool,
    jobs: dict[str, list[dict]] | None = None,
    inputs: dict[str, list[dict]] | None = None,
    send_inputs: bool = True,
) -> dict[str, Any]:
    """Stop the stopped creatures of ``session_id``; with ``nudge``, wake the rest that need it.

    A creature cut off mid-turn, or whose jobs (``jobs``) the restart killed,
    is told so once its saved state is restored; reported jobs are recorded
    so a later restart does not report them again. One that only stood still for the
    user's answer is not told: the answer starts its next turn. Without ``nudge`` it
    waits until the user writes or has the creature go on, and hears of its lost jobs
    then. ``inputs`` are given to their creatures either way;
    without ``send_inputs``, or in a stopped creature, they wait for the user to send them.
    A creature whose last turn failed, or that asked and stood still, is still told so.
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
        if verdict == run_state.STOPPED:
            await engine.stop(creature_id)
            stopped.append(creature.name)
            put_back(creature, waiting, send=False)
            continue
        cut_off = verdict in (INTERRUPTED, LEFT_TO_USER)
        record = await store.run(run_state.read_run, store, key) if store else None
        lost = jobs.get(key, [])
        if asks := _still_asks(creature, lost):
            lost = [job for job in lost if job["name"] != ASK]
            if not lost and store is not None:
                await store.run(run_state.leave_standing, store, key)
            cut_off = cut_off and bool(lost)
        if record:
            creature.recall_turn(record, bool(asks or record.get("stands")))
        if cut_off:
            interrupted.append(creature.name)
        if lost:
            killed[creature.name] = [
                {"job_id": job["job_id"], "kind": job["kind"], "name": job["name"]}
                for job in lost
            ]
        if cut_off or lost:
            text = nudge_text(cut_off, lost, asks)
            told = partial(_mark_told, store, key, lost) if lost else None
            if nudge and verdict != LEFT_TO_USER:
                creature.cut_off = CutOff(text, told)
                creature.go_on()
            else:
                if told is not None:
                    creature.agent.add_slip(
                        text, source=JOBS_LOST, lasting=True, any_branch=True
                    )
                    await told()
                creature.cut_off = CutOff(nudge_text(cut_off, []))
                if verdict == INTERRUPTED and store is not None:
                    await store.run(run_state.leave_to_user, store, key)
        put_back(creature, waiting, send=send_inputs)
    return {"stopped": stopped, "interrupted": interrupted, "killed": killed}
