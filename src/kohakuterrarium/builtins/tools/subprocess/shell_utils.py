"""Shared helpers for shell-like built-in tools."""

import asyncio
import contextlib
import os
import signal
import subprocess
import sys
from typing import Any


def windows_process_kwargs() -> dict[str, Any]:
    """Return spawn options that keep Windows children from opening console windows.

    ``CREATE_NO_WINDOW`` detaches the child from the parent console, so console
    control events no longer reach it; callers must terminate children
    explicitly (``terminate_process_tree`` uses ``taskkill``).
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
    try:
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
