"""Unit tests for the ``python -m kohakuterrarium.api.main`` entry point."""

import os
import subprocess
import sys

import pytest

_RUN = """
import runpy, sys, uvicorn
uvicorn.run = lambda app, **bound: print("bound to", bound["host"], bound["port"])
sys.argv = ["main", *sys.argv[1:]]
runpy.run_module("kohakuterrarium.api.main", run_name="__main__")
"""


def _start(*args: str, **env: str) -> list[str]:
    """The lines the entry point prints before it serves."""
    result = subprocess.run(
        [sys.executable, "-c", _RUN, *args],
        env=os.environ | env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


@pytest.mark.parametrize("args", [(), ("--reload",)])
def test_an_open_server_names_its_address_and_the_risk(args):
    url, *notes, bound = _start(*args)
    assert url == "KohakuTerrarium API server: http://127.0.0.1:8001"
    assert "WARNING: no login is set" in notes[-1]
    assert bound == "bound to 0.0.0.0 8001"


def test_a_protected_or_local_server_does_not_warn():
    protected = _start("--port", "8080", KT_AUTH_HOST_TOKEN="a-token")
    assert protected[0].endswith("http://127.0.0.1:8080")
    assert "WARNING" not in "\n".join(protected)
    assert _start("--host", "127.0.0.1", "--port", "8080") == [
        "KohakuTerrarium API server: http://127.0.0.1:8080",
        "bound to 127.0.0.1 8080",
    ]
