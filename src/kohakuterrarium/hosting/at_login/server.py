"""The start at login of the KT server of one config folder."""

import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.hosting.at_login.entries import SERVER_PREFIX
from kohakuterrarium.hosting.at_login.keeper import ORDER
from kohakuterrarium.hosting.at_login.worker import (
    LoginStart,
    plain_program,
    start_order,
)
from kohakuterrarium.utils.config_dir import config_path

RUN_COMMAND = "__serve-at-login"
# What tells a server where its files are and who may reach it.
_KEPT = {
    "KT_AUTO_RESUME",
    "KT_CONFIG_DIR",
    "KT_CONFIG_FILE",
    "KT_CREATURES_DIRS",
    "KT_HOST_TOKEN",
    "KT_LOG_LEVEL",
    "KT_SECRET_STORE",
    "KT_SERVER_RUN_DIR",
    "KT_TERRARIUMS_DIRS",
}
_PATHS = ("_DB", "_DIR", "_FILE")
_KEPT_GROUPS = ("KT_AUTH_", "KT_HTTP_", "KT_LAB_", "KT_MARKETPLACE_", "KT_SESSION_")


class ServerStart(LoginStart):
    """Switches the start at login on and off for the server of ``home``."""

    FOLDER = "server-at-login"
    PREFIX = SERVER_PREFIX
    PROGRAM = "KohakuTerrarium.exe"

    @property
    def title(self) -> str:
        return "the KT server"

    def on(self, options: Sequence[str], environment: Mapping[str, str]) -> None:
        """Start it with the ``options`` of ``kt serve start`` and what is set here."""
        order = start_order([RUN_COMMAND, *options], environment)
        order["env"] |= {
            # The login starts it in another folder.
            name: _whole(value) if name.endswith(_PATHS) else value
            for name, value in environment.items()
            if value and (name in _KEPT or name.startswith(_KEPT_GROUPS))
        }
        self.add(order)

    def add(self, order: Mapping[str, Any]) -> None:
        """Also names the program of the keeper where it is another one."""
        order = {name: value for name, value in order.items() if name != "keeper"}
        if (plain := plain_program()) != order["command"][0]:
            order["keeper"] = plain
        super().add(order)

    def state(self) -> dict[str, Any]:
        """Also names the command that lets it outlive a logout, where one is needed."""
        now = super().state()
        lasts = self.entries.to_outlive_logout() if now["on"] else ""
        return {**now, "to_outlive_logout": lasts}

    def options(self) -> list[str]:
        """The options it starts with."""
        command = self.order().get("command", [])
        at = command.index(RUN_COMMAND) + 1 if RUN_COMMAND in command else len(command)
        return command[at:]


def order_path() -> Path:
    """The file that is there while the server of this config folder starts at login."""
    return config_path() / ServerStart.FOLDER / ORDER


def _whole(path: str) -> str:
    return os.path.abspath(os.path.expanduser(path))


__all__ = ["RUN_COMMAND", "ServerStart", "order_path"]
