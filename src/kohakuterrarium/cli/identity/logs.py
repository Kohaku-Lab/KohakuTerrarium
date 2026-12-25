"""``kt config logs``: how long log files are kept."""

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.log_files import load_settings, save_settings
from kohakuterrarium.utils.logging import log_dir


def show_cli() -> int:
    """Print the setting and the folder it is about."""
    days = load_settings().keep_days
    kept = days or say("{days} (all are kept)", days=days)
    print(f"keep_days: {kept}")
    print(f"{say('folder')}: {log_dir()}")
    return 0


def set_cli(field: str, value: str) -> int:
    """Set ``keep_days``; ``default`` brings the default back."""
    try:
        days = (
            None if value == "default" else int(value) if value.isdecimal() else value
        )
        save_settings({field: days})
    except ConfigError as exc:
        print(reason(exc))
        return 1
    return show_cli()
