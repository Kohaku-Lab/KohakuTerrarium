"""An account database from an earlier KT keeps its accounts and what they can do."""

import tomllib
from pathlib import Path

import pytest

from kohakuterrarium.api.auth import migrations
from kohakuterrarium.api.auth.accounts import invitations
from kohakuterrarium.api.auth.accounts import users
from kohakuterrarium.api.auth.db import (
    connection,
    ensure_migrated,
    _reset_migration_state_for_tests,
)
from kohakuterrarium.api.auth.migrations import run_migrations


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "auth.db"
    monkeypatch.setenv("KT_AUTH_DB", str(path))
    _reset_migration_state_for_tests()
    yield path
    _reset_migration_state_for_tests()


def test_accounts_and_invitations_that_exist_keep_what_they_can_do(
    db_path, monkeypatch
):
    every = migrations._list_migrations()
    monkeypatch.setattr(migrations, "_list_migrations", lambda: every[:2])
    ensure_migrated()
    with connection() as conn:
        conn.execute(
            "INSERT INTO users(username, password_hash, role, is_active, "
            "created_at) VALUES ('old', 'x', 'user', 1, '2026-01-01')"
        )
        conn.execute(
            "INSERT INTO invitations(token_hash, role, created_at) "
            "VALUES ('h', 'user', '2026-01-01')"
        )
        conn.commit()
    monkeypatch.undo()
    monkeypatch.setenv("KT_AUTH_DB", str(db_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        assert run_migrations(conn) == every[-1][0]
        user = users.get_user_by_username(conn, "old")
        [invitation] = invitations.list_unused(conn)
    assert user.kind == invitation.kind == "trusted"
    assert user.folders == invitation.folders == ()
    assert user.limited is False


def test_an_installed_package_has_every_migration():
    """The build copies the files that ``pyproject.toml`` lists, no others."""
    root = Path(__file__).parents[4]
    listed = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))
    data = listed["tool"]["setuptools"]["package-data"]
    folder = Path(migrations.__file__).parent
    packed = {
        path for pattern in data[migrations.__name__] for path in folder.glob(pattern)
    }
    assert packed >= {path for _version, path in migrations._list_migrations()}
