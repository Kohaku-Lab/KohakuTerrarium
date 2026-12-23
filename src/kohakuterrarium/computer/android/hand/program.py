"""The control server of scrcpy: getting it once, and putting it into a phone."""

from pathlib import Path

from kohakuterrarium.computer.android.phone.adb import Phone
from kohakuterrarium.computer.android.sdk.fetch import fetch_file

VERSION = "5.1"
URL = (
    "https://github.com/Genymobile/scrcpy/releases/download/"
    f"v{VERSION}/scrcpy-server-v{VERSION}"
)
SHA256 = "7adb82c9634e015df3b34d7eef44a2a0fde4cd2a5d302a886e438e47f15c1739"
IN_PHONE = f"/data/local/tmp/kt-hand-{VERSION}.jar"


async def put_program(phone: Phone, folder: Path) -> None:
    """Make sure the program lies in ``phone``; ``folder`` keeps it for the next one."""
    if (await phone.shell(f"[ -s {IN_PHONE} ]")).code == 0:
        return
    here = folder / f"scrcpy-server-{VERSION}.jar"
    if not here.is_file():
        await fetch_file(URL, here, SHA256)
    await phone.send_file(here, IN_PHONE)
