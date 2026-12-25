"""Which releases an update leaves on the disk: a wrong rule deletes the KT that runs, the
one to go back to, or what the user put there."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pydantic_core
import pytest

from kohakuterrarium.launcher import paths, pointer, settings

SOURCE = Path(paths.__file__).resolve().parents[1]
LIBRARY = Path(pydantic_core._pydantic_core.__file__)


@pytest.fixture
def unpack(tmp_path, monkeypatch):
    """Puts a release of a version in place, as an update does."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

    def put(version: str, folder: str = "") -> Path:
        release = paths.version_dir(folder or version)
        package = paths.site_packages_dir(release) / "kohakuterrarium"
        package.mkdir(parents=True)
        shutil.copy2(SOURCE / "__init__.py", package)
        leave = shutil.ignore_patterns("__pycache__")
        shutil.copytree(SOURCE / "launcher", package / "launcher", ignore=leave)
        said = {"name": "kohakuterrarium", "version": version, "build_id": "t"}
        paths.manifest_path(release).write_text(json.dumps(said), encoding="utf-8")
        return release

    return put


def _run(version: str, code: str) -> None:
    """Let the release of ``version`` run ``code`` of its own ``keeping``."""
    site = paths.site_packages_dir(paths.version_dir(version))
    subprocess.run(
        [
            sys.executable,
            "-c",
            f"from kohakuterrarium.launcher.keeping import *; {code}",
        ],
        env={**os.environ, "PYTHONPATH": str(site), "PYTHONDONTWRITEBYTECODE": "1"},
        cwd=site,
        check=True,
    )


def _start(version: str) -> None:
    pointer.write_active_pointer(version)
    _run(version, "release_started()")


def _there() -> set[str]:
    return {entry.name for entry in paths.versions_dir().iterdir()}


def test_older_releases_go_once_the_newer_one_has_started_well(unpack):
    for version in ("2.9.0", "3.0.0"):
        unpack(version)
    unpack("3.0.0", "mine")
    (paths.versions_dir() / "notes").mkdir()
    cfg = settings.load()
    cfg.pinned_version = "2.9.0"
    settings.save(cfg)

    _start("3.0.0")
    unpack("3.0.1")
    _run("3.0.1", "release_started()")  # it runs, but the next start is of another
    unpack("3.0.2")
    everything = _there()
    pointer.write_active_pointer("3.0.2")
    _run("3.0.2", "tidy()")  # not known to start well yet
    assert (
        _there() == everything == {"2.9.0", "3.0.0", "3.0.1", "3.0.2", "mine", "notes"}
    )

    _start("3.0.2")
    assert _there() == everything - {"3.0.0"}


@pytest.mark.skipif(sys.platform == "darwin", reason="needs the lsof of a real desktop")
def test_a_release_that_a_program_runs_from_stays_whole(unpack):
    old = unpack("3.0.0")
    library = old / "site-packages" / LIBRARY.name
    shutil.copy2(LIBRARY, library)
    for version in ("3.0.1", "3.0.2"):
        unpack(version)
        _run(version, "note_start()")
    code = (
        f"import ctypes; ctypes.CDLL({str(library)!r}); print(1, flush=True); input()"
    )
    program = subprocess.Popen(
        [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    try:
        assert program.stdout.readline().strip() == b"1"
        _start("3.0.2")
        assert _there() == {"3.0.0", "3.0.1", "3.0.2"}
        assert paths.manifest_path(old).is_file()
    finally:
        program.communicate(b"\n")
    _start("3.0.2")
    assert _there() == {"3.0.1", "3.0.2"}
