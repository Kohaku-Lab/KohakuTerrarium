"""Second seats are switched on and off for the whole computer, by an administrator."""

import asyncio

from kohakuterrarium.computer.commands import run_command
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.windows.seat.powershell import POWERSHELL, packed_text
from kohakuterrarium.computer.windows.seat.sessions import is_allowed

# Runs as administrator: one call of Windows, and nothing that lies in a file.
_SWITCH = """$env:LIB = ""
Add-Type -Namespace KT -Name Seats -MemberDefinition '[DllImport("wtsapi32.dll")]
public static extern bool WTSEnableChildSessions(bool on);'
exit [int](-not [KT.Seats]::WTSEnableChildSessions(${on}))
"""
_ASK = (
    "try {{ $asked = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden "
    "-Wait -PassThru -ArgumentList '-NoProfile -EncodedCommand {script}'; "
    "exit $asked.ExitCode }} catch {{ exit 1 }}"
)
ANSWER_S = 300.0
REFUSED = "the question for the administrator was not agreed to"


async def allow_seats(on: bool) -> None:
    """Let Windows ask for an administrator, and switch second seats ``on`` or off."""
    if await asyncio.to_thread(is_allowed) == on:
        return
    script = _SWITCH.replace("{on}", "true" if on else "false")
    ask = _ASK.format(script=packed_text(script, "utf-16-le"))
    try:
        await run_command(
            [*POWERSHELL, "-Command", ask], name="Windows", timeout=ANSWER_S
        )
    except PlaceUnavailableError:
        if await asyncio.to_thread(is_allowed) != on:
            raise PlaceUnavailableError(REFUSED) from None
