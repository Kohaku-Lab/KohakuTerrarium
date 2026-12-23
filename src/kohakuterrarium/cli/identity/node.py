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
    print(f"process: {load_settings().process}")
    if (chosen := process_from_environment()) is not None:
        print(f"{VARIABLE}={chosen} goes before it")
    return 0


def set_cli(field: str, value: str) -> int:
    """Set ``process``; ``default`` brings the default back."""
    try:
        save_settings({field: None if value == "default" else value})
    except ConfigError as exc:
        print(exc)
        return 1
    print("A server reads it when it starts")
    return show_cli()
