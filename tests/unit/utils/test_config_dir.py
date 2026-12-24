"""Unit tests for :mod:`kohakuterrarium.utils.config_dir`.

The whole module is two functions; both must hit 100% with real
filesystem effects observed (directory creation is the only side
effect, so the test asserts the directory exists after each call).
"""

import os

import pytest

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


class TestConfigDir:
    def test_default_resolves_under_home_and_creates(self, tmp_path):
        out = config_dir()
        assert out == tmp_path / ".kohakuterrarium"
        # Side effect — directory MUST exist after the call.
        assert out.is_dir()

    def test_env_override_takes_priority(self, monkeypatch, tmp_path):
        override = tmp_path / "elsewhere"
        monkeypatch.setenv("KT_CONFIG_DIR", str(override))
        out = config_dir()
        assert out == override
        assert out.is_dir()

    def test_file_uri_env_creates_the_named_directory(self, monkeypatch, tmp_path):
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        named = tmp_path / "elsewhere"
        monkeypatch.setenv("KT_CONFIG_DIR", named.resolve().as_uri())
        out = config_dir()
        assert out == named.resolve()
        assert named.is_dir()
        assert not (cwd / "file:").exists()

    def test_env_override_with_user_expansion(self, monkeypatch, tmp_path):
        # ``~/foo`` should expand to ``<home>/foo``.
        monkeypatch.setenv("KT_CONFIG_DIR", os.path.join("~", "kt-test-cd"))
        out = config_dir()
        assert out == tmp_path / "kt-test-cd"
        assert out.is_dir()

    def test_relative_env_override_is_made_absolute(self, monkeypatch, tmp_path):
        # The docstring promises an absolute path; a relative override must
        # not be created under the working directory as-is.
        cwd = tmp_path / "cwd"
        cwd.mkdir()
        monkeypatch.chdir(cwd)
        monkeypatch.setenv("KT_CONFIG_DIR", "rel-config")
        out = config_dir()
        assert out.is_absolute()
        assert out == cwd / "rel-config"
        assert out.is_dir()

    def test_idempotent_creation(self, tmp_path):
        a = config_dir()
        b = config_dir()
        assert a == b
        # Calling twice must not raise even though the dir exists.

    def test_empty_env_var_falls_back_to_default(self, monkeypatch, tmp_path):
        # ``setenv`` with empty string — the implementation treats
        # empty as "fall back to default" via ``os.environ.get(...) or _DEFAULT``.
        monkeypatch.setenv("KT_CONFIG_DIR", "")
        out = config_dir()
        assert out == tmp_path / ".kohakuterrarium"


class TestConfigSubdir:
    def test_creates_nested_path(self, tmp_path):
        out = config_subdir("logs")
        assert out == tmp_path / ".kohakuterrarium" / "logs"
        assert out.is_dir()

    def test_multiple_parts_joined(self, tmp_path):
        out = config_subdir("a", "b", "c")
        assert out == tmp_path / ".kohakuterrarium" / "a" / "b" / "c"
        assert out.is_dir()

    def test_zero_parts_returns_root(self, tmp_path):
        out = config_subdir()
        assert out == tmp_path / ".kohakuterrarium"
        assert out.is_dir()

    def test_idempotent(self, tmp_path):
        # Second call when path already exists must not raise.
        a = config_subdir("data")
        b = config_subdir("data")
        assert a == b == tmp_path / ".kohakuterrarium" / "data"


class TestConfigPath:
    def test_names_the_directory_without_creating_it(self, tmp_path, monkeypatch):
        target = tmp_path / "not-yet"
        monkeypatch.setenv("KT_CONFIG_DIR", str(target))
        assert config_path() == target
        assert not target.exists()
        assert config_dir() == target
        assert target.is_dir()


class TestSavedSessionsDir:
    def test_lies_in_the_config_directory_unless_named(self, tmp_path, monkeypatch):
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
