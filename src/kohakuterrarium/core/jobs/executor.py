"""Asynchronous tool execution, status tracking, and completion events."""

import asyncio
import time
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any, Callable
from weakref import WeakValueDictionary

from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.tools.execution_context import (
    ExecutionBinding,
    ExecutorContextMixin,
)
from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.core.events import TriggerEvent, create_tool_complete_event
from kohakuterrarium.core.jobs.call_order import CallOrder, OrderedCall
from kohakuterrarium.core.jobs.durable import commit_records
from kohakuterrarium.core.jobs.job import (
    USER_STOPPED,
    JobResult,
    JobState,
    JobStatus,
    JobStore,
    JobType,
    WAITS_FOR_USER,
    generate_job_id,
)
from kohakuterrarium.core.jobs.label import call_subject
from kohakuterrarium.core.jobs.output import output_so_far
from kohakuterrarium.core.tools.gate import tool_turned_off_message
from kohakuterrarium.core.tools.whole_output import shown_file
from kohakuterrarium.core.tools.output import (
    cut_error,
    normalize_tool_result,
    noted,
    render_content_text,
    with_note,
)
from kohakuterrarium.llm.media.reference import store_media_scope
from kohakuterrarium.llm.room import Room, enter_room
from kohakuterrarium.modules.output.event import NobodyAnsweredError
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.tool.base import BaseTool, Tool, ToolResult
from kohakuterrarium.parsing.events import ToolCallEvent
from kohakuterrarium.session.pearls.generated import (
    MADE_OF,
    keep_generated,
    place_of,
)
from kohakuterrarium.utils.file.guard import noting_outside_paths
from kohakuterrarium.utils.limits import current_limits, runs_code, under
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.mobile_sandbox import default_workdir
from kohakuterrarium.utils.text import fault_text, says_yes
from kohakuterrarium.utils.timeouts import resolve_timeout_arg
from kohakuterrarium.utils.tool_names import REMOVED_TOOLS
from kohakuterrarium.utils.work_clock import WorkClock, counting, within

logger = get_logger(__name__)


class Executor(ExecutorContextMixin):
    """Run tools in background tasks and expose their lifecycle as jobs."""

    def __init__(
        self,
        job_store: JobStore | None = None,
        on_complete: Callable[[TriggerEvent], Any] | None = None,
        *,
        binding: ExecutionBinding | None = None,
    ):
        """``on_complete`` hears of each job that ends and that nobody awaits."""
        self.binding = binding
        self.limits = current_limits()
        self.job_store = job_store or JobStore()
        self._tools: dict[str, Tool] = {}
        self._tasks: dict[str, asyncio.Task[JobResult]] = {}
        self._on_complete = on_complete

        # Tools that change shared state run in the order of the answer; the others
        # remain parallel.
        self._order = CallOrder(self._show_wait)
        # Seconds a call started for the background stays in its turn, so that the
        # model reads what it printed first, or how it ended at once.
        self.start_seconds = 3.0
        self._stop_reasons: dict[str, str] = {}
        # Given a job id, returns what moves that job to the background, or
        # ``None`` when the job has to end within its turn.
        self.background_mover: Callable[[str], Callable[[], Any] | None] | None = None

        self._agent_name: str = ""
        self._creature_id: str = ""
        self._tool_format: str = "native"
        self._agent: Any = None  # Agent instance, set during init
        self._session: Any = None  # Session, set by agent during init
        self._environment: Any = None  # Environment, set by agent during init
        # Mobile packaging may start in an unwritable root directory, so tools
        # need a platform-safe default before the agent supplies its workdir.
        self._working_dir: Path = default_workdir()
        self._memory_path: Path | None = None
        self._file_read_state: Any = None  # FileReadState, set by agent
        self._path_guard: Any = None  # PathBoundaryGuard, set by agent
        # The context of the model that reads the results of the present answer.
        self.answer_room = Room()
        self._processes: WeakValueDictionary[str, Any] = WeakValueDictionary()

    def register_tool(self, tool: Tool) -> None:
        """Register a tool for execution; under limits, not one that runs code."""
        if self.limits is not None and runs_code(tool):
            return
        self._tools[tool.tool_name] = tool
        logger.debug("Registered tool", tool_name=tool.tool_name)

    def unregister_tool(self, tool_name: str) -> bool:
        """Stop accepting new calls for a tool without cancelling active work."""
        return self._tools.pop(tool_name, None) is not None

    def get_tool(self, tool_name: str) -> Tool | None:
        """Get a registered tool by name."""
        return self._tools.get(tool_name)

    def list_tools(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    async def submit(
        self,
        tool_name: str,
        args: dict[str, Any],
        job_id: str | None = None,
        is_direct: bool = False,
        asker: str = "",
        beside: bool = False,
    ) -> str:
        """Submit a tool for execution and return its job id.

        ``is_direct`` skips the completion callback, for tools
        the processing loop awaits itself. ``asker`` tells several clients apart:
        their calls have no order among each other. ``beside`` moves a direct call to
        the background once it has started. Raises ValueError for an unknown tool.
        """
        tool = self._tools.get(tool_name)
        if tool is None:
            raise ValueError(
                REMOVED_TOOLS.get(tool_name) or f"Tool not registered: {tool_name}"
            )

        if job_id is None:
            job_id = generate_job_id(
                f"{self.binding.job_namespace}_{tool_name}"
                if self.binding
                else tool_name
            )

        status = JobStatus(
            job_id=job_id,
            job_type=JobType.TOOL,
            type_name=tool_name,
            state=JobState.RUNNING,
        )
        self.job_store.register(status)

        call = None
        # Only tools that declare unsafe shared-state access have an order.
        ordered = isinstance(tool, BaseTool) and not tool.is_concurrency_safe
        # Calls of older sessions may ask to have no order.
        if ordered and not says_yes(args.get("allow_concurrent")):
            call = OrderedCall(job_id, tool_name, call_subject(args), asker)
            self._order.enter(call)
            if not is_direct:
                self.let_go(job_id)

        task = asyncio.create_task(
            self._run_tool(job_id, tool, args, is_direct, call, asker, beside)
        )
        self._tasks[job_id] = task
        task.add_done_callback(
            lambda completed, jid=job_id, direct=is_direct: self._finalize_task(
                jid, completed, direct
            )
        )

        logger.info("Running tool: %s", tool_name)
        logger.debug("Tool job submitted", job_id=job_id, tool_name=tool_name)
        return job_id

    async def submit_from_event(
        self,
        event: ToolCallEvent,
        is_direct: bool = False,
        asker: str = "",
        beside: bool = False,
    ) -> str:
        """Submit a parsed tool-call event and return its job id."""
        return await self.submit(
            event.name, event.args, is_direct=is_direct, asker=asker, beside=beside
        )

    def begin_answer(self) -> None:
        """The calls submitted from now on do not wait for those before."""
        self._order.begin_answer()

    def let_go(self, job_id: str) -> None:
        """Let the calls behind this one start: it goes on in the background."""
        self._order.let_go(job_id)

    def let_go_later(self, job_id: str, seconds: float) -> None:
        """Let the calls behind this one start in ``seconds``, also if it never ends."""
        asyncio.get_running_loop().call_later(seconds, self.let_go, job_id)

    def _set_output_file(self, job_id: str, path: Path, guard: Any = None) -> None:
        """Note the file a job writes to, which its creature may read."""
        if guard is not None:
            guard.allow_session_path(str(path))
        status = self.job_store.get_status(job_id)
        if status is not None:
            status.output_file = path

    def process_of(self, job_id: str) -> Any:
        """The process of a command that runs as this job, if it is one."""
        return self._processes.get(job_id)

    async def _wait_for_turn(self, call: OrderedCall) -> None:
        """Wait for the calls before ``call``; that takes nothing from its time limit."""
        started = time.monotonic()
        try:
            await self._order.wait(call)
        finally:
            wait_ms = (time.monotonic() - started) * 1000.0
            # Ignore sub-millisecond waits to avoid noisy telemetry.
            if wait_ms >= 1.0:
                self._emit_tool_wait(call.tool_name, wait_ms, "call_order")

    def background_note(self, job_id: str) -> str:
        """What a job that goes on waits for, or has printed so far, and into which file."""
        if self.waits_for_user(job_id):
            return " It waits for the user to answer or to allow it."
        status = self.job_store.get_status(job_id)
        if status is None or status.output_file is None:
            return ""
        so_far = output_so_far(status)
        printed = f":\n{so_far}\n" if so_far else " is empty."
        return f" Its output so far ({shown_file(str(status.output_file))}){printed}"

    def waits_for_user(self, job_id: str) -> bool:
        """Whether this job has asked the user something and has no answer yet."""
        status = self.job_store.get_status(job_id)
        return status is not None and status.waiting_for == WAITS_FOR_USER

    @contextmanager
    def _noting_waits_for_user(self, job_id: str):
        """Keep ``waiting_for`` of the job while the block waits for a person."""
        clock = WorkClock()

        def note() -> None:
            status = self.job_store.get_status(job_id)
            if status is not None:
                status.waiting_for = WAITS_FOR_USER if clock.paused else ""

        with clock.on_change(note), counting(clock):
            yield

    def _show_wait(self, call: OrderedCall, other: OrderedCall | None) -> None:
        """Tell the user interfaces whom ``call`` waits for, or that it goes on."""
        status = self.job_store.get_status(call.job_id)
        if status is not None:
            status.waiting_for = other.job_id if other else ""
        self._emit_waiting_for(call, other)

    def call_waits(self) -> dict[str, dict[str, str]]:
        """For each job shown as waiting for its turn, the job it waits for."""
        return {
            job_id: {"id": other.job_id, "tool": other.tool_name, "about": other.about}
            for job_id, other in self._order.waits().items()
        }

    @contextmanager
    def _moving_to_background(self, move: Callable[[], Any] | None, seconds: float):
        """Call ``move`` once the work inside the block has taken ``seconds``."""
        if move is None:
            yield
            return
        clock = WorkClock()

        async def move_later() -> None:
            try:
                await within(asyncio.Event().wait(), seconds, clock=clock)
            except asyncio.TimeoutError:
                move()

        mover = asyncio.create_task(move_later())
        try:
            with counting(clock):
                yield
        finally:
            mover.cancel()

    def _mover_of(
        self, job_id: str, tool: Tool, args: dict[str, Any]
    ) -> Callable[[], Any] | None:
        """What moves this call to the background when it has no time limit of its own."""
        if (
            self.background_mover is None
            or not isinstance(tool, BaseTool)
            or not tool.moves_to_background
            or tool.has_time_limit(args)
        ):
            return None
        return self.background_mover(job_id)

    async def _run_tool(
        self,
        job_id: str,
        tool: Tool,
        args: dict[str, Any],
        is_direct: bool = False,
        call: OrderedCall | None = None,
        asker: str = "",
        beside: bool = False,
    ) -> JobResult:
        """Run a tool and update status."""
        room = self.answer_room
        enter_room(room)
        if room.round is not None:
            room.round.begin()
        used = 0.0
        try:
            ended = await self._run_in_room(
                job_id, tool, args, is_direct, call, asker, beside
            )
            if room.round is not None:
                used = closer_tokens(render_content_text(ended.output))
            return ended
        finally:
            if room.round is not None:
                room.round.end(used)

    async def _run_in_room(
        self,
        job_id: str,
        tool: Tool,
        args: dict[str, Any],
        is_direct: bool,
        call: OrderedCall | None,
        asker: str,
        beside: bool,
    ) -> JobResult:
        try:
            others = tool.stands_for(args) if isinstance(tool, BaseTool) else ()
            names = (tool.tool_name, *others)
            off = next((name for name in names if self._tool_turned_off(name)), None)
            if off is not None:
                message = tool_turned_off_message(off)
                return self._refuse(job_id, message, message, is_direct)

            if (
                self._requires_manual_read(tool)
                and not tool._manual_read
                and self._manual_read_gate_active()
            ):
                error_msg = f"Call info(name={tool.tool_name}) first to read tool docs"
                output_msg = (
                    f"Tool '{tool.tool_name}' requires reading its documentation "
                    f"before first use. Call: info(name={tool.tool_name})\n"
                    f"This is NOT about reading a file. Use the 'info' tool to "
                    f"load the tool's usage manual, then retry your call."
                )
                return self._refuse(job_id, error_msg, output_msg, is_direct)

            await commit_records(getattr(self._agent, "session_store", None))
            context = self._build_tool_context(asker)
            context.job_id = job_id
            context.report_output_file = partial(
                self._set_output_file, job_id, guard=context.path_guard
            )
            context.report_process = partial(self._processes.__setitem__, job_id)

            # Call-site wrapping keeps shared tool instances free of agent-specific
            # plugin state.
            exec_fn = self._wrap_tool_execute(
                tool, args, job_id=job_id, context=context
            )

            # Session images a tool reads are in the folder of the agent's own session.
            store = getattr(context.agent, "session_store", None)
            with (
                store_media_scope(store),
                under(self.limits),
                noting_outside_paths() as notes,
            ):
                move = self._mover_of(job_id, tool, args)
                context.open_ended = move is not None
                seconds = tool.config.background_after if move else 0.0
                if beside and self.background_mover is not None:
                    move = self.background_mover(job_id)
                    seconds = self.start_seconds

                def move_on() -> None:
                    move()
                    self.let_go(job_id)

                async def execute(call_args: dict[str, Any]) -> ToolResult:
                    with (
                        self._noting_waits_for_user(job_id),
                        self._moving_to_background(move and move_on, seconds),
                    ):
                        return await exec_fn(call_args, context=context)

                timeout_error = None
                if tool.tool_name == "bash" and not context.open_ended:
                    _, timeout_error = resolve_timeout_arg(
                        args, tool.config.timeout if isinstance(tool, BaseTool) else 60
                    )
                if timeout_error is not None:
                    result = ToolResult(error=timeout_error)
                else:
                    if call is not None:
                        await self._wait_for_turn(call)
                    result = await execute(args)
            if notes and result.success:
                result.output = with_note(result.output, "\n".join(notes))
            made = place = None
            if isinstance(result.metadata, dict):
                made = result.metadata.pop(MADE_OF, None)
            if made is not None:
                place = await place_of(self._agent, made)
            if result.error is not None:
                result.error = cut_error(result.error, tool)
            normalized, metadata = normalize_tool_result(
                tool,
                result,
                job_id=job_id,
                artifact_store=self._artifact_store,
                image_name=place.title if place else "",
            )
            whole = metadata.get("raw_output_path")
            guard = getattr(context, "path_guard", None)
            if whole and guard:
                guard.allow_session_path(whole)
            if place is not None:
                stored = [
                    one["relative_path"] for one in metadata.get("artifacts") or ()
                ]
                files = [made.artifact] if made.artifact else stored
                note = await keep_generated(self._agent, files, place, made.kind)
                if note:
                    normalized = noted(normalized, note)
                    for name in files if guard else ():
                        guard.allow_session_path(
                            self._artifact_store.artifacts_dir / name
                        )
            job_result = JobResult(
                job_id=job_id,
                output=normalized.output,
                exit_code=result.exit_code,
                error=result.error,
                metadata=metadata,
            )

            self.job_store.update_status(
                job_id,
                state=JobState.DONE if result.success else JobState.ERROR,
                output_lines=normalized.stats.lines,
                output_bytes=normalized.stats.bytes,
                preview=normalized.stats.preview,
                error=result.error,
            )
            self.job_store.store_result(job_result)

            status = "done" if result.success else "failed"
            logger.info("Tool %s: %s", tool.tool_name, status)
            logger.debug("Tool job completed", job_id=job_id, success=result.success)

            # Direct calls are already awaited by the processing loop; publishing a
            # completion event would process the same result twice.
            if not is_direct:
                event = create_tool_complete_event(
                    job_id=job_id,
                    content=normalized.output if normalized.output else "",
                    exit_code=result.exit_code,
                    error=result.error,
                    result_metadata=metadata,
                )
                self._publish_completion(event)

            return job_result

        except asyncio.CancelledError as cancelled:
            error_msg = self._stop_reasons.pop(job_id, USER_STOPPED)
            if isinstance(cancelled, NobodyAnsweredError):
                error_msg = f"This call was stopped: {cancelled}"
            logger.info("Tool cancelled", job_id=job_id, reason=error_msg)

            self.job_store.update_status(
                job_id,
                state=JobState.CANCELLED,
                error=error_msg,
            )

            job_result = JobResult(job_id=job_id, error=error_msg, cancelled=True)
            self.job_store.store_result(job_result)
            if not is_direct:
                event = create_tool_complete_event(
                    job_id=job_id,
                    content="",
                    error=error_msg,
                    cancelled=True,
                    final_state="cancelled",
                )
                self._publish_completion(event)

            return job_result

        except PluginBlockError as block:
            logger.info("Tool blocked by plugin", job_id=job_id, error=str(block))
            return self._refuse(job_id, str(block), "", is_direct)

        except (Exception, SystemExit) as e:
            error = cut_error(fault_text(e), tool)
            logger.error("Tool execution failed", job_id=job_id, error=error[:500])

            self.job_store.update_status(
                job_id,
                state=JobState.ERROR,
                error=error,
            )

            job_result = JobResult(job_id=job_id, error=error)
            self.job_store.store_result(job_result)

            if not is_direct:
                event = create_tool_complete_event(
                    job_id=job_id,
                    content="",
                    error=error,
                )
                self._publish_completion(event)

            return job_result

    def _refuse(
        self, job_id: str, error: str, output: str, is_direct: bool
    ) -> JobResult:
        """End a job whose tool was not run and deliver the reason."""
        self.job_store.update_status(job_id, state=JobState.ERROR, error=error)
        result = JobResult(
            job_id=job_id,
            output=output,
            exit_code=1 if output else None,
            error=error,
            metadata={"refused": True},
        )
        self.job_store.store_result(result)
        if not is_direct:
            self._publish_completion(
                create_tool_complete_event(
                    job_id=job_id,
                    content=output,
                    exit_code=result.exit_code,
                    error=error,
                    result_metadata=result.metadata,
                )
            )
        return result

    def _finalize_task(
        self,
        job_id: str,
        task: asyncio.Task[JobResult],
        is_direct: bool,
    ) -> None:
        """Release completed tasks and record cancellation before coroutine entry."""
        self.let_go(job_id)
        if self._tasks.get(job_id) is task:
            self._tasks.pop(job_id, None)
        if not task.cancelled():
            self._stop_reasons.pop(job_id, None)
        if not task.cancelled() or self.job_store.get_result(job_id) is not None:
            return

        error_msg = self._stop_reasons.pop(job_id, USER_STOPPED)
        self.job_store.update_status(
            job_id,
            state=JobState.CANCELLED,
            error=error_msg,
        )
        result = JobResult(job_id=job_id, error=error_msg, cancelled=True)
        self.job_store.store_result(result)
        if is_direct:
            return
        event = create_tool_complete_event(
            job_id=job_id,
            content="",
            error=error_msg,
            cancelled=True,
            final_state="cancelled",
        )
        self._publish_completion(event)

    def _publish_completion(self, event: TriggerEvent) -> None:
        if self._on_complete:
            self._on_complete(event)

    def _retained_results(self) -> dict[str, JobResult]:
        """Return the bounded completed-result history owned by the JobStore."""
        results: dict[str, JobResult] = {}
        for status in self.job_store.get_completed_jobs():
            result = self.job_store.get_result(status.job_id)
            if result is not None:
                results[status.job_id] = result
        return results

    async def wait_for(
        self,
        job_id: str,
        timeout: float | None = None,
    ) -> JobResult | None:
        """Wait for a job result, returning ``None`` on timeout or unknown id."""
        task = self._tasks.get(job_id)
        if task is None:
            return self.job_store.get_result(job_id)

        try:
            return await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("Wait timed out", job_id=job_id)
            return None
        except asyncio.CancelledError:
            if task.cancelled():
                return self.job_store.get_result(job_id)
            raise

    async def wait_all(
        self,
        timeout: float | None = None,
    ) -> dict[str, JobResult]:
        """Wait for tracked jobs and return results available before timeout."""
        tasks = list(self._tasks.values())
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=timeout)
            if pending:
                logger.warning("Wait all timed out")
        return self._retained_results()

    def stopped_because(self, job_id: str, reason: str) -> None:
        """Note what the result of a running job says once it is cancelled."""
        task = self._tasks.get(job_id)
        if task is not None and not task.done():
            self._stop_reasons[job_id] = reason

    async def cancel(self, job_id: str) -> bool:
        """Request cancellation without waiting for execution or result delivery.

        Status stays RUNNING until execution settles. A tool that suppresses
        cancellation retains its actual success or error outcome.
        """
        task = self._tasks.get(job_id)
        if task is None or task.done():
            return False

        request_cancellation(task)
        logger.debug("Job cancellation requested", job_id=job_id)
        return True

    def get_status(self, job_id: str) -> JobStatus | None:
        """Get job status."""
        return self.job_store.get_status(job_id)

    def get_result(self, job_id: str) -> JobResult | None:
        """Get job result (if completed)."""
        return self.job_store.get_result(job_id)

    def get_task(self, job_id: str) -> asyncio.Task | None:
        """Return the task tracking ``job_id``, if present."""
        return self._tasks.get(job_id)

    def get_pending_count(self) -> int:
        """Return the number of unfinished tasks tracked by the executor."""
        return sum(not task.done() for task in self._tasks.values())

    def get_running_jobs(self) -> list[JobStatus]:
        """Get all running jobs."""
        return self.job_store.get_running_jobs()
