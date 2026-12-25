"""Launcher logger: one set of handlers per process, whichever copy of the module asks.

A shell's ``launcher.log`` and the adopted release's ``launcher.log`` are two
module objects sharing the process-global ``kt-launcher`` logger; each record
must reach ``launcher.log`` exactly once.
"""

import importlib.util
import logging

import pytest
from _pytest.logging import LogCaptureHandler

from kohakuterrarium.launcher import log


@pytest.fixture
def launcher_logger(tmp_path, monkeypatch):
    """The ``kt-launcher`` logger as a fresh process has it, restored afterwards.

    A propagating logger is what an unconfigured process has, and keeps pytest's
    capture handlers (attached only to non-propagating loggers) off it.
    """
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(log, "_logger", None)
    logger = logging.getLogger("kt-launcher")
    previous = list(logger.handlers)
    propagate = logger.propagate
    for handler in previous:
        logger.removeHandler(handler)
    logger.propagate = True
    yield logger
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    for handler in previous:
        if not isinstance(handler, LogCaptureHandler):
            logger.addHandler(handler)
    logger.propagate = propagate


def _fresh_log_module():
    """A second, independently loaded copy of ``launcher/log.py``."""
    spec = importlib.util.spec_from_file_location("kt_fresh_launcher_log", log.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _logged(tmp_path, logger, marker: str) -> int:
    for handler in logger.handlers:
        handler.flush()
    text = (tmp_path / "logs" / "launcher.log").read_text(encoding="utf-8")
    return text.count(marker)


def test_first_call_installs_handlers_once_and_writes_each_record_once(
    launcher_logger, tmp_path
):
    logger = log.get_logger()
    handlers = list(logger.handlers)

    assert log.get_logger() is logger
    assert logger.handlers == handlers
    assert any(isinstance(h, logging.FileHandler) for h in handlers)

    logger.warning("first-call-marker")
    assert _logged(tmp_path, logger, "first-call-marker") == 1


def test_fresh_module_reuses_the_logger_another_copy_configured(
    launcher_logger, tmp_path
):
    shell_logger = log.get_logger()
    handlers = list(shell_logger.handlers)

    release_log = _fresh_log_module()
    assert release_log._logger is None
    release_logger = release_log.get_logger()

    assert release_logger is shell_logger
    assert release_logger.handlers == handlers
    assert release_log.get_logger() is release_logger
    assert release_logger.handlers == handlers

    release_logger.warning("adopted-marker")
    assert _logged(tmp_path, release_logger, "adopted-marker") == 1


def test_a_process_that_only_reads_the_settings_has_no_steps_on_stderr(
    launcher_logger, tmp_path, capsys
):
    log.get_logger().info("step-marker")

    assert _logged(tmp_path, launcher_logger, "step-marker") == 1
    assert "step-marker" not in capsys.readouterr().err
