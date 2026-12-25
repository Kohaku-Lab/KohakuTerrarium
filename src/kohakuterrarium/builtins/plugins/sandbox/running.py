"""Run one command for the sandbox, and tell which commands use the network."""

import asyncio
import contextlib
import shlex
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.sandbox.confine import ConfinedCommand
from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    start_process_tree,
    terminate_process_tree,
)

_CHUNK = 64 * 1024


def may_use_network(argv: list[str]) -> bool:
    network_bins = {
        "curl",
        "wget",
        "git",
        "pip",
        "pip3",
        "npm",
        "pnpm",
        "yarn",
        "uv",
        "python",
        "python3",
    }
    first = Path(argv[0]).name.lower() if argv else ""
    first = first.removesuffix(".exe").removesuffix(".cmd")
    joined = " ".join(shlex.quote(a) for a in argv)
    return first in network_bins or "://" in joined


def spawn_failure(command: ConfinedCommand, exc: OSError) -> str:
    """The sandbox error for a confined command the OS refused to start."""
    grants = (
        f" with {command.grant_count} write grants"
        if command.grant_count is not None
        else ""
    )
    return (
        f"SandboxError[spawn]: cannot start the {command.backend}-confined "
        f"command{grants}: {exc}"
    )


async def run_plain_subprocess(
    argv: list[str],
    *,
    cwd: str | Path | None,
    env: dict[str, str] | None,
    timeout: float | None,
    input_data: bytes | None,
    max_output_bytes: int | None,
    pass_fds: tuple[int, ...] = (),
) -> dict[str, Any]:
    """Run a subprocess and return bounded byte streams and timeout state."""
    spawn_kwargs: dict[str, Any] = {"pass_fds": pass_fds} if pass_fds else {}
    process = await start_process_tree(
        *argv,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        stdin=asyncio.subprocess.PIPE if input_data is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        **spawn_kwargs,
    )
    stdout, stderr = bytearray(), bytearray()
    late = False
    try:
        work = _talk(process, input_data, stdout, stderr)
        await asyncio.wait_for(work, timeout=timeout if timeout else None)
    except asyncio.CancelledError:
        await terminate_process_tree(process)
        raise
    except asyncio.TimeoutError:
        await terminate_process_tree(process)
        late = True
    if max_output_bytes and len(stdout) + len(stderr) > max_output_bytes:
        stdout = stdout[:max_output_bytes]
        stderr = stderr[: max(0, max_output_bytes - len(stdout))]
    return {
        "returncode": 124 if late else process.returncode,
        "stdout": bytes(stdout),
        "stderr": bytes(stderr),
        "timed_out": late,
    }


async def _talk(
    process: asyncio.subprocess.Process,
    input_data: bytes | None,
    stdout: bytearray,
    stderr: bytearray,
) -> None:
    """Give the process its input, and take its output until it ends."""

    async def take(stream: asyncio.StreamReader, into: bytearray) -> None:
        while chunk := await stream.read(_CHUNK):
            into += chunk

    async def give() -> None:
        if process.stdin is None:
            return
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            process.stdin.write(input_data or b"")
            await process.stdin.drain()
        process.stdin.close()

    await asyncio.gather(
        give(), take(process.stdout, stdout), take(process.stderr, stderr)
    )
    await process.wait()
