"""No test holds up a run for ever (``tests/helpers/system/standstill.py``)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.timeout(150)

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = sys.platform == "win32"

WAITS = """\
import asyncio
import ctypes
import sqlite3
import sys
import threading
import time

import pytest



def ask_a_library(folder):
    if sys.platform == "win32":
        ctypes.PyDLL("kernel32").Sleep(100_000)
    held = sqlite3.connect(folder / "a.db")
    held.execute("begin exclusive")
    sqlite3.connect(folder / "a.db", timeout=100).execute("begin exclusive")


def test_library(tmp_path):
    ask_a_library(tmp_path)


@pytest.fixture
def puts_away():
    yield
    threading.Event().wait()


def test_end(puts_away):
    threading.Event().wait()


async def works_on():
    while True:
        time.sleep(0.05)
        await asyncio.sleep(0)


async def nobody_comes():
    await asyncio.Event().wait()


def test_loop():
    async def both():
        beside = asyncio.create_task(works_on())
        await nobody_comes()

    asyncio.run(both())


def test_passes():
    pass
"""


def _run(folder: Path, *options: str) -> str:
    (folder / "conftest.py").write_text(
        "import time\n\nfrom tests.helpers.system import standstill\n\n\n"
        "def pytest_configure(config):\n    standstill.install(config)\n\n\n"
        # A report that takes longer than a test may.
        "def pytest_runtest_makereport(item, call):\n"
        "    if call.excinfo and item.name == 'test_loop':\n"
        "        time.sleep(2.5)\n",
        encoding="utf-8",
    )
    (folder / "test_waits.py").write_text(WAITS, encoding="utf-8")
    command = [sys.executable, "-m", "pytest", "--timeout=1", "-p", "no:cacheprovider"]
    command.append(f"--timeout-method={'thread' if WINDOWS else 'signal'}")
    given = {
        "PYTHONPATH": str(ROOT),
        "PYTEST_ADDOPTS": "",
        "KT_TEST_GRACE_SECONDS": "1",
    }
    done = subprocess.run(
        [*command, *options],
        cwd=folder,
        env=os.environ | given,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )
    assert done.returncode, done.stdout
    return done.stdout + done.stderr


def test_a_worker_that_stands_still_is_reported_with_its_place(tmp_path):
    out = _run(tmp_path, "-n1")
    assert "1 passed" in out, out
    assert "Stood still past its limit: test_waits.py::test_library" in out, out
    assert "in ask_a_library" in out
    if not WINDOWS:
        # Again while it is put away, and once a step of another task had taken the first.
        assert "ERROR at teardown of test_end" in out, out
        assert (
            "FAILED test_waits.py::test_loop" in out and "in nobody_comes" in out
        ), out


def test_a_run_without_workers_ends_with_the_place(tmp_path):
    out = _run(tmp_path, "-n0", "test_waits.py::test_library")
    assert "Timeout (" in out and "in ask_a_library" in out, out
