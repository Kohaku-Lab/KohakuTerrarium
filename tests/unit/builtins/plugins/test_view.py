"""The option of the ``ui.view`` plugin; its tool is used in ``test_modules.py``."""

import pytest

from kohakuterrarium.modules.plugin.option_validation import PluginOptionError
from kohakuterrarium.builtins.plugins.view.plugin import ViewPlugin


def test_the_timeout_stays_within_its_bounds():
    plugin = ViewPlugin(timeout_s=30)
    (tool,) = plugin.contribute_tools()
    assert tool.timeout_s == 30.0
    assert ViewPlugin(options={"timeout_s": 2}).tool.timeout_s == 5.0
    assert ViewPlugin(timeout_s=10_000).tool.timeout_s == 600.0
    plugin.set_options({"timeout_s": 300})
    assert tool.timeout_s == 300.0
    for bad in ("soon", True, float("nan"), [1]):
        with pytest.raises(PluginOptionError, match="timeout_s"):
            ViewPlugin(timeout_s=bad)
        with pytest.raises(PluginOptionError, match="timeout_s"):
            plugin.set_options({"timeout_s": bad})
    with pytest.raises(PluginOptionError, match="nope"):
        ViewPlugin(options={"nope": 1})
    assert tool.timeout_s == 300.0
