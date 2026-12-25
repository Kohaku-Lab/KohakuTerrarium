"""Services of the system that start this KT; only an administrator removes them."""

import re
from pathlib import Path

from kohakuterrarium.cli.uninstall.own import is_inside, own_folders
from kohakuterrarium.cli.worker.service import SYSTEMD_ENV_DIR, SYSTEMD_UNIT_DIR
from kohakuterrarium.utils.install.kind import started_by

_STARTS = re.compile(r"^ExecStart=(\S+)", re.MULTILINE)


def service_commands() -> list[str]:
    """What removes each of them, without the help of ``kt``."""
    own, found = own_folders(), []
    for unit in sorted(SYSTEMD_UNIT_DIR.glob("kohakuterrarium-*.service")):
        try:
            starts = _STARTS.search(unit.read_text(encoding="utf-8"))
        except OSError:
            continue
        python = started_by(Path(starts[1]))[0] if starts else None
        if python is None or not is_inside(python, own):
            continue
        # systemd takes every worker of a template for one name with a star
        units = unit.name.replace("@", "@*")
        role = unit.name.removeprefix("kohakuterrarium-").split(".")[0].rstrip("@")
        found.append(
            f"sudo systemctl disable --now '{units}'; "
            f"sudo rm -f {unit} {SYSTEMD_ENV_DIR / role}*.env"
        )
    return found


__all__ = ["service_commands"]
