"""The programs an Android app brings along, and the folder its creatures work in."""

import json
import stat
import sys
from pathlib import Path

import pytest

from kohakuterrarium.utils.platform import mobile_sandbox

APPLETS = ("sh", "bash", "busybox", "grep", "find", "sed", "awk", "curl")


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    for name in ("PROFILE", "SANDBOX_BIN_DIR", "SANDBOX_ASSETS_DIR", "SANDBOX_ABI"):
        monkeypatch.delenv(f"KT_{name}", raising=False)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    return tmp_path / "config"


@pytest.mark.parametrize(
    "value, mobile",
    [(None, False), ("desktop", False), ("mobile", True), (" Mobile ", True)],
)
def test_the_profile_decides_where_a_creature_works(
    monkeypatch, tmp_path, config, value, mobile
):
    monkeypatch.chdir(tmp_path)
    if value:
        monkeypatch.setenv("KT_PROFILE", value)
    assert mobile_sandbox.is_mobile_profile() is mobile
    folder = mobile_sandbox.default_workdir()
    assert folder == (config / "work" if mobile else tmp_path.resolve())
    assert folder.is_dir()


@pytest.mark.parametrize("trouble", ["no config folder", "a file in its place"])
def test_a_mobile_app_without_a_folder_of_its_own(
    monkeypatch, tmp_path, config, trouble
):
    monkeypatch.setenv("KT_PROFILE", "mobile")
    monkeypatch.chdir(tmp_path)
    if trouble == "no config folder":
        monkeypatch.delenv("KT_CONFIG_DIR")
    else:
        config.write_text("in the way")
    assert mobile_sandbox.default_workdir() == tmp_path.resolve()


def test_the_folder_of_the_programs(monkeypatch, tmp_path, config):
    assert mobile_sandbox.sandbox_bin_dir() is None
    (config / "bin").mkdir(parents=True)
    assert mobile_sandbox.sandbox_bin_dir() == config / "bin"
    monkeypatch.setenv("KT_SANDBOX_BIN_DIR", str(tmp_path / "missing"))
    assert mobile_sandbox.sandbox_bin_dir() is None
    monkeypatch.setenv("KT_SANDBOX_BIN_DIR", str(tmp_path))
    assert mobile_sandbox.sandbox_bin_dir() == tmp_path


def test_every_command_is_the_one_program(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SANDBOX_BIN_DIR", str(tmp_path))
    assert mobile_sandbox.sandbox_binary("sh") is None
    assert mobile_sandbox.bundled_sh_command("echo hi") is None
    # Android runs only what lies under the name of a library
    for name in ("busybox", "libbusybox.so"):
        (tmp_path / name).write_bytes(b"program")
        found = {mobile_sandbox.sandbox_binary(applet) for applet in APPLETS}
        assert found == {tmp_path / name} == {mobile_sandbox.bundled_sh_exe()}
    assert mobile_sandbox.sandbox_binary("notarealtool") is None
    assert mobile_sandbox.bundled_sh_command("echo hi") == [
        *("busybox", "sh", "-c", "echo hi")
    ]


def _assets(root, files, **manifest):
    root.mkdir()
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name in files:
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text(name)


@pytest.mark.parametrize(
    "files, manifest, env, asked, taken",
    [
        (["busybox", "rg"], {}, None, None, "busybox"),
        (["arm/busybox", "x86/busybox"], {}, "arm", None, "arm/busybox"),
        (["arm/busybox", "x86/busybox"], {}, "x86", "arm", "arm/busybox"),
        (["v7/busybox"], {"abis": ["arm", "v7"]}, None, None, "v7/busybox"),
        # one of the promised programs is missing
        (["busybox"], {"binaries": ["busybox", "more"]}, None, None, None),
        (["busybox"], {"binaries": []}, None, None, None),
    ],
)
def test_the_programs_are_unpacked_for_this_processor(
    monkeypatch, tmp_path, config, files, manifest, env, asked, taken
):
    flat = [name for name in files if "/" not in name]
    _assets(tmp_path / "assets", files, **{"binaries": flat or ["busybox"], **manifest})
    monkeypatch.setenv("KT_SANDBOX_ASSETS_DIR", str(tmp_path / "assets"))
    if env:
        monkeypatch.setenv("KT_SANDBOX_ABI", env)
    folder = mobile_sandbox.ensure_extracted(abi=asked)
    if taken is None:
        assert folder is None
        return
    assert folder == config / "bin"
    program = folder / "busybox"
    assert program.read_text() == taken
    if sys.platform != "win32":
        assert program.stat().st_mode & stat.S_IXUSR
        program.write_text("already there")
        assert mobile_sandbox.ensure_extracted(abi=asked) == folder
        assert program.read_text() == "already there"


def test_nothing_to_unpack(monkeypatch, tmp_path):
    assert mobile_sandbox.ensure_extracted() is None
    (tmp_path / "manifest.json").write_text("not { json")
    monkeypatch.setenv("KT_SANDBOX_ASSETS_DIR", str(tmp_path))
    assert mobile_sandbox.ensure_extracted() is None
