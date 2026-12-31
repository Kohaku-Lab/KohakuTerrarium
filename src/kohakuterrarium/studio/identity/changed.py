"""Whether the settings of the whole KT changed, whoever changed them.

The files are looked at and not read, so any process can ask often: a page, ktui, or a
server whose creatures run in processes of their own.
"""

from pathlib import Path

from kohakuterrarium.builtins.plugins.permgate.asking import host_file
from kohakuterrarium.launcher import paths as launcher
from kohakuterrarium.llm.codex.image.budget import image_count_path
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.backends import profiles_path
from kohakuterrarium.llm.profiles.login_consent import login_files
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.studio.identity import (
    module_defaults,
    session_summary,
    ui_extensions,
)
from kohakuterrarium.studio.identity import node_settings as node
from kohakuterrarium.studio.identity.drive_settings.settings import (
    drive_settings_path,
)
from kohakuterrarium.studio.identity.mcp.servers import mcp_config_path
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.spawn import settings as spawn
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import stat_of, state_of

codex_login_path = deferred("kohakuterrarium.llm.codex.auth:_default_token_path")
key_states_path = deferred("kohakuterrarium.llm.keys.states:states_path")
order_of_the_server = deferred("kohakuterrarium.hosting.at_login.server:order_path")
computer_settings_path = deferred("kohakuterrarium.computer.settings:settings_path")

_FILES = (
    secret_store.keys_path,
    attention.settings_path,
    codex_login_path,
    computer_settings_path,
    drive_settings_path,
    host_file,
    image_count_path,
    key_states_path,
    launcher.settings_path,
    secret_store.lists_path,
    log_files.settings_path,
    mcp_config_path,
    module_defaults.defaults_path,
    node.settings_path,
    order_of_the_server,
    profiles_path,
    session_summary.settings_path,
    marketplace.sources_path,
    spawn.settings_path,
    ui_extensions.ui_extensions_path,
)
# Each gives several files.
_GROUPS = (login_files, secret_store.record_paths)


def settings_stamp(*also: Path) -> tuple:
    """Something that differs once a setting, a key or a login changed, or one of the
    files ``also``; blocks."""
    paths = [*also, *(path() for path in _FILES)]
    for several in _GROUPS:
        paths.extend(several())
    return tuple(map(_stamp, paths))


def _stamp(path: Path) -> tuple[int, int, int] | None:
    stat = stat_of(path)
    return None if stat is None else state_of(stat)


__all__ = ["settings_stamp"]
