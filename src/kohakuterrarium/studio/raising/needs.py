"""What a creature needs from its user: the ``${VAR}`` in its config (requires blocking)."""

from pathlib import Path

from kohakuterrarium.core.config.load import variables_of
from kohakuterrarium.core.config.secrets.fields import names_secret
from kohakuterrarium.core.config.secrets.given import give, is_given, value_of
from kohakuterrarium.errors import KTError

# Where a value comes from.
BY_USER, BY_ENVIRONMENT = "kt", "environment"


def needs_of(folder: Path) -> list[dict[str, str | bool]]:
    """``{name, secret, given}`` for each; ``given`` is "" while nobody said the value."""
    try:
        names = variables_of(folder)
    except (KTError, OSError, ValueError):
        return []
    return [
        {"name": one, "secret": names_secret(one), "given": _given(one)}
        for one in names
    ]


def _given(name: str) -> str:
    if is_given(name):
        return BY_USER
    return BY_ENVIRONMENT if value_of(name) else ""


def give_all(values: dict[str, str]) -> None:
    """Keep what the user gave; an empty value is forgotten."""
    for name, value in values.items():
        give(name, value.strip())


__all__ = ["give_all", "needs_of"]
