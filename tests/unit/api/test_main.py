"""What ``python -m kohakuterrarium.api.main`` says before it serves."""

import json
import os
import subprocess
import sys

STARTS = {
    "open": (["--host", "0.0.0.0"], {}),
    "reload": (["--host", "0.0.0.0", "--reload"], {}),
    "protected": (["--port", "8080"], {"KT_AUTH_HOST_TOKEN": "a-token"}),
    "local": (["--port", "8080"], {}),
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


def test_it_names_its_address_and_warns_only_when_anybody_may_come_in():
    result = subprocess.run(
        [sys.executable, "-c", _RUN, json.dumps(STARTS)],
        env=os.environ,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    printed = json.loads(result.stdout.splitlines()[-1])
    for start in ("open", "reload"):
        url, *notes, bound = printed[start]
        assert url == "KohakuTerrarium API server: http://127.0.0.1:8001"
        assert "WARNING: no login is set" in notes[-1]
        assert bound == "bound to 0.0.0.0 8001"
    assert printed["protected"][0].endswith("http://127.0.0.1:8080")
    assert "WARNING" not in "\n".join(printed["protected"])
    url, how, bound = printed["local"]
    assert url == "KohakuTerrarium API server: http://127.0.0.1:8080"
    assert "--host 0.0.0.0" in how and bound == "bound to 127.0.0.1 8080"
