"""Execute Python in a subprocess, with an embedded-runtime fallback.

Mobile profiles run code in the host interpreter because they cannot spawn a
standalone CPython process. Timeout handling is shared with the shell tool.
"""

import asyncio
import contextlib
import io
import os
import sys
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.bash.bash import (
    _create_output_file,
    _has_output,
    _printed,
    _read_output_file,
    _remove_output_file,
    _subprocess_runner,
    _wait_timeout,
    timed_out,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    start_process_tree,
    terminate_process_tree,
)
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.folder import command_place
from kohakuterrarium.utils.command_output import SYSTEM
from kohakuterrarium.utils.interpreter import python_command
from kohakuterrarium.utils.timeouts import resolve_timeout_arg
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.mobile_sandbox import is_mobile_profile

logger = get_logger(__name__)


@register_builtin("python")
class PythonTool(BaseTool):
    """Execute Python code and capture its combined output and exit status."""

    runs_code = True
    supports_background = True
    moves_to_background = True
    printed_limit = 32 * 1024

    needs_context = True

    @property
    def tool_name(self) -> str:
        return "python"

    @property
    def description(self) -> str:
        return (
            "Run a Python snippet and return its stdout. Use it for computation, data "
            "munging and quick checks. Not for shell pipelines - use bash."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Python code to execute"},
                "timeout": {
                    "type": "number",
                    "description": "Maximum execution time in seconds (0 = no timeout).",
                },
            },
            "required": ["code"],
        }

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Execute Python code."""
        context = kwargs.get("context")
        code = args.get("code", "")
        if not code:
            return ToolResult(error="No code provided")
        default = 0 if getattr(context, "open_ended", False) else self.config.timeout
        timeout, timeout_error = resolve_timeout_arg(args, default)
        if timeout_error is not None:
            return ToolResult(error=timeout_error)

        logger.debug("Executing Python code", code_length=len(code))

        cwd, place = command_place(self, context)
        if not Path(cwd).is_dir():
            return ToolResult(error=f"The folder to run in is not there: {cwd}")
        env = {**os.environ, **self.config.env} if self.config.env else None

        # Embedded Android runtimes cannot spawn ``sys.executable`` without ART
        # permission failures, so isolation is traded for tool availability.
        if is_mobile_profile():
            return await self._execute_in_process(code, cwd, timeout)

        python_cmd = [*python_command(), "-c", code]
        began = time.monotonic()

        try:
            runner = _subprocess_runner(context)
            if runner is not None and hasattr(runner, "run_subprocess_exec"):
                result = await runner.run_subprocess_exec(
                    python_cmd,
                    cwd=cwd,
                    env=env,
                    timeout=_wait_timeout(timeout),
                    max_output_bytes=self.config.max_output or None,
                    **place,
                )
                output = _printed(
                    result.get("stdout", b"") + result.get("stderr", b""), SYSTEM
                )
                exit_code = int(result.get("returncode") or 0)
                if result.get("timed_out"):
                    exit_code = None
                metadata: dict[str, Any] = {"timeout": timeout}
            else:
                report = getattr(context, "report_output_file", None)
                output, exit_code, path = await self._run_to_file(
                    python_cmd, cwd, env, timeout, report
                )
                metadata = {"timeout": timeout, "raw_output_path": str(path)}

            if exit_code is None:
                return ToolResult(
                    output=output,
                    error=timed_out("Python execution", timeout, began),
                    exit_code=-1,
                    metadata=metadata,
                )
            return ToolResult(
                output=output,
                exit_code=exit_code,
                error=(
                    None if exit_code == 0 else f"Python exited with code {exit_code}"
                ),
                metadata=metadata,
            )

        except Exception as e:
            logger.error("Python execution failed", error=str(e))
            return ToolResult(error=str(e))

    async def _run_to_file(
        self,
        command: list[str],
        cwd: str,
        env: dict[str, str] | None,
        timeout: float,
        report: Callable[[Path], None] | None,
    ) -> tuple[str, int | None, Path]:
        """Run ``command`` into a file: its output, exit code (None: timed out), file."""
        path, handle = _create_output_file("python")
        if report is not None:
            report(path)
        try:
            with handle:
                process = await start_process_tree(
                    *command,
                    stdout=handle,
                    stderr=asyncio.subprocess.STDOUT,
                    cwd=cwd,
                    env=env,
                )
            exit_code = None
            try:
                await asyncio.wait_for(process.wait(), _wait_timeout(timeout))
                exit_code = process.returncode or 0
            except asyncio.TimeoutError:
                await terminate_process_tree(process)
            except asyncio.CancelledError:
                await terminate_process_tree(process)
                raise
            return _read_output_file(path, SYSTEM), exit_code, path
        except BaseException:
            # what a stopped run had printed stays readable through its job
            if report is None or not _has_output(path):
                _remove_output_file(path)
            raise

    async def _execute_in_process(
        self, code: str, cwd: str, timeout: float
    ) -> ToolResult:
        """Execute in the host interpreter with cooperative timeout semantics."""
        loop = asyncio.get_running_loop()
        began = time.monotonic()

        def _run() -> tuple[str, int, str | None]:
            stdout = io.StringIO()
            stderr = io.StringIO()
            namespace: dict[str, Any] = {
                "__name__": "__main__",
                "__builtins__": __builtins__,
            }
            previous_cwd = os.getcwd()
            previous_stdin, sys.stdin = sys.stdin, io.StringIO()
            try:
                try:
                    os.chdir(cwd)
                except OSError:
                    # A missing working directory must not prevent code execution.
                    pass
                try:
                    with (
                        contextlib.redirect_stdout(stdout),
                        contextlib.redirect_stderr(stderr),
                    ):
                        exec(compile(code, "<python_tool>", "exec"), namespace)
                except SystemExit as exc:
                    # ``sys.exit`` communicates process-style status rather than failure.
                    code_val = (
                        exc.code
                        if isinstance(exc.code, int)
                        else (0 if exc.code is None else 1)
                    )
                    combined = stdout.getvalue() + stderr.getvalue()
                    return combined, code_val, None
                except BaseException:
                    tb = traceback.format_exc()
                    combined = stdout.getvalue() + stderr.getvalue() + tb
                    return combined, 1, "Exception during execution"
                combined = stdout.getvalue() + stderr.getvalue()
                return combined, 0, None
            finally:
                sys.stdin = previous_stdin
                try:
                    os.chdir(previous_cwd)
                except OSError:
                    pass

        try:
            output, exit_code, error = await asyncio.wait_for(
                loop.run_in_executor(None, _run),
                timeout=_wait_timeout(timeout),
            )
        except asyncio.TimeoutError:
            return ToolResult(
                error=timed_out("Python execution", timeout, began),
                exit_code=-1,
                metadata={"timeout": timeout, "runtime": "in_process"},
            )

        return ToolResult(
            output=output,
            exit_code=exit_code,
            error=error,
            metadata={"timeout": timeout, "runtime": "in_process"},
        )
