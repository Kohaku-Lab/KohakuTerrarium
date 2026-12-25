"""Say what macOS allows here, once: ``python -m …computer.macos.hand.asking``.

With the name of a permission macOS asks the user for it first. A process of its own, as
a running one is not told when a permission changes.
"""

import json
import sys

from kohakuterrarium.computer.macos.hand.system import processes, rights

ASKS = {"accessibility": rights.ask_to_reach, "screen": rights.ask_to_see}


def main() -> None:
    for name in sys.argv[1:]:
        ASKS[name]()
    said = {
        "app": processes.asker(),
        "accessibility": rights.may_reach(),
        "screen": rights.may_see(),
        "desktop": rights.has_desktop(),
    }
    sys.stdout.write(json.dumps(said))


if __name__ == "__main__":
    main()
