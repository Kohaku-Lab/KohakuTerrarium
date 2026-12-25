"""Starts scrcpy's server, which lies in the phone already, for one connection."""

import asyncio
import random
from contextlib import suppress

from kohakuterrarium.computer.android.hand.program import IN_PHONE, VERSION
from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.errors import ScreenError

# One connection from this side, and nothing is changed in the phone.
_ALWAYS = "tunnel_forward=true cleanup=false send_device_meta=false"
START_S = 15.0

Started = tuple[asyncio.StreamWriter, asyncio.StreamReader, asyncio.StreamWriter]


async def started(phone: Phone, options: str) -> Started:
    """The running server, which ends with its writer, and a connection to it."""
    number = f"{random.getrandbits(31):08x}"
    command = (
        f"CLASSPATH={IN_PHONE} exec app_process / "
        f"com.genymobile.scrcpy.Server {VERSION} scid={number} {options} {_ALWAYS}"
    )
    said, program = await phone.server.open(phone.serial, f"exec:{command} 2>&1")
    until = asyncio.get_running_loop().time() + START_S
    service = f"localabstract:scrcpy_{number}"
    while True:
        with suppress(ScreenError, OSError, EOFError):
            reader, writer = await phone.server.open(phone.serial, service)
            # one byte says that the server itself has answered
            await reader.readexactly(1)
            return program, reader, writer
        if said.at_eof() or asyncio.get_running_loop().time() > until:
            program.close()
            raise ScreenError("the control of the phone did not start")
        await asyncio.sleep(0.05)


__all__ = ["Started", "started"]
