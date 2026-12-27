"""Execute Python in a process of its own.

The app on a phone has no Python program to start; there the process comes from
``utils/process/in_app``. Recording and timeouts are shared with the shell tool.
"""

import time
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.bash.bash import (
    Ran,
    _subprocess_runner,
    run_confined,
    run_recorded,
    timed_out,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    command_env,
)
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.tool.folder import command_place
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile
from kohakuterrarium.utils.process.in_app.outside import end_code, start_code
from kohakuterrarium.utils.process.interpreter import python_command
from kohakuterrarium.utils.timing.timeouts import resolve_timeout_arg

logger = get_logger(__name__)


@register_builtin("python")
class PythonTool(BaseTool):
    """Execute Python code and capture its combined output and exit status."""

    works = "there"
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
        env = command_env(self.config.env)

        began = time.monotonic()
        try:
            runner = _subprocess_runner(context)
            if is_mobile_profile():
                ran = await _run_in_app(
                    code, runner, context=context, timeout=timeout, cwd=cwd, env=env
                )
            elif runner is not None and hasattr(runner, "run_subprocess_exec"):
                python_cmd = [*python_command(), "-c", code]
                ran = await run_confined(
                    runner, python_cmd, cwd=cwd, env=env, timeout=timeout, **place
                )
            else:
                python_cmd = [*python_command(), "-c", code]
                ran = await run_recorded(
                    python_cmd, context=context, timeout=timeout, cwd=cwd, env=env
                )
        except Exception as e:
            logger.error("Python execution failed", error=str(e))
            return ToolResult(error=str(e))

        metadata: dict[str, Any] = {"timeout": timeout}
        if ran.path is not None:
            metadata["raw_output_path"] = str(ran.path)
        error = None
        if ran.timed_out:
            error = timed_out("Python execution", timeout, began)
        elif ran.exit_code:
            error = f"Python exited with code {ran.exit_code}"
            if ran.note:
                error = f"{error}: {ran.note}"
        return ToolResult(
            output=ran.output, exit_code=ran.exit_code, error=error, metadata=metadata
        )


async def _run_in_app(code: str, runner: Any, *, cwd: str, **options: Any) -> Ran:
    """Run ``code`` in a process of the app, where the sandbox allows a program."""
    if (allow := getattr(runner, "confined", None)) is not None:
        allow(["python", "-c", code], cwd)
    start = partial(start_code, code)
    return await run_recorded([], start=start, end=end_code, cwd=cwd, **options)
