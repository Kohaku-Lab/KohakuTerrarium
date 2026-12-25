"""One set of log handlers per process, whichever copy of the launcher asks.

The launcher of a shell and the one of the release it starts are two modules
that share the logger ``kt-launcher``.
"""

import importlib.util
import logging

import pytest
from _pytest.logging import LogCaptureHandler

from kohakuterrarium.launcher import log


@pytest.fixture
def launcher_logger(cfg_home, monkeypatch):
    """The logger as a fresh process has it, restored afterwards.

    It propagates, as an unconfigured one does; pytest puts its own handlers
    only on loggers that do not.
    """
    monkeypatch.setattr(log, "_logger", None)
    logger = logging.getLogger("kt-launcher")
    previous, propagate = list(logger.handlers), logger.propagate
    logger.handlers.clear()
    logger.propagate = True
    yield logger
    for handler in logger.handlers:
        handler.close()
    logger.handlers[:] = [
        handler for handler in previous if not isinstance(handler, LogCaptureHandler)
    ]
    logger.propagate = propagate


def test_a_record_of_either_copy_is_written_once(launcher_logger, cfg_home):
    spec = importlib.util.spec_from_file_location("kt_second_log", log.__file__)
    second = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(second)

    for module, marker in ((log, "of the shell"), (second, "of the release")):
        module.get_logger()
        module.get_logger().warning(marker)

    text = (cfg_home / "logs" / "launcher.log").read_text(encoding="utf-8")
    assert text.count("of the shell") == 1
    assert text.count("of the release") == 1


def test_a_process_that_only_reads_the_settings_has_no_steps_on_stderr(
    launcher_logger, cfg_home, capsys
):
    log.get_logger().info("step-marker")
    text = (cfg_home / "logs" / "launcher.log").read_text(encoding="utf-8")
    assert text.count("step-marker") == 1
    assert "step-marker" not in capsys.readouterr().err
