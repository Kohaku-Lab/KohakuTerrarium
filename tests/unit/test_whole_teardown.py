"""A cancelled end of one test (``tests/helpers/system/whole_teardown.py``)."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = """
import asyncio
import os

import pytest


@pytest.fixture
def ends_cancelled():
    yield
    raise asyncio.CancelledError


def test_first(monkeypatch, tmp_path, ends_cancelled):
    monkeypatch.setattr(os, "sep", "patched")
    (tmp_path / "left").touch()


def test_second(monkeypatch, tmp_path):
    assert os.sep != "patched"
    assert not list(tmp_path.iterdir())
"""


def test_the_fixtures_of_a_test_whose_end_is_cancelled_are_all_undone(tmp_path):
    """Fault: one such test made 218 others of its process fail."""
    (tmp_path / "conftest.py").write_text(
        "from tests.helpers.system import whole_teardown\n\nwhole_teardown.install()\n",
        encoding="utf-8",
    )
    (tmp_path / "test_two.py").write_text(TESTS, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", str(tmp_path)],
        cwd=tmp_path,
        env=os.environ | {"PYTHONPATH": str(ROOT), "PYTEST_ADDOPTS": ""},
        capture_output=True,
        encoding="utf-8",
    )
    # What went wrong is still told, of the test that did it.
    assert "2 passed, 1 error" in result.stdout, result.stdout + result.stderr
    assert "ERROR test_two.py::test_first" in result.stdout
