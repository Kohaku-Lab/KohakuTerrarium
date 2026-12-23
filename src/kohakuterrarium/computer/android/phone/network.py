"""Closing a phone off from the network, and opening it again."""

import asyncio
from contextlib import suppress

from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.errors import ScreenError

BECOME_S = 15.0
# With an empty file over ``su`` nothing in the phone can take the rules away.
SU = "/system/xbin/su"
EMPTY = "/dev/kt-none"
CLOSED = f"[ ! -s {SU} ]"
EVERYWHERE = "nsenter -t 1 -m --"
RULES = ("iptables", "ip6tables")
CLOSE = " && ".join(
    (
        *(f"{rules} -I OUTPUT ! -o lo -j REJECT" for rules in RULES),
        f"touch {EMPTY}",
        f"{EVERYWHERE} mount -o bind {EMPTY} {SU}",
    )
)
OPEN = " && ".join(
    (
        *(f"{rules} -D OUTPUT ! -o lo -j REJECT" for rules in RULES),
        f"{EVERYWHERE} umount {SU}",
    )
)


async def set_network(phone: Phone, allowed: bool) -> None:
    """Make the phone reach the network or not; what is so already takes no time."""
    closed = (await phone.shell(CLOSED)).code == 0
    if closed != allowed:
        return
    await _become(phone, "root", "root:")
    try:
        said = await phone.shell(OPEN if allowed else CLOSE)
    finally:
        await _become(phone, "shell", "unroot:")
    if said.code:
        raise ScreenError(f"the network of the phone could not be set: {said.text}")


async def _become(phone: Phone, user: str, service: str) -> None:
    """Restart the ADB part of the phone with the rights of ``user``."""
    with suppress(ScreenError):
        await phone.ask(service)
    until = asyncio.get_running_loop().time() + BECOME_S
    while asyncio.get_running_loop().time() < until:
        with suppress(ScreenError):
            if (await phone.shell("id -un", timeout=2)).text == user:
                return
        await asyncio.sleep(0.1)
    raise ScreenError(f"the phone did not switch to the user {user}")
