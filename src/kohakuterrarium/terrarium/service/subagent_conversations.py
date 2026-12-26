"""Read sub-agent transcripts and deliver messages on the owning runtime."""

import re
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.modules.subagent.record import as_read, as_said, as_shown
from kohakuterrarium.session.store.records.run_facts import BY_USER, INHERITED_COUNT

_JOB_ID_RE = re.compile(r"^agent_(?P<name>.+)_[0-9a-f]{8}$")


def _parent_name(agent: Any) -> str:
    return getattr(getattr(agent, "subagent_manager", None), "_parent_name", "") or (
        getattr(getattr(agent, "config", None), "name", "") or ""
    )


def _side_enabled(agent: Any) -> bool:
    return bool(getattr(getattr(agent, "config", None), "fork_enabled", True))


def _side_running(manager: Any, job_id: str) -> bool:
    return manager is not None and manager.is_running(job_id)


def _subagent_name_from_job_id(job_id: str) -> str | None:
    match = _JOB_ID_RE.match(job_id)
    return match.group("name") if match else None


def _latest_persisted_run(store: Any, parent: str, name: str) -> int | None:
    upper = getattr(store, "_subagent_runs", {}).get(f"{parent}:{name}", 0)
    for run in range(int(upper) - 1, -1, -1):
        if store.load_subagent_meta(parent, name, run) is not None:
            return run
    return None


def _payload(
    creature_id: str,
    session_id: str,
    *,
    name: str,
    run: int | None,
    job_id: str | None,
    live: bool,
    can_receive: bool,
    messages: list[dict[str, Any]],
    meta: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "creature_id": creature_id,
        "session_id": session_id,
        "name": name,
        "run": run,
        "job_id": job_id,
        "live": live,
        "can_receive": can_receive,
        "messages": messages,
        "meta": meta,
    }


def read_subagent_conversation(
    agent: Any,
    session_id: str,
    creature_id: str,
    *,
    job_id: str | None = None,
    name: str | None = None,
    run: int | None = None,
) -> dict[str, Any]:
    """Read a live child or its persisted run, preferring an exact job ID."""
    manager = getattr(agent, "subagent_manager", None)
    if job_id:
        subagent = manager.get_live_subagent(job_id) if manager is not None else None
        if subagent is not None:
            user_side = subagent.audience == "user"
            return _payload(
                creature_id,
                session_id,
                name=subagent.config.name,
                run=None,
                job_id=job_id,
                live=True,
                can_receive=(
                    _side_enabled(agent) and not _side_running(manager, job_id)
                    if user_side
                    else subagent.is_running
                ),
                messages=[
                    *as_shown(
                        subagent.conversation,
                        subagent.inherited_message_count,
                        open_calls=True,
                    ),
                    *(
                        {"role": "user", "content": text, "by": BY_USER}
                        for text in subagent.unread
                    ),
                ],
                meta=manager.side_conversation(job_id)[1] if user_side else None,
            )
        fallback = _read_persisted_by_job_id(agent, creature_id, session_id, job_id)
        if fallback is not None:
            return fallback
        raise NotFoundError(f"sub-agent for job {job_id!r} not found")
    if not name:
        raise InvalidRequestError("provide job_id, or name (with optional run)")
    if run is None:
        store = getattr(agent, "session_store", None)
        latest = (
            _latest_persisted_run(store, _parent_name(agent), name)
            if store is not None
            else None
        )
        if latest is None:
            raise NotFoundError(
                f"no live sub-agent {name!r} and no saved run; pass a run "
                "index for a specific saved conversation"
            )
        run = latest
    return _read_persisted(agent, creature_id, session_id, name, run)


def _read_persisted(
    agent: Any, creature_id: str, session_id: str, name: str, run: int
) -> dict[str, Any]:
    store = getattr(agent, "session_store", None)
    if store is None:
        raise NotFoundError("session store not available for sub-agent read")
    parent = _parent_name(agent)
    meta, said = store.load_subagent_run(parent, name, run)
    if said is None and meta is None:
        raise NotFoundError(f"sub-agent run {parent}:{name}:{run} not found")
    job_id = meta.get("job_id") if isinstance(meta, dict) else None
    running = bool(job_id) and _side_running(
        getattr(agent, "subagent_manager", None), job_id
    )
    messages = as_shown(
        as_said(said or [], meta, runs=running), (meta or {}).get(INHERITED_COUNT) or 0
    )
    return _payload(
        creature_id,
        session_id,
        name=name,
        run=run,
        job_id=job_id,
        live=False,
        can_receive=bool(
            job_id
            and meta.get("audience") == "user"
            and _side_enabled(agent)
            and not running
        ),
        messages=messages,
        meta=meta if meta is None or running else as_read(meta),
    )


def _read_persisted_by_job_id(
    agent: Any, creature_id: str, session_id: str, job_id: str
) -> dict[str, Any] | None:
    store = getattr(agent, "session_store", None)
    find_run = getattr(store, "find_subagent_run", None) if store is not None else None
    if not callable(find_run):
        return None
    parent = _parent_name(agent)
    row = find_run(job_id, parent=parent)
    if row is None:
        name = _subagent_name_from_job_id(job_id)
        list_runs = getattr(store, "list_subagent_runs", None)
        if not name or not callable(list_runs):
            return None
        legacy = [
            candidate
            for candidate in list_runs(parent=parent, name=name)
            if not candidate.get("job_id")
        ]
        if len(legacy) > 1:
            raise ConflictError(f"multiple legacy runs match sub-agent {parent}:{name}")
        row = legacy[0] if legacy else None
    if row is None:
        return None
    return _read_persisted(
        agent, creature_id, session_id, str(row["name"]), int(row["run"])
    )


async def send_to_subagent(
    agent: Any,
    name: str,
    content: str,
    *,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Message a running child or continue an exact user-side thread."""
    if not content.strip():
        raise InvalidRequestError("message content is required")
    manager = getattr(agent, "subagent_manager", None)
    if manager is not None:
        child = manager.get_live_subagent(job_id) if job_id else None
        if not job_id:
            named_child = manager.find_live(name)
            if named_child is not None and named_child.audience == "user":
                raise ConflictError(
                    "Side conversations require an exact job_id and must be idle"
                )
        user_side = child is not None and child.audience == "user"
        if job_id and child is None:
            store = getattr(agent, "session_store", None)
            find_run = getattr(store, "find_subagent_run", None)
            row = (
                find_run(job_id, parent=_parent_name(agent))
                if callable(find_run)
                else None
            )
            user_side = bool(row and (row.get("meta") or {}).get("audience") == "user")
        if user_side:
            if _side_running(manager, job_id):
                raise ConflictError("Side conversation is still running")
            try:
                continued_id = await manager.continue_side(job_id, content)
            except ValueError as exc:
                raise InvalidRequestError(str(exc)) from exc
            return {"status": "sent", "name": name, "job_id": continued_id}
        if await manager.send_to_subagent(content, job_id=job_id, name=name):
            return {"status": "sent", "name": name, "job_id": job_id}
    raise ConflictError(
        f"no live sub-agent to receive the message (job_id={job_id!r}, "
        f"name={name!r}); completed task runs are read-only"
    )
