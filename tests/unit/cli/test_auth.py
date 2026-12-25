"""Unit tests for :mod:`kohakuterrarium.cli.auth` — login dispatch per backend."""

from kohakuterrarium.cli import auth as auth_mod
from kohakuterrarium.cli.auth import login_cli
from kohakuterrarium.cli.commands import COMMANDS, build_parser
from kohakuterrarium.cli.config.config import config_cli

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)


def _no_key_prompt(*_args):
    raise AssertionError("must not prompt for an API key")


class TestPackageBackendLogin:
    def test_own_login_backend_refuses_without_prompting(
        self, kt_home, monkeypatch, capsys
    ):
        install_backend_package(
            kt_home, "pkg-x", [echo_backend(credentials="external")]
        )
        monkeypatch.setattr(auth_mod, "login_with_api_key", _no_key_prompt)
        assert login_cli("echo") == 1
        out = capsys.readouterr().out
        assert "sign in to echo through its package pkg-x" in out

    def test_a_program_with_its_own_sign_in_is_named_with_its_command(
        self, kt_home, monkeypatch, capsys
    ):
        entry = echo_backend("claude-code", credentials="external")
        install_backend_package(kt_home, "kt-claude-code", [entry])
        monkeypatch.setattr(auth_mod, "login_with_api_key", _no_key_prompt)
        assert login_cli("claude-code") == 1
        assert "claude auth login" in capsys.readouterr().out

    def test_api_key_package_backend_uses_the_key_flow(self, kt_home, monkeypatch):
        install_backend_package(kt_home, "pkg-x", [echo_backend()])
        calls = []
        monkeypatch.setattr(
            auth_mod, "login_with_api_key", lambda p, env: calls.append(p) or 0
        )
        assert login_cli("echo") == 0
        assert calls == ["echo"]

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
