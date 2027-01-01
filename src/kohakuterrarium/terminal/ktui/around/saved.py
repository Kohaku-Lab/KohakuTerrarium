"""The saved sessions, to rename, pin, archive or delete one (``/sessions``), and those that
were deleted lately (``/deleted``)."""

from typing import TYPE_CHECKING

from kohakuterrarium.terminal.ktui.asked.elsewhere import Next
from kohakuterrarium.terminal.ktui.remote.servers import running_everywhere
from kohakuterrarium.terminal.ktui.start.deleted import show_deleted
from kohakuterrarium.terminal.ktui.start.saved_actions import (
    SEP,
    Asking,
    act_on_listed,
    act_on_saved,
)
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell


async def manage_sessions(shell: "KtuiShell") -> None:
    """The list of them, until it is closed or one of them goes on."""
    ui, sessions = Asking(shell.panel, shell.app.notify), shell.sessions
    hint = say("words from a session · enter: rename, pin, archive, delete")
    while chosen := await sessions.choose(hint, hidden=True):
        if (there := sessions.there) is not None:
            row = sessions.rows[chosen.action]
            goes_on = await act_on_listed(ui, there.base_url, row, more=True)
        else:
            running = await running_everywhere()
            goes_on = await act_on_saved(
                ui, chosen.action, chosen.name, running, more=True
            )
        if goes_on is not None:
            _go(shell, *goes_on)
            return


async def manage_deleted(shell: "KtuiShell") -> None:
    """The deleted sessions that can still come back."""
    there = shell.sessions.there
    ui = Asking(shell.panel, shell.app.notify)
    await show_deleted(ui, there.base_url if there is not None else "")


def _go(shell: "KtuiShell", verb: str, value: str) -> None:
    if verb == "resume":
        shell.next_session = value
        shell.exit()
        return
    url, _, session_id = value.rpartition(SEP)
    if shell.sessions.there is not None:
        shell.leave_for(Next(session_id))
        return
    shell.next_there = (url, session_id, "")
    shell.exit()


__all__ = ["manage_deleted", "manage_sessions"]
