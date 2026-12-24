"""Before a command that uses packages: their Python libraries, after KT got a new Python."""

import sys

from kohakuterrarium.cli.words import say
from kohakuterrarium.packages.libraries.state import is_wanting
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.math_threads import import_numpy

bring_back = deferred("kohakuterrarium.packages.libraries.restore:bring_back")


def ready_libraries() -> None:
    """Install what is missing, saying so on stderr."""
    import_numpy()
    if not is_wanting():
        return

    def tell(names: list[str]) -> None:
        text = "Installing the Python libraries of these packages again: {names}"
        print(say(text, names=", ".join(names)), file=sys.stderr, flush=True)

    for name, reason in bring_back(tell).items():
        text = "The Python libraries of {name} are missing; KT tries again at its next start."
        print(f"{say(text, name=name)}\n{reason}", file=sys.stderr)


__all__ = ["ready_libraries"]
