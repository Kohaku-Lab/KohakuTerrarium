"""Shared helpers for shell-like built-in tools."""

import asyncio
import contextlib
import os
import re
import signal
import subprocess
import sys
from collections.abc import Awaitable, Callable, Coroutine, Mapping
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.long_path import program_folder
from kohakuterrarium.utils.process.after_end import end_with_us, may_go_on
from kohakuterrarium.utils.process.job import (
    CREATE_SUSPENDED,
    ProcessJob,
    resume_in_job,
)
from kohakuterrarium.utils.process.mark import end_marked, with_mark

logger = get_logger(__name__)

# The job of each command started here (Windows), until the command is forgotten.
_jobs: WeakKeyDictionary[Any, ProcessJob] = WeakKeyDictionary()
# Its mark (Linux, macOS), likewise.
_marks: WeakKeyDictionary[Any, str] = WeakKeyDictionary()
# Those that wait for the end of a command (Linux, macOS).
_waiting: set[asyncio.Task[None]] = set()

_NO_INPUT = (
    "[Commands have no input: a program that waits for some gets the end of it at "
    "once. Put the answer into the command.]"
)


# Programs that read their input when only a pattern or a script is named.
_FILTERS = ("grep", "egrep", "fgrep", "sed", "awk")
# How the stand-in of the Microsoft Store for a Python that is not installed ends.
_STORE_EXIT = 49
_STORE = (
    "[This shell finds no Python, only the stand-in of the Microsoft Store. Use the "
    "python tool, or the full path of a Python.]"
)


def command_env(own: Mapping[str, str] | None = None) -> dict[str, str]:
    """The environment of a command, with ``own`` variables of the tool's options.

    Python programs write UTF-8 and at once, so that all of it can be read, also of
    one that is ended.
    """
    python = {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
    return {**python, **os.environ, **(own or {})}


def windows_process_kwargs() -> dict[str, Any]:
    """Return spawn options that keep Windows children from opening console windows.

    ``CREATE_NO_WINDOW`` detaches the child from the parent console, so console
    control events no longer reach it; callers must terminate children
    explicitly (``terminate_process_tree``).
    """
    if sys.platform != "win32":
        return {}

    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "startupinfo": startupinfo,
        "creationflags": (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        ),
    }


async def start_process_tree(
    *argv: str, leaves_nothing: bool = False, **options: Any
) -> asyncio.subprocess.Process:
    """Start a program whose whole tree ``terminate_process_tree`` can end.

    It gets a job of its own on Windows, a session and a mark of its own elsewhere, and
    without ``stdin`` an empty input, never the one of KT itself. What it leaves
    running when it ends by itself goes on. Cancelled meanwhile, it ends too, and so it
    does with KT, also when KT is ended by force. With ``leaves_nothing`` all it started
    ends with KT also after the program itself, unless ``terminate_process_tree`` was first.
    """
    if options.get("stdin") is None:
        options["stdin"] = subprocess.DEVNULL
    if sys.platform == "win32":
        options |= windows_process_kwargs()
        options["env"] = _never_asking(options.get("env") or os.environ)
        create = asyncio.create_subprocess_exec
        starting = _in_job(
            *(create, argv, options), ends_with_us=True, leaves_nothing=leaves_nothing
        )
    else:
        options["start_new_session"] = True
        starting = _in_group(argv, options, leaves_nothing)
    return await finish_start(starting, terminate_process_tree)


async def _in_group(
    argv: tuple[str, ...], options: dict[str, Any], leaves_nothing: bool
) -> asyncio.subprocess.Process:
    options["env"], mark = with_mark(options.get("env") or os.environ)
    process = await asyncio.create_subprocess_exec(*argv, **options)
    _marks[process] = mark
    end_with_us(process.pid, mark)
    if leaves_nothing:
        end_with_us(0, mark)

    async def until_it_ends() -> None:
        await process.wait()
        may_go_on(process.pid, mark)

    task = asyncio.create_task(until_it_ends())
    _waiting.add(task)
    task.add_done_callback(_waiting.discard)
    return process


def _never_asking(env: Mapping[str, str]) -> dict[str, str]:
    """``env`` in which ssh asks a program that does not exist, not a hidden console.

    It then goes on without a password, or fails. Keys and agents work as before.
    """
    return {"SSH_ASKPASS": "no-input", "SSH_ASKPASS_REQUIRE": "force", **env}


def job_of(process: asyncio.subprocess.Process) -> ProcessJob | None:
    """Windows: the job of a command started here, until the command has been ended."""
    return _jobs.get(process)


def mark_of(process: asyncio.subprocess.Process) -> str | None:
    """Elsewhere: the mark of a command started here, until the command has been ended."""
    return _marks.get(process)


async def start_shell_in_job(
    line: str, options: dict[str, Any]
) -> asyncio.subprocess.Process:
    """Windows: start a shell line in KT's own console, and in a job of its own.

    It is the user's, and goes on when KT is ended by force.
    """
    return await _in_job(asyncio.create_subprocess_shell, (line,), options)


async def finish_start(
    starting: Coroutine[Any, Any, asyncio.subprocess.Process],
    end: Callable[[asyncio.subprocess.Process], Awaitable[None]],
) -> asyncio.subprocess.Process:
    """The process that is starting; cancelled meanwhile, it is ended first."""
    task = asyncio.ensure_future(starting)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        with contextlib.suppress(OSError):
            await end(await task)
        raise


def with_note_on_failure(command: str, output: str, exit_code: int) -> str:
    """The output, with a word where it does not tell why the command did not work."""
    if exit_code == _STORE_EXIT and sys.platform == "win32" and not output.strip():
        return _STORE
    return with_input_note(command, output)


def with_input_note(command: str, output: str) -> str:
    """The output, with a word on the missing input where that may explain it.

    A command with an input of its own (``|``, ``<``) gets none.
    """
    if "|" in command or "<" in command:
        return output
    if output.strip():
        asked = re.search(r"[?:>)\]] \s*\Z", output)
        return f"{output}\n{_NO_INPUT}" if asked else output
    last = re.split(r"&&|[;\n]", command.strip())[-1].split()
    return _NO_INPUT if _reads_input(last) else output


def _reads_input(words: list[str]) -> bool:
    """Whether a silent program read its input: one alone, or a filter without a file."""
    if len(words) < 2:
        return bool(words)
    named = [word for word in words[1:] if not word.startswith("-")]
    recursive = any(re.match(r"-\w*[rR]|--(dereference-)?recursive", w) for w in words)
    return words[0] in _FILTERS and len(named) == 1 and not recursive


async def _in_job(
    create: Callable[..., Awaitable[asyncio.subprocess.Process]],
    argv: tuple[str, ...],
    options: dict[str, Any],
    ends_with_us: bool = False,
    leaves_nothing: bool = False,
) -> asyncio.subprocess.Process:
    options["creationflags"] = options.get("creationflags", 0) | CREATE_SUSPENDED
    # Python takes NUL for a terminal, and its newer prompt never sees the end.
    options["env"] = {"PYTHON_BASIC_REPL": "1", **(options.get("env") or os.environ)}
    if options.get("cwd"):
        options["cwd"] = await asyncio.to_thread(program_folder, options["cwd"])
    process = await create(*argv, **options)
    try:
        job = resume_in_job(
            process.pid, ends_with_us=ends_with_us, leaves_nothing=leaves_nothing
        )
    except OSError:
        process.kill()
        await process.wait()
        raise
    if job is None:
        logger.warning("Windows gave the command no job", pid=process.pid)
    else:
        _jobs[process] = job
    return process


async def _end_job(process: asyncio.subprocess.Process, job: ProcessJob) -> None:
    """End everything the command started, and return when it is gone."""
    job.terminate()
    deadline = asyncio.get_running_loop().time() + 5
    await asyncio.wait_for(process.wait(), timeout=5)
    while job.running() and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.02)


async def _wait_for_process_group_exit(pgid: int, deadline: float) -> bool:
    """Wait for a POSIX process group to disappear before a deadline."""
    loop = asyncio.get_running_loop()
    while True:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
        remaining = deadline - loop.time()
        if remaining <= 0:
            return False
        await asyncio.sleep(min(0.05, remaining))


async def terminate_process_tree(process: asyncio.subprocess.Process) -> None:
    """Terminate a process tree, escalating after bounded graceful waits."""
    await _terminate_tree(process)
    if (mark := _marks.pop(process, None)) is not None:
        if await asyncio.to_thread(end_marked, mark):
            may_go_on(0, mark)


async def _terminate_tree(process: asyncio.subprocess.Process) -> None:
    try:
        if (job := _jobs.pop(process, None)) is not None:
            await _end_job(process, job)
            return
        if process.returncode is not None and sys.platform == "win32":
            return
        group_deadline: float | None = None
        if sys.platform == "win32":
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/PID",
                str(process.pid),
                "/T",
                "/F",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                **windows_process_kwargs(),
            )
            await killer.wait()
        else:
            loop = asyncio.get_running_loop()
            grace_deadline = loop.time() + 3
            group_signaled = False
            try:
                os.killpg(process.pid, signal.SIGTERM)
                group_signaled = True
            except ProcessLookupError:
                with contextlib.suppress(ProcessLookupError):
                    process.terminate()
            except Exception:
                process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=3)
            except asyncio.TimeoutError:
                pass
            else:
                if not group_signaled or await _wait_for_process_group_exit(
                    process.pid, grace_deadline
                ):
                    return
            if group_signaled:
                group_deadline = loop.time() + 5
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
            except Exception:
                process.kill()
        await asyncio.wait_for(process.wait(), timeout=5)
        if group_deadline is not None:
            await _wait_for_process_group_exit(process.pid, group_deadline)
    except ProcessLookupError:
        pass
    except Exception:
        try:
            process.kill()
            await asyncio.wait_for(process.wait(), timeout=5)
        except Exception:
            pass
