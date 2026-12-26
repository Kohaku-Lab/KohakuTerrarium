"""The test suite's own behaviour on Windows (``tests/helpers/system/windows_runs.py``)."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PATHS = os.pathsep.join((str(ROOT), str(ROOT / "src")))

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.mark.parametrize("loop_class", ["ProactorEventLoop", "SelectorEventLoop"])
def test_a_closed_event_loop_leaves_no_port_waiting(loop_class):
    used = set()
    for _ in range(5):
        loop = getattr(asyncio, loop_class)()
        used |= {
            (f"127.0.0.1:{end.getsockname()[1]}", f"127.0.0.1:{end.getpeername()[1]}")
            for end in (loop._ssock, loop._csock)
        }
        assert used & _connections(), "netstat does not list an open pair"
        loop.run_until_complete(asyncio.sleep(0))
        loop.close()
    assert len(used) == 10
    assert used & _connections() == set()


def _connections() -> set[tuple[str, str]]:
    """The two ends of every TCP connection of the machine, closed ones included."""
    listed = subprocess.run(
        ["netstat", "-an", "-p", "tcp"], capture_output=True, check=True
    ).stdout.decode("ascii", errors="replace")
    rows = (line.split() for line in listed.splitlines())
    return {(row[1], row[2]) for row in rows if row[:1] == ["TCP"]}


def test_a_timed_out_test_is_reported_with_its_place(tmp_path):
    (tmp_path / "conftest.py").write_text(
        "from tests.helpers.system import windows_runs\n\n\n"
        "def pytest_configure(config):\n    windows_runs.install(config)\n",
        encoding="utf-8",
    )
    (tmp_path / "test_slow.py").write_text(
        "import os\nimport threading\n\n\n"
        "def wait_for_nobody():\n    threading.Event().wait()\n\n\n"
        "def test_waits():\n    wait_for_nobody()\n\n\n"
        "def test_crashes():\n    os._exit(3)\n\n\n"
        "def test_passes():\n    pass\n",
        encoding="utf-8",
    )
    command = [sys.executable, "-m", "pytest", "-n1", "--timeout=3"]
    command += ["--timeout-method=thread", "-p", "no:cacheprovider", str(tmp_path)]
    result = subprocess.run(
        command,
        cwd=tmp_path,
        env=os.environ | {"PYTHONPATH": PATHS, "PYTEST_ADDOPTS": ""},
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    out = result.stdout
    assert "2 failed, 1 passed" in out, out + result.stderr
    assert "Timed out after 3 s: test_slow.py::test_waits" in out
    assert "in wait_for_nobody" in out and "_pytest" not in out
    assert "crashed while running 'test_slow.py::test_crashes'" in out
    assert "crashed while running 'test_slow.py::test_waits'" not in out
