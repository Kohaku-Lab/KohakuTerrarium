"""Unit tests for :mod:`kohakuterrarium.utils.config_dir`.

The whole module is two functions; both must hit 100% with real
filesystem effects observed (directory creation is the only side
effect, so the test asserts the directory exists after each call).
"""

import pytest

from kohakuterrarium.core.config.words import translated
from kohakuterrarium.errors import NoHomeError
from kohakuterrarium.utils.config_dir import (
    config_dir,
    config_path,
    config_subdir,
    saved_sessions_dir,
    speaks_from,
    to_run,
)


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch, tmp_path):
    # Re-home both the env var and the literal ``~`` so neither path
    # touches the real user home.
    monkeypatch.delenv("KT_CONFIG_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    yield


@pytest.mark.parametrize("own", ["", "{tmp}/own", "{uri}/own", "~/own", "own"])
def test_the_config_directory(tmp_path, monkeypatch, own):
    monkeypatch.chdir(tmp_path)
    text = own.format(tmp=tmp_path, uri=tmp_path.resolve().as_uri())
    monkeypatch.setenv("KT_CONFIG_DIR", text)
    folder = tmp_path / ("own" if own else ".kohakuterrarium")
    assert config_path() == folder
    assert not folder.exists(), "naming it does not make it"
    assert config_dir() == config_subdir() == config_dir() == folder
    assert config_subdir("a", "b") == folder / "a" / "b"
    assert (folder / "a" / "b").is_dir()
    assert [path.name for path in tmp_path.iterdir()] == [folder.name]


@pytest.mark.parametrize("below", ["", "deeper/still"])
def test_a_file_in_the_place_of_the_folder_is_told(tmp_path, monkeypatch, below):
    file = tmp_path / "taken"
    file.write_text("a letter", encoding="utf-8")
    monkeypatch.setenv("KT_CONFIG_DIR", str(file / below))
    with pytest.raises(NoHomeError, match="is a file and no folder") as refused:
        config_dir()
    assert str(file) in str(refused.value)
    assert translated(str(refused.value), "de") != str(refused.value)
    assert file.read_text(encoding="utf-8") == "a letter"


def test_saved_sessions_lie_in_the_config_directory_unless_named(tmp_path, monkeypatch):
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    assert saved_sessions_dir() == tmp_path / ".kohakuterrarium" / "sessions"
    for named in (str(tmp_path / "s"), (tmp_path / "s").as_uri()):
        monkeypatch.setenv("KT_SESSION_DIR", named)
        assert saved_sessions_dir() == tmp_path / "s"


@pytest.mark.parametrize(
    "place, own, usual",
    [
        ("terminal", "'kt login x --home-dir {home}'", "'kt login x'"),
        ("server", "'kt login x --home-dir FOLDER' (For FOLDER", "'kt login x'"),
        ("worker", "'kt login x'", "'kt login x'"),
    ],
)
def test_a_command_in_a_message(tmp_path, monkeypatch, place, own, usual):
    """The path is for the terminal; a worker knows nothing of the folder of its host."""
    undo = speaks_from(place) if place != "terminal" else lambda: None
    try:
        assert to_run("kt login x", "'") == usual
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "own"))
        said = to_run("kt login x", "'")
    finally:
        undo()
    assert said.startswith(own.format(home=tmp_path / "own"))
    assert (str(tmp_path) in said) is (place == "terminal")
