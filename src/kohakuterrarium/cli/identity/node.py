"""``kt config node``: where the creatures of a server run."""

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.laboratory.node.settings import (
    VARIABLE,
    load_settings,
    process_from_environment,
    save_settings,
)


def show_cli() -> int:
    """Print the setting, and the environment variable that goes before it."""
    settings = load_settings()
    print(f"process: {settings.process}")
    print(f"idle_minutes: {settings.idle_minutes:g}")
    if (chosen := process_from_environment()) is not None:
        print(f"{VARIABLE}={chosen} goes before it")
    return 0


def _read(field: str, value: str) -> str | float | None:
    if value == "default":
        return None
    try:
        return float(value) if field == "idle_minutes" else value
    except ValueError:
        return value


def set_cli(field: str, value: str) -> int:
    """Set ``process`` or ``idle_minutes``; ``default`` brings the default back."""
    try:
        save_settings({field: _read(field, value)})
    except ConfigError as exc:
        print(exc)
        return 1
    print("A server reads it when it starts")
    return show_cli()
