"""What is wrong with the libraries of a KT, from the files pip left behind."""

import importlib
import json
import sys

import pytest

from kohakuterrarium.utils.install.health import (
    DAMAGED,
    MISSING,
    MOVED,
    NEWER,
    UNFIT,
    faults,
    outdated,
)
from kohakuterrarium.utils.install.kind import started_by


def _found():
    return {(fault.package, fault.kind) for fault in faults()}


@pytest.mark.parametrize(
    "needs, found",
    [
        ("kt-whole>=1", set()),
        ("kt-gone>=1", {("kt-gone", MISSING)}),
        ("kt-whole>=2", {("kt-whole", UNFIT)}),
        # above KT's limit: no fault, unless it cannot be loaded or the line says ~= or !=
        ("kt-whole>=0.5,<1", {("kt-whole", NEWER)}),
        ("kt-shared<1", {("kt-shared", NEWER)}),
        ("kt-short<1", {("kt-short", UNFIT)}),
        ("kt-whole>=0.5,~=0.5", {("kt-whole", UNFIT)}),
        ("kt-whole~=1.0,<1.0", {("kt-whole", UNFIT)}),
        ("kt-whole!=1.0", {("kt-whole", UNFIT)}),
        ("kt-whole>=0.5,!=1.*,<1", {("kt-whole", UNFIT)}),
        ("kt-short", {("kt-short", DAMAGED)}),
        ("kt-holed", {("kt-holed", DAMAGED)}),
        # what a library of KT needs is missing; how well it fits is that library's matter
        ("kt-parent", {("kt-gone", MISSING)}),
        ("kt-parent[more]", {("kt-gone", MISSING), ("kt-short", DAMAGED)}),
        # not asked for by this computer, or only by an extra nobody chose
        ("kt-gone; sys_platform == 'plan9'", set()),
        ("kt-gone; extra == 'desktop'", set()),
        ("kt-whole>=2; and kt-gone", {("kt-whole", UNFIT), ("kt-gone", MISSING)}),
    ],
)
def test_what_is_wrong(site_folder, needs, found):
    site_folder.lay("kohakuterrarium", "9.0", needs, start=4)
    site_folder.lay("kt-whole", code=4)
    site_folder.lay("kt-short", code=99)
    site_folder.lay("kt-holed", code=4, other=4)
    site_folder.path("kt-holed/other.py").unlink()
    site_folder.path("kt_whole.py").touch()
    whole = site_folder.path("kt_whole-1.0.dist-info/RECORD")
    whole.write_text("kt-whole/code.py,,4\nkt_whole.py,,0", encoding="utf-8")
    site_folder.lay("kt-shared")
    site_folder.path("kt_shared/inner/__init__.py").touch()
    shared = site_folder.path("kt_shared-1.0.dist-info/RECORD")
    shared.write_text("kt_shared/inner/__init__.py,,0", encoding="utf-8")
    more = "kt-gone; and kt-whole>=7; and kt-short; extra == 'more'"
    site_folder.lay("kt-parent", needs=more)
    importlib.invalidate_caches()
    assert _found() == found


@pytest.mark.parametrize(
    "needs, wrong, old",
    [
        ("kt-gone", {("kt-gone", MISSING)}, set()),
        ("kt-lib>=2", {("kt-lib", UNFIT)}, {"kt-lib"}),
        ("kt-lib>=0.5,<1", {("kt-lib", NEWER)}, set()),
        ("kt-lib>=1", set(), set()),
        ("kt-lib>=2; python_version < '3'", set(), set()),
        # no list of its own that can be read: what the installer wrote down counts
        (None, {("kt-was", MISSING)}, set()),
    ],
)
def test_a_checkout_is_asked_what_it_needs_now(
    site_folder, tmp_path, needs, wrong, old
):
    """An installer reads the list of a checkout once; the checkout goes on changing."""
    site_folder.lay("kohakuterrarium", "9.0", "kt-was")
    site_folder.lay("kt-lib")
    site_folder.path("kt_lib.py").touch()
    record = site_folder.path("kt_lib-1.0.dist-info/RECORD")
    record.write_text("kt_lib.py,,0", encoding="utf-8")
    importlib.invalidate_caches()
    source = {"url": tmp_path.as_uri(), "dir_info": {"editable": True}}
    origin = site_folder.path("kohakuterrarium-9.0.dist-info/direct_url.json")
    origin.write_text(json.dumps(source), encoding="utf-8")
    asks = f'[project]\ndependencies = ["{needs}"]\n' if needs else "[project]\n"
    (tmp_path / "pyproject.toml").write_text(asks, encoding="utf-8")
    assert _found() == wrong
    assert {fault.package for fault in outdated()} == old


def test_tests_and_scripts_left_out_and_signed_libraries_are_no_damage(site_folder):
    site_folder.lay("kohakuterrarium", "9.0", "kt-slim")
    site_folder.lay("kt-slim")
    record = site_folder.path("kt_slim-1.0.dist-info/RECORD")
    left_out = "kt-slim/tests/test_a.py,,4\n../../bin/kt_slim_setup.py,,4\n"
    # a release put together from wheels keeps the names of the wheel
    of_the_wheel = "".join(
        f"kt_slim-1.0.data/{name},,4\n"
        for name in ("scripts/kt_slim_run.py", "platlib/kt-slim/a.so", "headers/c.py")
    )
    script = site_folder.path("bin/kt_slim_run.py")
    script.write_bytes(b"here")
    record.write_text(f"{left_out}{of_the_wheel}kt-slim/a.so,,4\nkt-slim/b.pyc,,4")
    site_folder.path("kt-slim/a.so").write_bytes(b"longer than it was")
    assert _found() == set()


def _script(tmp_path, python: str, how: str) -> bytes:
    return {
        "first line": f"#!{python}\nimport sys\n".encode(),
        "uv": f"#!/bin/sh\n'''exec' '{python}' \"$0\" \"$@\"\n' '''\n".encode(),
        "pip": f"#!/bin/sh\n'''exec' \"{python}\" \"$0\" \"$@\"\n' '''\n".encode(),
        "windows": b"MZ\0\0stub\0#!" + python.encode() + b"\r\nPK\3\4",
        "windows, quoted": b'MZ\0\0stub\0#!"' + python.encode() + b'"\r\nPK\3\4',
    }[how]


@pytest.mark.parametrize(
    "how, python",
    [
        ("first line", "/srv/kt/bin/python3.13"),
        ("uv", "/srv/my envs/kt/bin/python"),
        ("pip", "/srv/my envs/kt/bin/python3"),
        ("windows", r"C:\kt\Scripts\python.exe"),
        ("windows, quoted", r"C:\my envs\kt\Scripts\python.exe"),
    ],
)
def test_the_python_a_command_starts_is_read_from_it(tmp_path, how, python):
    command = tmp_path / "kt"
    command.write_bytes(_script(tmp_path, python, how))
    found, _ = started_by(command)
    assert str(found).replace("/", "\\") == python.replace("/", "\\")


def test_a_moved_folder_is_told_beside_its_new_python(
    site_folder, tmp_path, monkeypatch
):
    site_folder.lay("kohakuterrarium", "9.0")
    windows = sys.platform == "win32"
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    command = tmp_path / ("kt.exe" if windows else "kt")
    gone = r"C:\gone\python.exe" if windows else "/gone/bin/python"
    how = "windows" if windows else "first line"
    command.write_bytes(_script(tmp_path, gone, how))
    assert _found() == {("kohakuterrarium", MOVED)}
