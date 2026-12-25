"""``kt config spawn``: how many creatures may live below one, for the whole KT."""

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.terrarium.spawn.settings import load_settings, save_settings


def show_cli() -> int:
    """Print the limits and what they give each generation."""
    settings = load_settings()
    print(f"first: {settings.first}")
    print(f"ratio: {settings.ratio:g}")
    print(f"{say('by generation')}: {settings.in_words}")
    return 0


def set_cli(field: str, value: str) -> int:
    """Set ``first`` or ``ratio``; ``default`` brings the default back."""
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
