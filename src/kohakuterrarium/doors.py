"""The console commands beside ``kt``, and ``kt`` for the launcher (``-m`` this module).

Nothing but the standard library is needed to get here, so an install that is not whole
is told in sentences.
"""

import sys

from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.install.guard import told_of_install

kt = told_of_install(deferred("kohakuterrarium.cli:main"))
ui = told_of_install(deferred("kohakuterrarium.cli.entry.ui:main"))
cli = told_of_install(deferred("kohakuterrarium.cli.entry.cli:main"))
tui = told_of_install(deferred("kohakuterrarium.cli.entry.tui:main"))
legacy_cli = told_of_install(deferred("kohakuterrarium.cli.entry.cli:legacy_main"))
legacy_tui = told_of_install(deferred("kohakuterrarium.cli.entry.tui:legacy_main"))
aio = told_of_install(deferred("kohakuterrarium.cli._aio_entrypoint:run"))

if __name__ == "__main__":
    sys.exit(kt())
