"""Cross-platform shell command execution with bounded output and timeouts."""

import asyncio
import os
import shutil
import subprocess
import time
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.tools.bash.reading import only_reads
from kohakuterrarium.builtins.tools.bash.windows import windows_git_bash_candidates
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    command_env,
    job_of,
    mark_of,
    start_process_tree,
    terminate_process_tree,
    with_note_on_failure,
)
from kohakuterrarium.core.tools.whole_output import new_output_file
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolResult,
    refusal_metadata,
)
from kohakuterrarium.modules.tool.folder import command_place
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.file.computer import computer_refusal
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import (
    bundled_sh_command,
    is_mobile_profile,
    sandbox_bin_dir,
    sandbox_binary,
)
from kohakuterrarium.utils.process.command_output import output_text
from kohakuterrarium.utils.process.left import LeftBehind, left_in
from kohakuterrarium.utils.timing.timeouts import resolve_timeout_arg

logger = get_logger(__name__)

# Each prefix is followed by the caller's command string.
_SHELL_SPECS: dict[str, tuple[str, list[str]]] = {
    "bash": ("bash", ["-c"]),
    "zsh": ("zsh", ["-c"]),
    "sh": ("sh", ["-c"]),
    "fish": ("fish", ["-c"]),
    "pwsh": ("pwsh", ["-NoProfile", "-NonInteractive", "-Command"]),
    "powershell": (
        "powershell",
        ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"],
    ),
}

_AVAILABLE_SHELLS: list[str] | None = None


def _shell_override_name(shell_type: str) -> str | None:
    """Return the environment variable providing the active shell override."""
    specific_name = f"KT_{shell_type.upper()}_PATH"
    if os.environ.get(specific_name):
        return specific_name
    if os.environ.get("KT_SHELL_PATH"):
        return "KT_SHELL_PATH"
    return None


def _shell_override_env(shell_type: str) -> str | None:
    override_name = _shell_override_name(shell_type)
    return os.environ.get(override_name) if override_name else None


def _resolve_override_executable(override: str | None) -> str | None:
    """Resolve an explicit shell override without selecting a fallback."""
    if not override:
        return None
    resolved = shutil.which(override)
    if resolved:
        return resolved
    if Path(override).exists():
        return override
    return None


def _resolve_shell_executable(shell_type: str) -> str | None:
    # The app brings a bash of its own (hosting/on_phone). Without it bash-like
    # requests share the system's shell, because Android has no other.
    if is_mobile_profile() and shell_type in {"bash", "sh", "zsh"}:
        if shell_type == "bash" and (own := shutil.which("bash")):
            return own
        system_sh = Path("/system/bin/sh")
        if system_sh.is_file():
            return str(system_sh)
        bundled = sandbox_binary("sh")
        if bundled is not None:
            return str(bundled)

    override = _resolve_override_executable(_shell_override_env(shell_type))
    if override:
        return override

    exe = _SHELL_SPECS[shell_type][0]
    if sys.platform == "win32" and shell_type == "bash":
        for candidate in windows_git_bash_candidates():
            if Path(candidate).exists():
                return candidate
    return shutil.which(exe)


def _build_shell_argv(shell_type: str, resolved_exe: str, command: str) -> list[str]:
    """Compose shell arguments, preserving BusyBox multicall dispatch."""
    if (
        is_mobile_profile()
        and shell_type in {"bash", "sh", "zsh"}
        and _is_bundled_busybox(resolved_exe)
    ):
        bundled = bundled_sh_command(command)
        if bundled is not None:
            return bundled
    prefix_args = _SHELL_SPECS[shell_type][1]
    return [resolved_exe, *prefix_args, command]


def _is_bundled_busybox(resolved_exe: str | None) -> bool:
    """Return whether the executable uses a supported bundled BusyBox layout."""
    if not resolved_exe:
        return False
    name = Path(resolved_exe).name
    return name == "busybox" or name == "libbusybox.so"


def _create_output_file() -> tuple[Path, Any]:
    handle = new_output_file("bash")
    return Path(handle.name), handle


async def _open_output_file() -> tuple[Path, Any]:
    """A new output file, made in a thread; one that nobody waits for any more goes away."""
    making = asyncio.ensure_future(asyncio.to_thread(_create_output_file))
    try:
        return await asyncio.shield(making)
    except asyncio.CancelledError:
        making.add_done_callback(_give_up_output_file)
        raise


def _give_up_output_file(making: asyncio.Future) -> None:
    if making.cancelled() or making.exception() is not None:
        return
    path, handle = making.result()
    handle.close()
    _remove_output_file(path)


def _has_output(path: Path | None) -> bool:
    return path is not None and path.exists() and path.stat().st_size > 0


def _remove_output_file(path: Path | None) -> None:
    if path is None:
        return
    try:
        remove_file(path)
    except OSError as e:
        logger.warning(
            "Failed to remove unused Bash output file",
            file_path=str(path),
            error=str(e),
        )


def _get_available_shells() -> list[str]:
    """Return shell types whose executable can be resolved (cached)."""
    global _AVAILABLE_SHELLS
    if _AVAILABLE_SHELLS is None:
        _AVAILABLE_SHELLS = [
            name for name in _SHELL_SPECS if _resolve_shell_executable(name)
        ]
    return _AVAILABLE_SHELLS


def _wait_timeout(timeout: float) -> float | None:
    return timeout if timeout > 0 else None


def _format_timeout(timeout: float) -> str:
    return f"{timeout:g}s"


# A limit that ends this much later was met by a computer that stood still.
_SLEPT_SECONDS = 10.0


def timed_out(what: str, timeout: float, began: float) -> str:
    """The error of a run that began at ``began`` and met its limit; it tells of a sleep."""
    late = time.monotonic() - began - timeout
    error = f"{what} timed out after {_format_timeout(timeout)}"
    if late < _SLEPT_SECONDS:
        return error
    return (
        f"{error}. The computer slept or stood still meanwhile, about {late:.0f}s, "
        "so the time was not used up by the work. It can be run again."
    )


def _shell_metadata(
    output_path: Path | None,
    shell_type: str,
    resolved_exe: str,
    env: dict[str, str],
    timeout: float,
) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "shell_type": shell_type,
        "shell_executable": resolved_exe,
        "shell_override": _shell_override_env(shell_type),
        "home": env.get("HOME"),
        "timeout": timeout,
    }
    if output_path is not None:
        metadata["raw_output_path"] = str(output_path)
    return metadata


@dataclass
class Ran:
    """A command that has ended: what it wrote, and the file with all of it."""

    output: str
    exit_code: int
    timed_out: bool = False
    path: Path | None = None
    # Why it ended, where the system tells more than the exit code.
    note: str = ""


async def _left_by(process: asyncio.subprocess.Process) -> LeftBehind | None:
    return await asyncio.to_thread(
        left_in, job_of(process), process.pid, mark_of(process)
    )


async def run_recorded(
    argv: list[str],
    *,
    context: Any,
    timeout: float,
    start: Callable[..., Awaitable[Any]] | None = None,
    end: Callable[[Any], Awaitable[None]] | None = None,
    **options: Any,
) -> Ran:
    """Run a program that writes to a file, which can be read meanwhile.

    The file is gone when the program is stopped, unless its job knows it. ``start`` and
    ``end`` are for what is not started as a program, and ends with all it started.
    """
    may_leave = start is None
    start, end = start or start_process_tree, end or terminate_process_tree
    path, handle = await _open_output_file()
    report = getattr(context, "report_output_file", None)
    if report is not None:
        report(path)
    process = None
    late = False
    try:
        with handle:
            process = await start(
                *argv, stdout=handle, stderr=subprocess.STDOUT, **options
            )
        if (tell := getattr(context, "report_process", None)) is not None:
            tell(process)
        try:
            await asyncio.wait_for(process.wait(), timeout=_wait_timeout(timeout))
        except asyncio.TimeoutError:
            await end(process)
            late = True
        if (
            may_leave
            and not late
            and (tell_left := getattr(context, "report_left", None)) is not None
            and (left := await _left_by(process)) is not None
        ):
            tell_left(argv[-1], left)
        text = await asyncio.to_thread(lambda: output_text(path.read_bytes()))
        code = -1 if late else process.returncode or 0
        return Ran(text, code, late, path, getattr(process, "note", ""))
    except BaseException as error:
        if process is not None:
            await end(process)
        stopped = isinstance(error, asyncio.CancelledError)
        if not (stopped and report is not None and _has_output(path)):
            _remove_output_file(path)
        raise


async def run_confined(
    runner: Any, argv: list[str], *, timeout: float, **options: Any
) -> Ran:
    """Run a program through the runner of a plugin, which gives its output at the end."""
    result = await runner.run_subprocess_exec(
        argv, timeout=_wait_timeout(timeout), **options
    )
    raw = result.get("stdout", b"") + result.get("stderr", b"")
    late = bool(result.get("timed_out"))
    code = -1 if late else int(result.get("returncode") or 0)
    return Ran(output_text(raw), code, late)


def _subprocess_runner(context: Any) -> Any:
    services = getattr(context, "runtime_services", {}) if context is not None else {}
    if isinstance(services, dict):
        return services.get("subprocess_runner")
    return None


@register_builtin("bash")
class ShellTool(BaseTool):
    """Execute a command with the selected shell and working directory."""

    works = "there"
    runs_code = True
    needs_context = True
    # Commands are opaque, so those of one answer cannot be proven independent.
    is_concurrency_safe = False
    supports_background = True
    moves_to_background = True
    printed_limit = 32 * 1024

    def __init__(self, config: ToolConfig | None = None):
        super().__init__(config)

    @property
    def tool_name(self) -> str:
        return "bash"

    @property
    def description(self) -> str:
        return (
            "Run a shell command. Use it for builds, tests, git, installs and process "
            "control. Not for reading or editing files - use read, glob, grep, "
            "multi_edit."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def prompt_contribution(self) -> str | None:
        """Redirect the shell habits that have a structured tool."""
        return (
            "Use `read` not cat/head/tail, `glob` not find/ls, `grep` not "
            "grep/rg, `write` and `multi_edit` not sed/awk/heredocs. "
            "Start a server with `run_in_background=true` and go on beside it. Calls "
            "of one answer run in their order; what runs in the background holds "
            "back no other call."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Shell command to execute; it has no input to read",
                },
                "type": {
                    "type": "string",
                    "description": (
                        "Shell type (default: bash). "
                        "Options: bash, zsh, sh, fish, pwsh, powershell"
                    ),
                },
                "timeout": {
                    "type": "number",
                    "description": (
                        "End the command after it ran this many seconds (0 = never). "
                        "Unset, it moves to the background after 60 s."
                    ),
                },
            },
            "required": ["command"],
        }

    def only_reads(self, args: dict[str, Any], context: Any = None) -> bool:
        shell = str(args.get("type") or "bash").lower().strip()
        return only_reads(args.get("command", ""), shell)

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        """Execute the command."""
        context = kwargs.get("context")
        command = args.get("command", "")
        if not command:
            return ToolResult(error="No command provided")
        default = 0 if getattr(context, "open_ended", False) else self.config.timeout
        timeout, timeout_error = resolve_timeout_arg(args, default)
        if timeout_error is not None:
            return ToolResult(error=timeout_error)

        shell_type = args.get("type", "bash").lower().strip()
        if shell_type not in _SHELL_SPECS:
            available = _get_available_shells()
            return ToolResult(
                error=f"Unknown shell type: {shell_type}. "
                f"Available: {', '.join(available) or 'none found'}"
            )

        spec_exe, _prefix_args = _SHELL_SPECS[shell_type]
        resolved_exe = _resolve_shell_executable(shell_type)
        if not resolved_exe:
            available = _get_available_shells()
            return ToolResult(
                error=(
                    f"Shell '{shell_type}' ({spec_exe}) not found. "
                    f"Available shells: {', '.join(available) or 'none found'}. "
                    f'Try: bash(type="{available[0]}", ...)'
                    if available
                    else "No shells found."
                )
            )

        full_command = _build_shell_argv(shell_type, resolved_exe, command)

        logger.debug("Executing command", shell=shell_type, command=command[:100])

        env = command_env(self.config.env)
        # System tool directories precede the bundled fallback so Android uses
        # executable platform binaries whenever they are available.
        if is_mobile_profile():
            android_path_parts = []
            for system_path in ("/system/bin", "/system/xbin"):
                if Path(system_path).is_dir():
                    android_path_parts.append(system_path)
            bin_dir = sandbox_bin_dir()
            if bin_dir is not None:
                android_path_parts.append(str(bin_dir))
            if android_path_parts:
                existing = env.get("PATH", "")
                env["PATH"] = os.pathsep.join(android_path_parts) + (
                    os.pathsep + existing if existing else ""
                )

        cwd, place = command_place(self, context)
        if not Path(cwd).is_dir():
            return ToolResult(error=f"The folder to run in is not there: {cwd}")

        began = time.monotonic()

        def metadata(path: Path | None = None) -> dict[str, Any]:
            facts = _shell_metadata(path, shell_type, resolved_exe, env, timeout)
            if only_reads(command, shell_type):
                facts["session_metadata"] = {"only_reads": True}
            return facts

        try:
            runner = _subprocess_runner(context)
            if runner is not None and hasattr(runner, "run_subprocess_exec"):
                ran = await run_confined(
                    runner, full_command, cwd=cwd, env=env, timeout=timeout, **place
                )
            else:
                # BusyBox chooses its program by argv[0], not by its own name.
                busybox = _is_bundled_busybox(resolved_exe)
                ran = await run_recorded(
                    full_command,
                    context=context,
                    timeout=timeout,
                    cwd=cwd,
                    env=env,
                    **({"executable": resolved_exe} if busybox else {}),
                )
        except FileNotFoundError:
            return ToolResult(error=f"Shell not found: {resolved_exe or spec_exe}")
        except PermissionError as e:
            return ToolResult(
                error=str(computer_refusal(e, resolved_exe) or "Permission denied")
            )
        except asyncio.CancelledError:
            logger.info("Command cancelled", shell=shell_type, command=command[:100])
            raise
        except Exception as e:
            logger.error("Command execution failed", error=str(e))
            return ToolResult(error=str(e), metadata=metadata() | refusal_metadata(e))

        if ran.timed_out:
            return ToolResult(
                output=ran.output,
                error=timed_out("Command", timeout, began),
                exit_code=-1,
                metadata=metadata(ran.path),
            )
        code = ran.exit_code
        logger.debug("Command completed", exit_code=code, output_length=len(ran.output))
        return ToolResult(
            output=with_note_on_failure(command, ran.output, code),
            exit_code=code,
            error=None if code == 0 else f"Command exited with code {code}",
            metadata=metadata(ran.path),
        )


# Preserve the public class name used by existing configurations.
BashTool = ShellTool
