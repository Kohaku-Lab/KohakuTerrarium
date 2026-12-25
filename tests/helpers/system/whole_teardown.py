"""A test whose end is cancelled spoils no other one.

Pytest undoes the fixtures of a test up to the first ``CancelledError``, which is no
``Exception``. The patches and folders of that test would then stay for all later ones
of its process.
"""

import asyncio

from _pytest import runner


def install() -> None:
    """Have pytest undo every fixture, whatever one of them ends with."""
    if asyncio.CancelledError not in runner.TEST_OUTCOME:
        runner.TEST_OUTCOME = (*runner.TEST_OUTCOME, asyncio.CancelledError)
