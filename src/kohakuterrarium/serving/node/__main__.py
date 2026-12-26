"""``python -m kohakuterrarium.serving.node``: the node process, or why it cannot run."""

import sys

from kohakuterrarium.doors import told_of_install
from kohakuterrarium.utils.deferred import load


@told_of_install
def main() -> int:
    try:
        node = load("kohakuterrarium.serving.node.entry:main")
    except Exception:
        # Without an order the host has ended, and says the same itself.
        if not sys.stdin.buffer.readline():
            return 1
        raise
    return node()


if __name__ == "__main__":
    sys.exit(main())
