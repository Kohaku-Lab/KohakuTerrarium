"""Find the tool and sub-agent jobs a server restart killed.

Every job leaves a start event (``tool_call`` / ``subagent_call``) and an end
event (``tool_result`` / ``subagent_result`` / ``background_result``) in the
session's event log. A job started under the boot that hosted the session,
with no end event (a crash) or ended by a graceful shutdown's cancel, died
with that process. ``state["jobs:reaped:<agent>"]``
lists the jobs already reported, so a later restart does not report them again.
"""

import time
from collections.abc import Collection
from typing import Any

from kohakuterrarium.core.slips.saved import told_in_slips
from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.session.store.events.digest import job_of

REAPED_PREFIX = "jobs:reaped:"
ARGS_LIMIT = 120
_READ_AT_ONCE = 8
# In the meta of a slip: the jobs it reports.
TOLD_JOBS = "jobs"

_STARTS = {"tool_call": "tool", "subagent_call": "subagent"}
_ENDS = ("tool_result", "subagent_result", "background_result")


def _torn_down(event: dict, shutdown_at: float | None) -> bool:
    """An end event written by a graceful shutdown cancelling the job."""
    if shutdown_at is None:
        return False
    cut = event.get("cancelled") or event.get("interrupted")
    return bool(cut) and float(event.get("ts") or 0) >= shutdown_at


def unfinished_jobs(
    events: list[dict], since: float = 0.0, shutdown_at: float | None = None
) -> list[dict]:
    """Jobs started at or after ``since`` that never finished, oldest first.

    A job never finished when it has no end event, or when its only end is a
    cancel written at or after ``shutdown_at`` (a graceful server shutdown).
    Each is ``{job_id, kind (tool|subagent), name, detail, background, ts}``;
    ``detail`` is the tool arguments or the sub-agent task, bounded.
    """
    started: dict[str, dict] = {}
    ended: set[str] = set()
    for event in events:
        if not isinstance(event, dict):
            continue
        etype = event.get("type")
        job_id = job_of(event)
        if not job_id:
            continue
        if is_carried(event) and etype in _STARTS:
            continue
        if etype in _STARTS and float(event.get("ts") or 0) >= since:
            started.setdefault(job_id, {"event": event, "kind": _STARTS[etype]})
        elif etype in _ENDS and not _torn_down(event, shutdown_at):
            ended.add(job_id)
    jobs = []
    for job_id, item in started.items():
        if job_id in ended:
            continue
        event = item["event"]
        detail = event.get("task") if item["kind"] == "subagent" else event.get("args")
        jobs.append(
            {
                "job_id": job_id,
                "kind": item["kind"],
                "name": str(event.get("name") or item["kind"]),
                "detail": _bounded(detail),
                "background": bool(event.get("background", False)),
                "ts": float(event.get("ts") or 0),
            }
        )
    return sorted(jobs, key=lambda job: job["ts"])


def _bounded(value: Any) -> str:
    if value in (None, "", {}, []):
        return ""
    if isinstance(value, dict):
        text = ", ".join(f"{k}={v!r}" for k, v in value.items())
    else:
        text = str(value)
    text = " ".join(text.split())
    return text if len(text) <= ARGS_LIMIT else text[: ARGS_LIMIT - 1] + "…"


def reaped_ids(store: Any, agent: str) -> set[str]:
    try:
        value = store.state.get(f"{REAPED_PREFIX}{agent}")
    except Exception:  # noqa: BLE001 - unreadable reads as none reported
        return set()
    return set(value) if isinstance(value, list) else set()


def mark_reaped(store: Any, agent: str, job_ids: list[str]) -> None:
    """Record jobs as reported (requires blocking)."""
    if not job_ids:
        return
    known = reaped_ids(store, agent) | set(job_ids)
    store.state[f"{REAPED_PREFIX}{agent}"] = sorted(known)


def _left_open(
    store: Any, agent: str, shutdown_at: float | None, done: Collection[str]
) -> list[dict]:
    """The calls of ``agent`` that have no end or only one that a shutdown gave them,
    with those ends, but for the jobs that are ``done``.

    The index of the log names the calls and results: of the others none is read.
    """
    rows = [row for row in store.job_rows(agent) if row[2]]
    torn = _torn_ends(store, agent, [seq for seq, ends, _ in rows if ends], shutdown_at)
    over = {job for seq, ends, job in rows if ends and seq not in torn}
    seqs = [seq for seq, _, job in rows if job not in over and job not in done]
    found = store.get_events_at_seqs(agent, seqs)
    return [found[seq] for seq in sorted(found)]


def _torn_ends(
    store: Any, agent: str, ends: list[int], shutdown_at: float | None
) -> set[int]:
    """Which of the results at ``ends`` a shutdown wrote, read from the last one back."""
    torn: set[int] = set()
    while ends and shutdown_at is not None:
        found = store.get_events_at_seqs(agent, ends[-_READ_AT_ONCE:])
        ends = ends[:-_READ_AT_ONCE]
        torn |= {seq for seq, one in found.items() if _torn_down(one, shutdown_at)}
        if found and all(float(e.get("ts") or 0) < shutdown_at for e in found.values()):
            break
    return torn


def killed_jobs(
    store: Any, agent: str, since: float = 0.0, shutdown_at: float | None = None
) -> list[dict]:
    """Unreported jobs of ``agent`` that the last boot left unfinished (requires blocking)."""
    done = reaped_ids(store, agent) | told_in_slips(store, agent, TOLD_JOBS)
    return unfinished_jobs(
        _left_open(store, agent, shutdown_at, done), since, shutdown_at
    )


def describe(jobs: list[dict], *, now: float | None = None) -> str:
    """One line per killed job: kind, name, what it was doing, when it started."""
    now = time.time() if now is None else now
    lines = []
    for job in jobs:
        label = "sub-agent" if job["kind"] == "subagent" else "tool"
        ago = _duration(now - job["ts"]) if job["ts"] else ""
        detail = f" ({job['detail']})" if job["detail"] else ""
        started = f", started {ago} ago" if ago else ""
        lines.append(f"- {label} `{job['name']}`{detail}, job {job['job_id']}{started}")
    return "\n".join(lines)


def _duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h{(seconds % 3600) // 60:02d}m"
