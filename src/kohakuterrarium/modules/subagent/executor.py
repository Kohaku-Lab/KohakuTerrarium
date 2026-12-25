"""Runs the tools of one sub-agent in the place of its creature."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.modules.subagent.fork_policy import ForkToolPolicy
from kohakuterrarium.modules.tool.base import Tool, ToolContext
from kohakuterrarium.utils.file.guard import FileReadState


class ChildExecutor(Executor):
    """The executor of a sub-agent.

    Its tools work in the folder and session of the creature that ``host`` runs
    tools for, and under its guards; the plugins, the known files and the record of
    what was read are the sub-agent's own. A ``forked`` one goes by its own name.
    """

    def __init__(
        self,
        name: str,
        host: Executor | None = None,
        *,
        plugins: Any = None,
        policy: ForkToolPolicy | None = None,
        known_files: Any = None,
        forked: bool = False,
    ) -> None:
        self._host = host
        super().__init__()
        self._name = name
        self._plugins = plugins
        self._policy = policy
        self._known_files = known_files
        self._forked = forked
        self._file_read_state = FileReadState()
        self._agent = getattr(host, "_agent", None)

    @property
    def _execution_plugins(self) -> Any:
        return self._plugins

    @property
    def _artifact_store(self) -> Any:
        return getattr(self._host, "_artifact_store", None)

    @property
    def _path_guard(self) -> Any:
        """The guard of the creature, which it changes with its folder."""
        return self._own_guard if self._host is None else self._host._path_guard

    @_path_guard.setter
    def _path_guard(self, guard: Any) -> None:
        self._own_guard = guard

    @property
    def _working_dir(self) -> Path:
        """Where the creature works now; it may move while the sub-agent runs."""
        return self._own_folder if self._host is None else self._host.working_folder

    @_working_dir.setter
    def _working_dir(self, folder: Path) -> None:
        self._own_folder = folder

    def _run_of(self, tool: Tool) -> Callable[..., Any]:
        if self._policy is None:
            return tool.execute
        return self._policy.wrap(tool.execute, tool_name=tool.tool_name, tool=tool)

    def _build_tool_context(self, asker: str = "") -> ToolContext:
        """The creature's context for a call of the sub-agent.

        What the sub-agent's plugins offer is there where the creature's offer nothing;
        a guard of its own offers what holds to the creature's guard too.
        """
        if self._host is None:
            context, services = super()._build_tool_context(asker), {}
        else:
            context = self._host._build_tool_context()
            services = context.runtime_services
        own, joined = {}, {}
        if self._plugins:
            own = self._plugins.collect_runtime_services(context, joining=False)
            joined = self._plugins.collect_runtime_services(context, joining=True)
        return replace(
            context,
            agent_name=self._name if self._forked else context.agent_name,
            subagent=self._name,
            file_read_state=self._file_read_state,
            known_files=self._known_files,
            runtime_services={**own, **services, **joined},
        )

    def _emit_tool_wait(self, tool_name: str, wait_ms: float, reason: str) -> None:
        """The lines of the creature are about its own calls."""

    def _emit_waiting_for(self, call: Any, holder: Any) -> None:
        """The lines of the creature are about its own calls."""

    def _manual_read_gate_active(self) -> bool:
        return False

    def _tool_turned_off(self, tool_name: str) -> bool:
        """A sub-agent keeps every tool that its config lists."""
        return False


__all__ = ["ChildExecutor"]
