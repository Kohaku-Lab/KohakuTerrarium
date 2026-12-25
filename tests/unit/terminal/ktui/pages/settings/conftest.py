"""Work a test started and did not wait for ends with the test."""

import pytest

from tests.helpers.terminal.ktui_settings import made_shells


@pytest.fixture(autouse=True)
def _nothing_unrun():
    yield
    while made_shells:
        made_shells.pop().drop_unrun()
