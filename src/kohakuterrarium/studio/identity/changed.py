"""Whether the settings of the whole KT changed, whoever changed them.

The files are looked at and not read, so any process can ask often: a page, ktui, or a
server whose creatures run in processes of their own.
"""

from pathlib import Path

from kohakuterrarium.builtins.plugins.permgate.asking import host_file
from kohakuterrarium.llm.codex.image.budget import image_count_path
from kohakuterrarium.llm.profiles.backends import profiles_path
from kohakuterrarium.studio.identity import module_defaults, session_summary
from kohakuterrarium.studio.identity.mcp.servers import mcp_config_path
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.file.look import stat_of

_FILES = (
    host_file,
    image_count_path,
    log_files.settings_path,
    mcp_config_path,
    module_defaults.defaults_path,
    profiles_path,
    session_summary.settings_path,
    spawn.settings_path,
)


def settings_stamp() -> tuple:
    """Something that differs once a setting changed; blocks."""
    return tuple(_stamp(path()) for path in _FILES)


def _stamp(path: Path) -> tuple[int, int] | None:
    stat = stat_of(path)
    return None if stat is None else (stat.st_mtime_ns, stat.st_size)


__all__ = ["settings_stamp"]
