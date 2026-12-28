"""Run this phone as a machine of a KohakuTerrarium on a computer.

It has a process, a Python and a config folder of its own beside the KohakuTerrarium of the
phone: a worker takes keys and settings from its host. The Java service gives it the host in
the environment, reads its state from a file and ends it with a marker, as
``serving/android.py`` is ended.
"""

import asyncio
import os
import sys
import time
from pathlib import Path

import certifi

from kohakuterrarium.cli.worker.lab_client import running_worker
from kohakuterrarium.errors import PackageError
from kohakuterrarium.hosting.at_login.parted import Parted
from kohakuterrarium.hosting.on_phone.installed import start_up
from kohakuterrarium.laboratory import ClientConfig
from kohakuterrarium.laboratory._internal.client import LinkChange
from kohakuterrarium.laboratory.machine_id import machine_id
from kohakuterrarium.packages.bundled import ensure_bundled, renew_bundled
from kohakuterrarium.packages.installed.newer import keep_looking
from kohakuterrarium.session import run_state
from kohakuterrarium.studio.setup.start import STARTER_PACKAGE
from kohakuterrarium.utils.config_dir import config_dir, speaks_from
from kohakuterrarium.utils.file.atomic import write_json
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.mobile_sandbox import (
    default_workdir,
    ensure_extracted,
)

logger = get_logger(__name__)

# What the phone has once for both: programs that were installed, packages, the files its
# creatures work on.
SHARED = ("programs", "packages", "work")
STATE_FILE = "member.json"
MARKER = "shutdown"
LOOK_SECONDS = 0.5
# A computer is off for hours, and each try costs the battery.
LONGEST_PAUSE_SECONDS = 60.0


def main() -> int:
    """Be a machine of the host until the marker is there; the exit code."""
    try:
        _share(os.environ.get("KT_PHONE_CONFIG_DIR", ""))
        ensure_extracted()
        start_up(os.environ.get("SSL_CERT_FILE") or certifi.where())
        os.chdir(default_workdir())
        # A phone that was only the screen so far has no creature yet.
        ensure_bundled(STARTER_PACKAGE)
        renew_bundled()
    except (OSError, PackageError) as exc:
        logger.warning("not all of the phone is there for a member", error=str(exc))
    # The service may have had a member in this process before.
    run_state.begin_boot()
    undo = speaks_from("worker")
    try:
        asyncio.run(_work(_config()))
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        logger.exception("the phone is no machine of the computer any more")
        _tell("failed", str(exc))
        return 1
    finally:
        undo()


def _config() -> ClientConfig:
    return ClientConfig(
        client_name=os.environ["KT_CLIENT_NAME"],
        host_url=os.environ["KT_HOST_URL"],
        token=os.environ["KT_HOST_TOKEN"],
        machine=machine_id(),
        reconnect_max_delay_seconds=LONGEST_PAUSE_SECONDS,
    )


async def _work(config: ClientConfig) -> None:
    ended = asyncio.create_task(_until_ended())
    work = asyncio.create_task(_serve(config))
    await asyncio.wait({ended, work}, return_when=asyncio.FIRST_COMPLETED)
    for task in (ended, work):
        task.cancel()
    # Its sessions are saved in here.
    await asyncio.wait({ended, work})
    if not work.cancelled():
        work.result()


class _Disconnected:
    """Whether the user has disconnected the phone at the computer: it stays off, also after
    a restart, until it is switched on here again."""

    def __init__(self) -> None:
        self._parted = Parted(config_dir())
        self._since = float(os.environ.get("KT_MEMBER_SINCE") or 0)

    def changed(self, change: LinkChange, why: str) -> None:
        if change is LinkChange.CONNECTED:
            self._parted.forget()
        elif change is LinkChange.PARTED and not self._parted.read():
            self._parted.note(os.environ["KT_CLIENT_NAME"], why)
        _tell(change.value, why)

    def wants_back(self) -> bool:
        noted = self._parted.read()
        return bool(noted) and self._since > noted["at"]


async def _serve(config: ClientConfig) -> None:
    _tell(LinkChange.NOT_YET.value, "")
    off = _Disconnected()
    async with running_worker(config, on_change=off.changed, wants_back=off.wants_back):
        await keep_looking()


async def _until_ended() -> None:
    marker = config_dir() / MARKER
    while not marker.exists():
        await asyncio.sleep(LOOK_SECONDS)


def _share(phone: str) -> None:
    """Have the folders of the KohakuTerrarium of this phone in that of the member too."""
    if not phone:
        return
    for name in SHARED:
        theirs, ours = Path(phone) / name, config_dir() / name
        theirs.mkdir(parents=True, exist_ok=True)
        if not ours.exists():
            ours.unlink(missing_ok=True)
            ours.symlink_to(theirs, target_is_directory=True)


def _tell(state: str, why: str) -> None:
    """Leave for the app how the connection stands: ``state`` is a :class:`LinkChange`, or
    ``failed`` once nothing is tried any more."""
    told = {"state": state, "why": why, "at": time.time()}
    try:
        write_json(config_dir() / STATE_FILE, told)
    except OSError as exc:
        # The app shows the state of before; the connection itself goes on.
        logger.warning("the app is not told how the phone stands", error=str(exc))


if __name__ == "__main__":
    sys.exit(main())
