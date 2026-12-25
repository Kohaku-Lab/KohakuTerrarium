"""Whether the settings of the whole KT changed, whoever changed them.

The files are looked at and not read, so any process can ask often: a page, ktui, or a
server whose creatures run in processes of their own.
"""

from pathlib import Path

from kohakuterrarium.builtins.plugins.permgate.asking import host_file
from kohakuterrarium.launcher import paths as launcher
from kohakuterrarium.llm.codex.image.budget import image_count_path
from kohakuterrarium.llm.profiles.backends import profiles_path
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.studio.identity import module_defaults, session_summary
from kohakuterrarium.studio.identity import node_settings as node
from kohakuterrarium.studio.identity.drive_settings.settings import (
    drive_settings_path,
)
from kohakuterrarium.studio.identity.mcp.servers import mcp_config_path
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import stat_of

order_of_the_server = deferred("kohakuterrarium.hosting.at_login.server:order_path")
computer_settings_path = deferred("kohakuterrarium.computer.settings:settings_path")

_FILES = (
    attention.settings_path,
    computer_settings_path,
    drive_settings_path,
    host_file,
    image_count_path,
    launcher.settings_path,
    log_files.settings_path,
    mcp_config_path,
    module_defaults.defaults_path,
    node.settings_path,
    order_of_the_server,
    profiles_path,
    session_summary.settings_path,
    marketplace.sources_path,
    spawn.settings_path,
)


def settings_stamp() -> tuple:
    """Something that differs once a setting changed; blocks."""
    return tuple(_stamp(path()) for path in _FILES)


def _stamp(path: Path) -> tuple[int, int] | None:
    stat = stat_of(path)
    return None if stat is None else (stat.st_mtime_ns, stat.st_size)


__all__ = ["settings_stamp"]
