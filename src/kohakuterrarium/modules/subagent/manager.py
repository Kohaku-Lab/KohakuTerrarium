"""Start, follow and stop the sub-agents of one creature.

How a run lives is told in ``README.md``.
"""

import asyncio
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.budget import IterationBudget
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.core.jobs.durable import commit_records
from kohakuterrarium.core.jobs.job import (
    USER_STOPPED,
    JobResult,
    JobState,
    JobStatus,
    JobStore,
    JobType,
    generate_job_id,
)
from kohakuterrarium.core.known_files.handover import task_note, with_note
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.output import truncate_text_utf8
from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.subagent.base import SubAgent
from kohakuterrarium.modules.subagent.config import SubAgentConfig, SubAgentInfo
from kohakuterrarium.modules.subagent.fork_policy import ForkToolPolicy
from kohakuterrarium.modules.subagent.live import LiveChildrenMixin
from kohakuterrarium.modules.subagent.model_resolve import (
    release_llm,
    resolve_subagent_llm,
)
from kohakuterrarium.modules.subagent.record import RunRecord
from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.modules.subagent.runtime_builders import (
    build_compact_manager,
    build_plugin_manager,
)
from kohakuterrarium.modules.subagent.side import ROLE, Side, SideConversationMixin
from kohakuterrarium.modules.tool.base import DEFAULT_MAX_OUTPUT
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.parsing.events import SubAgentCallEvent
from kohakuterrarium.utils.deleted import lies_at
from kohakuterrarium.utils.limits import current_limits, under
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.carried import fault_text, says_yes

logger = get_logger(__name__)

_NO_WORDS = "The sub-agent ended without an answer in words."
_STATES = {True: JobState.DONE, False: JobState.ERROR}


@dataclass
class SubAgentJob:
    """One run that the manager follows; one that never started has no ``subagent``.

    ``models`` are the model connections that belong to this run alone.
    """

    job_id: str
    name: str
    subagent: SubAgent | None = None
    record: RunRecord | None = None
    models: list[LLMProvider] = field(default_factory=list)
    task: asyncio.Task[SubAgentResult] | None = None
    result: SubAgentResult | None = None
    # Whether its work has begun, and whether that is over and only kept now.
    begun: bool = False
    settling: bool = False

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    @property
    def for_user(self) -> bool:
        """Whether it is a side conversation: the creature hears nothing of it and only
        counts what it costs."""
        return self.subagent is not None and self.subagent.side is not None


class SubAgentManager(SideConversationMixin, LiveChildrenMixin):
    """Register, spawn, track, and clean up sub-agents."""

    def __init__(
        self,
        parent_registry: Registry,
        llm: LLMProvider,
        job_store: JobStore | None = None,
        agent_path: Path | None = None,
        tool_format: str | None = None,
        default_plugin_specs: list[dict[str, Any]] | None = None,
        strict: bool = False,
        *,
        subagent_models: dict[str, str] | None = None,
        init_plugins: Callable[..., Any] | None = None,
    ):
        """Keep what the runs share; the creature sets the rest once it is built."""
        self._init_plugins = init_plugins
        self._subagent_models = subagent_models
        self.parent_registry = parent_registry
        self.llm = llm
        self.job_store = job_store or JobStore()
        self.agent_path = agent_path
        self._strict = strict
        self._tool_format: str | None = tool_format
        self._default_plugin_specs = default_plugin_specs or []
        self._loader = ModuleLoader(agent_path, of_session=True)
        self._limits = current_limits()

        self._on_tool_activity: Callable[..., None] | None = None
        self.on_note: Callable[[dict[str, Any]], None] | None = None
        self._parent_executor: Any = None
        self._host_agent: Any = None
        self._capture_context: Any = None
        # Parent post-run hooks execute at result collection without rebinding jobs.
        self._parent_plugins: Any = None
        # The legacy iteration budget is separate from plugin-owned budget state.
        self.iteration_budget: IterationBudget | None = None
        self._session_store: Any = None
        self._parent_name: str = ""

        self._configs: dict[str, SubAgentConfig] = {}

        self._jobs: dict[str, SubAgentJob] = {}
        self._init_sides()

    def _model_for(
        self, config: SubAgentConfig, models: list[LLMProvider]
    ) -> LLMProvider:
        """The model of a sub-agent; noted in ``models`` when it is not the creature's."""
        model = resolve_subagent_llm(
            self.llm, config, subagent_models=self._subagent_models
        )
        if model is not self.llm:
            models.append(model)
        if (follow := getattr(self._host_agent, "follow_key_choice", None)) is not None:
            follow(model)
        return model

    def _model_follower(
        self, config: SubAgentConfig, models: list[LLMProvider], isolated: bool
    ) -> Callable[[], LLMProvider | None]:
        """What gives a sub-agent its model anew, or None while the creature kept its own."""
        seen = self.llm

        def follow() -> LLMProvider | None:
            nonlocal seen
            if self.llm is seen:
                return None
            seen = self.llm
            model = self._model_for(config, models)
            return None if isolated and model is self.llm else model

        return follow

    def _resolve_child_budget(self, config: SubAgentConfig) -> IterationBudget | None:
        """Select an isolated allocation, inherited budget, or no child budget."""
        allocation = config.budget_allocation
        if allocation is not None:
            return IterationBudget(remaining=int(allocation), total=int(allocation))
        if config.budget_inherit and self.iteration_budget is not None:
            return self.iteration_budget
        return None

    def register(
        self,
        config: SubAgentConfig,
        origin: ToolOrigin | None = None,
        *,
        asked_for: bool = True,
    ) -> None:
        """Make a sub-agent spawnable here and callable by the parent's model.

        A config of the same name is replaced. Tools the parent lacks are
        warned about, since they may be added later, unless the sub-agent is one
        of KT itself that nobody ``asked_for``.
        """
        missing_tools = [
            t for t in config.tools if self.parent_registry.get_tool(t) is None
        ]
        missing_tools = [
            t for t in missing_tools if t not in self.parent_registry.left_out
        ]
        if missing_tools and asked_for:
            logger.warning(
                "Sub-agent references tools not in parent registry",
                subagent_name=config.name,
                missing_tools=missing_tools,
            )

        self._configs[config.name] = config
        self.parent_registry.register_subagent(config.name, config, origin=origin)
        logger.debug(
            "Registered sub-agent",
            subagent_name=config.name,
            tools=config.tools,
        )

    def unregister(self, name: str) -> bool:
        """Withdraw a sub-agent; running jobs finish. Report whether it was there."""
        self.parent_registry.unregister_subagent(name)
        return self._configs.pop(name, None) is not None

    def get_config(self, name: str) -> SubAgentConfig | None:
        """Get sub-agent config by name."""
        return self._configs.get(name)

    def list_subagents(self) -> list[str]:
        """List registered sub-agent names."""
        return list(self._configs.keys())

    def get_subagents_prompt(self, visible: Callable[[str], bool] | None = None) -> str:
        """Generate sub-agents section for system prompt.

        ``visible`` filters sub-agents by name; the section is empty when none pass.
        """
        configs = [
            (name, config)
            for name, config in self._configs.items()
            if visible is None or visible(name)
        ]
        if not configs:
            return ""

        lines = ["## Available Sub-Agents", ""]
        for name, config in configs:
            info = SubAgentInfo.from_config(config)
            lines.append(info.to_prompt_line())

        lines.append("")
        if self._tool_format == "native":
            lines.append("Sub-agents are called as tools via the API (param: `task`).")
        else:
            lines.append("Call sub-agents like tools with a task description.")

        return "\n".join(lines)

    def _child_plugin_specs(self) -> list[dict[str, Any]]:
        """The parent's default plugins that a sub-agent runs a copy of."""
        parent = self._parent_plugins
        if parent is None:
            return self._default_plugin_specs
        specs = []
        for spec in self._default_plugin_specs:
            plugin = parent.get_plugin(spec.get("name", ""))
            if not getattr(plugin, "copied_to_subagents", True):
                continue
            kept, options = getattr(plugin, "kept_by_creature", ()), spec.get("options")
            if options and any(name in options for name in kept):
                left = {k: v for k, v in options.items() if k not in kept}
                spec = {**spec, "options": left}
            specs.append(spec)
        return specs

    async def spawn(
        self,
        name: str,
        task: str,
        job_id: str | None = None,
        background: bool = True,
        *,
        snapshot: ContextSnapshot | None = None,
        side: Side | None = None,
    ) -> str:
        """Start a registered sub-agent and optionally await its end.

        Names in ``task`` that lead to no file but fit known ones are explained in a
        line below it; the sub-agent's ``task_text`` holds both. ``side`` makes it a
        conversation of the user.
        """
        config = self._configs.get(name)
        if config is None:
            raise ValueError(f"Sub-agent not registered: {name}")
        if config.fork_context and snapshot is None:
            if self._capture_context is None:
                raise ValueError("Parent context capture is unavailable")
            snapshot = self._capture_context()
        if side is not None:
            config = replace(config, budget_inherit=False, budget_allocation=None)

        job = SubAgentJob(job_id or generate_job_id(f"agent_{name}"), name)
        child = job.subagent = self._build(config, job.models, snapshot, side)
        try:
            if child.plugins:
                await child.plugins.load_all(
                    child.plugin_context(), strict=self._strict
                )
        except BaseException:
            await self._release(job)
            raise

        if snapshot is None:
            known = getattr(self._host_agent, "known_files", None)
            task = with_note(task, task_note(task, known))
        child.task_text = task
        job.record = RunRecord(
            child,
            job.job_id,
            lambda: (self._session_store, self._parent_name),
            run=side.run if side is not None else None,
        )
        self._listen_to(job)
        self._let_go_of_finished()
        self._follow(job)
        job.task = asyncio.create_task(self._run(job))
        logger.info("Sub-agent started", subagent_name=name, job_id=job.job_id)
        if not background:
            await job.task
        return job.job_id

    def _build(
        self,
        config: SubAgentConfig,
        models: list[LLMProvider],
        snapshot: ContextSnapshot | None,
        side: Side | None,
    ) -> SubAgent:
        """The sub-agent of a run, with everything but its loaded plugins."""
        plugins = build_plugin_manager(
            config,
            self._loader,
            self._child_plugin_specs(),
            strict=self._strict,
            init_plugins=self._init_plugins,
        )
        if plugins is not None and self._parent_plugins is not None:
            plugins.set_failure_callback(self._parent_plugins.note_failure)
            plugins.tell_note = self._parent_plugins.tell_note
            plugins.guards.belong_to(self._parent_plugins.guards, config.name)
        llm = self._model_for(config, models)
        if snapshot is not None and llm is self.llm:
            raise ValueError(
                "This provider cannot create an isolated context fork; implement fork()"
            )
        with under(self._limits):
            child = SubAgent(
                config=config,
                parent_registry=self.parent_registry,
                llm=llm,
                agent_path=lies_at(Path(self.agent_path)) if self.agent_path else None,
                tool_format=config.tool_format or self._tool_format,
                plugin_manager=plugins,
                compact_manager=build_compact_manager(config, llm),
                snapshot=snapshot,
                side=side,
                host=self._parent_executor,
                policy=ForkToolPolicy(self._parent_plugins, config.name),
                known_files=getattr(self._host_agent, "known_files", None),
                store=lambda: self._session_store,
            )
        child.new_compact_manager = partial(build_compact_manager, config)
        desk = getattr(self._host_agent, "outage", None)
        child.wait_at(desk, self._model_follower(config, models, snapshot is not None))
        child.iteration_budget = self._resolve_child_budget(config)
        return child

    def _listen_to(self, job: SubAgentJob) -> None:
        """Let the record and the displays follow the run."""
        child = job.subagent
        child.on_checkpoint = job.record.save
        child.on_note = self.on_note
        desk = getattr(self._host_agent, "silence", None)
        if desk is not None:
            child.controller.asks = partial(desk.asks, job=job.job_id)
        if self._on_tool_activity is None:
            return
        if job.for_user:
            child.on_tool_activity = partial(self._tell_side_spent, job)
            return
        told = self._on_tool_activity

        def forward(kind: str, tool: str, detail: str, extra: Any = None) -> None:
            told(job.name, kind, tool, detail, job.job_id, extra)

        child.on_tool_activity = forward

    async def spawn_from_event(self, event: SubAgentCallEvent) -> tuple[str, bool]:
        """Spawn from a parsed call while preserving the model's wait intent."""
        task = event.args.get("task", event.args.get("content", ""))
        is_background = says_yes(event.args.pop("run_in_background", True))
        job_id = await self.spawn(event.name, task, background=True)
        return job_id, is_background

    def fail_start(self, name: str, error: str) -> str:
        """Record a call that could not start as a finished, failed job."""
        result = SubAgentResult(success=False, error=error)
        result.metadata.update(subagent=name, refused=True)
        job = SubAgentJob(generate_job_id(f"agent_{name}"), name)
        job.result, job.settling = result, True
        self._follow(job)
        self._note_state(job, JobState.ERROR)
        job.task = asyncio.create_task(self._finished(result))
        return job.job_id

    @staticmethod
    async def _finished(result: SubAgentResult) -> SubAgentResult:
        return result

    def _follow(self, job: SubAgentJob) -> None:
        """Track ``job`` as one that runs."""
        self._jobs[job.job_id] = job
        self.job_store.register(
            JobStatus(
                job_id=job.job_id,
                job_type=JobType.SUBAGENT,
                type_name=ROLE if job.for_user else job.name,
                state=JobState.RUNNING,
            )
        )

    def _note_state(self, job: SubAgentJob, state: JobState) -> None:
        """Show how ``job`` ended; what a side conversation says stays private."""
        result = None if job.for_user else job.result
        output = result.output if result is not None else ""
        self.job_store.update_status(
            job.job_id,
            state=state,
            output_lines=output.count("\n") + 1 if output else 0,
            output_bytes=len(output),
            preview=output[:200],
            error=result.error if result is not None else None,
        )
        if result is not None:
            self.job_store.store_result(
                JobResult(
                    job_id=job.job_id,
                    output=output,
                    exit_code=0 if result.success else 1,
                    error=result.error,
                    metadata={"turns": result.turns, "duration": result.duration},
                )
            )

    # ── one run ─────────────────────────────────────────────────────

    async def _run(self, job: SubAgentJob) -> SubAgentResult:
        """Run a sub-agent to its end, whatever that is, and keep how it ended."""
        child = job.subagent
        try:
            job.begun = True
            if child.stop_reason is not None:
                raise asyncio.CancelledError
            await commit_records(self._session_store)
            result = await child.run(child.task_text)
        except asyncio.CancelledError:
            reason = child.stop_reason
            how = {"interrupted": True} if reason else {"cancelled": True}
            result = child.build_result(reason or USER_STOPPED, **how)
        except Exception as e:
            logger.error("Sub-agent failed", job_id=job.job_id, error=str(e))
            result = child.build_result(fault_text(e))
        job.settling = True
        try:
            return await self._settle(job, result)
        finally:
            await self._release(job)

    async def _settle(self, job: SubAgentJob, result: SubAgentResult) -> SubAgentResult:
        """Give the plugins, the session and the creature or the user the result."""
        child = job.subagent
        result = await self._tell_plugins(job, result)
        result.metadata.update(child.runs_on())
        await _step("late messages", child.take_late_messages())
        await _step("record", job.record.end(result))
        if not job.for_user:
            if result.success and not result.output.strip():
                result.output = _NO_WORDS
            result.output, _ = truncate_text_utf8(
                result.output,
                DEFAULT_MAX_OUTPUT.fitted(room_of(self.llm)),
                tool_name=job.name,
            )
        job.result = result
        state = JobState.CANCELLED if result.stopped else _STATES[result.success]
        self._note_state(job, state)
        logger.info(
            "Sub-agent ended",
            job_id=job.job_id,
            state=state.value,
            turns=result.turns,
            reason=result.error or "",
        )
        if job.for_user:
            said = result.output or result.error or "Side conversation finished"
            self._notify_side("btw_result", said, job.record.meta(result))
        return result

    async def _tell_plugins(
        self, job: SubAgentJob, result: SubAgentResult
    ) -> SubAgentResult:
        """Let the plugins of the creature see the result; they may replace it.

        That of a stopped run stays what it is.
        """
        plugins = self._parent_plugins
        if plugins is None or job.for_user:
            return result
        told = plugins.run_pre_hooks(
            "post_subagent_run", result, name=job.name, job_id=job.job_id
        )
        rewritten = await _step("post_subagent_run", told)
        if result.stopped or not isinstance(rewritten, SubAgentResult):
            return result
        return rewritten

    @staticmethod
    async def _release(job: SubAgentJob) -> None:
        """Give back everything the run held; one part that fails keeps no other."""
        child = job.subagent
        if child.plugins:
            await _step("plugins", child.plugins.unload_all())
        if (compaction := child.compact_manager) is not None:
            await _step("compaction", compaction.cancel())
            if compaction._llm is not child.llm:
                await _step("model", release_llm(compaction._llm))
        for model in job.models:
            await _step("model", release_llm(model))
        child.controller.given.cleanup()

    def is_running(self, job_id: str) -> bool:
        """Whether a run has not come to its end yet."""
        job = self._jobs.get(job_id)
        return job is not None and job.running

    def get_task(self, job_id: str) -> asyncio.Task | None:
        """Return the task tracking ``job_id``, if present."""
        job = self._jobs.get(job_id)
        return job.task if job is not None else None

    async def wait_for(
        self, job_id: str, timeout: float | None = None
    ) -> SubAgentResult | None:
        """The result of one run once it is over; None while it goes on or is unknown."""
        if self.is_running(job_id):
            await asyncio.wait({self.get_task(job_id)}, timeout=timeout)
        return self.get_result(job_id)

    def request_cancel(self, job_id: str, reason: str = "") -> bool:
        """Ask a run to stop, without waiting for it; whether it was still there.

        ``reason`` is what its result says when the user did not ask for it. A run
        that is over and only being kept is left alone.
        """
        job = self._jobs.get(job_id)
        if job is None or not job.running:
            return False
        if job.settling:
            return True
        if job.subagent.stop_reason is None:
            job.subagent.stop_reason = reason
        # One that has not begun sees that by itself, so that it is kept too.
        if job.begun:
            request_cancellation(job.task)
        return True

    def request_cancel_all(
        self, reason: str = "", skip: Collection[str] = ()
    ) -> dict[str, asyncio.Task]:
        """Request cancellation of the running children once, without joining.

        ``reason`` is what their results say; those in ``skip`` go on.
        """
        return {
            job_id: job.task
            for job_id, job in list(self._jobs.items())
            if job_id not in skip and self.request_cancel(job_id, reason)
        }

    async def cancel_all(self) -> int:
        """Cancel and join all children before owner resources can close."""
        pending = list(self.request_cancel_all().values())
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        return len(pending)

    async def cancel(self, job_id: str, reason: str = "") -> bool:
        """:meth:`request_cancel` for callers that await it."""
        return self.request_cancel(job_id, reason)

    def get_status(self, job_id: str) -> JobStatus | None:
        """Get sub-agent job status."""
        return self.job_store.get_status(job_id)

    def get_result(self, job_id: str) -> SubAgentResult | None:
        """Get sub-agent result (if completed)."""
        job = self._jobs.get(job_id)
        return job.result if job is not None else None

    def get_running_jobs(self) -> list[JobStatus]:
        """Get all running sub-agent jobs."""
        return [
            status
            for status in self.job_store.get_running_jobs()
            if status.job_type == JobType.SUBAGENT
        ]

    def _let_go_of_finished(self) -> None:
        """Forget the runs that are over and that the job store has forgotten.

        A side conversation that no session keeps stays.
        """
        for job_id, job in list(self._jobs.items()):
            forgotten = self.job_store.get_status(job_id) is None
            only_here = job.for_user and self._session_store is None
            if forgotten and not job.running and not only_here:
                del self._jobs[job_id]


async def _step(what: str, step: Awaitable[Any]) -> Any:
    """Await one step of the end of a run; a fault in it keeps none of the others."""
    try:
        return await step
    except (Exception, asyncio.CancelledError) as exc:
        logger.warning(
            "A step at the end of a sub-agent failed",
            step=what,
            error=str(exc),
            exc_info=True,
        )
        return None


__all__ = ["SubAgentJob", "SubAgentManager"]
