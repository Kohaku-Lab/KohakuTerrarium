"""Agent compact-model helpers.

Agent compaction helpers for overflow recovery and dedicated LLM selection.
"""

from collections.abc import Callable, Set
from dataclasses import dataclass
from typing import Any
from weakref import ReferenceType, ref

from kohakuterrarium.bootstrap.llm import create_llm_from_profile_name, stated_knobs
from kohakuterrarium.session.conversation.chosen import (
    live_branch_path,
    load_persisted_branch_view,
)
from kohakuterrarium.core.compact.manager import CompactManager
from kohakuterrarium.core.conversation.elide import (
    elide_after_compact,
    shorten_messages,
)
from kohakuterrarium.core.known_files.record import keep_known_files
from kohakuterrarium.core.token_ledger import context_figures
from kohakuterrarium.llm.base import fork_llm
from kohakuterrarium.llm.profiles.context import (
    CONTEXT_SELECTION_KEY,
    context_size_or_none,
)
from kohakuterrarium.llm.profiles.compaction.length import USUAL_LENGTH, room_for
from kohakuterrarium.llm.profiles.variations import (
    _SHORTHAND_SELECTION_KEY as SHORTHAND,
)
from kohakuterrarium.llm.profiles.variations import parse_variation_selector
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


_NOTHING_COMPACTED = {"compact_count": 0, "last_compact_time": 0.0}


@dataclass
class _ResumeCompactState:
    """Compact metadata for one restored conversation and manager lifetime."""

    store: ReferenceType
    namespace: str
    conversation: ReferenceType
    path: dict[int, int]
    persisted_view: dict[int, int] | None
    context_cutoff: int
    count: int
    cooldown: float
    manager: ReferenceType | None = None


def stage_resume_compact_state(
    agent: Any, store: Any, namespace: str, prepared: dict | None
) -> None:
    """Stage selected compact metadata after installing the restored conversation."""
    agent._resume_compact_state = None
    conversation = agent.controller.conversation
    try:
        compact = prepared["compact_state"] if prepared else _NOTHING_COMPACTED
        agent._resume_compact_state = _ResumeCompactState(
            ref(store),
            namespace,
            ref(conversation),
            live_branch_path(agent),
            load_persisted_branch_view(store, namespace),
            getattr(agent, "_context_cutoff_event_id", 0),
            int(compact["compact_count"]),
            float(compact["last_compact_time"]),
        )
    except (KeyError, TypeError, ValueError):
        return
    manager = getattr(agent, "compact_manager", None)
    if manager is not None:
        restore_resume_compact_state(manager, store, namespace)


def stage_live_compact_state(agent: Any, store: Any, namespace: str) -> None:
    """Keep the running manager's compact state when its store is replaced."""
    manager = getattr(agent, "compact_manager", None)
    conversation = getattr(getattr(agent, "controller", None), "conversation", None)
    if manager is None or conversation is None:
        return
    agent._resume_compact_state = _ResumeCompactState(
        ref(store),
        namespace,
        ref(conversation),
        live_branch_path(agent),
        load_persisted_branch_view(store, namespace),
        getattr(agent, "_context_cutoff_event_id", 0),
        manager._compact_count,
        manager._last_compact_time,
        ref(manager),
    )


def restore_resume_compact_state(
    manager: CompactManager, store: Any, namespace: str
) -> bool:
    """Seed a restored manager once, or retain its newer live compact state."""
    agent = getattr(manager, "_agent", None)
    saved = getattr(agent, "_resume_compact_state", None)
    if saved is None:
        return False
    source = saved.store()
    path = live_branch_path(agent)
    if (
        source is None
        or store is not None
        and source is not store
        or saved.namespace != namespace
        or saved.conversation() is not agent.controller.conversation
        or saved.persisted_view != load_persisted_branch_view(source, namespace)
        or saved.context_cutoff != getattr(agent, "_context_cutoff_event_id", 0)
        or any(path.get(turn) != branch for turn, branch in saved.path.items())
        or saved.manager is None
        and path != saved.path
        or saved.manager is not None
        and saved.manager() is not manager
    ):
        agent._resume_compact_state = None
        return False
    if saved.manager is None:
        manager._compact_count = saved.count
        manager._last_compact_time = saved.cooldown
        saved.manager = ref(manager)
    return True


class AgentCompactMixin:
    """Mixin providing compact-LLM construction helpers."""

    llm: Any
    config: Any
    compact_manager: Any
    _llm_is_given: bool
    # What a host keeps the conversation to with every model, 0 for all that one holds,
    # and who hears of a context that is chosen with a model.
    conversation_length: int | None = None
    _hears_length: Callable[[int], None] | None = None

    @property
    def compact_rounds(self) -> int:
        """Compaction rounds completed on this agent's conversation."""
        manager = getattr(self, "compact_manager", None)
        return int(getattr(manager, "_compact_count", 0) or 0)

    def context_emptied(self) -> None:
        """Say that nothing said so far is in the conversation, nor in a summary of it.

        For within a change that takes everything out of it; what was said must be
        recorded.
        """
        if (store := getattr(self, "session_store", None)) is not None:
            self._context_cutoff_event_id = store.max_event_id(self.config.name)

    def keep_conversation_to(
        self, tokens: int | None, hears: Callable[[int], None] | None = None
    ) -> None:
        """Keep the conversation to ``tokens`` with every model, and tell every display
        when that is new.

        0 is all that the model holds; None gives the length back to the config. A
        context that is chosen with a model is the length from then on, and ``hears``
        is told of it. An agent that does not compact its conversation itself is left
        alone.
        """
        if self.compact_manager is None:
            return
        before = context_figures(self)
        self.conversation_length, self._hears_length = tokens, hears
        self._follow_length()
        if context_figures(self) != before:
            self._publish_session_info()

    def _follow_length(self) -> None:
        """Have the models and the compactions work for the length that holds now."""
        if self.compact_manager is None:
            return
        length, config = self.conversation_length, self.compact_manager.config
        self._give_room(self.llm)
        self._give_room(self.compact_manager._llm)
        if length is None:
            config.usual, config.chosen = None, self._picked_context()
        elif length == USUAL_LENGTH:
            config.usual, config.chosen = length, None
        else:
            config.usual, config.chosen = None, length
        config.follow_window(room_of(self.llm).tokens or config.max_tokens)

    def _give_room(self, llm: Any) -> None:
        """Have ``llm`` work with as much of its window as the length needs."""
        own = getattr(llm, "_profile_max_context", 0)
        if self.conversation_length is None or not own:
            return
        window = getattr(llm, "_profile_context_window", None)
        llm._profile_max_context = room_for(self.conversation_length, own, window)

    def _picked_context(self) -> int | None:
        """The context that the user chose together with the model."""
        _, options = parse_variation_selector(self.chosen_model())
        named = options.get(CONTEXT_SELECTION_KEY) or options.get(SHORTHAND, "")
        return context_size_or_none(named)

    def shorten_old_results(
        self,
        keep: Set[str] = frozenset(),
        shorter: Callable[[str], str] | None = None,
    ) -> int:
        """Keep only the first lines of the tool results its model has answered.

        For a conversation that goes on after such a pause that no provider has it in
        its cache any more. Results of the tools in ``keep`` stay whole. An agent that
        does not compact its conversation itself is left alone. ``shorter`` says what
        is left of the text of each answered message. Returns how many results it
        shortened.
        """
        if self.compact_manager is None:
            return 0
        keep_known_files(self)
        if shorter is not None:
            shorten_messages(self.controller.conversation, shorter)
        return elide_after_compact(self.controller, keep)

    def _wire_overflow_rescue(self) -> None:
        """Point the active provider's overflow hook at the compact manager.

        The rescue is best-effort: an injected provider only needs the
        ``LLMProvider`` protocol, which doesn't guarantee writable
        attributes (``__slots__`` classes reject the assignment)."""
        if getattr(self, "compact_manager", None) is None:
            return
        try:
            self.llm._overflow_rescue = self.compact_manager.rescue_overflow
        except (AttributeError, TypeError):
            logger.debug(
                "Provider does not accept the overflow-rescue hook; skipping",
                provider=type(self.llm).__name__,
            )

    def _build_own_llm(self) -> Any:
        """A separate instance of the live model, for work beside the creature's turns.

        It is never another model than the one of the turns: what cannot be built
        again by its name is forked, and a provider without forks is shared.
        """
        name = getattr(self.llm, "_llm_identifier", "")
        if name and not self._llm_is_given:
            try:
                llm = create_llm_from_profile_name(name, **stated_knobs(self.config))
                self.follow_key_choice(llm)
                return llm
            except Exception as e:
                logger.warning(
                    "Failed to build a separate LLM; falling back to active provider",
                    agent_name=self.config.name,
                    profile=name,
                    error=str(e),
                    exc_info=True,
                )
        return fork_llm(self.llm)


def restore_compact_state_from_session(
    manager: CompactManager, session_store: Any, agent_name: str
) -> None:
    """Restore the persisted compact count and cooldown timestamp.

    Restoring both values prevents a quick resume from bypassing the cooldown
    while retaining display continuity for the compact count.
    """
    if restore_resume_compact_state(manager, session_store, agent_name):
        return
    lines = getattr(session_store, "lines", None)
    row = next(lines.heads(agent_name), (0, None))[1] if lines is not None else None
    if not isinstance(row, dict):
        return
    path = {turn: branch for turn, branch in row["path"]}
    if path == live_branch_path(manager._agent):
        manager._compact_count = row["compact"]["compact_count"]
        manager._last_compact_time = row["compact"]["last_compact_time"]
