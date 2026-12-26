"""Rebuild agents from session files and restore their persisted runtime state."""

import os
from collections.abc import Mapping
from contextlib import nullcontext
from functools import cached_property, partial
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.builtins.inputs import create_builtin_input
from kohakuterrarium.builtins.outputs import create_builtin_output
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.utils.deferred import import_module
from kohakuterrarium.core.agent.history.compact import stage_resume_compact_state
from kohakuterrarium.session.conversation.message_history import (
    replay_with_settled_tools,
)
from kohakuterrarium.core.agent.history.selection import restore_selections
from kohakuterrarium.core.config.settings import OPTION_ROWS
from kohakuterrarium.session.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.core.config.foreign.parts import (
    option_parts,
    search_part,
    trigger_parts,
)
from kohakuterrarium.core.config.load import AgentConfig, load_agent_config
from kohakuterrarium.core.config.saved import saved_agent_config
from kohakuterrarium.core.conversation.elide import (
    elide_stale_tool_results,
    estimate_tokens,
)
from kohakuterrarium.core.known_files.record import read_known_files
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.modules.input.base import InputModule
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.packages.walk import package_snapshot
from kohakuterrarium.core.conversation.file_note import is_over
from kohakuterrarium.session.own.allowed import hold_allowed
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.own.resuming import (
    built_known,
    readable,
    sifted_config,
    sifted_snapshot,
)
from kohakuterrarium.session.repair.note import note_unreadable
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    index_parent_paths,
    normalize_resumable_events,
    resolve_selected_branches,
)
from kohakuterrarium.session.pearls.deletion import record_hidden
from kohakuterrarium.session.pearls.read import session_agents
from kohakuterrarium.session.pearls.untold import leave_untold
from kohakuterrarium.session.resume.count import (
    PREPARED,
    READ,
    REBUILT,
    RestoreCount,
)
from kohakuterrarium.core.memory.saved import restore_scratchpad
from kohakuterrarium.session.resume.open import (
    # Re-exported for callers that import them from this module.
    detect_session_type as detect_session_type,  # noqa: F401
    open_store_with_migration as _open_store_with_migration,  # noqa: F401
    preflight_legacy_workspace as preflight_legacy_workspace,  # noqa: F401
)
from kohakuterrarium.session.resume.branch import (
    backfill_turn_metadata,
    prepare_saved_snapshot,
    replayed_messages_for,
    snapshot_has_turn_metadata,
    snapshot_mismatches_branch,
    snapshot_mismatches_path,
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.session.conversation.build import (
    build_conversation as _build_conversation,
)
from kohakuterrarium.session.output.checkpoint import prepare_clean_checkpoint
from kohakuterrarium.session.resume.prompt import (
    rebuild_system_prompt,
    with_system_prompt,
)
from kohakuterrarium.session.resume.skills import restore_skill_toggles
from kohakuterrarium.session.resume.window import ResumeWindow, read_resume_window
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import (
    holds_checkpoints,
    load_records,
    saved_through,
)
from kohakuterrarium.session.store.records.state_rows import EMBEDDING_KEY
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

IO_MODES = ("cli", "plain", "tui")


def __getattr__(name: str) -> Any:
    """Serve ``resume_agent``, which lives above this module in ``async_flow``."""
    if name != "resume_agent":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    flow = import_module("kohakuterrarium.session.resume.async_flow")
    return flow.resume_agent


def _mark_conversation_open(store: SessionStore) -> None:
    """Persist the UI lifecycle marker when the store supports it."""
    setter = getattr(store, "set_conversation_open", None)
    if callable(setter):
        setter(True)


def _create_io_modules(
    mode: str,
) -> tuple[InputModule, OutputModule]:
    """Create input and output modules for a given IO mode.

    Rich ``cli`` modules must be supplied by the caller because importing their
    higher-level dependencies here would create a package cycle.
    """
    match mode:
        case "plain":
            return create_builtin_input("cli", {}), create_builtin_output("stdout", {})
        case "tui":
            return create_builtin_input("tui", {}), create_builtin_output("tui", {})
        case _:
            raise ValueError(
                f"Unknown IO mode: {mode}. Use one of {IO_MODES} "
                "(``cli`` mode must be constructed by the caller and "
                "passed via ``input_module`` / ``output_module``)."
            )


_UNPREPARED = object()


class _LoadedConversation(NamedTuple):
    """Conversation messages and the source of a complete branch replay."""

    messages: list[dict] | None
    full_replay: bool = False
    branch_view: dict[int, int] | None = None


def _unread_events(
    store: SessionStore, agent_name: str, log: list[dict] | None = None
) -> int:
    """How many rows of the log are damaged; ``log`` is what was read of it."""
    if log is None:
        log = store.get_events(agent_name)
    end = store.event_sequence(agent_name)
    return len(store.event_seqs(agent_name, 0, end)) - len(log)


def _load_conversation_with_replay_fallback(
    store: SessionStore,
    agent_name: str,
    events: list[dict] | None = None,
    prepared: dict | None | object = _UNPREPARED,
) -> list[dict] | None:
    """Load a snapshot, append its tail, or fully replay a changed branch.

    Supplied ``events`` reuse the caller's raw read; omitted events are read here.
    """
    return _load_conversation_result(store, agent_name, events, prepared).messages


def _load_conversation_result(
    store: SessionStore,
    agent_name: str,
    events: list[dict] | None = None,
    prepared: dict | None | object = _UNPREPARED,
) -> _LoadedConversation:
    """Load messages with full-replay provenance for this restoration."""
    snapshot = store.load_conversation(agent_name)
    if events is None:
        events = store.get_events(agent_name)
    if prepared is _UNPREPARED:
        prepared = prepare_saved_snapshot(store, agent_name, events)
    if prepared:
        return _LoadedConversation(prepared["messages"])
    try:
        if holds_checkpoints(store, agent_name):
            branch_view = (
                load_persisted_branch_view(store, agent_name) if events else None
            )
            replayed = replayed_messages_for(
                store, agent_name, events, branch_view=branch_view
            )
            # A conversation that was emptied stays empty; one whose events are
            # damaged is what was saved of it.
            if replayed or snapshot is None or not _unread_events(store, agent_name):
                return _LoadedConversation(replayed, bool(replayed), branch_view)
    except (KeyError, TypeError, AttributeError):
        pass
    if not events:
        return _LoadedConversation(snapshot)
    last_event_id = 0
    for evt in events:
        eid = evt.get("event_id")
        if isinstance(eid, int) and eid > last_event_id:
            last_event_id = eid
    try:
        cached_up_to = saved_through(store, agent_name)
    except (KeyError, TypeError):
        cached_up_to = None
    if snapshot is not None and isinstance(cached_up_to, int):
        if cached_up_to >= last_event_id:
            if snapshot_has_turn_metadata(snapshot):
                return _LoadedConversation(snapshot)
            logger.info(
                "Legacy snapshot lacks turn metadata — backfill", agent=agent_name
            )
            return _LoadedConversation(backfill_turn_metadata(snapshot, events))
        # Compaction exists only in the snapshot, so replay just its normalized tail.
        tail = [
            evt
            for evt in events
            if isinstance(evt.get("event_id"), int) and evt["event_id"] > cached_up_to
        ]
        # New post-snapshot forks require full replay rather than tail appending.
        pre_pairs = {
            (evt.get("turn_index"), evt.get("branch_id"))
            for evt in events
            if isinstance(evt.get("event_id"), int) and evt["event_id"] <= cached_up_to
        }
        tail_has_forks = any(
            isinstance(evt.get("branch_id"), int)
            and evt["branch_id"] > 1
            and (evt.get("turn_index"), evt["branch_id"]) not in pre_pairs
            for evt in tail
        )
        if not tail_has_forks:
            appended = replay_with_settled_tools(
                tail,
                branch_view=load_persisted_branch_view(store, agent_name),
                include_metadata=True,
                resumable=True,
            )
            # Backfill legacy snapshot metadata from pre-watermark events only.
            base = snapshot
            if not snapshot_has_turn_metadata(snapshot):
                pre_events = [
                    evt
                    for evt in events
                    if isinstance(evt.get("event_id"), int)
                    and evt["event_id"] <= cached_up_to
                ]
                base = backfill_turn_metadata(snapshot, pre_events)
            logger.info(
                "Resume appended post-snapshot tail",
                agent=agent_name,
                snapshot_event_id=cached_up_to,
                last_event_id=last_event_id,
                appended=len(appended),
            )
            return _LoadedConversation(list(base) + appended)
        logger.info(
            "Post-snapshot tail contains branch forks — full replay",
            agent=agent_name,
            snapshot_event_id=cached_up_to,
        )
    if snapshot is not None and cached_up_to is None:
        if snapshot_has_turn_metadata(snapshot):
            return _LoadedConversation(snapshot)
        logger.info("Legacy snapshot lacks turn metadata — backfill", agent=agent_name)
        return _LoadedConversation(backfill_turn_metadata(snapshot, events))
    branch_view = load_persisted_branch_view(store, agent_name)
    replayed = replay_with_settled_tools(
        events, branch_view=branch_view, include_metadata=True, resumable=True
    )
    if replayed:
        logger.info(
            "Resume rebuilt conversation via replay",
            agent=agent_name,
            snapshot_event_id=cached_up_to,
            last_event_id=last_event_id,
            messages=len(replayed),
        )
        return _LoadedConversation(replayed, True, branch_view)
    return _LoadedConversation(snapshot)


class SavedConversation:
    """One creature's saved conversation, read and prepared once for a resume.

    Each part is worked out when first asked for and kept, so that checking a
    session and restoring it share one read of its event log. ``count`` hears
    how far that is.
    """

    def __init__(
        self, store: SessionStore, namespace: str, count: RestoreCount | None = None
    ) -> None:
        self._store = store
        self._namespace = namespace
        self._count = count
        self._read_at = self._position()

    def _position(self) -> tuple[int, dict[int, int] | None]:
        store, namespace = self._store, self._namespace
        return (
            store.event_sequence(namespace),
            load_persisted_branch_view(store, namespace),
        )

    def _step(self, start: float, end: float) -> Any:
        if self._count is None:
            return nullcontext()
        return self._count.step(self._namespace, start, end)

    def _reached(self, share: float) -> None:
        if self._count is not None:
            self._count.reach(self._namespace, share)

    def installed(self) -> None:
        """Its creature has the conversation."""
        self._reached(1)

    def is_current(self) -> bool:
        """Whether the log and the branch selection are as they were read."""
        return self._read_at == self._position()

    @cached_property
    def _records(self) -> list[dict]:
        return load_records(self._store, self._namespace)

    @cached_property
    def window(self) -> ResumeWindow | None:
        """The part of a compacted log a resume depends on, if that is enough."""
        return read_resume_window(
            self._store,
            self._namespace,
            replay=replay_with_settled_tools,
            needs_replay=snapshot_needs_settled_tool_replay,
            records=self._records,
        )

    @cached_property
    def log(self) -> list[dict]:
        """The whole event log."""
        with self._step(0, READ):
            return self._store.get_events(self._namespace)

    @property
    def unread_events(self) -> int:
        """How many rows of the whole log are damaged; 0 when only a part was read."""
        if self.window is not None:
            return 0
        return _unread_events(self._store, self._namespace, self.log)

    @property
    def events(self) -> list[dict]:
        """The events the restored conversation is built from."""
        return self.log if self.window is None else self.window.events

    @cached_property
    def _parent_paths(self) -> dict[int, tuple[tuple[int, int], ...]]:
        return index_parent_paths(self.events)

    @cached_property
    def selected(self) -> dict[int, int]:
        """The branch of every turn on the saved branch view."""
        if self.window is not None:
            return self.window.selected
        view = load_persisted_branch_view(self._store, self._namespace)
        return resolve_selected_branches(self.events, self._parent_paths, view)

    @cached_property
    def prepared(self) -> dict | None:
        """The checkpoint of the selected branch, brought up to date."""
        if self.window is not None:
            return self.window.prepared
        events = self.events
        with self._step(READ, PREPARED):
            return prepare_saved_snapshot(
                self._store,
                self._namespace,
                events,
                parent_paths=self._parent_paths,
                selected=self.selected,
                records=self._records,
            )

    @cached_property
    def loaded(self) -> _LoadedConversation:
        """The messages of the checkpoint, or of what stands in for one."""
        if self.prepared is not None:
            return _LoadedConversation(self.prepared["messages"])
        with self._step(PREPARED, REBUILT):
            return _load_conversation_result(
                self._store, self._namespace, self.events, None
            )

    def final_messages(self) -> list[dict]:
        """The messages a resume ends up with."""
        messages = final_resume_history(
            self._store,
            self._namespace,
            self.events,
            self.prepared,
            self.selected,
            loaded=self.loaded,
        )
        self._reached(REBUILT)
        return messages or []


def final_resume_history(
    store: SessionStore,
    namespace: str,
    events: list[dict],
    prepared: dict | None,
    selected: dict[int, int],
    *,
    loaded: _LoadedConversation | None = None,
) -> list[dict] | None:
    """Load the selected branch, including any replay needed after the snapshot."""
    if loaded is None:
        loaded = _load_conversation_result(store, namespace, events, prepared)
    if prepared is not None:
        return loaded.messages
    persisted = load_persisted_branch_view(store, namespace)
    replay_view = persisted if events else None
    if loaded.full_replay and loaded.branch_view == replay_view:
        return loaded.messages
    if not (
        snapshot_mismatches_path(store, namespace, sorted(selected.items()))
        or snapshot_needs_settled_tool_replay(
            events, persisted, snapshot=loaded.messages
        )
    ):
        return loaded.messages
    return (
        replayed_messages_for(store, namespace, events, branch_view=replay_view)
        or loaded.messages
    )


def _restore_turn_branch_state(
    agent,
    store: SessionStore,
    agent_name: str,
    events: list[dict] | None = None,
) -> None:
    """Set turn / branch / parent-path state on the agent from saved events.

    Picks the latest live subtree on resume (parent path = the latest
    branch of every prior turn). This matches ``replay_conversation``
    default selection so the in-memory conversation, the saved
    snapshot, and the agent's branch counters all agree. ``events`` is
    the caller's shared raw read; omit it to read the store here.
    """
    if events is None:
        try:
            events = store.get_events(agent_name)
        except Exception as e:
            logger.warning(
                "Failed to read events for turn/branch restore",
                error=str(e),
                exc_info=True,
            )
            return
    # Use replay's path-aware selector so restored branch ancestry actually existed.
    events_list = list(events)
    parent_paths = index_parent_paths(events_list)
    persisted = load_persisted_branch_view(store, agent_name)
    _apply_selected_branches(
        agent,
        agent_name,
        resolve_selected_branches(events_list, parent_paths, persisted),
    )


def _apply_selected_branches(agent, agent_name: str, selected: dict[int, int]) -> None:
    """Point the agent at the newest turn of ``selected`` and its ancestry."""
    if not selected:
        return
    max_turn = max(selected.keys())
    agent._turn_index = max_turn
    agent._branch_id = selected[max_turn]
    agent._parent_branch_path = [
        (t, selected[t])
        for t in sorted(selected.keys())
        if 0 < t < max_turn and selected[t] > 0
    ]
    logger.debug(
        "Turn/branch state restored",
        agent=agent_name,
        turn_index=max_turn,
        branch_id=agent._branch_id,
        parent_path_len=len(agent._parent_branch_path),
    )


def align_agent_name(agent, agent_name: str) -> None:
    """Force ``agent`` to identify as ``agent_name`` after resume.

    Rebuilding can generate a different runtime name, which would split reads and
    writes across namespaces. All subsystem name caches are aligned to the saved
    namespace.
    """
    if getattr(agent, "config", None) is not None:
        agent.config.name = agent_name
    executor = getattr(agent, "executor", None)
    if executor is not None and hasattr(executor, "_agent_name"):
        executor._agent_name = agent_name
    trigger_manager = getattr(agent, "trigger_manager", None)
    if trigger_manager is not None and hasattr(trigger_manager, "_agent_name"):
        trigger_manager._agent_name = agent_name
    compact_manager = getattr(agent, "compact_manager", None)
    if compact_manager is not None and hasattr(compact_manager, "_agent_name"):
        compact_manager._agent_name = agent_name


def _apply_restore_elision(agent: Any) -> None:
    """Re-apply tool-result elision after restoring/rebuilding a conversation.

    Rebuilds restore tool outputs elided during live turns, so re-apply
    elision when the estimated prompt is already past the compact threshold
    (prevents the first resumed LLM call from overflowing). Elision is a
    compact companion: it only fires under real pressure.
    """
    controller = getattr(agent, "controller", None)
    if controller is None:
        return
    config = getattr(controller, "config", None)
    if config is None or not getattr(config, "elide_tool_results", False):
        return
    compact = getattr(agent, "compact_manager", None)
    starts_at = (
        compact.config.starts_at
        if compact is not None and compact.config.enabled
        else 0
    )
    if starts_at and estimate_tokens(controller.conversation) >= starts_at:
        read_known_files(agent)
        elide_stale_tool_results(controller.conversation)


def _reapply_options(agent: Any, agent_name: str, attribute: str) -> None:
    options = getattr(agent, attribute, None)
    if options is None:
        return
    try:
        options.apply()
    except Exception as exc:  # pragma: no cover - resume continues without options
        message = f"Failed to reapply {attribute.replace('_', ' ')}"
        logger.warning(message, agent=agent_name, error=str(exc))


def inject_saved_state(
    agent,
    store: SessionStore,
    agent_name: str,
    saved: SavedConversation | None = None,
    *,
    keep_model: bool = False,
) -> None:
    """Restore identity, conversation, prompt, branch, scratchpad and pending work.

    ``saved`` is the conversation as already read from ``store`` for this
    resume; without it, or when the store moved on since, it is read here.
    ``keep_model`` says that the caller chose the model, so the saved one is not used.
    """
    built_prompt = agent.controller.conversation.get_system_message()
    align_agent_name(agent, agent_name)
    prepared = prepare_clean_checkpoint(agent, store, agent_name)
    clean_checkpoint = prepared is not None
    window = None
    events: list[dict] = []
    if not clean_checkpoint:
        if saved is None or not saved.is_current():
            saved = SavedConversation(store, agent_name)
        window, events, prepared = saved.window, saved.events, saved.prepared
    if window is not None:
        logger.info(
            "Resume read the post-cutoff window",
            agent=agent_name,
            events=len(events),
            skipped=window.skipped,
        )
    agent._context_cutoff_event_id = (
        prepared.get("context_cutoff_event_id", 0) if prepared is not None else 0
    )
    loaded = (
        _LoadedConversation(prepared["messages"]) if clean_checkpoint else saved.loaded
    )
    saved_messages = loaded.messages
    installed = None
    if saved_messages is not None:
        installed = _build_conversation(
            with_system_prompt(saved_messages, built_prompt)
        )
        agent.controller.conversation = installed
        _apply_restore_elision(agent)
        logger.info(
            "Conversation restored", agent=agent_name, messages=len(saved_messages)
        )

    if clean_checkpoint:
        selected = prepared["selected"]
        agent._turn_index = max(selected)
        agent._branch_id = selected[agent._turn_index]
        agent._parent_branch_path = [
            (t, selected[t]) for t in sorted(selected) if t < agent._turn_index
        ]
    elif prepared is not None:
        _apply_selected_branches(agent, agent_name, saved.selected)
    else:
        _restore_turn_branch_state(agent, store, agent_name, events)

    persisted = load_persisted_branch_view(store, agent_name)
    replay_view = persisted if events else None
    already_installed = (
        loaded.full_replay
        and agent.controller.conversation is installed
        and loaded.branch_view == replay_view
    )
    if (
        prepared is None
        and not already_installed
        and (
            snapshot_mismatches_branch(store, agent, agent_name)
            or snapshot_needs_settled_tool_replay(
                events, persisted, snapshot=saved_messages
            )
        )
    ):
        logger.info("Replaying target branch for resume", agent=agent_name)
        replayed = replayed_messages_for(
            store, agent_name, events, branch_view=replay_view
        )
        if replayed:
            agent.controller.conversation = _build_conversation(
                with_system_prompt(replayed, built_prompt)
            )
            _apply_restore_elision(agent)

    pad = agent.session.scratchpad
    pad_data = store.load_scratchpad(agent_name)
    legacy_native_options = pad_data.get("__native_tool_options__")
    if legacy_native_options:
        pad.set("__native_tool_options__", legacy_native_options)
    count = restore_scratchpad(store, agent_name, pad, settled=clean_checkpoint)
    if count or pad_data:
        logger.info("Notes restored", agent=agent_name, notes=count)
    restore_skill_toggles(agent, pad_data)

    _reapply_options(agent, agent_name, "native_tool_options")
    _reapply_options(agent, agent_name, "tool_options")

    # Match SessionStore.get_resumable_events using the shared raw read.
    defer = getattr(agent, "_defer_resume_events", None)
    if window is not None and defer is not None:
        defer(partial(store.get_resumable_events, agent_name))
        resume_events = []
    elif window is not None:
        resume_events = store.get_resumable_events(agent_name)
    else:
        resume_events = normalize_resumable_events(
            dedupe_adjacent_duplicate_events(
                [event for event in events if not is_over(event, None)]
            )
        )
    if resume_events:
        agent._pending_resume_events = resume_events
        logger.info("Resume events loaded", agent=agent_name, count=len(resume_events))

    agent.trigger_manager.ends_before = store.load_timer_ends(agent_name)
    saved_triggers = _allowed_triggers(agent, store.load_triggers(agent_name))
    if saved_triggers:
        agent._pending_resume_triggers = saved_triggers
        logger.info(
            "Resumable triggers loaded", agent=agent_name, count=len(saved_triggers)
        )

    # Restore persisted model/plugin selections before the store is attached.
    try:
        restore_selections(agent, store, keep_model=keep_model)
    except Exception:  # pragma: no cover - resume continues without selections
        logger.warning("selection restore failed", agent=agent_name, exc_info=True)
    try:
        _vouch_rows(agent, store, agent_name)
    except Exception:
        logger.warning("Rows of a session not looked at", exc_info=True)
    rebuild_system_prompt(agent, store)
    agent.workspace.tell_after_resume()

    stage_resume_compact_state(agent, store, agent_name, prepared)
    unread = 0 if clean_checkpoint else saved.unread_events
    note = note_unreadable(store, agent_name, entries=unread)
    if note is not None and window is None:
        agent._pending_resume_events = [*resume_events, note]
    if saved is not None:
        saved.installed()


def _vouch_rows(agent: Any, store: SessionStore, agent_name: str) -> None:
    """Have the session say of what it keeps for ``agent`` beside its config, and what
    that may use, that it is known here."""
    left = getattr(agent, "left_out", None)
    if left is None:
        return
    saved = store.state.get(EMBEDDING_KEY)
    left.search(saved)
    parts = list(search_part(saved)) if isinstance(saved, Mapping) else []
    parts = [one for one in parts if left.may_use(one, saved)]
    for row in OPTION_ROWS:
        saved = store.state.get(f"{agent_name}:{row}") or {}
        parts += [
            one
            for one in option_parts(row, saved)
            if left.may_use(one, saved[one.name])
        ]
    saved = store.load_triggers(agent_name)
    parts += [one for one in trigger_parts(saved) if left.may_use(one, None)]
    parts += left.guards.standing_here(agent)
    limited = limits_of(agent) is not None
    vouch(store, parts, limited=limited)
    left.guards.allowed = hold_allowed(store, agent_name, left.may_use, limited=limited)


def _allowed_triggers(agent: Any, saved: list[dict]) -> list[dict]:
    """The saved triggers that may be made again; the others are only kept."""
    left = getattr(agent, "left_out", None)
    if left is None:
        return saved
    allowed = left.triggers(saved)
    agent.trigger_manager.only_kept = left.held_triggers()
    return allowed


def _rebuild_agent(
    *,
    config_path: str,
    config_snapshot: dict[str, Any],
    llm: Any,
    io_kwargs: dict[str, Any],
    pwd: str | None = None,
    saved_model: str | None = None,
) -> Agent:
    """Build the ``Agent`` from saved meta.

    Prefer a resolvable config path, then fall back to the embedded snapshot for
    cross-node or inline-spawn sessions. Non-strict construction lets users open
    saved history even when the original model profile is unavailable.
    ``saved_model`` runs it unless ``llm`` is given: picked, or that of its config.
    """
    if config_path := readable(config_path):
        try:
            path_obj = resolve_any_path(config_path)
        except (FileNotFoundError, ValueError):
            path_obj = None
        if path_obj is not None and path_obj.exists():
            with package_snapshot():
                cfg, left_out = sifted_config(load_agent_config(str(path_obj)))
                llm = llm or _pick_of(saved_model, cfg)
                agent = Agent(cfg, llm=llm, pwd=pwd, strict=False, **io_kwargs)
                agent.left_out = left_out or agent.left_out
                return agent
    if not config_snapshot:
        # Without a snapshot, callers must deploy the original config before retrying.
        raise FileNotFoundError(
            f"Agent config folder not found at {config_path!r} and the "
            "session has no config_snapshot to rebuild from"
        )
    known = built_known()
    filled, missing, left = sifted_snapshot(config_snapshot, known)
    cfg = saved_agent_config(filled)
    llm = llm or _pick_of(saved_model, cfg)
    agent = Agent(cfg, llm=llm, pwd=pwd, strict=False, **io_kwargs)
    agent.missing_keys.marks = missing
    agent.left_out.take(known, left)
    return agent


def _pick_of(saved_model: str | None, config: AgentConfig) -> str | None:
    """``saved_model``, unless it is only what the config names itself."""
    return None if saved_model == config.llm_profile else saved_model


def _rebuild_resumed_agent(
    store: SessionStore,
    session_path: str | Path,
    *,
    pwd_override: str | None,
    io_mode: str | None,
    llm: Any,
    input_module: InputModule | None,
    output_module: OutputModule | None,
) -> tuple[Agent, str]:
    """Rebuild an agent and return its persisted namespace before state injection."""
    meta = store.load_meta()

    config_type = meta.get("config_type")
    if config_type not in (None, "", "agent"):
        raise ValueError(
            f"Session config_type is {config_type!r}, not 'agent'. "
            "Resume the saved file via "
            "`Terrarium.resume(path)` / `engine.adopt_session(path)` "
            "(see kohakuterrarium.terrarium.resume.resume.resume_into_engine) "
            "which dispatches between the agent and terrarium rebuild "
            "paths."
        )

    config_path = meta.get("config_path", "")
    config_snapshot = meta.get("config_snapshot") or {}
    if not config_path and not config_snapshot:
        raise ValueError("Session has no config_path or config_snapshot in metadata")

    saved_pwd = meta.get("pwd")
    pwd = pwd_override or saved_pwd
    if not (pwd and os.path.isdir(pwd)):
        source = "override" if pwd_override else "saved"
        raise SessionNotResumableError(
            f"The {source} working directory is missing or invalid: {pwd!r}. "
            "Choose a replacement directory or open the session history."
        )

    io_kwargs: dict[str, Any] = {}
    if input_module is not None or output_module is not None:
        if input_module is not None:
            io_kwargs["input_module"] = input_module
        if output_module is not None:
            io_kwargs["output_module"] = output_module
    elif io_mode:
        inp, out = _create_io_modules(io_mode)
        io_kwargs["input_module"] = inp
        io_kwargs["output_module"] = out

    saved_model = None
    if not llm:
        try:
            saved_model = store.state.get(
                f"{meta.get('agents', ['agent'])[0]}:llm_profile"
            )
        except (KeyError, Exception):
            pass

    agent = _rebuild_agent(
        config_path=config_path,
        config_snapshot=config_snapshot,
        llm=llm,
        saved_model=saved_model,
        io_kwargs=io_kwargs,
        pwd=pwd,
    )
    agent_name = meta.get("agents", [agent.config.name])[0]
    return agent, agent_name


def _attach_resumed_agent(
    agent: Agent,
    store: SessionStore,
    session_path: str | Path,
    agent_name: str,
    *,
    mark_conversation_open: bool,
) -> tuple[Agent, SessionStore]:
    """Mark the conversation open and attach the store for continued turns."""
    if mark_conversation_open:
        _mark_conversation_open(store)
        store.update_status("running")
        record_hidden(store)
        leave_untold(store, session_agents(store, agent_name))
    agent.attach_session_store(store)

    logger.info("Agent resumed", agent=agent_name, session=str(session_path))
    return agent, store
