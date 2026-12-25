"""What the account database says of logins, sessions, tokens and invitations."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.api.auth.accounts import invitations
from kohakuterrarium.api.auth.accounts import sessions
from kohakuterrarium.api.auth.accounts import tokens
from kohakuterrarium.api.auth.accounts import users
from kohakuterrarium.api.auth.accounts.crypto import verify_password
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.logins import begin_login


def _ago(**time):
    return (datetime.now(timezone.utc) - timedelta(**time)).isoformat()


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as opened:
        yield opened
    _reset_migration_state_for_tests()


def _user(conn, name="alice", **more):
    return users.create_user(conn, name, "pw", bcrypt_rounds=4, **more)


def _login(conn, user, hours=24):
    login, _ = begin_login(conn, user.id, expire_hours=hours)
    return login.session_id


class TestUsers:
    @pytest.mark.parametrize(
        "name", ["alice", "BOB", "user-1", "_underscore", "ab", "x" * 64, "  alice  "]
    )
    def test_a_name(self, name):
        assert users.validate_username(name) == name.strip()

    @pytest.mark.parametrize(
        "name", ["", "a", "x" * 65, "has space", "has.dot", "has@at", "ünıcode"]
    )
    def test_no_name(self, name):
        with pytest.raises(users.InvalidUsernameError):
            users.validate_username(name)

    def test_a_name_is_taken_in_any_case(self, conn):
        _user(conn, "Alice")
        with pytest.raises(users.UsernameInUseError):
            _user(conn, "ALICE")
        # Two servers that ask at the same moment: the database refuses as well.
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO users(username, password_hash, role, is_active, "
                "created_at) VALUES ('aLiCe', 'x', 'user', 1, '2026-05-22')"
            )

    def test_who_gets_in(self, conn):
        alice = _user(conn)
        check = users.verify_user_password
        assert check(conn, " ALICE ", "pw").id == alice.id
        assert check(conn, "alice", "no") is check(conn, "nobody", "pw") is None
        users.set_password(conn, alice.id, "new", bcrypt_rounds=4)
        assert check(conn, "alice", "pw") is None and check(conn, "alice", "new")
        users.set_active(conn, alice.id, False)
        # Only who knows the password hears that the account is there and off.
        assert check(conn, "alice", "pw") is None
        with pytest.raises(users.UserInactiveError):
            check(conn, "alice", "new")

    @pytest.mark.parametrize("stored", ["", "not-a-bcrypt-hash"])
    def test_a_broken_hash_lets_nobody_in(self, stored):
        assert verify_password("", stored) is False

    def test_what_is_not_stored(self, conn):
        alice = _user(conn)
        for refused in (
            lambda: users.create_user(conn, "bob", "", bcrypt_rounds=4),
            lambda: _user(conn, "bob", role="superuser"),
            lambda: users.set_password(conn, alice.id, "", bcrypt_rounds=4),
            lambda: users.set_role(conn, alice.id, "wizard"),
            lambda: users.set_password(conn, 999, "new", bcrypt_rounds=4),
        ):
            with pytest.raises(users.UserError):
                refused()
        assert [one.username for one in users.list_users(conn)] == ["alice"]
        assert users.verify_user_password(conn, "alice", "pw")

    def test_only_active_administrators_count(self, conn):
        _user(conn, "one", role="admin")
        two = _user(conn, "two", role="admin")
        assert users.count_admins(conn) == 2
        users.set_active(conn, two.id, False)
        assert users.count_admins(conn) == 1


class TestSessions:
    @pytest.mark.parametrize(
        "hours, seen, idle, alive",
        [
            (24, None, 0, True),
            (-1, None, 0, False),
            (168, {"hours": 48}, 0, True),
            (168, {"minutes": 29}, 30, True),
            (168, {"minutes": 60}, 30, False),
        ],
    )
    def test_how_long_one_lasts(self, conn, hours, seen, idle, alive):
        alice = _user(conn)
        sid = _login(conn, alice, hours)
        if seen:
            conn.execute("UPDATE sessions SET last_seen = ?", (_ago(**seen),))
        found = sessions.get_session_user(conn, sid, idle_minutes=idle)
        assert (found and found.id) == (alice.id if alive else None)
        assert sessions.gc_expired(conn) == (hours < 0)

    @pytest.mark.parametrize("age", [None, 11, 5])
    def test_a_use_is_written_when_the_stored_one_is_old(self, conn, age):
        alice = _user(conn)
        now = datetime.now(timezone.utc)
        stored = None if age is None else _ago(seconds=age)
        sid = _login(conn, alice)
        before = sessions.session_expiry(conn, sid, alice.id)
        conn.execute("UPDATE sessions SET last_seen = ?", (stored,))
        # A row without a time locks nobody out.
        assert sessions.get_session_user(conn, sid, idle_minutes=30)
        sessions.touch_last_seen(conn, sid, expire_hours=48)
        row = conn.execute("SELECT last_seen, expires_at FROM sessions").fetchone()
        if age == 5:
            assert (row["last_seen"], row["expires_at"]) == (stored, before)
        else:
            assert row["last_seen"] >= now.isoformat()
            assert row["expires_at"] >= (now + timedelta(hours=48)).isoformat()


class TestTokens:
    def test_only_its_owner_takes_one_back(self, conn):
        alice, bob = _user(conn), _user(conn, "bob")
        plain, token = tokens.create_token(conn, alice.id, "cli")
        tokens.create_token(conn, bob.id, "his")
        assert [t.name for t in tokens.list_user_tokens(conn, alice.id)] == ["cli"]
        assert not tokens.delete_token(conn, bob.id, token.id)
        assert tokens.get_token_user(conn, plain).id == alice.id
        assert tokens.delete_token(conn, alice.id, token.id)
        for wrong in (plain, "garbage", ""):
            assert tokens.get_token_user(conn, wrong) is None
        with pytest.raises(ValueError):
            tokens.create_token(conn, alice.id, "   ")

    def test_the_last_use_is_written_when_the_stored_one_is_old(self, conn):
        alice = _user(conn)
        plain, _ = tokens.create_token(conn, alice.id, "cli")
        tokens.get_token_user(conn, plain)
        writes = conn.total_changes
        tokens.get_token_user(conn, plain)
        assert conn.total_changes == writes
        conn.execute("UPDATE api_tokens SET last_used_at = '2020-01-01'")
        tokens.get_token_user(conn, plain)
        [token] = tokens.list_user_tokens(conn, alice.id)
        assert token.last_used_at > "2020-01-02"

    @pytest.mark.parametrize("gone", [True, False])
    def test_an_account_that_goes_takes_its_logins_along(self, conn, gone):
        alice = _user(conn)
        plain, _ = tokens.create_token(conn, alice.id, "cli")
        sid = _login(conn, alice)
        if gone:
            users.delete_user(conn, alice.id)
        else:
            users.set_active(conn, alice.id, False)
        assert tokens.get_token_user(conn, plain) is None
        assert sessions.get_session_user(conn, sid) is None


class TestInvitations:
    @pytest.mark.parametrize("state", ["open", "used", "expired", "unknown"])
    def test_it_makes_one_account(self, conn, state):
        boss, alice = _user(conn, "boss", role="admin"), _user(conn)
        plain, made = invitations.create(
            conn, created_by=boss.id, expires_in_hours=-1 if state == "expired" else 24
        )
        if state == "used":
            assert invitations.consume(conn, plain, used_by=boss.id)
        plain = "garbage" if state == "unknown" else plain
        # Two who looked at the same moment: only one gets it.
        seen = invitations.peek(conn, plain)
        taken = invitations.consume(conn, plain, used_by=alice.id)
        assert bool(seen) is bool(taken) is (state == "open")
        assert invitations.consume(conn, plain, used_by=boss.id) is None
        # A used one stays as a record.
        assert invitations.revoke(conn, made.id) is (state in ("expired", "unknown"))

    def test_it_outlives_who_made_and_who_used_it(self, conn):
        boss, alice = _user(conn, "boss", role="admin"), _user(conn)
        plain, _ = invitations.create(conn, created_by=boss.id)
        invitations.consume(conn, plain, used_by=alice.id)
        assert users.delete_user(conn, boss.id) and users.delete_user(conn, alice.id)
        [row] = conn.execute("SELECT created_by, used_by FROM invitations")
        assert tuple(row) == (None, None)

    def test_an_unknown_role(self, conn):
        with pytest.raises(ValueError):
            invitations.create(conn, created_by=_user(conn).id, role="superuser")
