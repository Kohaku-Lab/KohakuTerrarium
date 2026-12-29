"""Show in the log of a failed test what KT logs beside the message."""

import copy
import logging

from kohakuterrarium.utils.logging import extra_fields


class _WithFields(logging.Formatter):
    """Formats as ``shown``, with the extra fields of a record behind its message."""

    def __init__(self, shown: logging.Formatter) -> None:
        super().__init__()
        self._shown = shown

    def format(self, record: logging.LogRecord) -> str:
        whole = copy.copy(record)
        whole.msg, whole.args = record.getMessage() + extra_fields(record), None
        return self._shown.format(whole)


def install(config) -> None:
    """Have the reports of this run show them; ``caplog.text`` stays as it is."""
    plugin = config.pluginmanager.get_plugin("logging-plugin")
    if plugin is not None:
        plugin.report_handler.setFormatter(_WithFields(plugin.formatter))
