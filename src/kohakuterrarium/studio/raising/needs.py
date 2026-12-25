"""What a creature needs from its user: the ``${VAR}`` in its config (requires blocking)."""

from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.core.config.load import variables_of
from kohakuterrarium.core.config.secrets.fields import names_secret
from kohakuterrarium.core.config.secrets.given import give, is_given, value_of
from kohakuterrarium.errors import KTError

# Where a value comes from.
BY_USER, BY_ENVIRONMENT = "kt", "environment"


def needs_of(
    folders: Iterable[Path], recipe: Path | None = None
) -> list[dict[str, str | bool]]:
    """``{name, secret, given}`` for each that the creatures in ``folders`` need, and
    their ``recipe``; ``given`` is "" while nobody said the value."""
    names = [name for folder in folders for name in _named(folder)]
    if recipe is not None:
        names += _named(recipe.parent, recipe)
    return [
        {"name": one, "secret": names_secret(one), "given": _given(one)}
        for one in dict.fromkeys(names)
    ]


def _named(folder: Path, file: Path | None = None) -> list[str]:
    try:
        return variables_of(folder, file)
    except (KTError, OSError, ValueError):
        return []


def _given(name: str) -> str:
    if is_given(name):
        return BY_USER
    return BY_ENVIRONMENT if value_of(name) else ""


def give_all(values: dict[str, str]) -> None:
    """Keep what the user gave; an empty value is forgotten."""
    for name, value in values.items():
        give(name, value.strip())


__all__ = ["give_all", "needs_of"]
