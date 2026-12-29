"""pytest plugin of a slow run: longer limits, and each red written down at once."""

import os

import pytest_timeout

_longer = float(os.environ.get("KT_SLOW_LIMITS") or 1)
_settings_of = pytest_timeout._get_item_settings


def _settings(item, *marker):
    found = _settings_of(item, *marker)
    if not found.timeout:
        return found
    return found._replace(timeout=found.timeout * _longer)


pytest_timeout._get_item_settings = _settings


def pytest_runtest_logreport(report):
    out = os.environ.get("KT_SLOW_REDS")
    if out and report.failed and not os.environ.get("PYTEST_XDIST_WORKER"):
        head = f"##### {report.nodeid} {report.when} {report.duration:.1f}s"
        with open(out, "a", encoding="utf-8") as file:
            file.write(f"{head}\n{report.longreprtext}\n{report.caplog[-9000:]}\n\n")
