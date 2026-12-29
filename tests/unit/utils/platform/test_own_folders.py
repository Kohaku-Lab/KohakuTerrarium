"""``utils/platform/own_folders.py``: where the user keeps their things, also when moved."""

import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

from kohakuterrarium.utils.platform import own_folders as module
from kohakuterrarium.utils.platform.own_folders import own_folders


def _made(*folders: Path) -> list[str]:
    for one in folders:
        one.mkdir(parents=True)
    return [str(one) for one in folders]


def test_on_linux_they_are_where_the_desktop_says(tmp_path, monkeypatch):
    home, config = tmp_path / "home", tmp_path / "config"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.delenv("EXTERNAL_STORAGE", raising=False)
    papers, loads = _made(home / "Papiere", tmp_path / "disk" / "loads")
    usual, _config = _made(home / "Downloads", config)
    assert own_folders() == [usual]
    (config / "user-dirs.dirs").write_text(
        '# told by the desktop\nXDG_DOCUMENTS_DIR="$HOME/Papiere"\n'
        f'XDG_DOWNLOAD_DIR="{loads}"\nXDG_DESKTOP_DIR="$HOME"\n',
        "utf-8",
    )
    assert [Path(one) for one in own_folders()] == [Path(papers), Path(loads)]


def test_on_windows_they_are_where_the_registry_says(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("KT_TEST_CLOUD", str(tmp_path / "cloud"))
    papers, desktop, loads, plain = _made(
        tmp_path / "cloud" / "Papers",
        tmp_path / "cloud" / "Desktop",
        home / "Downloads",
        home / "Documents",
    )
    # As one that a cloud took over: with a variable, and Downloads not named at all.
    told = {"Personal": "${KT_TEST_CLOUD}/Papers", "Desktop": desktop}
    told["USERPROFILE"] = str(home)

    def value(_key, name):
        if name not in told:
            raise FileNotFoundError(name)
        return told[name], 2

    registry = SimpleNamespace(
        HKEY_CURRENT_USER=0, OpenKey=lambda *_: nullcontext(), QueryValueEx=value
    )
    monkeypatch.setattr(module, "winreg", registry, raising=False)
    found = [Path(one) for one in own_folders()]
    assert found == [Path(papers), Path(loads), Path(desktop)]
    # A KT that was started with another home stays out of those of the user.
    told["USERPROFILE"] = str(tmp_path / "of the user")
    assert [Path(one) for one in own_folders()] == [Path(plain), Path(loads)]
