"""The files of phones: the prepared one and its copies."""

import pytest

from kohakuterrarium.computer.android.phone.files import BASE, SAVED, About, PhoneFiles
from kohakuterrarium.computer.android.sdk.packages import Host


@pytest.fixture
def files(tmp_path):
    files = PhoneFiles(tmp_path / "phones")
    files.make_base(Host("windows", "x64"))
    base = files.path(BASE)
    (base / SAVED).mkdir(parents=True)
    for part in ("hardware-qemu.ini", f"{SAVED}/hardware.ini"):
        (base / part).write_text(f"avd.name = {BASE}\npath = {base}\\disk.img\n")
    (base / "disk.img").write_bytes(BASE.encode() + b"\0" * 1000)
    (base / "multiinstance.lock").touch()
    files.write_about(BASE, About(drawing="host"))
    return files


def test_the_system_fits_the_processor(tmp_path):
    files = PhoneFiles(tmp_path)
    for processor, kind in (("x64", "x86_64"), ("aarch64", "arm64-v8a")):
        files.make_base(Host("macosx", processor))
        config = (files.path(BASE) / "config.ini").read_text("utf-8")
        assert f"abi.type={kind}\n" in config
        assert f"system-images/android-36/default/{kind}/\n" in config
        assert "hw.audioInput=no\n" in config


def test_a_copy_has_its_own_name_everywhere(files):
    files.copy_base("one")
    copy = files.path("one")
    for part in ("config.ini", "hardware-qemu.ini", f"{SAVED}/hardware.ini"):
        text = (copy / part).read_text("utf-8")
        assert "one" in text and BASE not in text
    assert (copy / "disk.img").read_bytes().startswith(BASE.encode())
    assert not (copy / "multiinstance.lock").exists()
    assert str(copy) in (files.folder / "one.ini").read_text("utf-8")
    assert files.about("one") == About()


def test_the_prepared_phone_is_nobodys(files):
    files.copy_base("one")
    files.write_about("one", About("s1", "alice", "host"))
    assert files.names() == ["one"]
    assert files.about("one").creature == "alice"
    assert files.size("one") > 1000 and files.made("one") > 0


def test_a_half_copied_phone_does_not_count_and_is_copied_again(files):
    (files.path("one")).mkdir()
    (files.path("one") / "disk.img").write_bytes(b"half")
    assert not files.exists("one") and files.names() == []
    files.copy_base("one")
    assert len((files.path("one") / "disk.img").read_bytes()) > 1000


def test_removing_takes_the_log_too(files):
    files.copy_base("one")
    for name in ("one", BASE):
        (files.folder / f"{name}.log").touch()
    files.remove("one")
    assert not list(files.folder.glob("one*"))
    assert files.exists(BASE) and (files.folder / f"{BASE}.log").exists()
    files.remove("one")
