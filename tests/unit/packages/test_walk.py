"""The list of installed packages: when it is walked again, and what is in it."""

import asyncio
import os
import shutil

from kohakuterrarium.packages import locations
from kohakuterrarium.packages.walk import (
    active_package_snapshot,
    get_package_modules,
    list_packages,
    package_snapshot,
    packages_fingerprint,
)


def _package(parent, name, version="1.0", more=""):
    folder = parent / name
    folder.mkdir(exist_ok=True)
    manifest = folder / "kohaku.yaml"
    before = manifest.stat().st_mtime_ns if manifest.exists() else 0
    manifest.write_text(f"name: {name}\nversion: '{version}'\n{more}")
    if before:
        os.utime(manifest, ns=(before + 1_000_000, before + 1_000_000))
    return folder


def _versions():
    return {package["name"]: package["version"] for package in list_packages()}


def test_every_change_of_what_is_installed_shows(packages, tmp_path, monkeypatch):
    linked = _package(tmp_path, "linked")
    steps = [
        lambda: _package(packages, "a"),
        lambda: _package(packages, "a", "2.0"),
        lambda: (packages / "linked.link").write_text(str(linked)),
        lambda: _package(tmp_path, "linked", "2.0"),
        lambda: (packages / "linked.link").unlink(),
        lambda: shutil.rmtree(packages / "a"),
    ]
    seen = [packages_fingerprint()]
    for step in steps:
        step()
        assert packages_fingerprint() == packages_fingerprint() != seen[-1]
        seen.append(packages_fingerprint())
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "other")
    assert packages_fingerprint() != seen[0]
    assert list_packages() == [], "a folder that does not exist"


def test_what_is_listed(packages, tmp_path):
    _package(packages, "a", more="tools: [{name: t}]\nsome: thing\n")
    _package(packages, "twice")
    for name in ("own", "twice"):
        folder = _package(tmp_path, name, "9.9")
        (packages / f"{name}.link").write_text(str(folder))
    (packages / "ghost.link").write_text(str(tmp_path / "gone"))
    (packages / "README.txt").write_text("no package")
    listed = {package["name"]: package for package in list_packages()}
    assert sorted(p["name"] for p in list_packages()) == ["a", "own", "twice"]
    assert listed["own"]["editable"] and listed["own"]["path"] == str(tmp_path / "own")
    assert not listed["a"]["editable"] and listed["a"]["tools"] == [{"name": "t"}]
    assert listed["a"]["plugins"] == []
    assert get_package_modules("a", "tools") == [{"name": "t"}]


async def test_one_request_sees_one_list(packages):
    _package(packages, "a")
    release = asyncio.Event()

    async def later():
        await release.wait()
        return _versions()

    with package_snapshot():
        assert _versions() == {"a": "1.0"}
        _package(packages, "a", "2.0")
        with package_snapshot():
            list_packages()[0]["version"] = "changed by a reader"
            assert _versions() == {"a": "1.0"}
        kept = active_package_snapshot()
        task = asyncio.create_task(later())
    release.set()
    assert await task == {"a": "2.0"}, "a task that goes on after the request"
    assert _versions() == {"a": "2.0"} and active_package_snapshot() is None
    with package_snapshot(seed=kept):
        assert _versions() == {"a": "1.0"}
