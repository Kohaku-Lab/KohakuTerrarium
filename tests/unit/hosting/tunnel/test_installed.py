import os

import pytest

from kohakuterrarium.hosting.tunnel import installed

from tests.helpers.network.fake_tunnel_programs import launcher


@pytest.fixture(autouse=True)
def _nothing_kept(monkeypatch):
    monkeypatch.setattr(installed, "_answers", {})


def test_only_absolute_folders_of_the_path_count(tmp_path, monkeypatch):
    program = launcher(tmp_path / "here", "ngrok")
    monkeypatch.chdir(program.parent)
    monkeypatch.setenv("PATH", os.pathsep.join([".", ""]))
    assert installed.installed_program("ngrok") is None
    monkeypatch.setenv("PATH", os.pathsep.join([".", str(program.parent)]))
    assert os.path.samefile(installed.installed_program("ngrok"), program)


def test_an_answer_is_kept_for_a_while_but_a_removed_program_is_noticed(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("PATH", str(tmp_path / "programs"))
    assert installed.installed_program("ngrok") is None
    program = launcher(tmp_path, "ngrok")
    assert installed.installed_program("ngrok") is None
    monkeypatch.setattr(installed, "_KEPT_SECONDS", 0)
    assert installed.installed_program("ngrok") is not None
    monkeypatch.setattr(installed, "_KEPT_SECONDS", 60)
    program.unlink()
    assert installed.installed_program("ngrok") is None
