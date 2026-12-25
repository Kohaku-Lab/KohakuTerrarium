"""Applying the Drive settings while other accounts have engines of their own."""

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.identity import settings as settings_mod
from kohakuterrarium.studio.identity.drive_settings import settings as ds
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.drive.errors import DriveValidationError


def _save(enabled: bool) -> None:
    ds.save_settings(
        ds.DriveSettings(
            runtime=DriveRuntimeConfig(enabled=enabled),
            registrations={"generic": ds.RegistrationSetting(enabled=True)},
        )
    )


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("KT_SESSION_DIR", raising=False)
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    _save(True)
    app = FastAPI()
    app.state.scopes = Scopes(max_active=8, drive_resolver=ds.resolve_drive_kwargs)
    app.state.auth_config = AuthConfig(
        multi_user="optional", admin_token="operator", bcrypt_rounds=4
    )
    app.include_router(settings_mod.router, prefix="/api/settings")
    yield app
    asyncio.run(app.state.scopes.evict_all_async())
    set_service(None)
    _reset_migration_state_for_tests()


@pytest.mark.parametrize("result", ["applied_live", "restart_required", "rejected"])
def test_the_other_engines_are_made_anew_only_when_the_settings_did_change(
    app, monkeypatch, result
):
    pool: Scopes = app.state.scopes
    for user in (1, 2, None):
        pool.get_or_create(user)
    if result == "restart_required":
        _save(False)
    elif result == "rejected":

        def refuse(*_a, **_k):
            raise DriveValidationError("bad settings")

        monkeypatch.setattr(ds, "resolve_runtime", refuse)
    with TestClient(app) as client:
        body = client.post(
            "/api/settings/drives/apply", headers={"X-Admin-Token": "operator"}
        ).json()
    live = set(pool.live_user_ids())
    scope = body["pooled_scope"]
    if result == "applied_live":
        assert set(scope["evicted_for_reload"]) == {1, 2}
        assert not live & {1, 2}
        return
    assert body["result"] == result
    assert scope["applied_live_engine"] is None
    assert scope["evicted_for_reload"] == []
    assert {1, 2} <= live
