"""Rebuild agents from session files and restore their persisted runtime state."""

from collections.abc import Callable, Mapping
from contextlib import nullcontext
from functools import cached_property, partial
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.inputs import create_builtin_input
from kohakuterrarium.builtins.outputs import create_builtin_output
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.utils.deferred import import_module
from kohakuterrarium.core.agent.history.compact import stage_resume_compact_state
from kohakuterrarium.core.agent.history.selection import restore_selections
from kohakuterrarium.core.config.settings import OPTION_ROWS
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.core.config.foreign.parts import (
    option_parts,
    search_part,
    trigger_parts,
)
from kohakuterrarium.core.config.load import AgentConfig, load_agent_config
from kohakuterrarium.core.config.saved import saved_agent_config
from kohakuterrarium.core.config.settings import STARTED_WITH_STATE_KEY
from kohakuterrarium.core.conversation.elide import (
    elide_stale_tool_results,
    estimate_tokens,
)
from kohakuterrarium.core.known_files.record import read_known_files
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.external.binding import kind_of, model_of_saved
from kohakuterrarium.modules.input.base import InputModule
from kohakuterrarium.modules.output.base import OutputModule
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.packages.walk import package_snapshot
from kohakuterrarium.core.conversation.file_note import MODEL_GONE, is_over
from kohakuterrarium.session.own.allowed import hold_allowed
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.own.resuming import (
    built_known,
    readable,
    sifted_config,
    sifted_snapshot,
)
from kohakuterrarium.session.repair.note import add_file_note, note_unreadable
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    normalize_resumable_events,
)
from kohakuterrarium.session.pearls.deletion import record_hidden
from kohakuterrarium.session.pearls.read import session_agents
from kohakuterrarium.session.pearls.untold import leave_untold
from kohakuterrarium.session.resume.count import (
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
from kohakuterrarium.session.conversation.build import (
    build_conversation,
)
from kohakuterrarium.session.conversation.build import goes_on_from
from kohakuterrarium.session.conversation.line import (
    LogEnd,
    SavedLines,
    read_log_end,
)
from kohakuterrarium.session.resume.prompt import (
    rebuild_system_prompt,
    with_system_prompt,
)
from kohakuterrarium.session.resume.skills import restore_skill_toggles
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.tally import MODEL_TYPES
from kohakuterrarium.session.store.records.conversation.lines import LineLostError
from kohakuterrarium.session.store.records.state_rows import EMBEDDING_KEY
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.config_dir import is_folder

logger = get_logger(__name__)

line_from_log = deferred(
    "kohakuterrarium.session.conversation.older.rows:line_from_log"
)
is_behind = deferred("kohakuterrarium.session.conversation.older.rows:is_behind")
runs_before_rows = deferred(
    "kohakuterrarium.session.conversation.older.runs:runs_before_rows"
)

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


class SavedConversation:
    """One creature's saved conversation, read once for a resume.

    Each part is worked out when first asked for and kept, so that checking a
    session and restoring it share one read. ``count`` hears how far that is.
    A conversation without rows gets them here, so a store that a creature writes to is
    read on its own thread (``store.run``).
    """

    def __init__(
        self, store: SessionStore, namespace: str, count: RestoreCount | None = None
    ) -> None:
        self._store = store
        self._namespace = namespace
        self._count = count
        self._read_at = self._position()
        # How many rows of the log are damaged, once it was read for the conversation.
        self._unread: int | None = None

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
    def end(self) -> LogEnd | None:
        """The part of the log that the last row of the conversation needs, if it is
        enough."""
        try:
            return read_log_end(self._store, self._namespace, self._read_at[1])
        except LineLostError:
            return None

    @cached_property
    def log(self) -> list[dict]:
        """The whole event log."""
        with self._step(0, READ):
            return self._store.get_events(self._namespace)

    @property
    def unread_events(self) -> int:
        """How many rows of the whole log are damaged; 0 when only a part was read."""
        if self._unread is None and self.end is None:
            self._was_read(len(self.log))
        return self._unread or 0

    def _was_read(self, count: int) -> None:
        """The whole log was read and gave ``count`` events."""
        store, name = self._store, self._namespace
        there = store.event_seqs(name, 0, store.event_sequence(name))
        self._unread = len(there) - count

    @property
    def events(self) -> list[dict]:
        """The events that were read."""
        return self.log if self.end is None else self.end.events

    @cached_property
    def line(self) -> dict | None:
        """The conversation the creature goes on with; None when nothing was said."""
        line = self._saved_line()
        if not self._store.read_only:
            runs_before_rows(self._store)
        return line

    def _is_behind(self) -> bool:
        """Whether something saved by an earlier KT knows more than the rows."""
        store, name = self._store, self._namespace
        segments = store.conversation.segments
        has_older = segments is not None and segments.rows(name)
        return bool(has_older) and is_behind(store, name, self.end.events)

    def _saved_line(self) -> dict | None:
        store, name, chosen = self._store, self._namespace, self._read_at[1]
        if self.end is not None and not self._is_behind():
            found = SavedLines(store, name, self.end.events, self.end.pairs)
            if (line := found.newest(chosen)) is not None:
                return line
        with self._step(0, REBUILT):
            line = line_from_log(store, name, chosen, self._was_read)
        # With the rows that are there now, the end of the log may be enough.
        self.__dict__.pop("end", None)
        return line

    @property
    def selected(self) -> dict[int, int]:
        """The branch of every turn of the conversation."""
        return self.line["selected"] if self.line is not None else {}

    def final_messages(self) -> list[dict]:
        """The messages a resume ends up with."""
        messages = self.line["messages"] if self.line is not None else []
        self._reached(REBUILT)
        return messages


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
    if saved is None or not saved.is_current():
        saved = SavedConversation(store, agent_name)
    line, end = saved.line, saved.end
    if end is not None:
        logger.info(
            "Resume read the end of the log",
            agent=agent_name,
            events=len(end.events),
            skipped=end.skipped,
        )
    agent._context_cutoff_event_id = line["context_cutoff_event_id"] if line else 0
    if line is not None:
        messages = line["messages"]
        installed = build_conversation(with_system_prompt(messages, built_prompt))
        goes_on_from(installed, line)
        _apply_selected_branches(agent, agent_name, line["selected"])
        agent.controller.conversation = installed
        _apply_restore_elision(agent)
        logger.info("Conversation restored", agent=agent_name, messages=len(messages))

    pad = agent.session.scratchpad
    pad_data = store.load_scratchpad(agent_name)
    legacy_native_options = pad_data.get("__native_tool_options__")
    if legacy_native_options:
        pad.set("__native_tool_options__", legacy_native_options)
    count = restore_scratchpad(store, agent_name, pad, settled=False)
    if count or pad_data:
        logger.info("Notes restored", agent=agent_name, notes=count)
    restore_skill_toggles(agent, pad_data)

    _reapply_options(agent, agent_name, "native_tool_options")
    _reapply_options(agent, agent_name, "tool_options")

    # Match SessionStore.get_resumable_events using the shared raw read.
    defer = getattr(agent, "_defer_resume_events", None)
    if end is not None and defer is not None:
        defer(partial(store.get_resumable_events, agent_name))
        resume_events = []
    elif end is not None:
        resume_events = store.get_resumable_events(agent_name)
    else:
        resume_events = normalize_resumable_events(
            dedupe_adjacent_duplicate_events(
                [event for event in saved.events if not is_over(event, None)]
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
    gone = None
    try:
        gone = restore_selections(agent, store, keep_model=keep_model)
    except Exception:  # pragma: no cover - resume continues without selections
        logger.warning("selection restore failed", agent=agent_name, exc_info=True)
    try:
        _vouch_rows(agent, store, agent_name)
    except Exception:
        logger.warning("Rows of a session not looked at", exc_info=True)
    rebuild_system_prompt(agent, store)
    agent.workspace.tell_after_resume()

    stage_resume_compact_state(agent, store, agent_name, line)
    unread = saved.unread_events
    notes = [note_unreadable(store, agent_name, entries=unread)]
    if gone is not None:
        model, error = gone
        on = "" if getattr(agent.llm, "stands_in", False) else agent.llm_identifier()
        facts = {"model": model, "error": error, "now": on}
        notes.append(add_file_note(store, MODEL_GONE, agent=agent_name, **facts))
    if (notes := [note for note in notes if note is not None]) and end is None:
        agent._pending_resume_events = [*resume_events, *notes]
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
    model_for: Callable[[AgentConfig], str | None],
) -> Agent:
    """Build the ``Agent`` from saved meta.

    Prefer a resolvable config path, then fall back to the embedded snapshot for
    cross-node or inline-spawn sessions. Non-strict construction lets users open
    saved history even when the original model profile is unavailable.
    ``model_for`` says what runs a config unless ``llm`` is given, None for its own.
    """
    if config_path := readable(config_path):
        try:
            path_obj = resolve_any_path(config_path)
        except (FileNotFoundError, ValueError):
            path_obj = None
        if path_obj is not None and path_obj.exists():
            with package_snapshot():
                cfg, left_out = sifted_config(load_agent_config(str(path_obj)))
                llm = llm or model_for(cfg)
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
    llm = llm or model_for(cfg)
    agent = Agent(cfg, llm=llm, pwd=pwd, strict=False, **io_kwargs)
    agent.missing_keys.marks = missing
    agent.left_out.take(known, left)
    return agent


def model_to_build(store: SessionStore, name: str, config: AgentConfig) -> str | None:
    """The model that the creature ``name`` of ``store`` has to be built with, None where
    ``config`` or the default model does; see :func:`model_of_saved` (blocking)."""

    def ran_on() -> list[str]:
        events, _ = store.usage_events(name)
        told = MODEL_TYPES - {"subagent_call"}
        named = [one.get("llm_name") for one in events if one.get("type") in told]
        return [str(one) for one in reversed(named) if one]

    try:
        return model_of_saved(config, store.state, name, ran_on)
    except Exception:
        logger.warning("Model of a saved creature not read", exc_info=True)
        return None


def _started_with(store: SessionStore, name: str, config: AgentConfig) -> str | None:
    """The model named when the creature was started, unless ``config`` names it or it
    makes another kind of creature."""
    model = store.state.get(f"{name}:{STARTED_WITH_STATE_KEY}")
    if not model or model == config.llm_profile:
        return None
    return model if kind_of(config, model) == kind_of(config) else None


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
    if not (pwd and is_folder(pwd)):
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

    saved_name = meta.get("agents", ["agent"])[0]

    def model_for(config: AgentConfig) -> str | None:
        own = model_to_build(store, saved_name, config)
        return own or _started_with(store, saved_name, config)

    agent = _rebuild_agent(
        config_path=config_path,
        config_snapshot=config_snapshot,
        llm=llm,
        model_for=model_for,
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
