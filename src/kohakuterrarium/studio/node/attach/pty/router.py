"""Resolve shell settings and dispatch PTY attachments by platform."""

import os
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if sys.platform != "win32":
    import pwd

if TYPE_CHECKING:
    from starlette.websockets import WebSocket

# What an account has that nobody signs in to, or that chose no shell.
_NO_CHOICE = {"nologin", "false", "true", "git-shell", "sh", "dash"}


def _find_shell() -> str:
    """The shell a terminal opens: on POSIX that of the account, if it has one."""
    if sys.platform == "win32":
        pwsh = shutil.which("pwsh") or shutil.which("powershell")
        if pwsh:
            return pwsh
        return os.environ.get("COMSPEC", "cmd.exe")
    if own := _account_shell():
        return own
    for sh in ("bash", "sh", "zsh"):
        path = shutil.which(sh)
        if path:
            return path
    return "sh"


def _account_shell() -> str:
    """What ``SHELL`` or the entry of the account names; empty when that is no choice of a person."""
    named = [os.environ.get("SHELL", "")]
    try:
        named.append(pwd.getpwuid(os.getuid()).pw_shell)
    except KeyError:
        pass
    return next(
        (
            one
            for one in named
            if shutil.which(one) and Path(one).name not in _NO_CHOICE
        ),
        "",
    )


def session_cwd(holder) -> str:
    """Resolve the working directory from any holder exposing ``.agent``.

    Creature and legacy session holders share this shape. The server working
    directory is the fallback when the executor does not advertise one.
    """
    cwd = None
    if hasattr(holder.agent, "executor"):
        cwd = getattr(holder.agent.executor, "_working_dir", None)
    return str(cwd or os.getcwd())


async def pty_session(websocket: "WebSocket", cwd: str) -> None:
    """Bridge a shell to the websocket using the platform-specific backend.

    Windows prefers ConPTY when available and otherwise uses subprocess pipes;
    POSIX systems use the native PTY implementation.
    """
    if sys.platform == "win32":
        from kohakuterrarium.studio.node.attach.pty import windows as pty_windows

        if pty_windows.has_conpty():
            await pty_windows.conpty_session(websocket, cwd)
        else:
            await pty_windows.pipe_session(websocket, cwd)
        return

    from kohakuterrarium.studio.node.attach.pty import posix as pty_posix

    await pty_posix.pty_session(websocket, cwd)
