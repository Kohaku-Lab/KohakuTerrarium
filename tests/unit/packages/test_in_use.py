"""Whether a process still runs the former code of a package."""

import importlib
import sys
from pathlib import Path

import pytest

from kohakuterrarium.packages import in_use, locations
from kohakuterrarium.packages.install import uninstall_package
from kohakuterrarium.packages.resolve import ensure_package_importable


def _write(root: Path, **files: str) -> Path:
    for name, text in {"__init__": "", **files}.items():
        path = root / "ferns_kit" / f"{name}.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / "kohaku.yaml").write_text("name: ferns\n", encoding="utf-8")
    return root


@pytest.fixture
def ferns(tmp_path, monkeypatch):
    """The package ``ferns``, with ``water`` of its two modules loaded."""
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")
    monkeypatch.setattr(sys, "path", [*sys.path])
    root = _write(tmp_path / "packages" / "ferns", water="ML = 1", prune="CUT = 1")
    ensure_package_importable("ferns")
    importlib.import_module("ferns_kit.water")
    yield root
    in_use.forget_code()


@pytest.mark.parametrize(
    ("files", "is_old"),
    [
        ({}, False),
        ({"prune": "CUT = 2"}, False),
        ({"shade": "NEW = 1"}, False),
        ({"water": "ML = 2"}, True),
    ],
    ids=["nothing", "a module nobody loaded", "a new module", "the loaded one"],
)
def test_only_what_is_loaded_can_be_old(ferns, files, is_old):
    """Fault: creatures start again for an update that changes nothing for them, or go
    on with old code without a word."""
    assert in_use.old_code()["packages"] == []
    _write(ferns, **files)
    assert in_use.old_code()["packages"] == (["ferns"] if is_old else [])


def _library(folder: Path, version: str) -> None:
    """``ferns_lib`` in ``version``, in place of the one before."""
    for old in folder.glob("ferns_lib-*"):
        for file in old.iterdir():
            file.unlink()
        old.rmdir()
    info = folder / f"ferns_lib-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Name: ferns-lib\nVersion: {version}\n")
    (info / "RECORD").write_text("ferns_lib.py,,\n")
    (folder / "ferns_lib.py").write_text(f"VERSION = '{version}'\n")
    importlib.invalidate_caches()


@pytest.mark.parametrize("is_loaded", [False, True])
def test_what_a_package_runs_with(ferns, tmp_path, monkeypatch, is_loaded):
    """Fault: what a package told of itself, such as its models, is kept as fresh past an
    update, or is told by the old code and kept as if the new had told it."""
    libraries = tmp_path / "libraries"
    _library(libraries, "1.0")
    monkeypatch.syspath_prepend(str(libraries))
    manifest = "name: ferns\nversion: {}\npython_dependencies: [ferns-lib]\n"
    (ferns / "kohaku.yaml").write_text(manifest.format(1), encoding="utf-8")
    runs = [in_use.code_in_use("ferns")]
    if is_loaded:
        importlib.import_module("ferns_lib")
    assert in_use.code_in_use("ferns") == runs[0]

    # What is loaded stays as it is until this process begins anew.
    _library(libraries, "2.0")
    assert (in_use.code_in_use("ferns") == runs[0]) == is_loaded
    runs.append(in_use.code_in_use("ferns"))
    (ferns / "ferns_kit" / "water.py").write_text("ML = 2", encoding="utf-8")
    assert in_use.code_in_use("ferns") == runs[1]
    in_use.forget_code()
    runs.append(in_use.code_in_use("ferns"))
    (ferns / "kohaku.yaml").write_text(manifest.format(20), encoding="utf-8")
    runs.append(in_use.code_in_use("ferns"))
    assert len(set(runs)) == (3 if is_loaded else 4)
    assert in_use.code_in_use("nobody") == ""
    sys.modules.pop("ferns_lib", None)


def test_a_package_that_is_removed_is_not_old(ferns):
    assert uninstall_package("ferns") and not ferns.exists()
    assert in_use.old_code()["packages"] == []
