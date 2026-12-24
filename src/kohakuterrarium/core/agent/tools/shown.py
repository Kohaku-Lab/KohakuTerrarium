"""What the outputs are told of a call that ended, whichever way it ran."""

from typing import Any

from kohakuterrarium.core.jobs.job import FINAL_STATE_LABELS
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.core.tools.results import Ended
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.modules.subagent.result import run_facts

_PREVIEW_CHARS = 5000


def _of_run(name: str, end: Ended) -> dict[str, Any]:
    facts = run_facts() | dict(end.facts or {})
    facts["subagent"] = facts["subagent"] or name
    return facts | {"result": render_content_text(end.output)}


def _of_tool(end: Ended) -> dict[str, Any]:
    text = render_content_text(end.output)
    said: dict[str, Any] = {
        # The log keeps the whole output, a display shows the preview.
        "output": end.output,
        "output_preview": text[:_PREVIEW_CHARS],
    }
    if end.exit_code is not None:
        said["exit_code"] = end.exit_code
    if isinstance(end.output, list):
        said["result"] = content_parts_to_dicts(end.output)
    elif end.state != "ok":
        said["result"] = text
    # One that failed in part has changed its file as well.
    if change := end.metadata.get("change"):
        said["change"] = change
    if isinstance(session := end.metadata.get("session_metadata"), dict):
        said["tool_metadata"] = dict(session)
    if end.state == "ok" and (preview := end.metadata.get("canvas_preview")):
        said["canvas_preview"] = preview
    return said


def shown_end(
    job_id: str, name: str, end: Ended, *, is_subagent: bool
) -> tuple[str, str, dict[str, Any]]:
    """The activity that tells of the end of a call: its kind, its line and its data."""
    _, label = make_job_label(job_id)
    said = {"job_id": job_id} | (_of_run(name, end) if is_subagent else _of_tool(end))
    kind = "subagent" if is_subagent else "tool"
    if end.state == "ok":
        return f"{kind}_done", f"[{label}] OK", said
    error = end.error or (
        f"Tool exited with code {end.exit_code}"
        if end.exit_code
        else "It failed without a reason."
    )
    said |= {
        "error": error,
        "final_state": end.state,
        "interrupted": end.state == "interrupted",
        "cancelled": end.state == "cancelled",
    }
    return f"{kind}_error", f"[{label}] {FINAL_STATE_LABELS[end.state]}{error}", said


__all__ = ["shown_end"]
