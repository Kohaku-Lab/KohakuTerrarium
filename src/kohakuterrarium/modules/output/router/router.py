"""Route parsed and typed events across default, named, and secondary outputs."""

from typing import Any

from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.interactive import (
    OutputRouterInteractiveMixin,
)
from kohakuterrarium.modules.output.router.parsing import OutputRouterParseEventMixin
from kohakuterrarium.modules.output.router.state import CompletedOutput, OutputState
from kohakuterrarium.modules.output.router.widgets import OutputRouterWidgetsMixin
from kohakuterrarium.modules.output.widgets.service import (
    WIDGET_EVENT_TYPES,
    WidgetService,
)
from kohakuterrarium.modules.output.widgets.legacy import LEGACY_EVENT_TYPES
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    CommandEvent,
    OutputCallEvent,
    SubAgentCallEvent,
    ToolCallEvent,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _whole_draft(before: dict | None, report: dict) -> dict | None:
    """``report`` with all the text of its draft; None when it has no draft."""
    draft = report.get("draft")
    if draft is None:
        return None
    text = draft["text"]
    if draft["part"] and before and before["index"] == report["index"]:
        text = before["draft"]["text"] + text
    return {**report, "draft": {**draft, "text": text}}


class OutputRouter(
    OutputRouterParseEventMixin,
    OutputRouterInteractiveMixin,
    OutputRouterWidgetsMixin,
):
    """Coordinate output state, typed events, lifecycle, and interactive replies."""

    def __init__(
        self,
        default_output: OutputModule,
        *,
        named_outputs: dict[str, OutputModule] | None = None,
        suppress_tool_blocks: bool = True,
        suppress_subagent_blocks: bool = True,
    ):
        """Initialize output targets, suppression state, and event queues."""
        self.default_output = default_output
        self.named_outputs = named_outputs or {}
        self.suppress_tool_blocks = suppress_tool_blocks
        self.suppress_subagent_blocks = suppress_subagent_blocks

        self.model_recovery_status: dict | None = None
        # The last report of a tool call being written, with its whole draft.
        self.open_draft: dict | None = None
        self._state = OutputState.NORMAL
        self._pending_tool_calls: list[ToolCallEvent] = []
        self._pending_subagent_calls: list[SubAgentCallEvent] = []
        self._pending_commands: list[CommandEvent] = []
        self._pending_outputs: list[OutputCallEvent] = []

        self._completed_outputs: list[CompletedOutput] = []

        self._secondary_outputs: list[OutputModule] = []
        self._revoked = False

        self._init_widgets()
        self.widgets = WidgetService(self)
        # Inline <ui> block state (builtins.kt_ui.inline_state); set by agent construction.
        self.inline_ui: Any = None
        # Interactive reply futures, keyed by the originating event ID.
        self._pending_replies = self.widgets.pending_replies
        self._closed_interactions = self.widgets.closed_interactions

        # Interactive outputs need a back-reference for reply submission.
        for output in (default_output, *self._secondary_outputs):
            self._maybe_link_router(output)
        for output in (self.named_outputs or {}).values():
            self._maybe_link_router(output)

    @property
    def default_output(self) -> OutputModule:
        """The primary output; replacing it links the new one and re-aggregates renderers."""
        return self._default_output

    @default_output.setter
    def default_output(self, output: OutputModule) -> None:
        self._default_output = output
        self.note_answerer(output)
        if hasattr(self, "_renderers_listeners"):
            self._maybe_link_router(output)
            self.refresh_renderers()

    @property
    def state(self) -> OutputState:
        """Current output state."""
        return self._state

    @property
    def pending_tool_calls(self) -> list[ToolCallEvent]:
        """Get and clear pending tool calls."""
        calls = self._pending_tool_calls
        self._pending_tool_calls = []
        return calls

    @property
    def pending_subagent_calls(self) -> list[SubAgentCallEvent]:
        """Get and clear pending sub-agent calls."""
        calls = self._pending_subagent_calls
        self._pending_subagent_calls = []
        return calls

    @property
    def pending_commands(self) -> list[CommandEvent]:
        """Get and clear pending commands."""
        commands = self._pending_commands
        self._pending_commands = []
        return commands

    @property
    def pending_outputs(self) -> list[OutputCallEvent]:
        """Get and clear pending output events."""
        outputs = self._pending_outputs
        self._pending_outputs = []
        return outputs

    @property
    def completed_outputs(self) -> list[CompletedOutput]:
        """Return completed outputs without consuming them."""
        return self._completed_outputs

    def get_and_clear_completed_outputs(self) -> list[CompletedOutput]:
        """Get and clear completed outputs."""
        outputs = self._completed_outputs
        self._completed_outputs = []
        return outputs

    def get_output_feedback(self) -> str | None:
        """Consume completed outputs and format controller feedback."""
        outputs = self.get_and_clear_completed_outputs()
        if not outputs:
            return None

        lines = [out.to_feedback_line() for out in outputs]
        return "## Outputs Sent\n" + "\n".join(lines)

    def get_output_targets(self) -> list[str]:
        """Get list of registered output target names."""
        return list(self.named_outputs.keys())

    def add_secondary(self, output: OutputModule, *, first: bool = False) -> None:
        """Add a secondary output that receives copies of all text output.

        With ``first`` it receives each output before the other secondaries.
        """
        if first:
            self._secondary_outputs.insert(0, output)
        else:
            self._secondary_outputs.append(output)
        self._maybe_link_router(output)
        self.note_answerer(output)
        self.refresh_renderers()

    def _maybe_link_router(self, output: OutputModule) -> None:
        """Best-effort link an interactive output back to this router."""
        try:
            object.__setattr__(output, "_router", self)
        except Exception:
            # Non-interactive or slotted outputs do not require the back-reference.
            pass

    def remove_secondary(self, output: OutputModule) -> None:
        """Remove a secondary output."""
        self._secondary_outputs = [
            o for o in self._secondary_outputs if o is not output
        ]
        self.refresh_renderers()

    @property
    def revoked(self) -> bool:
        """Whether events are dropped after an incomplete agent shutdown."""
        return getattr(self, "_revoked", False)

    def revoke(self) -> None:
        """Drop every later event so abandoned work cannot reach the outputs."""
        self._revoked = True

    def restore(self) -> None:
        """Deliver events again once no abandoned writer is alive."""
        self._revoked = False

    def _drop_revoked(self, event_type: str) -> bool:
        if not getattr(self, "_revoked", False):
            return False
        logger.debug("Dropped event after shutdown revocation", event_type=event_type)
        return True

    async def emit(self, event: OutputEvent) -> None:
        """Dispatch a typed event according to its output visibility contract."""
        if self._drop_revoked(event.type):
            return
        match event.type:
            case "model_recovery":
                self.model_recovery_status = dict(event.payload)
                await self._fan_event_to_outputs(event)
            case "tool_args_progress":
                self.open_draft = _whole_draft(self.open_draft, event.payload)
                await self._fan_event_to_outputs(event)
            case "workspace_moved":
                await self._fan_event_to_outputs(event)
            case "text":
                content = event.content
                if isinstance(content, str):
                    await self._handle_text(content)
            case "processing_start":
                await self.on_processing_start()
            case "processing_end":
                await self.on_processing_end()
            case "assistant_round_start" | "assistant_message":
                await self._fan_event_to_outputs(event)
            case "user_input":
                await self._fan_event_to_outputs(event)
            case "assistant_image":
                payload = event.payload
                self._handle_assistant_image(
                    AssistantImageEvent(
                        url=payload["url"],
                        detail=payload.get("detail", "auto"),
                        source_type=payload.get("source_type"),
                        source_name=payload.get("source_name"),
                        revised_prompt=payload.get("revised_prompt"),
                    )
                )
            case "resume_batch":
                await self.on_resume(event.payload.get("events", []))
            case kind if kind in WIDGET_EVENT_TYPES:
                await self.emit_widget(event)
            case kind if kind in LEGACY_EVENT_TYPES:
                await self.widgets.emit_legacy(event)
            case _:
                self._dispatch_activity_event(event)

    async def _fan_event_to_outputs(self, event: OutputEvent) -> None:
        """Fan a typed event to outputs while isolating renderer failures."""
        targets = [self.default_output, *self._secondary_outputs]
        for target in targets:
            try:
                await target.emit(event)
            except Exception as e:  # pragma: no cover — defensive
                logger.warning(
                    "output emit failed",
                    output=type(target).__name__,
                    event_type=event.type,
                    error=str(e),
                    exc_info=True,
                )

    def _dispatch_activity_event(self, event: OutputEvent) -> None:
        """Synchronously dispatch activity events through legacy renderer hooks."""
        if self._drop_revoked(event.type):
            return
        detail = event.content if isinstance(event.content, str) else ""
        metadata = event.payload or None
        targets = [self.default_output, *self._secondary_outputs]
        for target in targets:
            # One renderer failure must not prevent delivery to remaining targets.
            try:
                if metadata and hasattr(target, "on_activity_with_metadata"):
                    target.on_activity_with_metadata(event.type, detail, metadata)
                else:
                    target.on_activity(event.type, detail)
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning(
                    "Output target raised in dispatch",
                    output=type(target).__name__,
                    event_type=event.type,
                    error=str(exc),
                    exc_info=True,
                )

    def notify_activity(
        self, activity_type: str, detail: str, metadata: dict | None = None
    ) -> None:
        """Broadcast an activity event from synchronous callback paths."""
        self._dispatch_activity_event(
            OutputEvent(
                type=activity_type,
                content=detail,
                payload=metadata or {},
            )
        )

    async def start(self) -> None:
        """Start the router and output modules."""
        await self.default_output.start()
        for name, output in self.named_outputs.items():
            await output.start()
            logger.debug("Named output started", output_name=name)
        logger.debug("Output router started")

    async def stop(self) -> None:
        """Stop the router and output modules."""
        await self._clear_model_recovery()
        for name, output in self.named_outputs.items():
            await output.stop()
            logger.debug("Named output stopped", output_name=name)
        await self.default_output.stop()
        # Secondaries carry state too (e.g. SessionOutput's write-behind
        # queue); skipping them would drop queued writes at shutdown.
        for output in self._secondary_outputs:
            await output.stop()
        logger.debug("Output router stopped")

    async def flush(self) -> None:
        """Flush output modules."""
        await self.default_output.flush()
        for output in self.named_outputs.values():
            await output.flush()
        for output in self._secondary_outputs:
            await output.flush()

    async def on_user_input(self, text: str) -> None:
        """Notify default output that user input was received."""
        if hasattr(self.default_output, "on_user_input"):
            await self.default_output.on_user_input(text)

    async def on_resume(self, events: list[dict]) -> None:
        """Replay session history only to the user-facing default output."""
        if hasattr(self.default_output, "on_resume"):
            await self.default_output.on_resume(events)

    async def on_processing_start(self) -> None:
        """Notify all output modules that processing is starting."""
        self.widgets.questions.look()
        await self.default_output.on_processing_start()
        for output in self.named_outputs.values():
            await output.on_processing_start()
        for secondary in self._secondary_outputs:
            await secondary.on_processing_start()

    async def on_processing_end(self) -> None:
        """Tell every output that processing has ended, then raise the first fault."""
        self.widgets.questions.look()
        await self._clear_model_recovery()
        fault = None
        for output in (
            self.default_output,
            *self.named_outputs.values(),
            *self._secondary_outputs,
        ):
            try:
                await output.on_processing_end()
            except Exception as exc:
                fault = fault or exc
        if fault is not None:
            raise fault

    async def _clear_model_recovery(self) -> None:
        """Keep a terminal sequence marker so stale queued frames cannot revive it."""
        state = self.model_recovery_status
        if state and state.get("phase"):
            await self.emit(
                OutputEvent(
                    type="model_recovery",
                    surface="status",
                    payload={
                        **state,
                        "phase": None,
                        "sequence": state["sequence"] + 1,
                    },
                )
            )

    def reset(self) -> None:
        """Reset per-round state while retaining unconsumed completion feedback."""
        self._state = OutputState.NORMAL
        self._pending_tool_calls.clear()
        self._pending_subagent_calls.clear()
        self._pending_commands.clear()
        self._pending_outputs.clear()

    def clear_all(self) -> None:
        """Clear per-round state and completed output feedback after a turn."""
        self.reset()
        self._completed_outputs.clear()


__all__ = ["CompletedOutput", "OutputRouter", "OutputState"]
