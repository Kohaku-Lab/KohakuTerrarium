"""Whether a process still runs the former code of a package."""

import importlib
import sys
from pathlib import Path

import pytest

from kohakuterrarium.packages import in_use, locations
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


def test_what_is_forgotten_is_loaded_anew(ferns):
    _write(ferns, water="ML = 200")
    in_use.forget_code()
    importlib.invalidate_caches()
    ensure_package_importable("ferns")
    assert importlib.import_module("ferns_kit.water").ML == 200
    assert in_use.old_code()["packages"] == []


def test_a_package_that_is_removed_is_not_old(ferns):
    for path in sorted(ferns.rglob("*"), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    ferns.rmdir()
    assert in_use.old_code()["packages"] == []
