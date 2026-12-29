"""The options of the ``ui.view`` plugin; its tool is used in ``test_modules.py``."""

import pytest

from kohakuterrarium.builtins.plugins.view.plugin import ViewPlugin
from kohakuterrarium.modules.plugin.option_validation import PluginOptionError


def test_a_config_that_set_the_old_waiting_time_still_starts():
    assert ViewPlugin(options={"timeout_s": 60}).contribute_tools()
    assert ViewPlugin(timeout_s=60).contribute_tools()
    with pytest.raises(PluginOptionError, match="no options"):
        ViewPlugin(options={"nope": 1})
