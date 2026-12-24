"""Peek panel — recent-events preview for the agent overlay.

Mounted as the right pane of the overlay when the user hits Space.
Read-only by design — the reply textarea is the existing composer;
the app routes its submit to the peeked creature instead of the
focus when peek is active.

Pulls from
:class:`~kohakuterrarium.builtins.cli_rich.live_state.LiveRegionState`
— specifically its ``recent_event_payloads(seconds=...)`` helper.
"""

from collections.abc import Callable

from rich.console import Group, RenderableType
from rich.panel import Panel
from rich.text import Text

from kohakuterrarium.builtins.cli_rich.live_state import LiveRegionState

_PEEK_WINDOW_SECONDS = 30.0
_MAX_PEEK_LINES = 24
_JOBS = ("tool_", "subagent_")


def _lines(events: list) -> list[str]:
    """What happened, a line for each job and the words of the creature together."""
    lines: list[str] = []
    said = ""
    for event in events:
        if isinstance(event, dict) and "text" in event:
            said += event["text"]
            continue
        if isinstance(event, dict) and "activity_type" not in event:
            continue
        if isinstance(event, dict) and not event["activity_type"].startswith(_JOBS):
            continue
        if said.strip():
            lines.extend(said.strip().splitlines())
        said = ""
        lines.append(_summarize_event(event))
    return lines + said.strip().splitlines()


def _summarize_event(event) -> str:
    """Best-effort one-line label for whatever event shape we got."""
    if isinstance(event, str):
        return f"[text] {event}"
    if isinstance(event, dict):
        return f"[{event['activity_type']}] {event['detail']}"
    kind = getattr(event, "type", None) or getattr(event, "kind", None) or "event"
    payload = getattr(event, "payload", None) or getattr(event, "content", "")
    if isinstance(payload, dict):
        for key in ("detail", "message", "name", "tool", "title"):
            if key in payload and payload[key]:
                return f"[{kind}] {payload[key]}"
    if isinstance(payload, str) and payload:
        return f"[{kind}] {payload}"
    return f"[{kind}]"


def render_peek(
    state: LiveRegionState | None, *, creature_name: str = ""
) -> RenderableType:
    """Build a Rich renderable from a creature's live state."""
    if state is None:
        return Panel(
            Text("No state for the selected creature.", style="dim"),
            title=f"{creature_name or '?'} (peek)",
            border_style="dim",
        )
    payloads = state.recent_event_payloads(seconds=_PEEK_WINDOW_SECONDS)
    rows: list[RenderableType] = []
    rows.append(Text(f"Last {int(_PEEK_WINDOW_SECONDS)}s of output:", style="dim"))
    rows.append(Text(""))
    lines = _lines(payloads)
    if lines:
        for line in lines[-_MAX_PEEK_LINES:]:
            rows.append(Text("  " + line))
    else:
        rows.append(Text("(no recent activity)", style="dim"))
    if state.text_buffer and not lines:
        rows.append(Text(""))
        rows.append(Text("Said before:", style="dim"))
        rows.append(
            Text(
                "  "
                + (
                    state.text_buffer
                    if len(state.text_buffer) < 400
                    else "…" + state.text_buffer[-400:]
                )
            )
        )
    rows.append(Text(""))
    rows.append(
        Text(
            "What you type below goes to this creature.",
            style="dim italic",
        )
    )
    return Panel(
        Group(*rows),
        title=(
            f"{state.creature_id} (peek)"
            if not creature_name
            else f"{creature_name} (peek)"
        ),
        border_style="cyan",
    )


class PeekPanel:
    """Stateless render wrapper around ``LiveRegionState``."""

    def __init__(
        self,
        get_state: Callable[[str | None], LiveRegionState | None],
        get_name: Callable[[str | None], str] | None = None,
    ) -> None:
        self.get_state = get_state
        self.get_name = get_name

    def render(self, creature_id: str | None) -> RenderableType | None:
        if not creature_id:
            return None
        state = self.get_state(creature_id)
        name = self.get_name(creature_id) if self.get_name else ""
        return render_peek(state, creature_name=name or "")


__all__ = ["PeekPanel", "render_peek"]
