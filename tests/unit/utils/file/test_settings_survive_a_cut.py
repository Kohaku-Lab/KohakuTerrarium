"""What KT keeps in small files is whole after a write that did not reach the disk."""

import errno
import os

import pytest

from kohakuterrarium.builtins.ktui.config import KtuiConfig
from kohakuterrarium.llm.profiles import secret_store
from kohakuterrarium.llm.profiles.backends import write_profile_bytes
from kohakuterrarium.packages.locations import read_link, write_link
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.store.records.artifacts import write_artifact_bytes
from kohakuterrarium.terrarium.spawn.settings import save_settings
from kohakuterrarium.utils.config_dir import config_dir


def _paths(folder, value):
    PathList(folder / "file").add(value, folder / "file")


WRITERS = {
    "models": lambda folder, v: write_profile_bytes(folder / "file", v.encode()),
    "picture": lambda folder, v: write_artifact_bytes(folder, "file", v.encode()),
    "ktui": lambda folder, v: KtuiConfig(theme=v).save(folder / "file"),
    "sessions": _paths,
    "spawn": lambda _folder, v: save_settings({"first": len(v)}),
    "secrets": lambda _folder, v: secret_store.set_configured_mode(
        secret_store.MODES[v != "old"]
    ),
}


def _content(folder):
    files = [path for path in folder.rglob("*") if path.is_file()]
    files = [path for path in files if path.suffix != ".log"]
    return {path: path.read_bytes() for path in files}


@pytest.mark.parametrize("what", WRITERS)
def test_the_file_before_stays(tmp_path, monkeypatch, what):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    WRITERS[what](tmp_path, "old")
    before = _content(tmp_path)
    assert before

    def full(_handle):
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", full)
        try:
            WRITERS[what](tmp_path, "newer")
        except OSError:
            # Some of them tell in another way.
            pass
    assert _content(tmp_path) == before
    WRITERS[what](tmp_path, "newer")
    assert _content(tmp_path) != before


def test_a_link_without_content_is_no_package(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    (config_dir() / "packages").mkdir(exist_ok=True)
    write_link("mine", tmp_path)
    assert read_link("mine") == tmp_path.resolve()
    (config_dir() / "packages" / "mine.link").write_text("")
    assert read_link("mine") is None
