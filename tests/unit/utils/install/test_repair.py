"""The one command that repairs a KT, for each way it can have been installed."""

import json
import sys

import pytest

from kohakuterrarium.utils.install import kind, trouble
from kohakuterrarium.utils.install.trouble import explained, install_lines

PIP = "{python} -m pip install"


@pytest.fixture
def installed(site_folder, tmp_path, monkeypatch):
    """KT 9.0 from an index in an environment that has pip."""
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "env"))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "python"))
    monkeypatch.setitem(sys.modules, "pip", sys)
    monkeypatch.setattr(kind, "is_launcher_install", lambda: False)
    (tmp_path / "env").mkdir()
    return site_folder


def _command() -> str:
    python = kind.as_typed(sys.executable)
    return install_lines()[-1].strip().replace(python, "{python}")


@pytest.mark.parametrize(
    "needs, command",
    [
        ("kt-gone", f"{PIP} kohakuterrarium==9.0"),
        ("kt-short", f"{PIP} --force-reinstall --no-deps kt-short==1.0"),
        (
            "kt-short; and kt-gone",
            f"{PIP} --force-reinstall kohakuterrarium==9.0",
        ),
    ],
)
def test_pip_lays_again_only_what_is_broken(installed, needs, command):
    installed.lay("kohakuterrarium", "9.0", needs)
    installed.lay("kt-short", code=99)
    assert _command() == command


@pytest.mark.parametrize(
    "source, asked",
    [
        ({"url": "https://a.b/kt.whl"}, '"kohakuterrarium @ https://a.b/kt.whl"'),
        (
            {"url": "https://a.b/kt", "vcs_info": {"vcs": "git", "commit_id": "c0"}},
            '"kohakuterrarium @ git+https://a.b/kt@c0"',
        ),
        ({"url": "{folder}", "dir_info": {"editable": True}}, '-e "{folder}"'),
    ],
    ids=["file", "git", "checkout"],
)
def test_a_kt_that_is_not_from_the_index_comes_from_its_source(
    installed, tmp_path, source, asked
):
    installed.lay("kohakuterrarium", "9.0", "kt-gone")
    if source["url"] == "{folder}":
        source = {**source, "url": tmp_path.as_uri()}
        asked = asked.format(folder=tmp_path)
    origin = installed.path("kohakuterrarium-9.0.dist-info/direct_url.json")
    origin.write_text(json.dumps(source), encoding="utf-8")
    assert _command() == f"{PIP} {asked}"


@pytest.mark.parametrize(
    "mark, command",
    [
        ("uv-receipt.toml", "uv tool upgrade --reinstall kohakuterrarium"),
        ("pipx_metadata.json", "pipx reinstall kohakuterrarium"),
    ],
)
def test_a_tool_is_repaired_by_what_installed_it(installed, mark, command):
    installed.lay("kohakuterrarium", "9.0", "kt-gone")
    (kind.Path(sys.prefix) / mark).write_text("")
    assert _command() == command


def test_an_app_without_a_command_is_installed_again(installed, monkeypatch):
    installed.lay("kohakuterrarium", "9.0", "kt-gone")
    monkeypatch.setattr(kind, "is_launcher_install", lambda: True)
    monkeypatch.setattr(kind.shutil, "which", lambda name: None)
    assert trouble.SITE in _command()


def _error(code: str) -> Exception:
    try:
        exec(code, {})
    except Exception as error:
        return error
    raise AssertionError(code)


def test_a_fault_in_the_code_stays_one(installed):
    installed.lay("kohakuterrarium", "9.0")
    assert explained(_error("import kt_is_nowhere")) == []
    # not while something was loaded: a broken install is not the reason
    (installed.folder / "kohakuterrarium-9.0.dist-info/METADATA").write_text(
        "Name: kohakuterrarium\nVersion: 9.0\nRequires-Dist: kt-gone\n"
    )
    assert explained(_error("import kt_is_nowhere")) != []
    assert explained(_error("{}['x']")) == []
