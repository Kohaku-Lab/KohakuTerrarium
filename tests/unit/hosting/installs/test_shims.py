"""``kt shims``: the commands a terminal finds, of every kind of install.

The wrappers of this system are written and run for real, with a stand-in launcher.
"""

import json
import os
import platform
import subprocess
import sys

import pytest

from kohakuterrarium.cli.install import shims as command
from kohakuterrarium.hosting.installs import shims

NAMES = ("kt", "kt-ui", "kt-cli", "kt-tui", "kt-link")
OLD = ("C:/Old/python.exe", "C:/Old/bootstrap")
NEW = ("C:/New/python.exe", "C:/New/bootstrap")
MINE = "a user's own command\n"
SYSTEM = platform.system()


@pytest.fixture
def bin_dir(tmp_path, monkeypatch):
    """The folder of the commands; ``use`` says which install is running."""
    build = shims.build_plan

    def use(**install):
        fixed = {"system": "Windows", "bundle": False, "path_env": str(folder)}
        plan = build(target_dir=folder, **fixed | install)
        for module in (shims, command):
            monkeypatch.setattr(module, "build_plan", lambda **_options: plan)
        return plan

    folder = tmp_path / "bin"
    folder.mkdir()
    use.folder = folder
    use.names = lambda: sorted(path.name for path in folder.iterdir())
    return use


def test_a_python_install_links_the_scripts_it_has(bin_dir, tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("kt", "kt-ui"):
        (scripts / name).write_text("#!/bin/sh\n")
    install = {"scripts_dir": scripts, "executable": str(scripts / "python")}
    plan = bin_dir(system="Linux", **install)
    actions = {item.name: item.action for item in plan.items}
    assert {name for name, action in actions.items() if action == "symlink"} == {
        "kt",
        "kt-ui",
    }
    assert plan.on_path and not bin_dir(system="Linux", path_env="", **install).on_path
    # On Windows pipx does it.
    plan = bin_dir(system="Windows", **install)
    assert plan.items == [] and "pipx" in plan.note
    assert shims.refresh_installed_shims() == []


@pytest.mark.skipif(os.name != "posix", reason="links")
def test_links_are_set_once_and_taken_out_again(bin_dir, tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in NAMES:
        (scripts / name).write_text("#!/bin/sh\n")
    # As in a virtual environment, whose interpreter is a link.
    (scripts / "python").symlink_to(sys.executable)
    plan = bin_dir(system="Linux", executable=str(scripts / "python"))
    assert "not installed" in command.shims_summary()
    for _again in range(2):
        shims.apply_plan(plan)
        assert bin_dir.names() == sorted(NAMES)
    assert "on PATH" in command.shims_summary()
    command.shims_uninstall()
    assert bin_dir.names() == []


@pytest.mark.parametrize("system", ["Windows", "Linux", "Darwin"])
@pytest.mark.parametrize("runtime", [None, NEW])
def test_an_app_gets_a_wrapper_for_every_command(bin_dir, system, runtime):
    # The interpreter an app ships wins over its own program.
    plan = bin_dir(system=system, bundle=True, executable="/A/KT", runtime=runtime)
    shims.apply_plan(plan)
    ending = ".cmd" if system == "Windows" else ""
    assert bin_dir.names() == sorted(f"{name}{ending}" for name in NAMES)
    program = f'"{NEW[0]}" -P -m kohakuterrarium.launcher' if runtime else '"/A/KT"'
    for name, word in zip(NAMES, ("", "ui ", "cli ", "tui ")):
        path = bin_dir.folder / f"{name}{ending}"
        rest = "%*" if system == "Windows" else '"$@"'
        assert f"{program} {word}{rest}" in path.read_text(encoding="utf-8")
        assert shims.is_ours(path)


def test_a_command_of_the_user_is_never_touched(bin_dir):
    own = bin_dir.folder / "kt"
    own.write_text(MINE, encoding="utf-8")
    plan = bin_dir(system="Linux", bundle=True, executable="/A/KT")
    said = shims.apply_plan(plan)
    assert any(str(own) in line and "stays" in line for line in said)
    shims.refresh_installed_shims()
    command.shims_uninstall()
    assert bin_dir.names() == ["kt"] and own.read_text(encoding="utf-8") == MINE


class TestRefresh:
    """At a start the commands an older install wrote are written for this one."""

    @pytest.fixture
    def kt(self, bin_dir):
        shims.apply_plan(bin_dir(runtime=OLD))
        bin_dir(runtime=NEW)
        return bin_dir.folder / "kt.cmd"

    def test_the_commands_of_an_older_install_follow_this_one(self, kt):
        assert OLD[0] in kt.read_text(encoding="utf-8")
        assert len(shims.refresh_installed_shims()) == len(NAMES)
        text = kt.read_text(encoding="utf-8")
        assert NEW[0] in text and "C:/Old" not in text
        written = kt.stat().st_mtime_ns
        assert shims.refresh_installed_shims() == []
        assert kt.stat().st_mtime_ns == written

    def test_those_of_another_install_that_works_stay_its_own(
        self, kt, bin_dir, tmp_path
    ):
        other = tmp_path / "terminal" / "python.exe"
        other.parent.mkdir()
        other.touch()
        shims.apply_plan(bin_dir(runtime=(str(other), "C:/Terminal/bootstrap")))
        bin_dir(runtime=NEW)
        assert shims.refresh_installed_shims() == []
        assert str(other) in kt.read_text(encoding="utf-8")
        other.unlink()
        assert len(shims.refresh_installed_shims()) == len(NAMES)

    def test_a_command_nobody_installed_is_not_created(self, bin_dir):
        bin_dir(runtime=NEW)
        assert shims.refresh_installed_shims() == [] and bin_dir.names() == []


def test_paths_as_the_shell_writes_them_become_plain_ones(bin_dir):
    runtime = ("\\\\?\\C:\\Kt\\python.exe", "\\\\?\\UNC\\host\\share\\bootstrap")
    shims.apply_plan(bin_dir(runtime=runtime))
    text = (bin_dir.folder / "kt.cmd").read_text(encoding="utf-8")
    assert '"C:\\Kt\\python.exe" -P -m' in text
    assert 'set "PYTHONPATH=\\\\host\\share\\bootstrap"' in text


@pytest.mark.parametrize(
    ("python", "bootstrap", "found"),
    [(None, None, None), ("p", None, None), ("p", "b", ("p", "b"))],
)
def test_the_environment_says_whether_the_app_ships_python(
    monkeypatch, python, bootstrap, found
):
    for name, value in (("KT_PYTHON", python), ("KT_BOOTSTRAP_DIR", bootstrap)):
        monkeypatch.setenv(name, value or "")
    assert shims.bundled_runtime() == found


def _stand_in_launcher(bootstrap, code: str) -> str:
    """A launcher in the folder ``bootstrap`` that runs ``code``."""
    package = bootstrap / "kohakuterrarium" / "launcher"
    package.mkdir(parents=True)
    for folder in (package, package.parent):
        (folder / "__init__.py").touch()
    (package / "__main__.py").write_text(code, encoding="utf-8")
    return str(bootstrap)


def test_a_command_that_is_open_while_it_is_written_anew_ends_as_ever(
    bin_dir, tmp_path
):
    """An installer runs beside it. ``cmd`` reads on in the file at the place it was."""
    code = "print(1, flush=True); input(); raise SystemExit(7)"
    old, new = (
        (sys.executable, _stand_in_launcher(tmp_path / name, code))
        for name in ("a", "a much longer folder")
    )
    plan = bin_dir(system=SYSTEM, runtime=old)
    shims.apply_plan(plan)
    kt = shims.shim_path(plan, "kt")
    with subprocess.Popen(
        [str(kt)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=SYSTEM == "Windows",
    ) as program:
        assert program.stdout.readline().strip() == b"1"
        shims.apply_plan(bin_dir(system=SYSTEM, runtime=new))
        assert new[1] in kt.read_text(encoding="utf-8")
        assert program.communicate(b"\n", timeout=60)[1] == b""
    assert program.returncode == 7


def test_a_wrapper_hands_on_the_words_the_environment_and_the_exit_code(
    bin_dir, tmp_path
):
    bootstrap = _stand_in_launcher(
        tmp_path / "bootstrap",
        "import json, os, sys\n"
        "print(json.dumps([sys.argv[1:], os.environ['PYTHONPATH'],"
        " os.environ['PYTHONNOUSERSITE']]))\n"
        "raise SystemExit(7)\n",
    )
    plan = bin_dir(system=SYSTEM, runtime=(sys.executable, bootstrap))
    shims.apply_plan(plan)
    done = subprocess.run(
        [str(shims.shim_path(plan, "kt-cli")), "run", "--flag", "two words"],
        capture_output=True,
        text=True,
        timeout=60,
        shell=SYSTEM == "Windows",
    )
    words, path, no_user_site = json.loads(done.stdout.splitlines()[-1])
    assert words == ["cli", "run", "--flag", "two words"]
    assert (path, no_user_site, done.returncode) == (bootstrap, "1", 7)
