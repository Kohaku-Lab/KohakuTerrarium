"""Per-agent runtime working-directory controller.

Composition helper attached to :class:`~kohakuterrarium.core.agent.Agent`
as ``agent.workspace``. Switches the agent's effective ``cwd`` mid-session
without rebuilding the agent.

Refresh checklist (kept in lockstep with ``bootstrap/agent_init``):

* ``agent.executor._working_dir`` — every ``ToolContext`` is built from
  this on demand (see ``Executor._build_tool_context``), so updating
  the attribute is enough — no per-tool reset needed.
* ``agent._path_guard`` is rebuilt with the new cwd (and the same
  ``mode``) and re-pointed at ``executor._path_guard``. Without this,
  paths inside the new tree would still trip the warn-once guard.
* ``agent.known_files`` takes in the paths named so far, which start in the
  old folder, and the model hears of the new one beside its next message.
* ``agent._file_read_state`` is replaced: what was read in the old folder
  counts for the file at the same place in the new one, if it holds the same.
* Sub-agents share the parent's executor reference
  (``subagent_manager._parent_executor``), so their tool contexts
  pick up the new cwd automatically.
* ``agent.session_store.meta["pwd"]`` is updated, except by a bud with a copy
  of the project for itself, so resume restores
  the latest cwd, not the initial one.

Constraints:

* Reject while a turn runs (``agent.running_turn``) — switching mid-turn
  would let some in-flight tools see the old cwd while others see the
  new one. Callers should interrupt first.
* Process-wide ``os.chdir`` is *not* called: the serving manager runs
  many agents in one process; chdir would cross-contaminate cwd for
  every agent.
"""

import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.conversation.sent_prompt import sent_prompt
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.known_files.reads import moved_file_reads
from kohakuterrarium.core.known_files.record import keep_known_files
from kohakuterrarium.core.tools.gate import visible_tool_names
from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.modules.plugin.base import PluginLockedError
from kohakuterrarium.prompt.aggregator import names_folder, works_in_folder
from kohakuterrarium.prompt.framework_hints import system_line, working_folder_line
from kohakuterrarium.utils.file.guard import PathBoundaryGuard
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import default_workdir

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

logger = get_logger(__name__)

_ANOTHER_BEFORE = (
    "It is another one from now on. What was done before was right for the folder of "
    "that time: go on here, there is nothing to excuse."
)


class WorkspaceController:
    """Switch the agent's tool-side working directory at runtime."""

    def __init__(self, agent: "Agent") -> None:
        self._agent = agent
        self.move_pending = False
        self.move_boundary = None
        # When the pending move was asked for, on the inbox's clock.
        self.move_requested_at: float | None = None

    def request_move(self, boundary: Callable[[], Awaitable[Any]]) -> None:
        """Hold back new events until the move at the end of the turn is done."""
        self.move_pending = True
        self.move_boundary = boundary
        self.move_requested_at = time.monotonic()

    def release_move(self) -> None:
        """Let events through again once the move has succeeded or failed."""
        self.move_pending = False
        self.move_boundary = None
        self.move_requested_at = None

    def require_input_available(self) -> None:
        if self.move_pending:
            raise WorkspaceMoveError(
                "pwd_change_pending",
                "The session is waiting to change working directory",
            )

    def snapshot_runtime(self) -> tuple:
        agent = self._agent
        executor = agent.executor
        return (
            executor._working_dir,
            getattr(agent, "_path_guard", None),
            getattr(executor, "_path_guard", None),
            getattr(agent, "_file_read_state", None),
            getattr(executor, "_file_read_state", None),
        )

    def restore_runtime(self, state: tuple) -> None:
        agent = self._agent
        executor = agent.executor
        (
            executor._working_dir,
            agent._path_guard,
            executor._path_guard,
            agent._file_read_state,
            executor._file_read_state,
        ) = state

    def get(self) -> str:
        """Return the agent's current resolved cwd as a string."""
        executor = getattr(self._agent, "executor", None)
        wd = getattr(executor, "_working_dir", None) if executor else None
        if wd is None:
            return str(default_workdir())
        return str(Path(wd).resolve())

    def _has_own_copy(self, store: Any, folder: Any) -> bool:
        """Whether the agent is a bud that worked apart from the folder of its session."""
        begun = getattr(store, "beginning_of", lambda _name: None)
        if begun(self._agent.config.name) is None or folder is None:
            return False
        session = str(store.meta.get("pwd") or "")
        return Path(session).resolve() != Path(folder).resolve()

    def _tell(self, folder: Path) -> None:
        """Let the model hear of its new folder.

        Beside its next message once it was asked something, so that the cached system
        prompt stays as it is.
        """
        agent = self._agent
        if not hasattr(agent, "follow_working_folder"):
            return
        if len(agent.controller.conversation.get_messages()) < 2:
            agent.follow_working_folder()
        elif works_in_folder(
            agent.registry,
            visible_tool_names(agent.registry, agent._visible_catalog()),
        ):
            self._add_slip(folder)

    def _told(self, folder: Path) -> str:
        """The folder as the model knows it, which may be one of another computer."""
        return getattr(self._agent, "told_folder", "") or str(folder)

    def _add_slip(self, folder: Path) -> None:
        line = working_folder_line(self._told(folder))
        if getattr(self._agent, "hands", None) is None:
            line = f"{line} {system_line()}"
        text = f"[{line} {_ANOTHER_BEFORE}]"
        self._agent.add_slip(text, source="workspace", key="folder", in_summary=True)

    def tell_after_resume(self) -> None:
        """Let the model hear of its folder when the resumed conversation has another."""
        agent = self._agent
        conversation = agent.controller.conversation
        messages = conversation.get_messages()
        if sent_prompt(conversation) is None:
            return
        told = next(
            (
                slip.text
                for message in reversed(messages)
                for slip in reversed(placed_slips(message.metadata))
                if (slip.source, slip.key) == ("workspace", "folder")
            ),
            messages[0].get_text_content(),
        )
        folder, now = Path(self.get()), agent.get_system_prompt()
        told_folder = self._told(folder)
        line = working_folder_line(told_folder)
        if line in now:
            has_heard = line in told
        else:
            has_heard = names_folder(told, told_folder)
            has_heard = has_heard or not names_folder(now, told_folder)
        if not has_heard:
            self._add_slip(folder)

    # ── Mutate ──────────────────────────────────────────────────

    def set(
        self, new_path: str | Path, *, persist: bool = True, preserve_path: bool = False
    ) -> str:
        """Switch the agent's cwd. Returns the resolved new path string.

        Raises:
            ValueError: ``new_path`` does not exist or is not a directory.
            RuntimeError: the agent is mid-turn (interrupt first).
        """
        if persist:
            self.require_input_available()
        if not new_path:
            raise ValueError("Working directory path is required")
        resolved = (
            Path(new_path) if preserve_path else Path(new_path).expanduser().resolve()
        )
        if not resolved.exists():
            raise ValueError(f"Working directory does not exist: {resolved}")
        if not resolved.is_dir():
            raise ValueError(f"Working directory is not a directory: {resolved}")

        agent = self._agent
        plugins = getattr(agent, "plugins", None)
        pinned_by = plugins.working_dir_pinned_by() if plugins is not None else None
        if pinned_by:
            raise PluginLockedError(
                f"working directory is pinned by the locked {pinned_by!r} plugin"
            )
        if getattr(agent, "running_turn", None) is not None:
            raise RuntimeError(
                "Cannot switch working directory while the agent is processing. "
                "Interrupt the current turn first."
            )

        executor = getattr(agent, "executor", None)
        if executor is None:
            raise RuntimeError("Agent has no executor; cannot switch working dir.")

        # Rebuild path guard with the same mode the agent was created with.
        previous_guard = getattr(agent, "_path_guard", None)
        mode = getattr(previous_guard, "mode", None) or getattr(
            agent.config, "pwd_guard", "warn"
        )
        new_guard = PathBoundaryGuard(resolved, mode, limits=limits_of(agent))
        for path in getattr(previous_guard, "session_allowed_paths", ()):
            new_guard.allow_session_path(path)
        new_state = moved_file_reads(agent, resolved)
        former = executor._working_dir
        # Paths named so far start in the folder that is left now.
        keep_known_files(agent)
        executor._working_dir = resolved
        agent._path_guard = new_guard
        executor._path_guard = new_guard

        # Replaced, not changed: a tool may still hold the former one.
        agent._file_read_state = new_state
        executor._file_read_state = new_state

        follow = getattr(agent, "refresh_project_subagents", None)
        if callable(follow):
            follow()
        if persist:
            self._tell(resolved)

        # Persist via session-store meta. Resume reads ``meta["pwd"]`` and
        # process-cwds into it before reconstructing the agent.
        store = getattr(agent, "session_store", None)
        if persist and store is not None and not self._has_own_copy(store, former):
            try:
                store.meta["pwd"] = str(resolved)
                touch = getattr(store, "touch", None)
                if callable(touch):
                    touch()
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning(
                    "Failed to persist new working_dir to session meta",
                    agent_name=getattr(agent.config, "name", ""),
                    error=str(exc),
                )

        logger.info(
            "agent_working_dir_switched",
            agent_name=getattr(agent.config, "name", ""),
            new_pwd=str(resolved),
        )
        return str(resolved)
