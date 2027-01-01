"""Agent session surface: store attachment, session info, prompt and state views."""

import asyncio
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.core.agent.history.compact import (
    restore_compact_state_from_session,
)
from kohakuterrarium.core.agent.history.selection import (
    persist_mcp_switches,
    persist_prompt_edits,
    persist_tool_selection,
)
from kohakuterrarium.core.agent.observability import (
    build_session_info as _build_session_info,
    shown_name,
    wire_plugin_hook_timing,
    wire_scratchpad_observer,
)
from kohakuterrarium.core.config.history import history_embedding
from kohakuterrarium.core.config.secrets.given import given_at_once
from kohakuterrarium.core.config.settings import (
    STARTED_WITH_STATE_KEY,
    keep_setting,
)
from kohakuterrarium.core.constants import NO_MODEL
from kohakuterrarium.core.conversation.context_snapshot import (
    ContextSnapshot,
    capture_agent_context,
)
from kohakuterrarium.core.conversation.pinned import (
    sync_with_store as sync_pinned_with_store,
)
from kohakuterrarium.core.host_resources import engine_of
from kohakuterrarium.core.known_files.reads import follow_file_reads
from kohakuterrarium.core.known_files.record import load_known_files
from kohakuterrarium.core.memory.slips import start_notes
from kohakuterrarium.core.token_ledger import context_figures, whole_cost
from kohakuterrarium.modules.plugin.creature import (
    CreatureInfo,
    DriveInfo,
    MemoryNote,
    SessionInfo,
)
from kohakuterrarium.session.attach.agent import attach_to_session as _attach_to_session
from kohakuterrarium.session.attach.agent import (
    detach_from_session as _detach_from_session,
)
from kohakuterrarium.session.conversation.chosen import live_branch_path
from kohakuterrarium.session.history.conversation_log import (
    ConversationRecord,
    read_conversation,
)
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.own.parts import vouch_search as _vouch_search
from kohakuterrarium.session.pearls.made import pearls_by_call
from kohakuterrarium.session.readonly.live import read_beside
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.project_key import project_key

logger = get_logger(__name__)


class AgentSessionMixin:
    """Persist the agent into a ``SessionStore`` and report its state."""

    def _init_session_state(self) -> None:
        # Its creature's first name, set once ``config.name`` may be another.
        self.created_name = ""
        # Session persistence (set externally via attach_session_store)
        self.session_store: Any = None
        self._session_output: Any = None
        self._session_attach_notice: asyncio.Task | None = None
        self._announced_store: Any = None
        self._resume_events: list[dict] | None = None
        self._resume_events_loader: Callable[[], list[dict]] | None = None

    @property
    def _pending_resume_events(self) -> list[dict] | None:
        """Saved history a front end replays once; read from the store on first use."""
        loader, self._resume_events_loader = self._resume_events_loader, None
        if loader is not None:
            self._resume_events = loader() or None
        return self._resume_events

    @_pending_resume_events.setter
    def _pending_resume_events(self, events: list[dict] | None) -> None:
        self._resume_events_loader = None
        self._resume_events = events

    @property
    def _resume_events_wait(self) -> bool:
        """Whether there is saved history to replay, without reading it."""
        return self._resume_events_loader is not None or bool(self._resume_events)

    def _go_on_compacting(self, store: Any) -> None:
        if self.compact_manager:
            restore_compact_state_from_session(
                self.compact_manager, store, self.config.name
            )

    def _defer_resume_events(self, loader: Callable[[], list[dict]]) -> None:
        """Have ``loader`` supply the replayable history when it is first wanted."""
        self._resume_events = None
        self._resume_events_loader = loader

    def _publish_session_info(self) -> None:
        """Publish session info to output (for TUI session panel).

        Handles session ID retrieval, LLM profile persistence,
        prompt cache key, embedding config, and session_info notification.
        """
        session_id = self._bind_model_session(self.llm)

        # Save selected preset/profile name to session state for resume
        selected_llm_name = self._llm_selector or self.config.llm_profile or ""
        if self.session_store and selected_llm_name:
            key = f"{self.config.name}:{STARTED_WITH_STATE_KEY}"
            keep_setting(self.session_store, key, selected_llm_name)

        # Save embedding config to session state for search_history tool and resume
        if self.session_store:
            if embed_cfg := history_embedding(self.config):
                self.session_store.state["embedding_config"] = embed_cfg
                _vouch_search(self.session_store, embed_cfg)

        self.output_router.notify_activity(
            "session_info", "", metadata=self._session_info_told(session_id)
        )

    def _session_info_told(self, session_id: str) -> dict[str, Any]:
        """What ``session_info`` says: the model by its names, and its room."""
        model = (
            getattr(self.llm, "model", "")
            or getattr(getattr(self.llm, "config", None), "model", "")
            or NO_MODEL
        )
        # ``llm_name`` carries the canonical ``provider/name[@variations]``
        # identifier so CLI banners, the web ModelSwitcher pill, and
        # future ``/model`` invocations all show the same selector form.
        # Falls back to whatever the user originally specified if
        # resolution failed (shouldn't happen at this point but we're
        # conservative — the event still fires with best-effort data).
        llm_identifier = self.llm_identifier()
        if not llm_identifier and not self._llm_is_given:
            llm_identifier = self._llm_selector or self.config.llm_profile or ""
        return {
            "session_id": session_id,
            "model": model,
            "llm_name": llm_identifier,
            "agent_name": shown_name(self),
            **context_figures(self),
        }

    def tell_what_it_gets(self) -> None:
        """Tell every open view the model again, with what it gets of files now.

        The session does not keep it: the model is still the same.
        """
        told = {
            "model": getattr(self.llm, "model", ""),
            "llm_name": self.llm_identifier(),
            **context_figures(self),
        }
        self.output_router.notify_activity(
            "session_info", "", metadata={**told, "logged": True}
        )

    def _on_recording_refused(self, provider: tuple[str, str, str]) -> None:
        is_at = getattr(self.llm, "is_at", None)
        if is_at is None or not is_at(provider):
            return
        try:
            self.tell_what_it_gets()
        except Exception as error:
            logger.warning("What the model gets was not told", error=str(error))

    def capture_context(self) -> ContextSnapshot:
        """Return an immutable snapshot of the current effective conversation."""
        return capture_agent_context(self)

    def attach_session_store(
        self, store: Any, *, capture_activity: bool = True
    ) -> None:
        """Attach a SessionStore; registers a SessionOutput sink.

        Wires scratchpad + plugin-hook observers so
        ``scratchpad_write`` / ``plugin_hook_timing`` events flow. What it writes into
        the session is one commit.
        """
        with given_at_once(), getattr(store, "as_one", nullcontext)():
            self._attach_store(store, capture_activity)

    def _attach_store(self, store: Any, capture_activity: bool) -> None:
        comes_late = store is not None and self.session_store is None and self._running
        if self.session_store is not store:
            # The engine can attach its store after start, before the first turn.
            if self.session_store is not None and hasattr(self.llm, "prompt_cache_key"):
                self.llm.prompt_cache_key = None
            self.session_store = store
            self._bind_model_session(self.llm)
        # Controller needs direct access for artifact writes.
        if hasattr(self, "controller") and self.controller is not None:
            self.controller.session_store = store
        if store is None:
            if self._session_output is not None:
                self.controller.conversation.watch(None)
                self.output_router.remove_secondary(self._session_output)
                self._session_output.stop_watching()
                self._session_output = None
        elif (
            self._session_output is None
            or getattr(self._session_output, "_store", None) is not store
        ):
            # Before the first row that this agent writes.
            self._go_on_compacting(store)
            if self._session_output is not None:
                self.output_router.remove_secondary(self._session_output)
                self._session_output.stop_watching()
            self._session_output = SessionOutput(
                self.config.name, store, self, capture_activity=capture_activity
            )
            # Viewer frames carry the position the session output has reached.
            self.output_router.add_secondary(self._session_output, first=True)
            self.controller.conversation.watch(self._session_output.line_changed)
        else:
            self._go_on_compacting(store)
            self._session_output._capture_activity = capture_activity
            # A session merged or split off lists what its creatures ask, too.
            self.output_router.widgets.questions.look()
        if hasattr(self, "subagent_manager"):
            self.subagent_manager._session_store = store
            self.subagent_manager._parent_name = self.config.name
        self.trigger_manager._session_store = store
        self.trigger_manager._agent_name = self.config.name
        self.trigger_manager.save_ends()
        follow_file_reads(self)
        if self.compact_manager:
            self.compact_manager._session_store = store
        if store is None:
            self._announced_store = None
            return
        embedding = history_embedding(self.config)
        if embedding and store.state.get("embedding_config") is None:
            store.state["embedding_config"] = embedding
            _vouch_search(store, embedding)
        sync_pinned_with_store(self, store)
        self.load_waiting_slips()
        self.follow_session()
        load_known_files(self)
        if self.environment is not None:
            self.environment.team_notes.bind(store)
        native_tool_options = getattr(self, "native_tool_options", None)
        if native_tool_options is not None:
            try:
                native_tool_options.apply()
            except Exception as e:
                logger.warning(
                    "native tool option apply skipped",
                    agent=self.config.name,
                    error=str(e),
                    exc_info=True,
                )
        tool_options = getattr(self, "tool_options", None)
        if tool_options is not None:
            try:
                tool_options.apply()
            except Exception as e:
                logger.warning(
                    "tool option apply skipped",
                    agent=self.config.name,
                    error=str(e),
                    exc_info=True,
                )
        plugin_options = getattr(self, "plugin_options", None)
        if plugin_options is not None:
            try:
                plugin_options.apply()
            except Exception as e:
                logger.warning(
                    "plugin options apply skipped",
                    agent=self.config.name,
                    error=str(e),
                    exc_info=True,
                )
        disabled_tools = getattr(
            getattr(self, "registry", None), "disabled_tools", None
        )
        if isinstance(disabled_tools, frozenset) and disabled_tools:
            persist_tool_selection(self, sorted(disabled_tools))
        if getattr(self, "mcp_switches", None):
            persist_mcp_switches(self)
        if getattr(self, "_system_prompt_override", None) is not None or getattr(
            self, "_system_prompt_appends", None
        ):
            persist_prompt_edits(self)
        wire_scratchpad_observer(self)
        wire_plugin_hook_timing(self)
        if comes_late:
            # The session was not there when the creature named its model at its start.
            told = self._session_info_told(self._bind_model_session(self.llm))
            self._session_output.on_activity_with_metadata("session_info", "", told)
        self._announce_session_attach()
        self.missing_keys.tell(self)
        logger.debug("Session store attached", agent=self.config.name)

    def _announce_session_attach(self) -> None:
        """Tell plugins once per attached store, when a loop is there to run them."""
        plugins = getattr(self, "plugins", None)
        store = self.session_store
        if not plugins or store is None or store is self._announced_store:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(plugins.notify("on_session_attach"))
        self._session_attach_notice = task
        self._announced_store = store

    async def conversation_records(self) -> list[ConversationRecord]:
        """What the saved session holds of this agent's current branch, oldest first."""
        store = self.session_store
        if store is None:
            return []
        if self._session_output is not None:
            await self._session_output.drain()
        view = live_branch_path(self)
        name = self.config.name
        made = await store.run(pearls_by_call, store, name, view)
        return await read_beside(store, read_conversation, name, view, made)

    async def whole_cost(self) -> dict[str, float]:
        """What this agent and its sub-agents cost in the session, see ``llm.cost``."""
        return await whole_cost(self)

    async def memory_notes(self) -> list[MemoryNote]:
        """The notes of the session, the team and the kept ones, as they are now, and what
        is kept elsewhere in front of this agent."""
        if (kept := getattr(self, "kept_notes", None)) is not None:
            await kept.refresh()
        notes, whole = start_notes(self)
        found = [
            MemoryNote(n.name, n.text or "", n.where, n.at, n in whole) for n in notes
        ]
        for more in getattr(self, "notes_elsewhere", {}).values():
            found += more()
        return found

    async def sessions_known(self, session_ids: list[str]) -> dict[str, SessionInfo]:
        """What became of these sessions; without an engine nothing is known of them."""
        ask = getattr(engine_of(self), "sessions_known", None)
        return await ask(self, session_ids) if ask is not None else {}

    async def drives_known(self) -> list[DriveInfo]:
        """The Drives this agent's creature works on, oldest first."""
        read = getattr(engine_of(self), "drives_known", None)
        return await read(self) if read is not None else []

    def creature_info(self) -> CreatureInfo:
        """Who this agent is in its engine, and where it works (blocking)."""
        executor = getattr(self, "executor", None)
        folder = Path(getattr(executor, "_working_dir", None) or Path.cwd())
        describe = getattr(engine_of(self), "creature_info", None)
        name = self.config.name
        return (describe(self, folder) if describe else None) or CreatureInfo(
            name, name, project_key(folder), folder, name
        )

    @property
    def account_dir(self) -> str | None:
        """The data folder of the account the engine runs for, or None."""
        return getattr(engine_of(self), "data_dir", None)

    def save_scratchpad(self) -> None:
        """Persist the scratchpad now instead of waiting for the next turn end."""
        if self._session_output is not None:
            self._session_output.save_scratchpad()

    # Aliases preserve the Agent API while session attachment remains centralized.
    attach_to_session = _attach_to_session
    detach_from_session = _detach_from_session

    def update_system_prompt(self, content: str, replace: bool = False) -> None:
        """Add ``content`` to the system prompt, or let it stand instead of all of it.

        The next request has it: a prompt that was not sent yet is changed itself.
        After that the model is told an addition beside its newest message, while
        ``replace`` builds the prompt anew, so that the former text is gone.
        """
        if self.controller.conversation.get_system_message() is None:
            return

        if replace:
            self._system_prompt_override = content
            self._managed_prompt_sections = {}
            self._system_prompt_appends = []
            if self._mcp_start is not None:
                self._mcp_start.lists_servers = False
        else:
            self._system_prompt_appends = [*self._system_prompt_appends, content]
        self.refresh_system_prompt()
        persist_prompt_edits(self)

        logger.info("System prompt updated", replace=replace, added_length=len(content))

    def get_state(self) -> dict[str, Any]:
        """Get agent state for monitoring."""
        return {
            "name": self.config.name,
            "running": self._running,
            "tools": self.tools,
            "subagents": self.subagents,
            "message_count": len(self.conversation_history),
            "pending_jobs": self.executor.get_pending_count() if self.executor else 0,
        }

    def session_info(self, tokens_view: str = "own") -> dict[str, Any]:
        """Build a session snapshot with the requested token accounting view."""
        return _build_session_info(self, tokens_view)
