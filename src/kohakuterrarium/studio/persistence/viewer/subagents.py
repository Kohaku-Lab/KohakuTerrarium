"""Build read-only persisted sub-agent run and conversation payloads."""

from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.modules.subagent.record import as_read, as_said, as_shown
from kohakuterrarium.session.occupancy.registry import live_store_for
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.run_facts import INHERITED_COUNT


def _meta(store: SessionStore, row: dict[str, Any]) -> dict[str, Any] | None:
    """What is saved of a run; in a session nobody has open none goes on."""
    meta = row.get("meta")
    if not isinstance(meta, dict):
        return None
    return meta if live_store_for(store.path) is not None else as_read(meta)


def _public_run(store: SessionStore, row: dict[str, Any]) -> dict[str, Any]:
    meta = _meta(store, row) or {}
    return {
        "parent": row["parent"],
        "name": row["name"],
        "run": row["run"],
        "job_id": row.get("job_id"),
        "task": meta.get("task", ""),
        "success": meta.get("success"),
        "turns": meta.get("turns", 0),
        "ts": meta.get("ts"),
        "output_preview": meta.get("output_preview", ""),
        "source": meta.get("source"),
    }


def build_subagent_runs_payload(
    store: SessionStore,
    session_name: str,
    *,
    parent: str | None,
    name: str | None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Return persisted sub-agent runs suitable for viewer selection."""
    rows = store.list_subagent_runs(
        parent=None if job_id else parent, name=None if job_id else name
    )
    if job_id:
        exact = [row for row in rows if row.get("job_id") == job_id]
        rows = exact or [
            row
            for row in store.list_subagent_runs(parent=parent, name=name)
            if not row.get("job_id")
        ]
    runs = [_public_run(store, row) for row in rows]
    return {"session_name": session_name, "runs": runs}


def build_subagent_conversation_payload(
    store: SessionStore,
    session_name: str,
    *,
    parent: str,
    job_id: str | None,
    name: str | None,
    run: int | None,
) -> dict[str, Any]:
    """Return one persisted conversation with honest legacy resolution."""
    if not parent:
        raise InvalidRequestError("parent is required")

    resolution = "explicit_run"
    row: dict[str, Any] | None = None
    if job_id:
        exact = [
            candidate
            for candidate in store.list_subagent_runs()
            if candidate.get("job_id") == job_id
        ]
        if len(exact) > 1:
            raise ConflictError(f"multiple persisted runs match job_id {job_id!r}")
        row = exact[0] if exact else None
        if row is not None:
            resolution = "exact_job_id"
        elif name:
            candidates = store.list_subagent_runs(parent=parent, name=name)
            legacy = [
                candidate for candidate in candidates if not candidate.get("job_id")
            ]
            if len(legacy) == 1:
                row = legacy[0]
                resolution = "unique_legacy_candidate"
            elif len(legacy) > 1:
                raise ConflictError(
                    f"multiple legacy runs match sub-agent {parent}:{name}"
                )
    elif name and run is not None:
        meta = store.load_subagent_meta(parent, name, run)
        if meta is not None:
            row = {
                "parent": parent,
                "name": name,
                "run": run,
                "job_id": meta.get("job_id") if isinstance(meta, dict) else None,
                "meta": meta,
            }
    else:
        raise InvalidRequestError("provide job_id, or name and run")

    if row is None:
        raise NotFoundError("sub-agent conversation not found")

    resolved_parent = str(row["parent"])
    resolved_name = str(row["name"])
    resolved_run = int(row["run"])
    known, said = store.load_subagent_run(resolved_parent, resolved_name, resolved_run)
    meta = _meta(store, {"meta": known})
    if said is None and meta is None:
        raise NotFoundError(
            f"sub-agent run {resolved_parent}:{resolved_name}:{resolved_run} not found"
        )
    goes_on = live_store_for(store.path) is not None
    messages = as_shown(
        as_said(said or [], known, runs=goes_on),
        (known or {}).get(INHERITED_COUNT) or 0,
    )
    return {
        "session_id": store.session_id,
        "session_name": session_name,
        "parent": resolved_parent,
        "name": resolved_name,
        "run": resolved_run,
        "job_id": row.get("job_id"),
        "live": False,
        "can_receive": False,
        "messages": messages,
        "meta": meta,
        "resolution": resolution,
    }
