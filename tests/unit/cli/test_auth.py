"""Unit tests for :mod:`kohakuterrarium.cli.auth` — login dispatch per backend."""

import pytest

from kohakuterrarium.cli import auth as auth_mod
from kohakuterrarium.cli.auth import login_cli
from kohakuterrarium.cli.commands import COMMANDS, build_parser
from kohakuterrarium.cli.config.config import config_cli
from kohakuterrarium.llm.profiles.api_keys import get_api_key

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


def _no_key_prompt(*_args):
    raise AssertionError("must not prompt for an API key")


class TestPackageBackendLogin:
    @pytest.mark.parametrize(
        ("name", "package", "says"),
        [
            ("echo", "pkg-x", "sign in to echo through its package pkg-x"),
            ("claude-code", "kt-claude-code", "claude auth login"),
        ],
    )
    def test_one_with_its_own_sign_in_is_named_without_asking_for_a_key(
        self, kt_home, monkeypatch, capsys, name, package, says
    ):
        entry = echo_backend(name, credentials="external")
        install_backend_package(kt_home, package, [entry])
        monkeypatch.setattr("getpass.getpass", _no_key_prompt)
        assert login_cli(name) == 1
        assert says in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("name", "variable"), [("echo", ""), ("openai", "OPENAI_API_KEY")]
    )
    def test_a_provider_with_a_key_asks_for_it(
        self, kt_home, monkeypatch, capsys, name, variable
    ):
        install_backend_package(kt_home, "pkg-x", [echo_backend()])
        monkeypatch.setattr("getpass.getpass", lambda _text: "typed")
        assert login_cli(name) == 0
        assert get_api_key(name) == "typed"
        assert variable in capsys.readouterr().out

    def test_codex_signs_in_with_a_code_on_request(self, kt_home, monkeypatch):
        ways = []
        monkeypatch.setattr(auth_mod, "_codex_login", lambda way: ways.append(way) or 0)
        for line in (["login", "codex"], ["login", "codex", "--device-auth"]):
            args = build_parser().parse_args(line)
            assert COMMANDS["login"](args) == 0
        args = build_parser().parse_args(["config", *line])
        assert config_cli(args) == 0
        assert ways == ["", "code", "code"]

    def test_unknown_provider(self, kt_home, capsys):
        assert login_cli("ghost") == 1
        out = capsys.readouterr().out
        assert "no provider 'ghost'" in out
        assert "codex" in out and "openai" in out
