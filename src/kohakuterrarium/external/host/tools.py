"""KT tools and sub-agents offered to a harness, and their execution.

A call runs the same pipeline a model tool call runs: ``pre_tool_dispatch``,
the executor with its ``pre/post_tool_execute`` chain (sandbox, permgate,
repeat guard, ...), and the ``tool_*`` / ``subagent_*`` activity that UIs and
session recording read. Calls always run direct: the harness awaits the result.
"""

import asyncio
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.given.reader import GivenFiles
from kohakuterrarium.core.jobs.ending import Ending, ending_of
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.tools.dispatch import ToolDispatchBlocked, dispatch_tool_hooks
from kohakuterrarium.core.tools.gate import (
    tool_turned_off_message,
    visible_subagent_names,
    visible_tool_names,
)
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.core.tools.schemas import build_tool_schemas
from kohakuterrarium.core.tools.settle import settled_call
from kohakuterrarium.errors import ExternalCreatureUnsupportedError
from kohakuterrarium.external.types import ExternalTool, ExternalToolResult
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext
from kohakuterrarium.parsing import ToolCallEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _host_result(ending: Ending, call_id: str, given: GivenFiles) -> ExternalToolResult:
    """How a call ended, as the harness takes it: a file by its place (blocking)."""
    told = ending.told()
    images: tuple[ImagePart, ...] = ()
    if isinstance(told, list):
        images = tuple(part for part in told if isinstance(part, ImagePart))
        told = [
            TextPart(text=given.named(part)) if isinstance(part, FilePart) else part
            for part in told
        ]
    return ExternalToolResult(
        text=render_content_text(told),
        images=images,
        is_error=not ending.ok,
        job_id=ending.job_id,
        metadata={
            **({"call_id": call_id} if call_id else {}),
            "exit_code": ending.exit_code,
            "interrupted": ending.state == "interrupted",
        },
    )


def _without_background(parameters: dict[str, Any]) -> dict[str, Any]:
    """The schema minus KT's ``run_in_background`` control (host calls run direct)."""
    properties = parameters.get("properties")
    if not isinstance(properties, dict) or "run_in_background" not in properties:
        return dict(parameters)
    trimmed = dict(parameters)
    trimmed["properties"] = {
        k: v for k, v in properties.items() if k != "run_in_background"
    }
    return trimmed


class HostToolsMixin:
    """``tools`` / ``execute_tool`` and ``subagents`` / ``run_subagent``."""

    creature: Any

    def _init_tools_state(self) -> None:
        self._jobs: dict[str, tuple[str, asyncio.Task]] = {}
        self._interrupted: set[str] = set()

    def _require(self, interface: str, service: str) -> None:
        if not self.supports(interface):
            raise ExternalCreatureUnsupportedError(
                f"{service}() needs the {interface!r} interface, which "
                f"{type(self.creature).__name__} does not declare"
            )

    def _schemas(self, names: set[str]) -> list[ExternalTool]:
        creature = self.creature
        schemas = build_tool_schemas(
            creature.registry, tool_doc_mode=creature.config.tool_doc_mode
        )
        return [
            ExternalTool(s.name, s.description, _without_background(s.parameters))
            for s in schemas
            if s.name in names
        ]

    def _visible_tools(self) -> set[str]:
        creature = self.creature
        visible = set(
            visible_tool_names(creature.registry, creature._visible_catalog())
        )
        return visible - set(creature.registry.list_subagents())

    def _visible_subagents(self) -> set[str]:
        """Visible sub-agents, minus context forks (they continue the parent's model)."""
        creature = self.creature
        manager = creature.subagent_manager
        return {
            name
            for name in visible_subagent_names(
                creature.registry, creature._visible_catalog()
            )
            if not getattr(manager.get_config(name), "fork_context", False)
        }

    def tools(self) -> list[ExternalTool]:
        """The creature's visible, turned-on KT tools; empty without ``tools``."""
        if not self.supports("tools"):
            return []
        return self._schemas(self._visible_tools())

    def subagents(self) -> list[ExternalTool]:
        """The creature's visible sub-agents; empty without ``subagents``."""
        if not self.supports("subagents"):
            return []
        return self._schemas(self._visible_subagents())

    def _plugin_context(self) -> PluginContext:
        creature = self.creature
        return PluginContext(
            agent_name=creature.config.name,
            working_dir=Path(getattr(creature.executor, "_working_dir", ".")),
            model=getattr(creature.llm, "model", ""),
            _host_agent=creature,
        )

    def _track(self, job_id: str, kind: str, name: str, task: asyncio.Task) -> None:
        self._jobs[job_id] = (kind, task)
        self._begins(job_id)
        self.creature._direct_job_meta[job_id] = {
            "kind": kind,
            "name": name,
            "background": False,
            "settlement_owner": "external",
            "started_at": time.monotonic(),
        }
        self._turn_text.part()

    async def _settle(self, job_id: str, task: asyncio.Task) -> Ending:
        """Await a job without letting its cancellation cancel the caller."""
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            request_cancellation(task)
            self._jobs.pop(job_id, None)
            self.creature._clear_direct_job_tracking(job_id)
            self._ends(job_id)
            raise
        try:
            result = task.result()
        except asyncio.CancelledError as exc:
            result = exc
        except Exception as exc:
            result = exc
        if job_id in self._interrupted and (
            getattr(result, "cancelled", False) or getattr(result, "interrupted", False)
        ):
            result = asyncio.CancelledError()
        self._interrupted.discard(job_id)
        ending = ending_of(job_id, result)
        self.creature._tell_ended(ending)
        self.creature._clear_direct_job_tracking(job_id)
        self._jobs.pop(job_id, None)
        self._ends(job_id)
        return ending

    async def execute_tool(
        self, name: str, args: dict[str, Any], call_id: str = ""
    ) -> ExternalToolResult:
        """Run a KT tool through the normal plugin chain and await its result.

        Raises:
            ExternalCreatureUnsupportedError: The creature does not declare ``tools``.
        """
        self._require("tools", "execute_tool")
        creature = self.creature
        if name not in self._visible_tools():
            disabled = getattr(creature.registry, "disabled_tools", frozenset())
            message = (
                tool_turned_off_message(name)
                if name in disabled
                else f"Tool {name!r} is not available to this creature."
            )
            return ExternalToolResult(text=message, is_error=True)
        event = ToolCallEvent(name=name, args=dict(args or {}))
        event = settled_call(event, creature.registry, creature.executor.working_folder)
        if event.fault:
            return ExternalToolResult(text=event.fault, is_error=True)
        try:
            event = await dispatch_tool_hooks(
                creature.plugins,
                event,
                self._plugin_context(),
                creature.registry.list_tools(),
            )
        except ToolDispatchBlocked as block:
            return ExternalToolResult(
                text=f"[{block.plugin_name}] {block}", is_error=True
            )
        event.args.pop("run_in_background", None)
        await self._flush_thoughts()
        await creature._flush_output()
        try:
            job_id = await creature.executor.submit_from_event(event, is_direct=True)
        except Exception as exc:
            return ExternalToolResult(text=str(exc), is_error=True)
        task = creature.executor.get_task(job_id)
        self._track(job_id, "tool", event.name, task)
        creature._notify_tool_start(event, job_id, True)
        return await self._told(await self._settle(job_id, task), call_id)

    async def run_subagent(
        self, name: str, task: str, call_id: str = ""
    ) -> ExternalToolResult:
        """Run a KT sub-agent on ``task`` and await its result.

        The sub-agent needs a model of its own: one that inherits the parent's
        model fails with a clear error, since the harness owns that model.

        Raises:
            ExternalCreatureUnsupportedError: The creature does not declare ``subagents``.
        """
        self._require("subagents", "run_subagent")
        creature = self.creature
        if name not in self._visible_subagents():
            return ExternalToolResult(
                text=f"Sub-agent {name!r} is not available to this creature.",
                is_error=True,
            )
        plugins = creature.plugins
        if plugins is not None and plugins._plugins:
            try:
                updated = await plugins.run_pre_hooks(
                    "pre_subagent_run", task, name=name, is_background=False
                )
            except PluginBlockError as block:
                return ExternalToolResult(text=f"[{name}] {block}", is_error=True)
            if isinstance(updated, str):
                task = updated
        await self._flush_thoughts()
        await creature._flush_output()
        manager = creature.subagent_manager
        try:
            job_id = await manager.spawn(name, task, background=True)
        except Exception as exc:
            logger.warning("External sub-agent spawn failed", error=str(exc))
            return ExternalToolResult(text=str(exc), is_error=True)
        job_task = manager.get_task(job_id)
        self._track(job_id, "subagent", name, job_task)
        subagent = manager.get_live_subagent(job_id)
        provider = getattr(subagent, "llm", None)
        _, label = make_job_label(job_id)
        task = getattr(subagent, "task_text", "") or task
        creature.output_router.notify_activity(
            "subagent_start",
            f"[{label}] {task[:60]}",
            metadata={
                "job_id": job_id,
                "task": task,
                "background": False,
                "subagent": name,
                "llm_name": getattr(provider, "_llm_identifier", "") or "",
                "model": getattr(provider, "model", "") or "",
            },
        )
        return await self._told(await self._settle(job_id, job_task), call_id)

    async def _told(self, ending: Ending, call_id: str) -> ExternalToolResult:
        given = self.creature.controller.given
        return await asyncio.to_thread(_host_result, ending, call_id, given)

    def _cancel_jobs(self) -> None:
        """Cancel every KT tool / sub-agent job the harness is awaiting."""
        manager = self.creature.subagent_manager
        for job_id, (kind, task) in list(self._jobs.items()):
            if task.done():
                continue
            self._interrupted.add(job_id)
            if kind == "subagent":
                manager.request_cancel(job_id)
            else:
                request_cancellation(task)
