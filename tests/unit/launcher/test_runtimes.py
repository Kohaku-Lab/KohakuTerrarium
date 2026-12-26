"""The runtimes of the terminal install: a wrong rule takes the Python away from a KT that
runs, leaves every old one on the disk, or tells winget of another version."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pydantic_core
import pytest

from kohakuterrarium.hosting.installs import follow, shims
from kohakuterrarium.hosting.installs.follow import leave_older_runtimes
from kohakuterrarium.launcher import listing, paths, pointer
from kohakuterrarium.launcher.runtimes import (
    current_runtime,
    is_replaced,
    make_current,
    next_runtime,
)

LIBRARY = Path(pydantic_core._pydantic_core.__file__)


@pytest.fixture
def lay(tmp_path, monkeypatch):
    """Puts a runtime in place as an installer does; without a name as that of KT 2."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

    def put(name: str) -> Path:
        folder = paths.terminal_dir() / name
        for part in ("python", "bootstrap"):
            (folder / part).mkdir(parents=True)
            (folder / part / "module.py").touch()
        shutil.copy2(LIBRARY, folder / "python")
        return folder

    return put


def _start_from(folder: Path, monkeypatch) -> None:
    """This process runs on the Python of ``folder`` and becomes what the commands start."""
    monkeypatch.setattr(sys, "executable", str(folder / "python" / "python.exe"))
    make_current()


def test_what_starts_kt_anew_starts_the_version_that_an_update_put_there(
    lay, tmp_path, monkeypatch
):
    """Fault: the restart after an update, or the next login, starts the old one again, or
    one that is deleted by then."""

    def python(folder: Path) -> tuple[str, str]:
        return str(folder / "python/bin/python3"), str(folder / "bootstrap")

    old, new = lay("0123456789ab"), lay("ba9876543210")
    _start_from(old, monkeypatch)
    assert next_runtime(*python(old)) == python(old)
    _start_from(new, monkeypatch)
    assert next_runtime(*python(old)) == python(new) == next_runtime(*python(new))

    copy, home = paths.package_releases_dir() / "3.0.0", tmp_path / "opt/kt/libexec"
    (copy / "python/bin").mkdir(parents=True)
    mark = {"manager": "brew", "package": "kt", "home": str(home)}
    (copy / "installed-by.json").write_text(json.dumps(mark))
    assert next_runtime(*python(copy)) == python(home)
    app = python(tmp_path / "app")
    assert next_runtime(*app) == app


def _files(folder: Path) -> set[Path]:
    return {path for path in folder.rglob("*") if path.is_file()}


@pytest.mark.skipif(sys.platform == "darwin", reason="needs the lsof of a real desktop")
@pytest.mark.parametrize("before", ["", "0123456789ab"], ids=["of KT 2", "older"])
def test_a_kt_that_is_open_keeps_its_runtime_whole_until_it_ends(
    lay, monkeypatch, before
):
    old = lay(before)
    assert before or current_runtime() == old
    whole, library = _files(old), old / "python" / LIBRARY.name
    new = lay("ba9876543210")
    _start_from(new, monkeypatch)
    assert is_replaced(library) and not is_replaced(new / "python")
    code = (
        f"import ctypes; ctypes.CDLL({str(library)!r}); print(1, flush=True); input()"
    )
    program = subprocess.Popen(
        [sys._base_executable, "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        assert program.stdout.readline().strip() == b"1"
        assert leave_older_runtimes()
        assert whole <= _files(old)
    finally:
        program.communicate(b"\n")
    assert leave_older_runtimes()
    left = {path.name for path in paths.terminal_dir().iterdir()}
    assert left == {"current", new.name}
    assert len(_files(new)) == len(whole)


def test_an_installer_that_was_ended_halfway_costs_no_command_its_python(
    lay, monkeypatch, tmp_path
):
    """The new runtime is named already, and ``kt`` still starts the one before."""
    old, new = lay("0123456789ab"), lay("ba9876543210")
    build = shims.build_plan
    for module in (follow, shims):
        monkeypatch.setattr(
            module,
            "build_plan",
            lambda **how: build(target_dir=tmp_path / "bin", **how),
        )

    def write_commands(folder: Path) -> None:
        runtime = (str(folder / "python" / "python.exe"), str(folder / "bootstrap"))
        shims.apply_plan(shims.build_plan(runtime=runtime))

    write_commands(old)
    _start_from(new, monkeypatch)
    whole = _files(old)
    assert not leave_older_runtimes() and _files(old) == whole
    write_commands(new)
    assert leave_older_runtimes() and not old.exists()


def test_another_kt_replaces_no_runtime(lay, monkeypatch):
    """The desktop app shares the folder, and a pip install may read it."""
    old, new = lay("0123456789ab"), lay("ba9876543210")
    _start_from(new, monkeypatch)
    monkeypatch.setattr(sys, "executable", str(old.parents[3] / "app" / "python.exe"))
    make_current()
    assert current_runtime() == new
    assert not is_replaced(old / "python") and not is_replaced(sys.executable)


def test_the_list_of_apps_has_the_version_that_starts(lay, login_registry):
    """winget offers what is newer than that, and would take KT back with an old number."""
    lay("0123456789ab")
    pointer.write_active_pointer("3.0.0")
    assert login_registry.keys == {}  # the one-line install is not in the list

    (paths.terminal_dir() / listing.UNINSTALLER).touch()
    for version in ("3.0.1", "3.0.0"):
        pointer.write_active_pointer(version)
        assert login_registry.keys[listing.KEY]["DisplayVersion"][0] == version
    listing.unlist()
    listing.unlist()
    assert login_registry.keys == {}
