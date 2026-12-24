"""Unit tests for ``kt admin`` verbs.

The CLI module talks straight to the auth.db + config.toml on disk —
no server involved.  Tests redirect both via ``KT_CONFIG_DIR`` /
``KT_AUTH_DB`` to per-test tmpdirs.
"""

import argparse
from pathlib import Path

import pytest

from kohakuterrarium.api.auth.config_write import (
    config_toml_path as _config_toml_path,
    read_config_toml as _read_config_toml,
)
from kohakuterrarium.api.auth.db import (
    connection,
    ensure_migrated,
    _reset_migration_state_for_tests,
)
from kohakuterrarium.api.auth.sessions import create_session, delete_user_sessions
from kohakuterrarium.api.auth.users import (
    create_user,
    get_user_by_username,
    verify_user_password,
)
from kohakuterrarium.cli.admin.admin import admin_cli
from kohakuterrarium.cli.parser.admin import add_admin_subparser

_TEST_ROUNDS = 4


@pytest.fixture
def cli_env(tmp_path, monkeypatch):
    """Redirect config + auth.db to a per-test tmp area."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    _reset_migration_state_for_tests()
    ensure_migrated()
    yield tmp_path
    _reset_migration_state_for_tests()


def _ns(**kwargs) -> argparse.Namespace:
    return argparse.Namespace(**kwargs)


# ---------------------------------------------------------------------------
# Token verbs
# ---------------------------------------------------------------------------


class TestSetHostToken:
    def test_writes_token_to_config_toml(self, cli_env):
        rc = admin_cli(_ns(admin_command="set-host-token"))
        assert rc == 0
        data = _read_config_toml()
        assert data["auth"]["host_token"]
        assert len(data["auth"]["host_token"]) == 64  # hex 32 bytes

    def test_preserves_other_auth_fields(self, cli_env):
        # Pre-seed an admin_token then rotate the host_token; admin must survive.
        cfg_path = _config_toml_path()
        cfg_path.write_text('[auth]\nadmin_token = "preexisting"\n', encoding="utf-8")
        admin_cli(_ns(admin_command="set-host-token"))
        data = _read_config_toml()
        assert data["auth"]["admin_token"] == "preexisting"
        assert "host_token" in data["auth"]


class TestSetAdminToken:
    def test_writes_admin_token(self, cli_env):
        rc = admin_cli(_ns(admin_command="set-admin-token"))
        assert rc == 0
        data = _read_config_toml()
        assert data["auth"]["admin_token"]


class TestShowHostToken:
    def test_without_yes_flag_refuses(self, cli_env, capsys):
        admin_cli(_ns(admin_command="set-host-token"))
        rc = admin_cli(_ns(admin_command="show-host-token", yes=False))
        assert rc == 1

    def test_with_yes_flag_prints(self, cli_env, capsys):
        admin_cli(_ns(admin_command="set-host-token"))
        capsys.readouterr()  # drain output from the set-host-token call
        rc = admin_cli(_ns(admin_command="show-host-token", yes=True))
        captured = capsys.readouterr()
        assert rc == 0
        assert len(captured.out.strip()) == 64

    def test_unset_token_returns_zero_with_message(self, cli_env, capsys):
        rc = admin_cli(_ns(admin_command="show-host-token", yes=True))
        captured = capsys.readouterr()
        assert rc == 0
        assert "(host_token is not set)" in captured.out


class TestShowHostQr:
    def test_requires_yes(self, cli_env, capsys):
        admin_cli(_ns(admin_command="set-host-token"))
        rc = admin_cli(_ns(admin_command="show-host-qr", url="", yes=False))
        captured = capsys.readouterr()
        assert rc == 1
        assert "re-run with --yes" in captured.err

    def test_returns_1_when_no_token(self, cli_env, capsys):
        rc = admin_cli(_ns(admin_command="show-host-qr", url="", yes=True))
        captured = capsys.readouterr()
        assert rc == 1
        assert "host_token is not set" in captured.err

    def test_prints_qr_and_uri(self, cli_env, capsys):
        admin_cli(_ns(admin_command="set-host-token"))
        rc = admin_cli(
            _ns(
                admin_command="show-host-qr",
                url="https://kt.home.lan:8001",
                yes=True,
            )
        )
        captured = capsys.readouterr()
        assert rc == 0
        # The URI form is what the mobile client decodes.
        assert "ktconnect://kt.home.lan:8001/?token=" in captured.out
        assert "https://kt.home.lan:8001" in captured.out

    def test_uri_scheme_param_captures_https(self, cli_env, capsys):
        # The ktconnect URI carries the original scheme as a query
        # param so the mobile client knows TLS vs plain.  Pin so the
        # contract doesn't drift if a future refactor drops it.
        admin_cli(_ns(admin_command="set-host-token"))
        admin_cli(
            _ns(
                admin_command="show-host-qr",
                url="https://example.com:443",
                yes=True,
            )
        )
        out = capsys.readouterr().out
        assert "scheme=https" in out

    def test_token_in_uri_is_url_encoded(self, cli_env, capsys):
        # Manually seed a token with special chars to verify quoting.
        from kohakuterrarium.api.auth.config_write import write_auth_section

        write_auth_section({"host_token": "abc def/+="})
        admin_cli(
            _ns(
                admin_command="show-host-qr",
                url="http://1.2.3.4:8001",
                yes=True,
            )
        )
        out = capsys.readouterr().out
        # `+`, `=`, `/`, ` ` all need encoding.
        assert "token=abc%20def%2F%2B%3D" in out


class TestRotateHostToken:
    def test_rotation_generates_distinct_token(self, cli_env):
        admin_cli(_ns(admin_command="set-host-token"))
        before = _read_config_toml()["auth"]["host_token"]
        admin_cli(_ns(admin_command="rotate-host-token"))
        after = _read_config_toml()["auth"]["host_token"]
        assert before != after


class TestConfigShapeError:
    """Config.toml in a shape the minimal writer refuses must produce
    a clean operator message, not a Python traceback (audit nit)."""

    def test_top_level_scalar_returns_2_with_message(self, cli_env, capsys):
        (cli_env / "config.toml").write_text(
            'version = 7\n\n[auth]\nhost_token = "x"\n', encoding="utf-8"
        )
        rc = admin_cli(_ns(admin_command="set-host-token"))
        captured = capsys.readouterr()
        assert rc == 2
        assert "config.toml" in captured.err
        assert "fix:" in captured.err
        # Original token preserved — write_auth_section's raise leaves
        # the file untouched.
        assert _read_config_toml()["auth"]["host_token"] == "x"


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


class TestUsersAdd:
    def test_creates_user(self, cli_env, monkeypatch, capsys):
        # Bypass the interactive getpass prompt.
        passwords = iter(["secret", "secret"])
        monkeypatch.setattr(
            "kohakuterrarium.cli.admin.admin.getpass.getpass",
            lambda prompt="Password: ": next(passwords),
        )
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="add",
                limited=False,
                folders=[],
                username="alice",
                role="user",
            )
        )
        assert rc == 0
        captured = capsys.readouterr()
        assert "user created" in captured.out
        with connection() as conn:
            assert get_user_by_username(conn, "alice") is not None

    def test_mismatched_passwords_aborts(self, cli_env, monkeypatch):
        passwords = iter(["one", "two"])
        monkeypatch.setattr(
            "kohakuterrarium.cli.admin.admin.getpass.getpass",
            lambda prompt="Password: ": next(passwords),
        )
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="add",
                limited=False,
                folders=[],
                username="alice",
                role="user",
            )
        )
        assert rc == 1
        with connection() as conn:
            assert get_user_by_username(conn, "alice") is None


class TestUsersResetPassword:
    def test_the_account_stays_and_only_the_new_password_opens_it(
        self, cli_env, monkeypatch, capsys
    ):
        with connection() as conn:
            alice = create_user(conn, "alice", "old", bcrypt_rounds=_TEST_ROUNDS)
            create_session(conn, alice.id, expire_hours=1)
        parser = argparse.ArgumentParser()
        add_admin_subparser(parser.add_subparsers())
        typed = iter(["one", "two", "new", "new"])
        monkeypatch.setattr("getpass.getpass", lambda _prompt="": next(typed))

        def reset(name: str) -> int:
            return admin_cli(
                parser.parse_args(["admin", "users", "reset-password", name])
            )

        assert reset("nobody") == 1 and reset("alice") == 1
        with connection() as conn:
            assert verify_user_password(conn, "alice", "old")
        assert reset("alice") == 0
        assert "1 active session" in capsys.readouterr().out
        with connection() as conn:
            assert verify_user_password(conn, "alice", "old") is None
            assert verify_user_password(conn, "alice", "new").id == alice.id
            assert delete_user_sessions(conn, alice.id) == 0


class TestUsersList:
    def test_empty(self, cli_env, capsys):
        rc = admin_cli(_ns(admin_command="users", users_command="list"))
        assert rc == 0
        assert "(no users)" in capsys.readouterr().out

    def test_with_users(self, cli_env, capsys):
        with connection() as conn:
            create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)
            create_user(conn, "bob", "x", bcrypt_rounds=_TEST_ROUNDS)
        rc = admin_cli(_ns(admin_command="users", users_command="list"))
        out = capsys.readouterr().out
        assert rc == 0
        assert "alice" in out
        assert "bob" in out


class TestUsersRoleAndActive:
    def test_grant_promotes(self, cli_env):
        with connection() as conn:
            create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)
        # Need at least one admin so the last-admin guard doesn't fire.
        with connection() as conn:
            create_user(conn, "root", "x", role="admin", bcrypt_rounds=_TEST_ROUNDS)
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="grant",
                username="alice",
            )
        )
        assert rc == 0
        with connection() as conn:
            updated = get_user_by_username(conn, "alice")
        assert updated.role == "admin"

    def test_demote_blocked_when_only_admin(self, cli_env, capsys):
        with connection() as conn:
            create_user(conn, "root", "x", role="admin", bcrypt_rounds=_TEST_ROUNDS)
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="demote",
                username="root",
            )
        )
        assert rc == 1
        assert "only active admin" in capsys.readouterr().err

    def test_disable_drops_sessions(self, cli_env):
        with connection() as conn:
            user = create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)
            from kohakuterrarium.api.auth.sessions import create_session

            create_session(conn, user.id, expire_hours=24)
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="disable",
                username="alice",
            )
        )
        assert rc == 0
        with connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM sessions WHERE user_id = ?", (user.id,)
            ).fetchone()
        assert row[0] == 0


class TestUsersDelete:
    def test_delete_with_yes_skips_prompt(self, cli_env, capsys):
        with connection() as conn:
            create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="delete",
                username="alice",
                yes=True,
            )
        )
        assert rc == 0
        with connection() as conn:
            assert get_user_by_username(conn, "alice") is None

    def test_delete_only_admin_blocked(self, cli_env, capsys):
        with connection() as conn:
            create_user(conn, "root", "x", role="admin", bcrypt_rounds=_TEST_ROUNDS)
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="delete",
                username="root",
                yes=True,
            )
        )
        assert rc == 1


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------


class TestInvitations:
    def test_create_then_list(self, cli_env, capsys):
        rc = admin_cli(
            _ns(
                admin_command="invitations",
                inv_command="create",
                limited=False,
                folders=[],
                role="user",
                expires_in_hours=None,
            )
        )
        assert rc == 0
        # Plaintext token printed.
        first = capsys.readouterr().out
        assert "token:" in first

        rc = admin_cli(_ns(admin_command="invitations", inv_command="list"))
        out = capsys.readouterr().out
        assert rc == 0
        assert "user" in out

    def test_revoke_unused(self, cli_env):
        from kohakuterrarium.api.auth import invitations as invitations_db

        with connection() as conn:
            _, invite = invitations_db.create(conn, created_by=None)
        rc = admin_cli(
            _ns(
                admin_command="invitations",
                inv_command="revoke",
                invite_id=invite.id,
            )
        )
        assert rc == 0


# ---------------------------------------------------------------------------
# Migrate
# ---------------------------------------------------------------------------


class TestMigrate:
    def test_migrates_ui_prefs_and_sessions(self, cli_env, tmp_path):
        cfg = Path(cli_env)
        # Seed shared state.
        (cfg / "ui_prefs.json").write_text('{"theme": "dark"}', encoding="utf-8")
        (cfg / "projects.json").write_text("[]", encoding="utf-8")
        (cfg / "sessions").mkdir()
        (cfg / "sessions" / "alpha.kohakutr").write_bytes(b"hello-session")
        # A converted session has its new file, its Drives and its pictures too.
        with_it = ["alpha.kohakutr-v4", "alpha.kohakutr-v4.drives"]
        for name in (*with_it, "alpha.kohakutr.lock", "note.txt"):
            (cfg / "sessions" / name).write_bytes(b"x")
        (cfg / "sessions" / "alpha.kohakutr.artifacts").mkdir()

        with connection() as conn:
            user = create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)

        rc = admin_cli(
            _ns(
                admin_command="migrate",
                from_shared_state=True,
                to_user="alice",
                dry_run=False,
            )
        )
        assert rc == 0
        assert not (cfg / "ui_prefs.json").exists()
        assert not (cfg / "projects.json").exists()
        assert (cfg / "users" / str(user.id) / "projects.json").is_file()
        assert not (cfg / "sessions" / "alpha.kohakutr").exists()
        dst_prefs = cfg / "users" / str(user.id) / "ui_prefs.json"
        dst_session = cfg / "users" / str(user.id) / "sessions" / "alpha.kohakutr"
        assert dst_prefs.is_file()
        assert dst_session.is_file()
        assert dst_session.read_bytes() == b"hello-session"
        assert {path.name for path in dst_session.parent.iterdir()} == {
            "alpha.kohakutr",
            "alpha.kohakutr.artifacts",
            *with_it,
        }

    def test_dry_run_does_not_move(self, cli_env, capsys):
        cfg = Path(cli_env)
        (cfg / "ui_prefs.json").write_text("{}", encoding="utf-8")
        with connection() as conn:
            create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)
        rc = admin_cli(
            _ns(
                admin_command="migrate",
                from_shared_state=True,
                to_user="alice",
                dry_run=True,
            )
        )
        assert rc == 0
        assert (cfg / "ui_prefs.json").exists()  # untouched

    def test_unknown_user_404s(self, cli_env, capsys):
        rc = admin_cli(
            _ns(
                admin_command="migrate",
                from_shared_state=True,
                to_user="nobody",
                dry_run=False,
            )
        )
        assert rc == 1


# ---------------------------------------------------------------------------
# Argparse wiring + dispatch edge cases
# ---------------------------------------------------------------------------


class TestParserWiring:
    def test_add_admin_subparser_builds_clean(self):
        # The function only mutates a passed-in subparsers object;
        # build a fresh parser and verify the verbs land where the
        # dispatch table expects them.
        parser = argparse.ArgumentParser(prog="kt-test")
        sub = parser.add_subparsers(dest="command", required=False)
        add_admin_subparser(sub)
        # All top-level verbs parse without error.
        for verb in (
            "set-host-token",
            "set-admin-token",
            "rotate-host-token",
        ):
            ns = parser.parse_args(["admin", verb])
            assert ns.command == "admin"
            assert ns.admin_command == verb

    @pytest.mark.parametrize("place", ["before", "after"])
    def test_home_dir_is_the_folder_it_works_in(self, cli_env, capsys, place):
        parser = argparse.ArgumentParser()
        add_admin_subparser(parser.add_subparsers(dest="command"))
        words, home = ["set-host-token"], ["--home-dir", str(cli_env / "own")]
        words = [*home, *words] if place == "before" else [*words, *home]
        assert admin_cli(parser.parse_args(["admin", *words])) == 0
        assert (cli_env / "own" / "config.toml").is_file()
        assert not (cli_env / "config.toml").exists()

    def test_no_admin_command_prints_help(self, cli_env, capsys):
        rc = admin_cli(_ns(admin_command=None))
        out = capsys.readouterr().out
        assert rc == 0
        assert "usage:" in out

    def test_unknown_verb_returns_2(self, cli_env, capsys):
        rc = admin_cli(_ns(admin_command="not-a-real-verb"))
        assert rc == 2

    def test_unknown_users_verb_returns_2(self, cli_env, capsys):
        rc = admin_cli(_ns(admin_command="users", users_command="ascend"))
        assert rc == 2

    def test_unknown_invitations_verb_returns_2(self, cli_env):
        rc = admin_cli(_ns(admin_command="invitations", inv_command="evict"))
        assert rc == 2

    def test_migrate_without_from_shared_state_returns_2(self, cli_env):
        # The only supported source today is --from-shared-state.
        rc = admin_cli(
            _ns(
                admin_command="migrate",
                from_shared_state=False,
                to_user="alice",
                dry_run=False,
            )
        )
        assert rc == 2


class TestUserVerbsErrorPaths:
    def test_grant_unknown_user_fails(self, cli_env):
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="grant",
                username="ghost",
            )
        )
        assert rc == 1

    def test_disable_unknown_user_fails(self, cli_env):
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="disable",
                username="ghost",
            )
        )
        assert rc == 1

    def test_delete_unknown_user_fails(self, cli_env):
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="delete",
                username="ghost",
                yes=True,
            )
        )
        assert rc == 1

    def test_add_invalid_username(self, cli_env, monkeypatch, capsys):
        passwords = iter(["x", "x"])
        monkeypatch.setattr(
            "kohakuterrarium.cli.admin.admin.getpass.getpass",
            lambda prompt="Password: ": next(passwords),
        )
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="add",
                limited=False,
                folders=[],
                username="has space",
                role="user",
            )
        )
        assert rc == 1

    def test_enable_user(self, cli_env, monkeypatch):
        passwords = iter(["x", "x"])
        monkeypatch.setattr(
            "kohakuterrarium.cli.admin.admin.getpass.getpass",
            lambda prompt="Password: ": next(passwords),
        )
        # Add then disable then re-enable.
        admin_cli(
            _ns(
                admin_command="users",
                users_command="add",
                limited=False,
                folders=[],
                username="alice",
                role="user",
            )
        )
        admin_cli(
            _ns(
                admin_command="users",
                users_command="disable",
                username="alice",
            )
        )
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="enable",
                username="alice",
            )
        )
        assert rc == 0


class TestInvitationsRevoke:
    def test_revoke_missing_returns_1(self, cli_env):
        rc = admin_cli(
            _ns(
                admin_command="invitations",
                inv_command="revoke",
                invite_id=9999,
            )
        )
        assert rc == 1


class TestDeleteWithoutYes:
    def test_aborts_when_confirm_mismatches(self, cli_env, monkeypatch, capsys):
        with connection() as conn:
            create_user(conn, "alice", "x", bcrypt_rounds=_TEST_ROUNDS)
        monkeypatch.setattr("builtins.input", lambda prompt="": "not-alice")
        rc = admin_cli(
            _ns(
                admin_command="users",
                users_command="delete",
                username="alice",
                yes=False,
            )
        )
        assert rc == 1
        assert get_user_by_username_via_conn("alice") is not None


def get_user_by_username_via_conn(username):
    """Helper — opens a fresh connection so the test doesn't leak one."""
    with connection() as conn:
        return get_user_by_username(conn, username)


class TestKinds:
    def _run(self, *argv) -> int:
        parser = argparse.ArgumentParser()
        add_admin_subparser(parser.add_subparsers())
        return admin_cli(parser.parse_args(["admin", *argv]))

    def test_an_account_is_limited_and_trusted_again(
        self, cli_env, tmp_path_factory, monkeypatch, capsys
    ):
        monkeypatch.setattr(
            "kohakuterrarium.cli.admin.admin.getpass.getpass", lambda _prompt: "secret"
        )
        code = tmp_path_factory.mktemp("code")
        assert self._run("users", "add", "tess") == 0
        named = ("--limited", "--folder", str(code), "--folder", "laptop: /srv")
        assert self._run("users", "add", "ann", *named) == 0
        assert self._run("users", "add", "wrong", "--folder", str(code)) == 1
        assert self._run("users", "limit", "ann", "--folder", "relative") == 1
        capsys.readouterr()

        def listed() -> dict[str, str]:
            capsys.readouterr()
            assert self._run("users", "list") == 0
            rows = capsys.readouterr().out.splitlines()[2:]
            return {row.split()[1]: row for row in rows}

        assert listed()["tess"].endswith(" trusted")
        assert listed()["ann"].endswith(f" limited ({code}, laptop: /srv)")
        assert set(listed()) == {"ann", "tess"}

        assert self._run("users", "trust", "ann") == 0
        assert self._run("users", "limit", "tess") == 0
        assert self._run("users", "limit", "nobody") == 1
        assert listed()["ann"].endswith(" trusted")
        assert listed()["tess"].endswith(" limited")

    def test_an_invitation_shows_its_kind(self, cli_env, tmp_path_factory, capsys):
        folder = str(cli_env)
        assert self._run("invitations", "create", "--limited", "--folder", folder) == 1
        folder = str(tmp_path_factory.mktemp("code"))
        assert self._run("invitations", "create", "--limited", "--folder", folder) == 0
        capsys.readouterr()
        assert self._run("invitations", "list") == 0
        assert f"limited ({folder})" in capsys.readouterr().out
