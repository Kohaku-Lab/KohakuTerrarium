"""Workflow: somebody removes KT from a computer, changes their mind, and comes back.

The programs that were downloaded are small files in the places where KT puts them;
everything that looks for them, lists them and deletes them is real.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from kohakuterrarium.cli.commands import COMMANDS, build_parser
from kohakuterrarium.cli.open_in_app import SHELL_RECORD
from kohakuterrarium.cli.uninstall import command as uninstall
from kohakuterrarium.cli.uninstall import services
from kohakuterrarium.computer.desks import note_used
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.at_login.worker import LoginStart, installed
from kohakuterrarium.hosting.installs.shims import apply_plan, build_plan, shim_path
from kohakuterrarium.laboratory.pairing.joined import Joined
from kohakuterrarium.launcher import listing
from kohakuterrarium.machines.joined.places import keep
from kohakuterrarium.terrarium.budding.folder import make_own
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.platform import user_path
from tests.helpers.packages.git_tree import Tree
from tests.helpers.system.login_starts import SYSTEMS, use_system

GIT = shutil.which("git")
MINE = {
    "sessions/talk.kohakutr": "what was said",
    "api_keys.yaml": "openai: not-a-key\n",
    "llm_profiles.yaml": "default: x\n",
    "packages/helpers/kohaku.yaml": "name: helpers\n",
    "browser/kept/chromium/Local State": "signed in",
}
DOWNLOADED = {
    "browser/program/chromium-1200/chrome-linux/chrome": "x" * 2_000_000,
    "browser/program/playwright-1.55-cp313/playwright/__init__.py": "",
    "remote-access/programs/cloudflared-2026": "x",
}


def _lay(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _there(folder: Path, files: dict[str, str]) -> set[str]:
    return {name for name in files if (folder / name).is_file()}


def _delete_now(paths: list[Path], when_empty: list[Path]) -> None:
    for path in paths:
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    for folder in when_empty:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    """A computer with this KT only: no other ``kt``, no Docker."""
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    # this process does not end, which is when Windows lets go of the files
    monkeypatch.setattr(uninstall, "remove_later", _delete_now)
    monkeypatch.setattr(services, "SYSTEMD_UNIT_DIR", tmp_path / "units")
    (tmp_path / "units").mkdir()
    return config_path()


def _kt(*words: str) -> int:
    args = build_parser().parse_args(words)
    return COMMANDS[words[0]](args)


def _with_git(folder: Path) -> str:
    """A PATH with Git, and none of the other programs of the computer."""
    if sys.platform == "win32":
        return str(Path(GIT).parent)
    folder.mkdir()
    (folder / "git").symlink_to(GIT)
    return str(folder)


def _put_commands(python: str) -> Path:
    apply_plan(build_plan(runtime=(python, str(config_path() / "bootstrap"))))
    plan = build_plan()
    user_path.add_to_user_path(plan.target_dir)
    return shim_path(plan, "kt")


@pytest.mark.parametrize("system", sorted(SYSTEMS))
def test_somebody_removes_kt_and_comes_back(
    home, system, monkeypatch, capsys, tmp_path
):
    use_system(monkeypatch, system)
    monkeypatch.setattr(LoginStart, "start", lambda _start: None)
    answers: list[str] = []
    monkeypatch.setattr("builtins.input", lambda _question: answers.pop(0))
    _lay(home, MINE | DOWNLOADED)
    kt = _put_commands(sys.executable)
    ServerStart(home).on([], os.environ)
    # The page paired this computer with another KT, for which it works in the background.
    paired = keep(
        Joined("id", "https://a.example", "studio", "key", "key"), "desk"
    ).start
    paired.make_ready(os.environ)
    monkeypatch.setattr(LoginStart, "running", lambda one: int(one.home == paired.home))
    stopped: list[Path] = []
    monkeypatch.setattr(LoginStart, "stop", lambda one: stopped.append(one.home))
    (tmp_path / "units/kohakuterrarium-host.service").write_text(
        f"[Service]\nExecStart={kt} serve start\n", encoding="utf-8"
    )

    def said() -> str:
        return capsys.readouterr().out

    # The word they try first is for packages; it names the right one.
    assert _kt("uninstall") == 1
    text = said()
    assert "kt self-uninstall" in text and "helpers" in text
    assert _kt("uninstall", "KohakuTerrarium") == 1
    assert "kt self-uninstall" in said()

    # They read what would go and what would stay, and leave it.
    answers.append("n")
    assert _kt("self-uninstall") == 1
    goes, stays = said().split("This stays")
    assert "Chromium" in goes and "2 MB" in goes and "cloudflared" in goes
    assert "at login" in goes and str(kt.parent) in goes and "worker desk" in goes
    assert paired.home not in stopped
    assert str(home) in stays and "--purge" in stays
    assert _there(home, MINE | DOWNLOADED) == set(MINE | DOWNLOADED) and kt.exists()
    assert len(installed(ServerStart)) == 1

    # They go. Only what is theirs is left, and they hear what removes KT itself.
    answers.append("y")
    assert _kt("self-uninstall") == 0
    text = said()
    assert "uninstall kohakuterrarium" in text
    assert "systemctl disable --now 'kohakuterrarium-host.service'" in text
    assert _there(home, MINE | DOWNLOADED) == set(MINE)
    assert not kt.exists() and installed(ServerStart) == []
    assert paired.home in stopped and not paired.order_file.exists()
    assert not user_path.is_on_user_path(kt.parent)

    # They come back, and KT fetches what it needs again. A creature now has a desk.
    _lay(home, DOWNLOADED)
    desk = home / "computer/desks/desk-0123456789abcdef"
    about = json.dumps({"session": "talk", "creature": "c"})
    _lay(home, {"computer/desks/hand/Xlib/__init__.py": "x"})
    _lay(desk, {"desk.json": about, "home/drawing.txt": "of the creature"})
    note_used("linux.direct")

    # Another KT uses the same folder: what is downloaded stays for it, with its commands.
    other = tmp_path / "other/bin"
    _lay(other, {"python": "", "python.exe": ""})
    theirs = _put_commands(str(other / "python"))
    monkeypatch.setenv("PATH", str(theirs.parent))
    assert _kt("self-uninstall", "--yes") == 0
    assert f"{theirs}" in said() and theirs.exists()
    assert user_path.is_on_user_path(theirs.parent)
    assert _there(home, DOWNLOADED) == set(DOWNLOADED)

    # Alone again, the desk of the creature stays until all of it is to go.
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    assert _kt("self-uninstall", "--yes") == 0
    assert "desktops of creatures in it: 1" in said()
    assert (desk / "home/drawing.txt").is_file() and _there(home, DOWNLOADED) == set()

    # Two buds of theirs worked in copies of a project, one of an account; one has work.
    monkeypatch.setenv("PATH", _with_git(tmp_path / "git"))
    project = Tree(tmp_path / "project")
    project.commit(**{"a.txt": "one\n"})
    done = make_own(str(project.root), home / "users/1/buds", "done")
    busy = make_own(str(project.root), home / "buds", "busy")
    work = Path(busy.root) / "new.txt"
    work.write_text("not committed", encoding="utf-8")
    link = Path.home() / ".kt-link"
    _lay(link, {"one.json": "{}"})
    assert _kt("self-uninstall", "--purge", "--yes") == 0
    goes, stays = said().split("This stays")
    assert busy.root in stays and busy.branch in stays and done.root not in stays
    assert [one for one in home.rglob("new.txt")] == [work] and not link.exists()
    assert [one.name for one in home.iterdir()] == ["buds"]
    branches = project.git("branch", "--format=%(refname:short)").split()
    assert branches == [busy.branch, "main"]

    # They take it over, and nothing is left, in the project neither.
    work.unlink()
    assert _kt("self-uninstall", "--purge", "--yes") == 0
    assert not home.exists()
    assert project.git("branch", "--format=%(refname:short)") == "main"


@pytest.mark.parametrize("of", ["its Python", "a Mac's environment"])
def test_a_kt_that_is_open_in_a_terminal_goes_on_and_is_named(
    home, tmp_path, capsys, monkeypatch, of
):
    kt, python = tmp_path / "kt", sys.executable
    if of != "its Python":
        # The framework Python of a Mac runs under the name of its app, which every
        # environment made from it shares.
        if sys.platform == "win32":
            pytest.skip("no such Python here")
        app = tmp_path / "framework/Python.app/Contents/MacOS/Python"
        app.parent.mkdir(parents=True)
        app.symlink_to(python)
        kt, python = tmp_path / "venv/bin/kt", str(app)
        kt.parent.mkdir(parents=True)
        monkeypatch.setattr(sys, "executable", str(kt.with_name("python")))
    kt.write_text("print(flush=True); input()", encoding="utf-8")
    pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE}
    with subprocess.Popen([python, str(kt), "run"], **pipes) as running:
        running.stdout.readline()
        assert _kt("self-uninstall", "--yes") == 0
        assert str(running.pid) in capsys.readouterr().out
        assert running.poll() is None
        running.communicate(b"\n")


@pytest.fixture
def runtime(home, monkeypatch) -> Path:
    """This KT as the one-line install puts it into the folder of KT."""
    folder = home / "runtime"
    _lay(
        folder,
        {
            "terminal/python/bin/python3": "",
            "terminal/bootstrap/x": "",
            "versions/3.0.0/manifest.json": "{}",
            "active": "3.0.0",
            "live.kvault": "what ran",
        },
    )
    monkeypatch.setenv("KT_PYTHON", str(folder / "terminal/python/bin/python3"))
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(folder / "terminal/bootstrap"))
    monkeypatch.setattr("kohakuterrarium.cli.uninstall.own.is_launcher_install", _yes)
    monkeypatch.setattr(uninstall, "is_launcher_install", _yes)
    return folder


def _yes() -> bool:
    return True


def test_the_one_line_install_goes_whole_and_keeps_what_ran(home, runtime, capsys):
    _lay(home, MINE)
    kt = _put_commands(str(runtime / "terminal/python/bin/python3"))
    assert _kt("self-uninstall", "--yes") == 0
    assert "KohakuTerrarium is removed." in capsys.readouterr().out
    assert [path.name for path in runtime.iterdir()] == ["live.kvault"]
    assert _there(home, MINE) == set(MINE) and not kt.exists()


def test_the_terminal_install_leaves_the_app_beside_it(
    home, runtime, tmp_path, login_registry
):
    """``winget uninstall KohakuLab.kt`` runs this very command."""
    _lay(home, DOWNLOADED)
    kt = _put_commands(str(runtime / "terminal/python/bin/python3"))
    app = tmp_path / "app/kohakuterrarium.exe"
    _lay(app.parent, {app.name: ""})
    record = json.dumps({"exe": str(app)})
    _lay(home, {SHELL_RECORD: record})
    login_registry.keys[listing.KEY] = {}
    assert _kt("self-uninstall", "--yes") == 0
    assert not kt.exists() and not (runtime / "terminal").exists()
    assert login_registry.keys.get(listing.KEY) is None
    assert (runtime / "versions/3.0.0/manifest.json").is_file()
    assert (runtime / "active").is_file()
    assert _there(home, DOWNLOADED) == set(DOWNLOADED)


def test_the_app_leaves_the_one_line_install_beside_it(
    home, runtime, tmp_path, monkeypatch
):
    """They share the releases; the uninstaller of the app runs this very command."""
    _lay(home, DOWNLOADED)
    kt = _put_commands(str(runtime / "terminal/python/bin/python3"))
    app = tmp_path / "app"
    _lay(app, {"python/python.exe": "", "bootstrap/x": ""})
    monkeypatch.setenv("KT_PYTHON", str(app / "python/python.exe"))
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(app / "bootstrap"))
    assert _kt("self-uninstall", "--yes") == 0
    assert kt.exists() and (runtime / "versions/3.0.0/manifest.json").is_file()
    assert _there(home, DOWNLOADED) == set(DOWNLOADED)


@pytest.mark.skipif(sys.platform != "win32", reason="the browser of Windows")
def test_the_app_takes_its_cache_and_leaves_what_was_not_sent(
    home, runtime, tmp_path, monkeypatch
):
    """Both uninstallers of Windows run this command."""
    shutil.rmtree(runtime / "terminal")
    app = tmp_path / "app"
    _lay(app, {"python/python.exe": "", "bootstrap/x": ""})
    monkeypatch.setenv("KT_PYTHON", str(app / "python/python.exe"))
    monkeypatch.setenv("KT_BOOTSTRAP_DIR", str(app / "bootstrap"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    unsent = {
        "Default/Local Storage/leveldb/1.log": "a letter that was not sent",
        "Default/IndexedDB/kt.leveldb/1.log": "a recording",
    }
    cached = {"Local State": "{}", "ShaderCache/1": "x", "Default/Cache/1": "x"}
    window = tmp_path / "local/com.kohaku.terrarium/EBWebView"
    places = {"com.kohaku.terrarium/.window-state.json": "{}"}
    _lay(home, MINE)
    _lay(window, unsent | cached)
    _lay(tmp_path / "roaming", places)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    _lay(tmp_path / "temp", {"kt-desktop-1-a-2.json": "{}", "of-others.json": "{}"})
    assert _kt("self-uninstall", "--yes") == 0
    assert _there(window, unsent | cached) == set(unsent)
    assert [path.name for path in (tmp_path / "temp").iterdir()] == ["of-others.json"]
    assert _there(tmp_path / "roaming", places) == set(places)
    assert _kt("self-uninstall", "--purge", "--yes") == 0
    assert not window.parent.exists() and _there(tmp_path / "roaming", places) == set()
