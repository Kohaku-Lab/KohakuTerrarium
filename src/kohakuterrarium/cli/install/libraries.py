"""Before a command that uses packages: what an update of KT changes about them."""

import sys

from kohakuterrarium.cli.words import say
from kohakuterrarium.packages.libraries.state import is_wanting
from kohakuterrarium.packages.locations import differs_from_build
from kohakuterrarium.utils.deferred import deferred

bring_back = deferred("kohakuterrarium.packages.libraries.restore:bring_back")
renew_bundled = deferred("kohakuterrarium.packages.bundled:renew_bundled")


def ready_libraries() -> None:
    """Install what is missing, saying so on stderr; before that, the packages that came
    with KT become those of this KT."""
    if differs_from_build():
        renew_bundled()
    if not is_wanting():
        return

    def tell(names: list[str]) -> None:
        text = "Installing the Python libraries of these packages again: {names}"
        print(say(text, names=", ".join(names)), file=sys.stderr, flush=True)

    for name, reason in bring_back(tell).items():
        text = "The Python libraries of {name} are missing; KT tries again at its next start."
        print(f"{say(text, name=name)}\n{reason}", file=sys.stderr)


__all__ = ["ready_libraries"]
