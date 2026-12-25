"""Unit tests for :mod:`kohakuterrarium.api.auth.nodes.worker_tokens`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.api.auth.accounts.users import create_user, set_active
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.worker_tokens import (
    NoOwnerError,
    UnknownTokenError,
    WorkerTokens,
)
from kohakuterrarium.laboratory.host_token import host_token_path


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    """A user, then two administrators."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        for name, role in (("ann", "user"), ("boss", "admin"), ("deputy", "admin")):
            create_user(conn, name, "x", role=role, bcrypt_rounds=4)
    yield {"ann": 1, "boss": 2, "deputy": 3}
    _reset_migration_state_for_tests()


def _tokens(*, multi_user="required", made=False):
    state = SimpleNamespace(
        auth_config=AuthConfig(multi_user=multi_user),
        lab_token="main",
        lab_token_made=made,
    )
    return WorkerTokens(state), state


def _active(user_id, is_active):
    with connection() as conn:
        set_active(conn, user_id, is_active)


def test_without_accounts_there_is_one_token():
    tokens, state = _tokens(multi_user="off")
    assert tokens.account_of("main") is None
    for wrong in ("", "mai", "main "):
        with pytest.raises(UnknownTokenError):
            tokens.account_of(wrong)
    renewed = tokens.renew(None)
    assert state.lab_token == renewed != "main"
    assert not host_token_path().exists()


def test_a_token_this_server_made_is_kept_for_its_next_start():
    tokens, _state = _tokens(multi_user="off", made=True)
    renewed = tokens.renew(None)
    assert host_token_path().read_text(encoding="utf-8").strip() == renewed


def test_the_main_token_belongs_to_the_first_active_administrator(accounts):
    tokens, state = _tokens()
    assert tokens.account_of("main").id == accounts["boss"]
    _active(accounts["boss"], False)
    assert tokens.account_of("main").id == accounts["deputy"]
    _active(accounts["deputy"], False)
    with pytest.raises(NoOwnerError):
        tokens.account_of("main")

    # That administrator renews the main token, not one of their own.
    _active(accounts["boss"], True)
    assert tokens.renew(accounts["boss"]) == state.lab_token


def test_each_other_account_has_its_own_token(accounts):
    tokens, state = _tokens()
    for user_id in (accounts["ann"], accounts["deputy"]):
        first, second = tokens.renew(user_id), tokens.renew(user_id)
        assert tokens.account_of(second).id == user_id
        with pytest.raises(UnknownTokenError):
            tokens.account_of(first)
    assert state.lab_token == "main"

    of_ann = tokens.renew(accounts["ann"])
    _active(accounts["ann"], False)
    with pytest.raises(UnknownTokenError):
        tokens.account_of(of_ann)
    with pytest.raises(LookupError):
        tokens.renew(accounts["ann"])
    with pytest.raises(LookupError):
        tokens.renew(99)
