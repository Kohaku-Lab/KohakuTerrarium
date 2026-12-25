"""Unit tests for ``scripts/build_release_tree.py``."""

import importlib.util
import os
import re
import subprocess
import sys

import pytest

from kohakuterrarium.launcher.downloader import extract_tarball
from kohakuterrarium.launcher.tree_ops import LIMITED_ACCOUNTS
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION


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


def test_a_release_says_which_sessions_and_accounts_it_reads(script, repo_root):
    assert script.session_format(repo_root / "src") == FORMAT_VERSION
    assert script.account_format(repo_root / "src") >= LIMITED_ACCOUNTS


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
def test_a_release_out_of_its_archive_compiles_nothing(script, tmp_path, use_zstd):
    """Python compiles a module again when the time of its source is another one."""
    if use_zstd:
        pytest.importorskip("zstandard")
    package = tmp_path / "root" / "site-packages" / "kt_plain"
    package.mkdir(parents=True)
    source = package / "__init__.py"
    source.write_text("VALUE = 42\n", encoding="utf-8")
    os.utime(source, (1_700_000_001.7, 1_700_000_001.7))
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    subprocess.run([sys.executable, "-m", "compileall", "-q", package], check=True)
    archive = tmp_path / f"tree.tar.{'zst' if use_zstd else 'gz'}"
    script._pack_tarball(tmp_path / "root", archive, use_zstd=use_zstd)
    extract_tarball(archive, tmp_path / "unpacked")

    site = tmp_path / "unpacked" / "site-packages"
    done = subprocess.run(
        [sys.executable, "-v", "-c", "import kt_plain; print(kt_plain.VALUE)"],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == "42"
    assert not re.search(r"wrote .*kt_plain", done.stderr)
    assert len(list(site.rglob("*.pyc"))) == 1
