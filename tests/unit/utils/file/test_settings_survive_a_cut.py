"""What KT keeps in small files is whole after a write that did not reach the disk."""

import ctypes
import errno
import os
import threading

import pytest

from kohakuterrarium.llm.media.stored import write_artifact_bytes
from kohakuterrarium.llm.profiles import login_consent, secret_store
from kohakuterrarium.llm.profiles.backends import write_profile_bytes
from kohakuterrarium.mcp_server.registry import WorkspaceRegistry
from kohakuterrarium.packages.locations import read_link, write_link
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.terminal.ktui.settings.remembered import KtuiConfig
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


class _Keychain:
    def set_password(self, *_): ...


def _folder(folder, name):
    WorkspaceRegistry(folder / "folders.json").add(name, folder)


@pytest.mark.skipif(os.name != "nt", reason="elsewhere nobody is in the way")
@pytest.mark.parametrize(
    ("add", "one", "other"),
    [
        (lambda _folder, name: secret_store.put(name, "k"), "openai", "groq"),
        (
            lambda _folder, name: login_consent.allow(name),
            login_consent.CODEX_CLI,
            login_consent.GROK_CLI,
        ),
        (_folder, "one", "other"),
    ],
    ids=["keys", "logins", "folders"],
)
def test_what_is_added_while_the_file_is_held_takes_nothing_out(
    tmp_path, monkeypatch, add, one, other
):
    """Fault: a list that Windows does not let anybody read for a moment counts as
    empty, and what is added to it is all that is left."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(secret_store, "_keyring", _Keychain)
    before = set(tmp_path.rglob("*"))
    add(tmp_path, one)
    (kept,) = [p for p in set(tmp_path.rglob("*.json")) - before if p.is_file()]
    system = ctypes.WinDLL("kernel32")
    system.CreateFileW.restype = ctypes.c_void_p
    held = system.CreateFileW(str(kept), 0x80000000, 0, None, 3, 0, None)
    letting_go = threading.Timer(0.2, lambda: system.CloseHandle(ctypes.c_void_p(held)))
    letting_go.start()
    add(tmp_path, other)
    letting_go.join()
    said = kept.read_text(encoding="utf-8")
    assert f'"{one}"' in said and f'"{other}"' in said


def test_a_link_without_content_is_no_package(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    (config_dir() / "packages").mkdir(exist_ok=True)
    write_link("mine", tmp_path)
    assert read_link("mine") == tmp_path.resolve()
    (config_dir() / "packages" / "mine.link").write_text("")
    assert read_link("mine") is None
