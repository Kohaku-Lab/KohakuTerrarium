"""Small shell features: ``!`` shell commands and attention (the
terminal title while working, a notification and a bell when a turn ends or an approval waits
while the terminal is in the background)."""

import asyncio
import tempfile
import time
import uuid
from typing import IO, TYPE_CHECKING, Any

from kohakuterrarium.builtins.ktui.attach import working_dir
from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.builtins.tools.subprocess.terminal import TerminalCommand

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import Entry, KtuiShell

SHELL_TIMEOUT = 600.0


async def run_shell(shell: "KtuiShell", entry: "Entry", command: str) -> None:
    """``!command``: runs it in the creature's working directory, output in a tool cell.
    What the command leaves running when it ends goes on."""
    if not command:
        return
    view = entry.view
    job_id = f"shell:{uuid.uuid4().hex[:8]}"
    view.render("tool_start", job_id, "!", one_line(command, 80), False)
    shell.refresh()
    started = time.monotonic()
    out = b""
    try:
        with tempfile.TemporaryFile() as written:
            error = await _run(command, working_dir(entry.agent), written)
            written.seek(0)
            out = written.read()
    except OSError as exc:
        error = str(exc)
    text = out.decode("utf-8", errors="replace")
    if error and text.strip():
        error = f"{error}\n{text}"
    view.render("tool_end", job_id, "!", text, error, time.monotonic() - started)
    shell.refresh()


async def _run(line: str, folder: Any, written: IO[bytes]) -> str:
    """Runs the line until its shell ends; what went wrong, or nothing."""
    command = await TerminalCommand.start(
        line, cwd=str(folder), stdout=written, stderr=asyncio.subprocess.STDOUT
    )
    try:
        code = await asyncio.wait_for(command.process.wait(), SHELL_TIMEOUT)
    except asyncio.TimeoutError:
        left = await command.end()
        error = say("stopped after {seconds} s", seconds=f"{SHELL_TIMEOUT:.0f}")
        if left:
            error += " · " + say("still running: {names}", names=", ".join(left))
        return error
    except asyncio.CancelledError:
        await command.end()
        raise
    return say("exit {code}", code=code) if code else ""


class Attention:
    """The terminal title says what is going on; a turn that ends or an approval that waits
    while the window is in the background raises a notification (OSC 9 / 777) and a bell.
    """

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        self.away = False
        self._title = ""

    def focus(self, gained: bool) -> None:
        self.away = not gained

    def _on(self, key: str) -> bool:
        return bool(self.shell.config.attention.get(key, True))

    def update(self, force: bool = False) -> None:
        shell = self.shell
        if not shell.entries:
            return
        if not self._on("title"):
            if self._title or force:
                self._title = ""
                shell.app.set_title("")
            return
        if force:
            self._title = ""
        busy = any(shell.is_busy(e) for e in shell.entries.values())
        waiting = shell.interactions.answerable
        name = shell.focused.view.name
        mark = "⚠ " if waiting else ("⟳ " if busy else "")
        title = f"{mark}{name} · kt"
        if title != self._title:
            self._title = title
            shell.app.set_title(title)

    def turn_done(self, name: str) -> None:
        if self.away and self._on("notify_done"):
            self.shell.app.alert(say("{name} finished", name=name), "KohakuTerrarium")
            if self._on("bell"):
                self.shell.app.bell()

    def approval(self, text: str) -> None:
        if self.away and self._on("notify_waiting"):
            self.shell.app.alert(
                say("approval needed · {text}", text=one_line(text, 80)),
                "KohakuTerrarium",
            )
            if self._on("bell"):
                self.shell.app.bell()

    def close(self) -> None:
        self.shell.app.set_title("")
