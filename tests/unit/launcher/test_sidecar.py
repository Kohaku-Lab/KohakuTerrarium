"""Sidecar: the headless desktop-server entry point used by native shells.

The first start runs the real module in a child interpreter against a tiny
shipped release, exactly as a shell does.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.launcher import paths, sidecar
from kohakuterrarium.launcher.bootloader import PrepareResult
from tests.unit.launcher.conftest import release_members, write_archive

SOURCE = Path(sidecar.__file__).resolve().parents[2]

SERVER = """
import json, os
from pathlib import Path
from kt_release_dependency import VALUE
from kt_package_dep import VALUE as PKG_VALUE

def run_server_child(port, log_level, state_path, parent_pid=0):
    Path(state_path).write_text(json.dumps({
        "port": port,
        "parent_pid": parent_pid,
        "pythonpath": os.environ["PYTHONPATH"].split(os.pathsep),
        "launcher_exec": os.environ["KT_LAUNCHER_EXEC"],
        "module_file": __file__,
        "dependencies": [VALUE, PKG_VALUE],
    }), encoding="utf-8")
    return 0
"""


def test_the_first_start_installs_reports_progress_and_serves_from_the_release(
    ship, monkeypatch, tmp_path
):
    archive = ship("9.9.9")
    package = "site-packages/kohakuterrarium"
    write_archive(
        archive,
        release_members("9.9.9")
        | {
            "site-packages/dependencies.pth": "extra\n",
            "site-packages/extra/kt_release_dependency.py": "VALUE = 'release'\n",
            f"{package}/serving/__init__.py": "",
            f"{package}/serving/desktop/__init__.py": "",
            f"{package}/serving/desktop/server.py": SERVER,
        }
        # what no archive makes smaller, so that the bar has a way to go
        | {f"site-packages/library/{n}": os.urandom(20_000).hex() for n in range(20)},
    )
    monkeypatch.setenv("KT_BUNDLED_RELEASE_DIR", str(archive.parent))
    bootstrap = tmp_path / "bootstrap"
    bootstrap.mkdir()
    (bootstrap / "kt_release_dependency.py").write_text("VALUE = 'bootstrap'\n")
    before = [str(bootstrap), str(SOURCE)]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(before))
    deps = paths.scheme_site_dirs(paths.package_deps_prefix())
    deps[0].mkdir(parents=True)
    (deps[0] / "kt_package_dep.py").write_text("VALUE = 'package'\n")
    state = tmp_path / "state.json"

    command = [sys.executable, "-m", "kohakuterrarium.launcher.sidecar"]
    command += ["--port", "8123", "--state-path", str(state), "--parent-pid", "77"]
    result = subprocess.run(
        command, cwd=tmp_path, capture_output=True, text=True, timeout=120
    )

    assert result.returncode == 0, result.stderr
    progress = [json.loads(line) for line in result.stdout.splitlines()]
    assert all({"phase", "percent", "message"} == set(line) for line in progress)
    assert progress[-1]["phase"] == "Starting"
    percents = [line["percent"] for line in progress]
    assert percents == sorted(percents) and percents[-1] < 100
    assert sum(line["phase"] == "extract" for line in progress) > 3
    site = paths.version_dir("9.9.9") / "site-packages"
    served = json.loads(state.read_text(encoding="utf-8"))
    assert served.pop("module_file").startswith(str(site))
    assert served == {
        "port": 8123,
        "parent_pid": 77,
        "pythonpath": [str(site), str(site / "extra"), *map(str, deps), *before],
        "launcher_exec": "1",
        "dependencies": ["release", "package"],
    }


def test_nothing_is_printed_after_the_server_has_ended(monkeypatch, tmp_path):
    """Fault: Python aborts (exit -6) when it ends while a thread still prints."""
    ready = PrepareResult(site_packages=tmp_path, version_root=tmp_path, version="9")
    monkeypatch.setattr(sidecar, "prepare", lambda *_a, **_k: ready)
    monkeypatch.setattr(sidecar, "export_release_path", lambda _site: None)
    monkeypatch.setattr(
        sidecar.interpreter_mode, "activate_release", lambda _site: None
    )

    def shows_loading() -> bool:
        return "kt-loading" in {thread.name for thread in threading.enumerate()}

    during = []
    server = SimpleNamespace(
        run_server_child=lambda *_a, **_k: during.append(shows_loading()) or 0
    )
    monkeypatch.setitem(sys.modules, "kohakuterrarium.serving.desktop.server", server)
    # The server ends without a word in the state file.
    assert sidecar.main(["--state-path", str(tmp_path / "state.json")]) == 0
    assert during == [True] and not shows_loading()


def test_a_runtime_that_cannot_be_prepared_is_told_in_the_state_file(
    monkeypatch, tmp_path
):
    failed = PrepareResult(exit_code=5, said="No network.", error="offline")
    monkeypatch.setattr(sidecar, "prepare", lambda *_a, **_k: failed)
    state = tmp_path / "state.json"
    assert sidecar.main(["--state-path", str(state)]) == 5
    told = json.loads(state.read_text(encoding="utf-8"))
    assert told == {"status": "error", "error": "No network.\n\noffline"}


@pytest.mark.parametrize("inherited", ["", "boot"])
def test_child_processes_get_the_release_first_and_no_empty_entry(
    cfg_home, monkeypatch, tmp_path, inherited
):
    monkeypatch.setenv("PYTHONPATH", inherited)
    sidecar.export_release_path(tmp_path / "site")
    deps = paths.scheme_site_dirs(paths.package_deps_prefix())
    expected = [str(tmp_path / "site"), *map(str, deps), *filter(None, [inherited])]
    assert os.environ["PYTHONPATH"].split(os.pathsep) == expected
    assert os.environ["PYTHONNOUSERSITE"] == "1"
