"""Explicit tool execution bindings shared by agents and tool-only hosts."""

from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.tool.base import BaseTool, Tool, ToolContext, ToolResult
from kohakuterrarium.modules.tool.doc_mode import (
    DEFAULT_DOC_MODE,
    DOC_MODE_BRIEF,
    DOC_MODE_FULL,
    resolve_doc_mode,
)
from kohakuterrarium.utils.file.guard import FileReadState
from kohakuterrarium.utils.limits import runs_code
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import Part, Tell, in_steps, part

logger = get_logger(__name__)


@dataclass
class ExecutionBinding:
    """Dependencies for execution without constructing an Agent or LLM."""

    context: ToolContext
    plugins: PluginManager
    tool_doc_mode: str = DEFAULT_DOC_MODE
    job_namespace: str = "tool"
    artifact_store: Any = None
    # What each client has read, so that none writes over what another one changed.
    read_states: dict[str, FileReadState] = field(default_factory=dict)


async def _closed_here(args: dict[str, Any], context: Any = None) -> ToolResult:
    """In place of a tool that this account may not run on this computer."""
    return ToolResult(error="Your account may not run commands on this computer.")


class ExecutorContextMixin:
    """Resolve explicit bindings or the existing live Agent binding."""

    def _init_parts_state(self) -> None:
        # Hears what the user has to know of a tool from outside KT.
        self.tell_note: Tell | None = None
        # Of a creature that works on another computer (``hypha/hands.py``): what runs its
        # tools there; None for one that works here.
        self.hands: Any = None
        self._parts: dict[str, Part] = {}

    @property
    def _execution_plugins(self):
        if self.binding is not None:
            return self.binding.plugins
        return getattr(self._agent, "plugins", None)

    @property
    def _artifact_store(self):
        if self.binding is not None:
            return self.binding.artifact_store
        return getattr(self._agent, "session_store", None)

    def _emit_tool_wait(self, tool_name: str, wait_ms: float, reason: str) -> None:
        """Emit lock-wait observability without affecting tool execution."""
        agent = self._agent
        if agent is None:
            return
        router = getattr(agent, "output_router", None)
        if router is None:
            return
        try:
            router.notify_activity(
                "tool_wait",
                f"[{tool_name}] waited {wait_ms:.1f}ms on {reason}",
                metadata={
                    "tool": tool_name,
                    "wait_ms": wait_ms,
                    "reason": reason,
                },
            )
        except Exception as e:  # pragma: no cover - telemetry must not fail tools
            logger.warning("tool_wait emit failed", error=str(e), exc_info=True)

    def _emit_waiting_for(self, call: Any, holder: Any) -> None:
        """Announce that ``call`` waits for the job ``holder``, or no longer waits."""
        router = getattr(self._agent, "output_router", None)
        if router is None:
            return
        detail = f"waiting for job {holder}" if holder else "goes on"
        router.notify_activity(
            "tool_waiting",
            f"[{call.tool_name}] {detail}",
            metadata={
                "job_id": call.job_id,
                "waiting_for": holder.job_id if holder else "",
                "waiting_for_tool": holder.tool_name if holder else "",
                "waiting_for_about": holder.about if holder else "",
            },
        )

    def _run_of(self, tool: Tool) -> Callable[..., Any]:
        """What runs ``tool`` once every plugin hook has seen the arguments."""
        run = self._run_here(tool)
        if self.hands is not None:
            return self.hands.run_of(tool, run)
        # One that a limited creature had at another place only.
        return _closed_here if self.limits is not None and runs_code(tool) else run

    def _run_here(self, tool: Tool) -> Callable[..., Any]:
        """What runs ``tool`` on this computer."""
        known = self._parts.get(tool.tool_name)
        if known is None or known.about is not tool:
            known = part(tool.tool_name, tool, tell=self.tell_note)
            if known is None:
                return tool.execute
            self._parts[tool.tool_name] = known
        return partial(in_steps, known, tool.execute)

    def _wrap_tool_execute(
        self,
        tool: Tool,
        args: dict[str, Any],
        *,
        job_id: str,
        context: ToolContext | None = None,
    ) -> Callable[..., Any]:
        """Wrap execution with this agent's plugin hooks without rebinding the tool.

        Tool instances may be shared with sub-agents, so mutating ``execute`` would
        leak one agent's policy chain into another agent's calls.
        """
        if context is None:
            context = self._build_tool_context()
        plugins = self._execution_plugins
        if plugins is None:
            return self._run_of(tool)
        return plugins.wrap_method(
            "pre_tool_execute",
            "post_tool_execute",
            self._run_of(tool),
            input_kwarg="args",
            extra_kwargs={
                "tool_name": tool.tool_name,
                "tool": tool,
                "job_id": job_id,
                "context": context,
            },
        )

    def _manual_read_gate_active(self) -> bool:
        """Return whether first-use documentation gating is actionable.

        Inlined docs make the gate redundant; a missing ``info`` tool makes it
        impossible to satisfy.
        """
        if self.binding is not None:
            return self.binding.tool_doc_mode != DOC_MODE_FULL
        agent = self._agent
        if agent is None:
            return True
        config = getattr(agent, "config", None)
        if getattr(config, "tool_doc_mode", DEFAULT_DOC_MODE) == DOC_MODE_FULL:
            return False
        registry = getattr(agent, "registry", None)
        if registry is not None and registry.get_tool("info") is None:
            return False
        if self._tool_turned_off("info"):
            return False
        return True

    def _tool_turned_off(self, tool_name: str) -> bool:
        """Whether the bound agent turned this tool off; tool-only hosts never do."""
        registry = getattr(self._agent, "registry", None)
        is_enabled = getattr(registry, "is_tool_enabled", None)
        if not callable(is_enabled):
            return False
        return is_enabled(tool_name) is False

    def _requires_manual_read(self, tool: Tool) -> bool:
        """Return whether this tool must be documented before its first use.

        Either the tool declares it, or its resolved tier withheld the
        parameter prose that would let the model call it correctly. ``info``, which
        brings the documentation, needs none.
        """
        if not isinstance(tool, BaseTool) or tool.tool_name == "info":
            return False
        if tool.require_manual_read:
            return True
        default = getattr(
            getattr(self._agent, "config", None), "tool_doc_mode", DEFAULT_DOC_MODE
        )
        if self.binding is not None:
            default = self.binding.tool_doc_mode
        return resolve_doc_mode(tool, default) == DOC_MODE_BRIEF

    @property
    def working_folder(self) -> Path:
        """Where the tools of a call that starts now work."""
        return self.binding.context.working_dir if self.binding else self._working_dir

    def _build_tool_context(self, asker: str = "") -> ToolContext:
        """Build ToolContext for context-aware tools; ``asker`` is a client, if several."""
        if self.binding is not None:
            context = replace(
                self.binding.context,
                runtime_services=dict(self.binding.context.runtime_services),
            )
            if asker:
                context.file_read_state = self.binding.read_states.setdefault(
                    asker, FileReadState()
                )
            context.runtime_services.update(
                self.binding.plugins.collect_runtime_services(context)
            )
            return context
        context = ToolContext(
            agent_name=self._agent_name,
            session=self._session,
            working_dir=self._working_dir,
            creature_id=self._creature_id,
            memory_path=self._memory_path,
            environment=self._environment,
            tool_format=self._tool_format,
            agent=self._agent,
            file_read_state=self._file_read_state,
            path_guard=self._path_guard,
            known_files=getattr(self._agent, "known_files", None),
            hands=self.hands,
            plugins=self._execution_plugins,
        )
        plugins = self._execution_plugins
        if plugins is not None and hasattr(plugins, "collect_runtime_services"):
            context.runtime_services.update(plugins.collect_runtime_services(context))
        return context
