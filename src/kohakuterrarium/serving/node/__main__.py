"""``python -m kohakuterrarium.serving.node``: the node process, or why it cannot run."""

import sys

from kohakuterrarium.utils.deferred import deferred, load
from kohakuterrarium.utils.logging import configure_utf8_stdio

explained_text = deferred("kohakuterrarium.utils.install.trouble:explained_text")


def main() -> int:
    try:
        node = load("kohakuterrarium.serving.node.entry:main")
    except Exception as error:
        # Without an order the host has ended, and says the same itself.
        if not sys.stdin.buffer.readline():
            return 1
        if not (said := explained_text(error)):
            raise
        configure_utf8_stdio(log=False)
        print(said, file=sys.stderr)
        return 1
    return node()


if __name__ == "__main__":
    sys.exit(main())
