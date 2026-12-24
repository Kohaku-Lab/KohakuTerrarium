"""Manage sub-agent lifecycle, jobs, and results."""

import asyncio
from collections.abc import Collection
from copy import deepcopy
from functools import partial
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.budget import IterationBudget
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.modules.subagent.side import SideConversationMixin, side_title
from kohakuterrarium.core.jobs.durable import commit_records
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobStore, JobType
from kohakuterrarium.core.jobs.job import generate_job_id
from kohakuterrarium.core.known_files.handover import task_note, with_note
from kohakuterrarium.core.known_files.record import KnownFiles
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.output import truncate_text_utf8
from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.modules.subagent.base import SubAgent, SubAgentJob, SubAgentResult
from kohakuterrarium.modules.subagent.config import SubAgentConfig, SubAgentInfo
from kohakuterrarium.modules.subagent.fork_policy import ForkToolPolicy
from kohakuterrarium.modules.subagent.live import LiveChildrenMixin
from kohakuterrarium.modules.subagent.runtime_builders import (
    build_compact_manager,
    build_plugin_manager,
    child_tool_context,
    load_and_wrap_plugins,
    resolve_llm,
)
from kohakuterrarium.modules.subagent.model_resolve import release_forked_llm
from kohakuterrarium.modules.tool.base import DEFAULT_MAX_OUTPUT
from kohakuterrarium.parsing.events import SubAgentCallEvent
from kohakuterrarium.utils.limits import current_limits, under
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.text import says_yes

logger = get_logger(__name__)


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
        working_dir: Path | None = None,
        *,
        subagent_models: dict[str, str] | None = None,
        init_plugins: Callable[..., Any] | None = None,
    ):
        """Initialize parent resources, depth limits, and job tracking."""
        self._init_plugins = init_plugins
        self._subagent_models = subagent_models
        self.parent_registry = parent_registry
        self.llm = llm
        self.job_store = job_store or JobStore()
        self.agent_path = agent_path
        self._strict = strict
        self._working_dir = working_dir
        self._tool_format: str | None = tool_format
        self._default_plugin_specs = default_plugin_specs or []
        self._loader = ModuleLoader(agent_path=agent_path)
        self._limits = current_limits()

        self._on_complete: Callable[[Any], None] | None = None
        self._on_tool_activity: Callable[[str, str, str, str], None] | None = None
        self.on_note: Callable[[dict[str, Any]], None] | None = None
        self._parent_executor: Any = None
        self._host_agent: Any = None
        self._capture_context: Any = None
        self._side_locks: dict[str, asyncio.Lock] = {}
        # Parent post-run hooks execute at result collection without rebinding jobs.
        self._parent_plugins: Any = None
        # The legacy iteration budget is separate from plugin-owned budget state.
        self.iteration_budget: IterationBudget | None = None
        self._session_store: Any = None
        self._parent_name: str = ""

        self._configs: dict[str, SubAgentConfig] = {}

        self._jobs: dict[str, SubAgentJob] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._results: dict[str, SubAgentResult] = {}

    def _resolve_subagent_llm(self, config: SubAgentConfig) -> LLMProvider:
        return resolve_llm(self.llm, config, subagent_models=self._subagent_models)

    def _model_follower(
        self, config: SubAgentConfig, isolated: bool
    ) -> Callable[[], LLMProvider | None]:
        """What gives a sub-agent its model anew, or None while the creature kept its own."""
        seen = self.llm

        def follow() -> LLMProvider | None:
            nonlocal seen
            if self.llm is seen:
                return None
            seen = self.llm
            model = self._resolve_subagent_llm(config)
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

    def register(self, config: SubAgentConfig) -> None:
        """Make a sub-agent spawnable here and callable by the parent's model.

        A config of the same name is replaced. Tools the parent lacks are
        warned about, since they may be added later.
        """
        missing_tools = [
            t for t in config.tools if self.parent_registry.get_tool(t) is None
        ]
        missing_tools = [
            t for t in missing_tools if t not in self.parent_registry.left_out
        ]
        if missing_tools:
            logger.warning(
                "Sub-agent references tools not in parent registry",
                subagent_name=config.name,
                missing_tools=missing_tools,
            )

        self._configs[config.name] = config
        self.parent_registry.register_subagent(config.name, config)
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

    def get_subagent_info(self, name: str) -> SubAgentInfo | None:
        """Get sub-agent info for system prompt."""
        config = self._configs.get(name)
        if config:
            return SubAgentInfo.from_config(config)
        return None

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
        return [
            spec
            for spec in self._default_plugin_specs
            if getattr(
                parent.get_plugin(spec.get("name", "")), "copied_to_subagents", True
            )
        ]

    async def spawn(
        self,
        name: str,
        task: str,
        job_id: str | None = None,
        background: bool = True,
        *,
        snapshot: ContextSnapshot | None = None,
        audience: str = "controller",
        continuation: bool = False,
        run_index: int | None = None,
        inherited_message_count: int | None = None,
    ) -> str:
        """Spawn a registered sub-agent and optionally await its completion.

        Names in ``task`` that lead to no file but fit known ones are explained in a
        line below it; the sub-agent's ``task_text`` holds both.
        """
        config = self._configs.get(name)
        if config is None:
            raise ValueError(f"Sub-agent not registered: {name}")

        if job_id is None:
            job_id = generate_job_id(f"agent_{name}")

        if audience not in {"controller", "user"}:
            raise ValueError("Invalid sub-agent audience")
        if config.fork_context and snapshot is None:
            if self._capture_context is None:
                raise ValueError("Parent context capture is unavailable")
            snapshot = self._capture_context()
        if audience == "user":
            config = deepcopy(config)
            config.budget_inherit = False
            config.budget_allocation = None
        effective_tool_format = config.tool_format or self._tool_format

        plugin_manager = build_plugin_manager(
            config,
            self._loader,
            self._child_plugin_specs(),
            strict=self._strict,
            init_plugins=self._init_plugins,
        )
        llm = self._resolve_subagent_llm(config)
        if snapshot is not None and llm is self.llm:
            raise ValueError(
                "This provider cannot create an isolated context fork; implement fork()"
            )
        compact_manager = build_compact_manager(config, llm)

        with under(self._limits):
            subagent = SubAgent(
                config=config,
                parent_registry=self.parent_registry,
                llm=llm,
                agent_path=self.agent_path,
                tool_format=effective_tool_format,
                plugin_manager=plugin_manager,
                compact_manager=compact_manager,
                snapshot=snapshot,
                audience=audience,
                continuation=continuation,
            )
        if inherited_message_count is not None:
            subagent._inherited_message_count = inherited_message_count

        subagent._job_id = job_id
        desk = getattr(self._host_agent, "outage", None)
        subagent.wait_at(desk, self._model_follower(config, snapshot is not None))
        subagent._fork_policy = ForkToolPolicy(self._parent_plugins, config.name)

        # Preserve the legacy shared-budget contract when configured.
        subagent.iteration_budget = self._resolve_child_budget(config)
        try:
            await load_and_wrap_plugins(
                plugin_manager,
                subagent,
                llm,
                self._working_dir or self.agent_path,
                strict=self._strict,
            )
        except BaseException:
            await plugin_manager.unload_all()
            if compact_manager is not None:
                await compact_manager.cancel()
            if llm is not self.llm:
                await llm.close()
            raise

        if self._on_tool_activity and audience == "controller":
            sa_name = name
            sa_job_id = job_id
            parent_cb = self._on_tool_activity

            def _forward_activity(activity_type, tool_name, detail, extra=None):
                parent_cb(sa_name, activity_type, tool_name, detail, sa_job_id, extra)

            subagent.on_tool_activity = _forward_activity

        subagent.on_note = self.on_note
        subagent.new_compact_manager = partial(build_compact_manager, config)

        known = getattr(self._host_agent, "known_files", None)
        if snapshot is None:
            task = with_note(task, task_note(task, known))
        subagent._task_text = task
        if self._parent_executor:
            builder = self._parent_executor._build_tool_context
            subagent.working_folder = lambda: getattr(
                self._parent_executor, "working_folder", None
            )
            subagent.known_files = KnownFiles(
                lambda: subagent.conversation.get_messages(),
                subagent.working_folder,
                known,
            )
            subagent._build_tool_context = child_tool_context(
                builder, subagent, forked=snapshot is not None
            )

        if self._session_store:
            subagent._session_store = self._session_store
            subagent._parent_name = self._parent_name
            subagent._run_index = (
                run_index
                if run_index is not None
                else self._session_store.next_subagent_run(self._parent_name, name)
            )

        if audience == "user":
            subagent._side_title = side_title(task)
            subagent.on_checkpoint = lambda: self._persist_side(job_id, subagent)
        self._let_go_of_finished()
        job = SubAgentJob(subagent, job_id)
        self._jobs[job_id] = job

        status = JobStatus(
            job_id=job_id,
            job_type=JobType.SUBAGENT,
            type_name=name,
            state=JobState.RUNNING,
        )
        self.job_store.register(status)

        task_obj = asyncio.create_task(self._run_subagent(job_id, job, task))
        self._tasks[job_id] = task_obj

        if not background:
            await task_obj

        logger.info(
            "Spawned sub-agent",
            subagent_name=name,
            job_id=job_id,
            background=background,
        )

        return job_id

    async def spawn_from_event(self, event: SubAgentCallEvent) -> tuple[str, bool]:
        """Spawn from a parsed call while preserving the model's wait intent."""
        task = event.args.get("task", event.args.get("content", ""))
        is_background = says_yes(event.args.pop("run_in_background", True))
        job_id = await self.spawn(event.name, task, background=True)
        return job_id, is_background

    def fail_start(self, name: str, error: str) -> str:
        """Record a call that could not start as a finished, failed job."""
        job_id = generate_job_id(f"agent_{name}")
        result = SubAgentResult(success=False, error=error)
        result.metadata.update(subagent=name, refused=True)
        self._results[job_id] = result
        self.job_store.register(
            JobStatus(
                job_id=job_id,
                job_type=JobType.SUBAGENT,
                type_name=name,
                state=JobState.ERROR,
                error=error,
            )
        )
        self._tasks[job_id] = asyncio.create_task(self._finished(result))
        return job_id

    @staticmethod
    async def _finished(result: SubAgentResult) -> SubAgentResult:
        return result

    def _update_persisted_result(self, job_id: str, result: SubAgentResult) -> None:
        """Keep canonical persisted metadata aligned with transformed results."""
        store = self._session_store
        find_run = (
            getattr(store, "find_subagent_run", None) if store is not None else None
        )
        if not callable(find_run):
            return
        row = find_run(job_id, parent=self._parent_name)
        if row is None:
            return
        meta = dict(row.get("meta") or {})
        meta.update(
            {
                "success": result.success,
                "error": result.error,
                "interrupted": result.interrupted,
                "cancelled": result.cancelled,
                "turns": result.turns,
                "duration": result.duration,
                "total_tokens": result.total_tokens,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "cached_tokens": result.cached_tokens,
                **result.cost,
            }
        )
        store.save_subagent(
            parent=str(row["parent"]),
            name=str(row["name"]),
            run=int(row["run"]),
            meta=meta,
        )

    @staticmethod
    def _stamp_model_metadata(result: SubAgentResult, subagent: SubAgent) -> None:
        result.metadata.update(
            {
                "subagent": subagent.config.name,
                "llm_name": getattr(subagent.llm, "_llm_identifier", "") or "",
                "model": getattr(subagent.llm, "model", "")
                or getattr(getattr(subagent.llm, "config", None), "model", "")
                or "",
            }
        )

    def _keep_result(
        self, job_id: str, job: SubAgentJob, result: SubAgentResult
    ) -> None:
        """Save how a run ended, with its conversation and what it cost."""
        self._stamp_model_metadata(result, job.subagent)
        job.subagent.keep(result)
        self._update_persisted_result(job_id, result)

    async def _tell_plugins(
        self, job_id: str, job: SubAgentJob, result: SubAgentResult
    ) -> SubAgentResult:
        """Let the plugins of the parent see the result; they may replace it."""
        plugins = self._parent_plugins
        if plugins is None or job.subagent._audience != "controller":
            return result
        try:
            rewritten = await plugins.run_pre_hooks(
                "post_subagent_run",
                result,
                name=job.subagent.config.name,
                job_id=job_id,
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(
                "post_subagent_run hook failed",
                job_id=job_id,
                error=str(exc),
                exc_info=True,
            )
            return result
        return rewritten if isinstance(rewritten, SubAgentResult) else result

    async def _run_subagent(
        self,
        job_id: str,
        job: SubAgentJob,
        task: str,
    ) -> SubAgentResult:
        """Run sub-agent and update status."""
        try:
            await commit_records(self._session_store)
            result = await self._tell_plugins(job_id, job, await job.run(task))
            self._keep_result(job_id, job, result)
            if job.subagent._audience == "controller" and result.output:
                result.output, _ = truncate_text_utf8(
                    result.output,
                    DEFAULT_MAX_OUTPUT.fitted(room_of(self.llm)),
                    tool_name=job.subagent.config.name,
                )
            self._results[job_id] = result

            if result.interrupted or result.cancelled:
                state = JobState.CANCELLED
            elif result.success:
                state = JobState.DONE
            else:
                state = JobState.ERROR
            public_output = (
                result.output if job.subagent._audience == "controller" else ""
            )
            self.job_store.update_status(
                job_id,
                state=state,
                output_lines=public_output.count("\n") + 1 if public_output else 0,
                output_bytes=len(public_output),
                preview=public_output[:200],
                error=result.error if job.subagent._audience == "controller" else None,
            )

            job_result = job.to_job_result()
            if job_result and job.subagent._audience == "controller":
                self.job_store.store_result(job_result)

            logger.info(
                "Sub-agent completed",
                job_id=job_id,
                success=result.success,
                turns=result.turns,
            )
            return result

        except asyncio.CancelledError:
            reason = getattr(job.subagent, "cancel_reason", "")
            error_msg = reason or "Background sub-agent was cancelled by user."
            logger.info("Sub-agent cancelled", job_id=job_id, reason=error_msg)
            how = {"interrupted": True} if reason else {"cancelled": True}
            result = job.subagent.build_result(error_msg, **how)
            self._keep_result(job_id, job, result)
            self._results[job_id] = result
            self.job_store.update_status(
                job_id,
                state=JobState.CANCELLED,
                error=error_msg,
            )
            await self._tell_plugins(job_id, job, result)
            return result

        except Exception as e:
            logger.error("Sub-agent failed", job_id=job_id, error=str(e))
            result = job.subagent.build_result(str(e))
            self._keep_result(job_id, job, result)
            self._results[job_id] = result
            self.job_store.update_status(
                job_id,
                state=JobState.ERROR,
                error=(
                    str(e)
                    if job.subagent._audience == "controller"
                    else "Side conversation failed"
                ),
            )
            return result

        finally:
            if job.subagent._audience == "user":
                try:
                    self._finish_side(job_id, job.subagent, self._results.get(job_id))
                except Exception as exc:
                    logger.error(
                        "Side conversation delivery failed",
                        job_id=job_id,
                        error=str(exc),
                    )
            if hasattr(job.subagent, "plugins") and job.subagent.plugins:
                await job.subagent.plugins.unload_all()
            compaction = job.subagent.compact_manager
            if compaction is not None:
                await compaction.cancel()
                if compaction._llm is not job.subagent.llm:
                    await release_forked_llm(compaction._llm)
            if job.subagent._snapshot is not None:
                await job.subagent.llm.close()
            else:
                await release_forked_llm(job.subagent.llm)

    def get_task(self, job_id: str) -> asyncio.Task | None:
        """Return the task tracking ``job_id``, if present."""
        return self._tasks.get(job_id)

    async def wait_for(
        self,
        job_id: str,
        timeout: float | None = None,
    ) -> SubAgentResult | None:
        """Wait for one sub-agent result or return none on timeout."""
        task = self._tasks.get(job_id)
        if task is None:
            return self._results.get(job_id)

        try:
            return await asyncio.wait_for(task, timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("Wait timed out", job_id=job_id)
            return None

    async def wait_all(
        self,
        timeout: float | None = None,
    ) -> dict[str, SubAgentResult]:
        """Wait for all tracked tasks within one total timeout."""
        if not self._tasks:
            return {}

        try:
            results = await asyncio.wait_for(
                asyncio.gather(*self._tasks.values(), return_exceptions=True),
                timeout=timeout,
            )

            return {
                job_id: (
                    result
                    if isinstance(result, SubAgentResult)
                    else SubAgentResult(error=str(result))
                )
                for job_id, result in zip(self._tasks.keys(), results)
            }
        except asyncio.TimeoutError:
            return {
                job_id: self._results.get(job_id, SubAgentResult(error="Timeout"))
                for job_id in self._tasks.keys()
            }

    def request_cancel_all(
        self, reason: str = "", skip: Collection[str] = ()
    ) -> dict[str, asyncio.Task]:
        """Request cancellation of the running children once, without joining.

        ``reason`` is what their results say; those in ``skip`` go on.
        """
        pending: dict[str, asyncio.Task] = {}
        for job_id, task in list(self._tasks.items()):
            if not task.done() and job_id not in skip:
                if (job := self._jobs.get(job_id)) and hasattr(job, "subagent"):
                    job.subagent.cancel(reason)
                request_cancellation(task)
                pending[job_id] = task
        return pending

    async def cancel_all(self) -> int:
        """Cancel and join all children before owner resources can close."""
        pending = list(self.request_cancel_all().values())
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        return len(pending)

    async def cancel(self, job_id: str, reason: str = "") -> bool:
        """Request cooperative cancellation and cancel the backing task.

        ``reason`` is what its result says when the user did not ask for it.
        """
        task = self._tasks.get(job_id)
        if task is None or task.done():
            return False

        job = self._jobs.get(job_id)
        if job and hasattr(job, "subagent"):
            job.subagent.cancel(reason)

        request_cancellation(task)
        logger.debug("Cancelled sub-agent", job_id=job_id)
        return True

    def get_status(self, job_id: str) -> JobStatus | None:
        """Get sub-agent job status."""
        return self.job_store.get_status(job_id)

    def get_result(self, job_id: str) -> SubAgentResult | None:
        """Get sub-agent result (if completed)."""
        return self._results.get(job_id)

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
        for job_id, task in list(self._tasks.items()):
            if not task.done() or self.job_store.get_status(job_id) is not None:
                continue
            job = self._jobs.get(job_id)
            if (
                job is not None
                and job.subagent._audience == "user"
                and self._session_store is None
            ):
                continue
            for kept in (self._tasks, self._jobs, self._results):
                kept.pop(job_id, None)
