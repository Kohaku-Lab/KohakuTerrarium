"""The folder a plugin keeps files in that outlive a session."""

import re
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir

_UNSAFE = re.compile(r"[^\w.-]+")


def plugin_data_dir(account_dir: str | Path | None, name: str) -> Path:
    """The folder of plugin ``name`` for one account, created when missing.

    ``account_dir`` holds the account's data; ``None`` is the config directory,
    which belongs to whoever runs KT without accounts.
    """
    safe = _UNSAFE.sub("-", name).strip("-.")
    if not safe:
        raise ValueError(f"no data folder for a plugin called {name!r}")
    folder = Path(account_dir or config_dir()) / "plugins" / safe
    folder.mkdir(parents=True, exist_ok=True)
    return folder


__all__ = ["plugin_data_dir"]
