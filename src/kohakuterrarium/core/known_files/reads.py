"""Which files a creature has read and may write to, kept in its session."""

from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _key(agent: Any) -> str:
    return f"{agent.config.name}:files_read"


def follow_file_reads(agent: Any) -> None:
    """Take back what the session of ``agent`` says it has read, and keep that up to date."""
    state = getattr(agent, "_file_read_state", None)
    if not isinstance(state, FileReadState):
        return
    store = agent.session_store
    if store is None:
        state.on_read = None
        return
    try:
        rows = store.state.get(_key(agent))
    except (AttributeError, KeyError):
        rows = None
    state.load(rows, agent.executor._working_dir)
    state.on_read = partial(_keep, agent)
    if state.rows(agent.executor._working_dir) != (rows or []):
        _keep(agent)


def moved_file_reads(agent: Any, folder: Path) -> FileReadState:
    """What ``agent`` has read, for the same files in its new working ``folder``."""
    former, state = getattr(agent, "_file_read_state", None), FileReadState()
    if isinstance(former, FileReadState):
        state.load(former.rows(agent.executor._working_dir), folder)
        state.on_read = former.on_read
    return state


def _keep(agent: Any) -> None:
    store = agent.session_store
    if store is None:
        return
    rows = agent._file_read_state.rows(agent.executor._working_dir)
    try:
        store.submit(store.state.__setitem__, _key(agent), rows)
    except Exception as e:  # noqa: BLE001 - the running agent still knows them
        logger.warning("Files that were read not saved", error=str(e))


__all__ = ["follow_file_reads", "moved_file_reads"]
