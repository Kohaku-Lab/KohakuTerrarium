"""``python -m tests.helpers.terminal.kt_seldom_looks …`` is ``kt …`` whose server looks for changed
lists once in LOOK_SECONDS, so that a page shows sooner only what the server is told of.
"""

import sys

from kohakuterrarium.api.ws import changes
from kohakuterrarium.cli import main

# Less than the silence after which a page takes the connection for dead.
LOOK_SECONDS = 40.0

if __name__ == "__main__":
    changes.BEAT_SECONDS = LOOK_SECONDS
    sys.exit(main())
