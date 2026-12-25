"""Slash commands that a part above the built-in ones brings along."""

_modules: list[str] = []


def offer_commands(*modules: str) -> None:
    """Name modules that register commands; they are imported once one is asked for."""
    _modules.extend(name for name in modules if name not in _modules)


def offered_modules() -> tuple[str, ...]:
    return tuple(_modules)


__all__ = ["offer_commands", "offered_modules"]
