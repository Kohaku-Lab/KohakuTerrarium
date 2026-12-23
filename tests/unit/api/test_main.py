"""Unit tests for the ``python -m kohakuterrarium.api.main`` entry point."""

import functools
import json
import os
import subprocess
import sys

import pytest

STARTS = {
    "open": ([], {}),
    "reload": (["--reload"], {}),
    "protected": (["--port", "8080"], {"KT_AUTH_HOST_TOKEN": "a-token"}),
    "local": (["--host", "127.0.0.1", "--port", "8080"], {}),
}
_RUN = """
import contextlib, io, json, os, runpy, sys, uvicorn
uvicorn.run = lambda app, **bound: print("bound to", bound["host"], bound["port"])
printed, inherited = {}, dict(os.environ)
for name, (args, env) in json.loads(sys.argv[1]).items():
    os.environ.clear()
    os.environ.update(inherited | env)
    sys.argv = ["main", *args]
    out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True)
    with contextlib.redirect_stdout(out):
        runpy.run_module("kohakuterrarium.api.main", run_name="__main__")
    printed[name] = out.buffer.getvalue().decode("utf-8").splitlines()
print(json.dumps(printed))
"""


@functools.cache
def _printed() -> dict[str, list[str]]:
    """The lines the entry point prints before it serves, for each of ``STARTS``."""
    result = subprocess.run(
        [sys.executable, "-c", _RUN, json.dumps(STARTS)],
        env=os.environ,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.splitlines()[-1])


@pytest.mark.parametrize("start", ["open", "reload"])
def test_an_open_server_names_its_address_and_the_risk(start):
    url, *notes, bound = _printed()[start]
    assert url == "KohakuTerrarium API server: http://127.0.0.1:8001"
    assert "WARNING: no login is set" in notes[-1]
    assert bound == "bound to 0.0.0.0 8001"


def test_a_protected_or_local_server_does_not_warn():
    protected = _printed()["protected"]
    assert protected[0].endswith("http://127.0.0.1:8080")
    assert "WARNING" not in "\n".join(protected)
    assert _printed()["local"] == [
        "KohakuTerrarium API server: http://127.0.0.1:8080",
        "bound to 127.0.0.1 8080",
    ]
