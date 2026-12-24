"""Unit tests for :mod:`kohakuterrarium.core.config.types`."""

import copy
import dataclasses

from kohakuterrarium.core.config.types import (
    OutputConfig,
)

# ── dataclass shapes ─────────────────────────────────────────────


class TestDataclassDefaults:

    def test_older_controller_direct_false_warns_once_and_is_not_stored(self, caplog):
        c = OutputConfig(controller_direct=False)
        assert c == OutputConfig()
        assert "controller_direct" not in dataclasses.asdict(c)
        copy.deepcopy(c)
        dataclasses.replace(c, type="tui")
        assert caplog.text.count("controller_direct: false, which has no effect") == 1

    def test_older_controller_direct_true_is_what_happens_anyway(self, caplog):
        assert OutputConfig(controller_direct=True) == OutputConfig()
        assert caplog.text == ""
