"""``kt config attention``: which creatures read a channel message at once."""

from dataclasses import asdict

from kohakuterrarium.cli.words import reason
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.terrarium.attention.settings import load_settings, save_settings


def show_cli() -> int:
    for field, value in asdict(load_settings()).items():
        print(f"{field}: {value}")
    return 0


def set_cli(field: str, value: str) -> int:
    """Set one field; ``default`` brings its default back."""
    try:
        save_settings({field: None if value == "default" else _number(value)})
    except ConfigError as exc:
        print(reason(exc))
        return 1
    return show_cli()


def _number(text: str) -> int | float | str:
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            continue
    return text
