"""Unit tests for ``scripts/build_release_tree.py``."""

import importlib.util
import os
import re
import subprocess
import sys
import tarfile

import pytest


@pytest.fixture
def script(scripts_dir):
    spec = importlib.util.spec_from_file_location(
        "build_release_tree", scripts_dir / "build_release_tree.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _library(path, *versions):
    path.parent.mkdir(parents=True, exist_ok=True)
    names = b"".join(b"\0GLIBC_" + version.encode() for version in versions)
    path.write_bytes(b"\x7fELF" + names + b"\0GLIBC_PRIVATE\0")


def test_libraries_for_a_newer_glibc_are_named(script, tmp_path):
    _library(tmp_path / "old" / "a.abi3.so", "2.2.5", "2.17")
    _library(tmp_path / "edge" / "b.so.1", "2.28")
    _library(tmp_path / "bcrypt" / "_bcrypt.abi3.so", "2.9", "2.34")
    (tmp_path / "text.py").write_bytes(b"\0GLIBC_2.99\0")
    assert script.newer_glibc_users(tmp_path) == {"bcrypt/_bcrypt.abi3.so": "2.34"}


def test_a_tree_with_such_a_library_fails_the_build(script, tmp_path, monkeypatch):
    monkeypatch.setattr(script.sys, "platform", "linux")
    monkeypatch.setattr(script.subprocess, "run", lambda *a, **k: None)
    _library(tmp_path / "ok.so", "2.17")
    script.check_tree(tmp_path)
    _library(tmp_path / "new.so", "2.39")
    with pytest.raises(SystemExit, match=r"newer than 2\.28:\n  new\.so: glibc 2\.39"):
        script.check_tree(tmp_path)


def test_a_tree_whose_packages_do_not_import_fails_the_build(
    script, tmp_path, monkeypatch
):
    monkeypatch.setattr(script, "NATIVE_MODULES", ("kt_missing_native",))
    (tmp_path / "kohakuterrarium" / "cli").mkdir(parents=True)
    (tmp_path / "kohakuterrarium" / "__init__.py").write_text("")
    (tmp_path / "kohakuterrarium" / "cli" / "__init__.py").write_text("")
    with pytest.raises(subprocess.CalledProcessError):
        script.check_tree(tmp_path)


def test_pip_is_told_which_wheels_to_refuse(script, tmp_path):
    env = script.glibc_pip_env(tmp_path)
    assert env["PYTHONPATH"].split(os.pathsep)[0] == str(tmp_path)
    code = (
        "import _manylinux as m; "
        "print([m.manylinux_compatible(2, n, 'x86_64') for n in (17, 28, 34)])"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True
    )
    assert result.stdout.strip() == "[True, True, False]"


def test_the_installer_asks_for_the_same_glibc(script, repo_root):
    text = (repo_root / "packaging/terminal/install.sh").read_text(encoding="utf-8")
    floor = re.search(r"^MIN_GLIBC=(\S+)", text, re.M)[1]
    assert tuple(int(part) for part in floor.split(".")) == script.GLIBC_FLOOR


@pytest.mark.parametrize("use_zstd", [False, True])
def test_the_archive_holds_the_tree_without_compiled_caches(script, tmp_path, use_zstd):
    if use_zstd:
        zstandard = pytest.importorskip("zstandard")
    package = tmp_path / "root" / "site-packages" / "kt_plain"
    (package / "__pycache__").mkdir(parents=True)
    for name in ("__init__.py", "old.pyc", "__pycache__/__init__.cpython-313.pyc"):
        (package / name).write_text("")
    archive = tmp_path / "out" / "tree.tar"
    script._pack_tarball(tmp_path / "root", archive, use_zstd=use_zstd)
    if use_zstd:
        plain = tmp_path / "plain.tar"
        with archive.open("rb") as packed, plain.open("wb") as unpacked:
            zstandard.ZstdDecompressor().copy_stream(packed, unpacked)
        archive = plain
    with tarfile.open(archive) as tar:
        assert tar.getnames() == [
            "site-packages",
            "site-packages/kt_plain",
            "site-packages/kt_plain/__init__.py",
        ]
