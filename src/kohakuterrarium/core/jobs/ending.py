"""How a call ended, said once for everybody who hears of it.

The model, the pages and terminals, the session log, the plugins and an agent outside
KT all read one ``Ending``, so that none of them decides by itself what is a failure
and what was said about it.
"""

import asyncio
import re
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.events import TriggerEvent, create_tool_complete_event
from kohakuterrarium.core.jobs.job import (
    FINAL_STATE_LABELS,
    USER_STOPPED,
    failed_final_state,
)
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import TextPart, content_parts_to_dicts
from kohakuterrarium.utils.text import fault_text

if TYPE_CHECKING:
    from kohakuterrarium.llm.message import ContentPart

    Output = str | list[ContentPart]

OK = "ok"
# How much of an output goes to whoever watches; the session log has all of it.
PREVIEW_CHARS = 5000

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_WORDS = {"interrupted": "Interrupted", "cancelled": "Cancelled"}
_USED = (
    "turns",
    "duration",
    "total_tokens",
    "prompt_tokens",
    "completion_tokens",
    "cached_tokens",
)


@dataclass(frozen=True, slots=True)
class Ending:
    """The end of one call; ``state`` is ``OK`` or a key of ``FINAL_STATE_LABELS``."""

    job_id: str
    state: str = OK
    error: str = ""
    output: "Output" = ""
    exit_code: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    # What the run of a sub-agent used; ``None`` for a tool.
    run: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return self.state == OK

    @property
    def stopped(self) -> bool:
        """Whether somebody ended the call before it was done."""
        return self.state in _WORDS

    @property
    def refused(self) -> bool:
        """Whether the call never ran."""
        return bool(self.metadata.get("refused"))

    @property
    def text(self) -> str:
        """The output as text, with a placeholder for each picture and file."""
        return render_content_text(self.output or "")

    def interrupted(self) -> "Ending":
        """The same end, of a call that was stopped with its turn."""
        return replace(self, state="interrupted")

    def told(self) -> "Output":
        """What the model is told: the output, below the error when there is one."""
        if self.ok:
            return self.output or ""
        line = f"{_WORDS.get(self.state, 'Error')}: {self.error}"
        return put_before(line, "" if self.output == self.error else self.output)

    def block(self) -> "Output":
        """What the model is told in a text format, where a result names its job."""
        word = "OK" if self.ok else _WORDS.get(self.state, "Error").upper()
        return put_before(f"## {self.job_id} - {word}", self.told())

    def delivery_line(self) -> str:
        """The line above a result that comes to the model by itself."""
        if self.ok:
            return f"[Tool {self.job_id} completed]"
        if self.stopped:
            return f"[Tool {self.job_id} cancelled]"
        code = f", exit {self.exit_code}" if self.exit_code else ""
        return f"[Tool {self.job_id} failed{code}]"

    def activity(self, subagent: bool) -> tuple[str, str, dict[str, Any]]:
        """Type, line and data of the activity that tells of this end."""
        text = self.text
        data: dict[str, Any] = {
            "job_id": self.job_id,
            "output": text,
            "output_preview": text[:PREVIEW_CHARS],
            "exit_code": self.exit_code,
        }
        if isinstance(self.output, list):
            data["result"] = content_parts_to_dicts(self.output)
        if subagent:
            data["result"] = text
            data.update(self.run or {})
        # A call that failed in part has changed its file as well.
        if self.metadata.get("change"):
            data["change"] = self.metadata["change"]
        if self.ok and self.metadata.get("canvas_preview"):
            data["canvas_preview"] = self.metadata["canvas_preview"]
        if isinstance(self.metadata.get("session_metadata"), dict):
            data["tool_metadata"] = dict(self.metadata["session_metadata"])
        kind = "subagent" if subagent else "tool"
        _, label = make_job_label(self.job_id)
        if self.ok:
            return f"{kind}_done", f"[{label}] OK", data
        data.update(
            error=self.error,
            final_state=self.state,
            interrupted=self.state == "interrupted",
            cancelled=self.state == "cancelled",
        )
        said = f"{FINAL_STATE_LABELS[self.state]}{self.error}"
        return f"{kind}_error", f"[{label}] {said}", data

    def event(self) -> TriggerEvent:
        """The end of a call that no turn waits for, as an event for the creature."""
        facts: dict[str, Any] = {"result_metadata": self.metadata}
        if self.run is not None:
            facts["subagent_metadata"] = self.run
        if self.stopped:
            facts.update({self.state: True, "final_state": self.state})
        return create_tool_complete_event(
            self.job_id,
            self.output or "",
            exit_code=self.exit_code,
            error=self.error or None,
            **facts,
        )


def ending_of(job_id: str, result: Any) -> Ending:
    """The end that a result, a fault, a completion event or a saved event tells of."""
    match result:
        case Ending():
            return result
        case None:
            return Ending(job_id)
        case asyncio.CancelledError():
            return Ending(job_id, "interrupted", USER_STOPPED)
        case BaseException():
            return Ending(job_id, "error", _plain(fault_text(result)))
        case TriggerEvent():
            facts = result.context or {}
            run = facts.get("subagent_metadata")
            metadata = facts.get("result_metadata")
            return _read(job_id, facts, result.content, metadata, run)
        case dict():
            return _read(job_id, result, result.get("output"), None, None)
        case _ if hasattr(result, "output"):
            names = ("error", "exit_code", "interrupted", "cancelled", "success")
            facts = {name: getattr(result, name, None) for name in names}
            metadata = getattr(result, "metadata", None)
            return _read(job_id, facts, result.output, metadata, run_of(result))
    return Ending(job_id, output=str(result))


def run_of(result: Any) -> dict[str, Any] | None:
    """What a sub-agent used for its result; ``None`` when a tool gave the result."""
    if not hasattr(result, "turns"):
        return None
    metadata = getattr(result, "metadata", None) or {}
    return {
        "tools_used": metadata.get("tools_used", []),
        **{name: metadata.get(name, "") for name in ("subagent", "llm_name", "model")},
        **{name: getattr(result, name, 0) for name in _USED},
        **(getattr(result, "cost", None) or {}),
    }


def _read(
    job_id: str,
    facts: dict[str, Any],
    output: Any,
    metadata: Any,
    run: dict[str, Any] | None,
) -> Ending:
    metadata = metadata if isinstance(metadata, dict) else {}
    final = facts.get("final_state") or metadata.get("final_state") or ""
    final = str(final).lower()
    interrupted = bool(
        facts.get("interrupted")
        or metadata.get("interrupted")
        or final == "interrupted"
    )
    cancelled = bool(facts.get("cancelled") or final == "cancelled")
    exit_code = facts.get("exit_code")
    error = _plain(str(facts.get("error") or ""))
    if not error:
        if interrupted or cancelled:
            error = USER_STOPPED
        elif exit_code not in (None, 0, "", "0"):
            error = f"Tool exited with code {exit_code}"
        elif facts.get("success") is False:
            error = "The call failed."
    if not error:
        state = OK
    elif final == "not_started":
        state = final
    else:
        state = failed_final_state(interrupted, cancelled, metadata)
    return Ending(job_id, state, error, output or "", exit_code, metadata, run)


def _plain(error: str) -> str:
    return _ANSI_ESCAPE.sub("", error)


def put_before(line: str, output: Any) -> Any:
    """``output`` of text or content parts below ``line``."""
    if isinstance(output, list) and output:
        head = TextPart(text=line)
        return [head.to_dict() if isinstance(output[0], dict) else head, *output]
    return f"{line}\n{output}" if output else line


def goes_on(name: str, job_id: str, note: str = "", *, waits: bool = False) -> str:
    """What the model is told of a call that its turn no longer waits for."""
    state = "not done yet; it is" if waits else "running in background as"
    return (
        f"[{name} {state} job {job_id}. The result will arrive as a separate message "
        f"when it ends: go on with other work or end your response.{note}]"
    )


__all__ = ["Ending", "OK", "ending_of", "goes_on", "put_before", "run_of"]
