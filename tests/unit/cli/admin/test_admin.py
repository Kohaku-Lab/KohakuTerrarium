"""``kt admin``: tokens, accounts, invitations and the move of a shared folder.

It works on ``config.toml`` and ``auth.db`` directly; no server runs. Every command goes
through the parser, as it is typed.
"""

import argparse
import sys

import pytest

from kohakuterrarium.api.auth.accounts.sessions import delete_user_sessions
from kohakuterrarium.api.auth.accounts.users import (
    create_user,
    get_user_by_username,
    verify_user_password,
)
from kohakuterrarium.api.auth.config_write import read_config_toml, write_auth_section
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.logins import begin_login
from kohakuterrarium.cli import main
from kohakuterrarium.cli.admin.admin import admin_cli
from kohakuterrarium.cli.parser.admin import add_admin_subparser


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    _reset_migration_state_for_tests()
    ensure_migrated()
    yield tmp_path
    _reset_migration_state_for_tests()


def kt(*words) -> int:
    parser = argparse.ArgumentParser()
    add_admin_subparser(parser.add_subparsers())
    return admin_cli(parser.parse_args(["admin", *words]))


def types(monkeypatch, *passwords):
    typed = iter(passwords)
    monkeypatch.setattr("getpass.getpass", lambda _prompt="": next(typed))


def account(name, password="x", role="user"):
    with connection() as conn:
        return create_user(conn, name, password, role=role, bcrypt_rounds=4)


def stored(name):
    with connection() as conn:
        return get_user_by_username(conn, name)


def test_the_tokens_of_a_server(home, capsys):
    token = lambda name="host_token": read_config_toml()["auth"][name]
    assert kt("show-host-token") == 0
    assert "(host_token is not set)" in capsys.readouterr().out
    assert kt("show-host-qr") == 1
    assert kt("set-admin-token") == kt("set-host-token") == 0
    first, admin = token(), token("admin_token")
    assert len(first) == 64
    capsys.readouterr()

    # Old scripts say --yes, which means nothing any more.
    for said in ((), ("--yes",)):
        assert kt("show-host-token", *said) == 0
        assert capsys.readouterr().out.strip() == first

    assert kt("rotate-host-token") == 0
    assert token() != first and token("admin_token") == admin

    # A phone reads the address of the server and the token out of the picture.
    write_auth_section({"host_token": "abc def/+="})
    capsys.readouterr()
    url = "https://kt.home.lan:8001"
    assert kt("show-host-qr", "--url", url) == 0
    shown = capsys.readouterr().out
    assert "ktconnect://kt.home.lan:8001/?token=abc%20def%2F%2B%3D" in shown
    assert "scheme=https" in shown


def test_a_config_file_it_cannot_write_is_left_as_it_is(home, capsys):
    text = 'version = 7\n\n[auth]\nhost_token = "x"\n'
    (home / "config.toml").write_text(text, encoding="utf-8")
    assert kt("set-host-token") == 2
    assert "config.toml" in capsys.readouterr().err
    assert (home / "config.toml").read_text(encoding="utf-8") == text


@pytest.mark.parametrize("place", ["before", "after"])
def test_home_dir_is_the_folder_it_works_in(home, monkeypatch, place):
    words, folder = ["set-host-token"], ["--home-dir", str(home / "own")]
    words = [*folder, *words] if place == "before" else [*words, *folder]
    monkeypatch.setattr(sys, "argv", ["kt", "admin", *words])
    assert main() == 0
    assert (home / "own" / "config.toml").is_file()
    assert not (home / "config.toml").exists()


def test_accounts_come_change_and_go(home, monkeypatch, capsys):
    types(monkeypatch, "one", "two", "secret", "secret", "x", "x")
    assert kt("users", "add", "alice") == 1 and stored("alice") is None
    assert kt("users", "add", "alice") == 0
    assert kt("users", "add", "has space") == 1
    with connection() as conn:
        alice = verify_user_password(conn, "alice", "secret")
        begin_login(conn, alice.id, expire_hours=24)

    account("root", role="admin")
    # The last administrator cannot lock everybody out.
    for verb in (["demote", "root"], ["disable", "root"], ["delete", "root", "--yes"]):
        assert kt("users", *verb) == 1, verb
    assert stored("root").role == "admin" and stored("root").is_active
    assert kt("users", "grant", "alice") == 0 and stored("alice").role == "admin"
    assert kt("users", "demote", "root") == 0 and stored("root").role == "user"

    assert kt("users", "grant", "root") == kt("users", "disable", "alice") == 0
    assert not stored("alice").is_active
    with connection() as conn:
        assert delete_user_sessions(conn, alice.id) == 0
    assert kt("users", "enable", "alice") == 0 and stored("alice").is_active

    monkeypatch.setattr("builtins.input", lambda _prompt="": "not-alice")
    assert kt("users", "delete", "alice") == 1 and stored("alice")
    assert kt("users", "delete", "alice", "--yes") == 0 and stored("alice") is None


def test_after_a_reset_only_the_new_password_opens_the_account(
    home, monkeypatch, capsys
):
    alice = account("alice", "old")
    with connection() as conn:
        begin_login(conn, alice.id, expire_hours=1)
    types(monkeypatch, "one", "two", "new", "new")
    assert kt("users", "reset-password", "alice") == 1
    with connection() as conn:
        assert verify_user_password(conn, "alice", "old")
    assert kt("users", "reset-password", "alice") == 0
    assert "on one device" in capsys.readouterr().out
    with connection() as conn:
        assert verify_user_password(conn, "alice", "old") is None
        assert verify_user_password(conn, "alice", "new").id == alice.id
        assert delete_user_sessions(conn, alice.id) == 0


def test_an_account_is_limited_and_trusted_again(
    home, tmp_path_factory, monkeypatch, capsys
):
    types(monkeypatch, *["secret"] * 6)
    code = tmp_path_factory.mktemp("code")

    def listed() -> dict[str, str]:
        capsys.readouterr()
        assert kt("users", "list") == 0
        rows = capsys.readouterr().out.splitlines()[2:]
        return {row.split()[1]: row for row in rows}

    assert listed() == {}
    assert kt("users", "add", "tess") == 0
    named = ("--limited", "--folder", str(code), "--folder", "laptop: /srv")
    assert kt("users", "add", "ann", *named) == 0
    assert kt("users", "add", "wrong", "--folder", str(code)) == 1
    assert kt("users", "limit", "ann", "--folder", "relative") == 1
    assert listed()["tess"].endswith(" trusted")
    assert listed()["ann"].endswith(f" limited ({code}, laptop: /srv)")
    assert set(listed()) == {"ann", "tess"}

    assert kt("users", "trust", "ann") == kt("users", "limit", "tess") == 0
    assert listed()["ann"].endswith(" trusted")
    assert listed()["tess"].endswith(" limited")


def test_an_invitation_shows_its_kind_and_is_taken_back(home, tmp_path_factory, capsys):
    limited = ("invitations", "create", "--limited", "--folder")
    # The folder of KT itself is not given away.
    assert kt(*limited, str(home)) == 1
    folder = str(tmp_path_factory.mktemp("code"))
    assert kt(*limited, folder) == 0
    assert "token:" in capsys.readouterr().out
    assert kt("invitations", "list") == 0
    row = capsys.readouterr().out.splitlines()[-1]
    assert f"limited ({folder})" in row
    number = row.split()[0]
    assert kt("invitations", "revoke", number) == 0
    assert kt("invitations", "revoke", number) == 1


def test_a_shared_folder_becomes_that_of_an_account(home):
    (home / "ui_prefs.json").write_text('{"theme": "dark"}', encoding="utf-8")
    (home / "projects.json").write_text("[]", encoding="utf-8")
    (home / "ui_prefs_devices.json").write_text("{}", encoding="utf-8")
    sessions = home / "sessions"
    (sessions / "alpha.kohakutr.artifacts").mkdir(parents=True)
    # A converted session has its new file, its Drives and its pictures too.
    whole = {"alpha.kohakutr", "alpha.kohakutr-v4", "alpha.kohakutr-v4.drives"}
    for name in (*whole, "alpha.kohakutr.lock", "note.txt"):
        (sessions / name).write_text(name, encoding="utf-8")
    own = home / "users" / str(account("alice").id)
    move = ("migrate", "--from-shared-state", "--to-user")

    assert kt(*move, "nobody") == 1 and kt("migrate", "--to-user", "alice") == 2
    assert kt(*move, "alice", "--dry-run") == 0
    assert (home / "ui_prefs.json").exists() and (sessions / "alpha.kohakutr").exists()

    assert kt(*move, "alice") == 0
    for name in ("ui_prefs.json", "ui_prefs_devices.json", "projects.json"):
        assert (own / name).is_file() and not (home / name).exists()
    moved = {path.name for path in (own / "sessions").iterdir()}
    assert moved == whole | {"alpha.kohakutr.artifacts"}
    assert not whole & {path.name for path in sessions.iterdir()}
    assert (own / "sessions" / "alpha.kohakutr").read_text() == "alpha.kohakutr"


@pytest.mark.parametrize("verb", ["grant", "disable", "limit", "reset-password"])
def test_an_unknown_account_is_an_error(home, verb):
    assert kt("users", verb, "ghost") == 1
    assert kt("users", "delete", "ghost", "--yes") == 1
