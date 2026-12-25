"""Routes writes of the notes and the scratchpad, and plugin timings, to the outputs."""

from typing import Any

from kohakuterrarium.core.agent.notes.parts import teller, tell_or_keep
from kohakuterrarium.core.agent.notes.standing import wire_guards
from kohakuterrarium.core.incoming.startup_output import output_turn
from kohakuterrarium.core.metrics_hook import metrics
from kohakuterrarium.core.memory.kept.notes import KeptHost, KeptNotes
from kohakuterrarium.core.memory.model import (
    CHANGED_EVENT,
    TOOL_NAME,
    NoteChange,
    Pair,
)
from kohakuterrarium.core.memory.store import NotesHost, notes_of
from kohakuterrarium.core.memory.team.notes import TeamNotes
from kohakuterrarium.packages.installed.at_fault import package_of
from kohakuterrarium.core.conversation.file_note import CALL_UNCHECKED, PLUGIN_FAILED
from kohakuterrarium.core.shown_name import shown_name as shown_name
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


_TOKEN_KEYS = ("prompt_tokens", "completion_tokens", "cached_tokens", "total_tokens")


def init_branch_state(agent: Any) -> None:
    """Initialize output wiring, branch lineage, turn text, and token state."""
    agent._wiring_resolver = None
    agent._turn_index = 0
    agent._branch_id = 0
    agent._parent_branch_path = []
    # Whether the user was told that the working folder is not there.
    agent._folder_gone_told = False
    agent._last_turn_text = []
    # Whether the last turn has nothing more to do but to be put away.
    agent.turn_over = True
    agent._turn_usage_accum = dict.fromkeys(_TOKEN_KEYS, 0)


def _live_path(agent: Any) -> set[Pair]:
    """The turns and branches the agent's conversation consists of."""
    path = {tuple(pair) for pair in getattr(agent, "_parent_branch_path", None) or ()}
    return path | {(getattr(agent, "_turn_index", 0), getattr(agent, "_branch_id", 0))}


def _current_pair(agent: Any) -> Pair | None:
    turn, branch, _ = output_turn(agent, CHANGED_EVENT)
    if type(turn) is int and type(branch) is int and turn > 0 and branch > 0:
        return turn, branch
    return None


def _record_note(agent: Any, change: NoteChange) -> None:
    output = getattr(agent, "_session_output", None)
    if output is not None:
        output.record_note(change)
    _tell_clients(agent, change)


def _tell_clients(agent: Any, change: NoteChange) -> None:
    router = getattr(agent, "output_router", None)
    if router is not None:
        name = agent.config.name
        router.notify_activity(
            CHANGED_EVENT,
            f"[{name}] {'delete' if change.text is None else 'write'} {change.name}",
            metadata={**change.payload(), "agent": name},
        )


def open_text(agent: Any) -> str:
    """What the creature is saying now and its session has no event of yet."""
    output = getattr(agent, "_session_output", None)
    return output.open_text() if output is not None else ""


def _record_notes_seen(agent: Any, ids: list[str], pair: Pair | None) -> None:
    output = getattr(agent, "_session_output", None)
    if output is not None:
        output.record_notes_seen(ids, pair)


_NOTES_HOST = NotesHost(
    path=_live_path,
    pair=_current_pair,
    changed=_record_note,
    seen=_record_notes_seen,
)


# The session that changes a kept note records it; the others only show it.
_KEPT_HOST = KeptHost(changed=_record_note, noticed=_tell_clients)


def wire_memory(agent: Any) -> None:
    """Let the notes follow the agent's branches and report every change."""
    notes = notes_of(agent)
    agent.kept_notes = agent.team_notes = None
    if notes is None:
        return
    notes.bind(agent, _NOTES_HOST)
    if (agent.config.memory or {}).get("enabled", True):
        agent.kept_notes = KeptNotes(agent, notes, _KEPT_HOST)
        agent.team_notes = TeamNotes(
            agent,
            notes,
            changed=_record_note,
            noticed=_tell_clients,
            name_of=shown_name,
        )
        tool = agent.registry.get_tool(TOOL_NAME)
        if tool is not None:
            tool.has_team = agent.team_notes.shared


def wire_scratchpad_observer(agent: Any) -> None:
    """Route writes of the scratchpad's code entries to the agent's output router.

    No-op when session / scratchpad / router is missing.
    """
    session = getattr(agent, "session", None)
    if session is None:
        return
    pad = getattr(session, "scratchpad", None)
    if pad is None or not hasattr(pad, "set_write_observer"):
        return
    agent_name = agent.config.name
    router = getattr(agent, "output_router", None)
    if router is None:
        return

    def _observe(key: str, action: str, size_bytes: int) -> None:
        try:
            router.notify_activity(
                "scratchpad_write",
                f"[{agent_name}] {action} {key}",
                metadata={
                    "agent": agent_name,
                    "key": key,
                    "action": action,
                    "size_bytes": size_bytes,
                },
            )
        except Exception as e:  # pragma: no cover — observability
            logger.debug("scratchpad_write emit failed", error=str(e), exc_info=True)

    pad.set_write_observer(_observe)


def wire_plugin_hook_timing(agent: Any) -> None:
    """Route plugin hook timings to agent output and process metrics.

    No-op when the plugin callback hook is unavailable.
    """
    plugins = getattr(agent, "plugins", None)
    if plugins is None or not hasattr(plugins, "set_hook_timing_callback"):
        return
    router = getattr(agent, "output_router", None)
    if router is None:
        return

    def _observe(hook: str, plugin: str, duration_ms: float, blocked: bool) -> None:
        try:
            router.notify_activity(
                "plugin_hook_timing",
                f"[{plugin}] {hook} {duration_ms:.2f}ms",
                metadata={
                    "hook": hook,
                    "plugin": plugin,
                    "duration_ms": duration_ms,
                    "blocked": blocked,
                },
            )
        except Exception as e:  # pragma: no cover — observability
            logger.debug(
                "plugin_hook_timing emit failed",
                error=str(e),
                exc_info=True,
            )
        try:
            metrics.observe_plugin_hook(plugin, hook, duration_ms)
            if blocked:
                metrics.observe_error("plugin")
        except Exception:  # pragma: no cover — observability
            pass

    plugins.set_hook_timing_callback(_observe)


def wire_plugin_failures(agent: Any) -> None:
    """Tell the user the first time that a hook of a plugin fails.

    A call that went on without the check of a guard is told every time.
    Until the creature takes its first event that is a note of its config.
    """

    def _tell(plugin: str, hook: str, error: str, unchecked: str | None = None) -> None:
        note = {"kind": PLUGIN_FAILED, "plugin": plugin, "hook": hook, "error": error}
        if unchecked is not None:
            note |= {"kind": CALL_UNCHECKED, "tool": unchecked}
        if package := package_of(agent.plugins.get_plugin(plugin)):
            note["package"] = package
        tell_or_keep(agent, note)

    agent.plugins.tell_note = teller(agent)
    agent.plugins.set_failure_callback(_tell)
    wire_guards(agent)


def build_session_info(agent: Any, tokens_view: str) -> dict[str, Any]:
    """Build agent and token-usage data for a ``session_info`` payload.

    Without a session store, the token value retains the selected view's shape:
    a mapping for ``"own"`` or a list for ``"all_loops"``.
    """
    info: dict[str, Any] = {"agent": agent.config.name}
    store = getattr(agent, "session_store", None)
    if store is None:
        info["tokens"] = [] if tokens_view == "all_loops" else {}
        return info
    if tokens_view == "all_loops":
        info["tokens"] = store.token_usage_all_loops()
    else:
        info["tokens"] = store.token_usage(agent.config.name)
    return info
