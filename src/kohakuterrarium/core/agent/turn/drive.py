"""Agent run loop and input injection: ``run_forever``, ``inject_input``."""

import asyncio
from typing import Any

from kohakuterrarium.core.agent.turn.input import drive_input
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_user_input_event,
)
from kohakuterrarium.core.incoming.pending import PENDING_ID_KEY, new_pending_id
from kohakuterrarium.core.incoming.listening import LISTENING
from kohakuterrarium.core.incoming.viewing import VIEWING
from kohakuterrarium.core.incoming.ways import WAY
from kohakuterrarium.core.recovery.budget import (
    sync_emergency_drop_conversation,
)
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.llm.message import ContentPart
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.questions.model import ANSWER_PREFIX
from kohakuterrarium.session.conversation.chosen import normalize_branch_view
from kohakuterrarium.session.conversation.continuation import (
    continue_on_branch,
    selected_history,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class AgentDriveMixin:
    """Run the agent until its input ends; accept input and events from outside."""

    def _on_provider_emergency_drop(self, messages: list[dict[str, Any]]) -> None:
        """Synchronize controller conversation after provider emergency drop."""
        sync_emergency_drop_conversation(self, messages)

    async def run_forever(self) -> None:
        """Run the agent lifecycle and input loop until input exits."""
        await self.start()
        try:
            await self._drive_input()
        finally:
            await self.stop()

    async def _drive_input(self) -> None:
        """Replay resume state, fire the startup trigger, then poll input.

        Extracted from :meth:`run` so engine-managed creatures can spawn
        this as a background task in ``Creature.start`` — that's the
        path headless configured-IO agents (Discord bot, webhook
        listener, custom polling input) depend on. ``run`` keeps the
        non-engine standalone path; both routes share this body.
        """
        try:
            # Replay session history to output if resuming; an input standing in for a later
            # front end leaves it for that front end (BaseInputModule.replay_resume_history)
            replays = getattr(self.input, "replay_resume_history", True)
            if replays and self._pending_resume_events:
                await self.output_router.emit(
                    OutputEvent(
                        type="resume_batch",
                        payload={
                            "events": selected_history(
                                self, self._pending_resume_events
                            )
                        },
                    )
                )
                self._pending_resume_events = None

            # Re-create resumable triggers from saved state
            pending_triggers = getattr(self, "_pending_resume_triggers", None)
            if pending_triggers:
                with self.trigger_manager.restoring():
                    await self._restore_triggers(pending_triggers)
                self._pending_resume_triggers = None

            await drive_input(self, startup=True)

        except KeyboardInterrupt:
            logger.info("Interrupted")
        except asyncio.CancelledError:
            logger.info("Agent cancelled")
            raise
        except Exception as e:
            logger.error("Fatal agent error", error=str(e))
            # Try to show error in output before stopping
            try:
                error_type = type(e).__name__
                await self.output_router.default_output.write(
                    f"\n[Fatal Error] {error_type}: {e}\n"
                )
                await self.output_router.emit(OutputEvent(type="processing_end"))
            except Exception as inner:
                logger.warning(
                    "Failed to write fatal error to output",
                    error=str(inner),
                    exc_info=True,
                )
            raise

    async def _restore_triggers(self, saved_triggers: list[dict]) -> None:
        """Re-create resumable triggers from saved state.

        One of the config that was taken away in this session stays away.
        """
        for saved in saved_triggers:
            if saved.get("dropped"):
                await self.trigger_manager.remove(saved["trigger_id"])
        for saved in saved_triggers:
            trigger_id = saved.get("trigger_id", "")
            type_name = saved.get("type", "")
            module_path = saved.get("module", "")
            data = saved.get("data", {})

            if not type_name or not module_path:
                continue

            # Skip triggers that already exist (e.g. config-defined ones)
            if trigger_id and trigger_id in self.trigger_manager._triggers:
                continue

            try:
                cls = self._loader.load_class(module_path, type_name, "package")
                trigger = cls.from_resume_dict(data)

                # Wire registry/session for ChannelTrigger
                if hasattr(trigger, "_registry") and trigger._registry is None:
                    if self.environment is not None:
                        trigger._registry = self.environment.shared_channels
                    elif self.session is not None:
                        trigger._registry = self.session.channels

                await self.trigger_manager.add(trigger, trigger_id=trigger_id)
                logger.info(
                    "Trigger restored",
                    trigger_id=trigger_id,
                    trigger_type=type_name,
                )
            except Exception as e:
                logger.warning(
                    "Failed to restore trigger",
                    trigger_id=trigger_id,
                    trigger_type=type_name,
                    error=str(e),
                )

    async def _fire_startup_trigger(self) -> None:
        """Fire startup trigger if configured."""
        startup_trigger = self.config.startup_trigger
        if not startup_trigger:
            return
        if not isinstance(startup_trigger, dict):
            startup_trigger = {"prompt": str(startup_trigger)}

        logger.info("Firing startup trigger")
        event = TriggerEvent(
            type=EventType.STARTUP,
            content=startup_trigger.get("prompt", "Agent starting up."),
            context={"trigger": "startup"},
            prompt_override=startup_trigger.get("prompt"),
            stackable=False,
        )
        await self._process_event(event)

    @property
    def is_running(self) -> bool:
        """Check if agent is running."""
        return self._running

    @property
    def tools(self) -> list[str]:
        """Get list of registered tool names."""
        return self.registry.list_tools()

    @property
    def subagents(self) -> list[str]:
        """Get list of registered sub-agent names."""
        return self.subagent_manager.list_subagents()

    @property
    def conversation_history(self) -> list[dict]:
        """Get conversation history as list of message dicts."""
        return self.controller.conversation.to_messages()

    async def inject_input(
        self,
        content: str | list[ContentPart],
        source: str = "programmatic",
        pending_id: str | None = None,
        *,
        branch_view: dict[int, int] | None = None,
        capture: ReplyCapture | None = None,
        viewing: dict[str, Any] | None = None,
        way: dict[str, Any] | None = None,
        listening: bool = False,
    ) -> bool:
        """Inject user input, optionally continuing a selected persisted branch.

        Returns True when the event ran; False when buffered for
        mid-turn drain — callers (WS attach) skip the post-call
        ``idle`` frame on False so KohakUwUing stays visible.
        Raises ``TurnError`` if failed job settlement prevents admission.

        ``pending_id`` is the id of the message where the caller knows it before;
        by it a queued one is edited or taken back, and open pages show it once.
        ``branch_view`` reseats the in-memory conversation onto that
        persisted subtree before the new turn runs.
        ``viewing`` is the file the user has open beside the chat (:mod:`core.viewing`),
        ``way`` how the message came (:mod:`core.ways`), ``listening`` whether they hear
        the answer instead of reading it.
        ``capture`` receives the text of every turn this input opens, folds
        into, or owes a completion turn to; a request that is rejected or
        consumed without a turn closes the capture.
        """
        view = normalize_branch_view(branch_view)
        command = (
            capture is not None and isinstance(content, str) and content.startswith("/")
        )
        if capture is not None:
            self._track_reply_capture(capture)
        if command:
            self.output_router.add_secondary(capture)
        try:
            try:
                content = await self._prepare_injected_input(content, source)
            finally:
                if command:
                    self.output_router.remove_secondary(capture)
        except BaseException:
            if capture is not None:
                self._close_reply_capture(capture)
            raise
        if content is None:
            # Slash-command or filter consumed the input — treat as processed.
            if capture is not None:
                self._close_reply_capture(capture)
            return True
        questions = self.output_router.widgets.questions
        if not (pending_id or "").startswith(ANSWER_PREFIX):
            heard = capture is None and not view
            if heard and questions.hear(content, pending_id or ""):
                return True
            questions.note_message()
        event = create_user_input_event(content, source=source)
        # By its id every client shows it, whoever sent it.
        event.context[PENDING_ID_KEY] = pending_id or new_pending_id()
        if viewing is not None:
            event.context[VIEWING] = viewing
        if way is not None:
            event.context[WAY] = way
        if listening:
            event.context[LISTENING] = True
        try:
            if view:
                processed = await continue_on_branch(self, event, view, capture=capture)
            elif capture is None:
                processed = await self._process_event(event)
            else:
                # A chat does not stay open for the length of a pause.
                waits = self._paused and self.running_turn is None
                processed = await self._process_event(
                    event, capture=None if waits else capture
                )
        except BaseException:
            if capture is not None:
                self._close_reply_capture(capture)
            raise
        if isinstance(capture, ReplyCapture) and not capture.joined:
            self._close_reply_capture(capture)
        return processed

    async def inject_event(self, event: TriggerEvent) -> bool:
        """Inject a custom TriggerEvent programmatically.

        Same return contract as :meth:`inject_input`."""
        return await self._process_event(event)
