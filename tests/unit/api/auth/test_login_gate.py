"""Every route and socket refuses anonymous callers when accounts are required.

The table walks the routes ``create_app`` mounts, so a new one is covered as soon as
it exists. It fails when a route answers without a login and is not listed below.
"""

import re

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api import app as app_mod
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.asset_token import mint_asset_token
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.tokens import create_token
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.api.deps import get_service, set_service

ROUNDS = 4
REFUSAL = {
    "detail": {"error": "auth_required", "message": "user authentication required"}
}
# What a client needs before it can log in, or to log out.
PUBLIC = {
    "/api/auth/capabilities",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/register",
}
# Outside the API: probes, and FastAPI's own pages, which hold no data.
OUTSIDE = {
    "/healthz",
    "/readyz",
    "/docs",
    "/docs/oauth2-redirect",
    "/openapi.json",
    "/redoc",
}


class _Reached:
    """Stand in for every handler, so no request of the table does anything."""

    def __init__(self, app):
        self._app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        await JSONResponse({"reached": True}, 299)(scope, receive, send)


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        create_user(conn, "ann", "x", bcrypt_rounds=ROUNDS)
    yield
    set_service(None)
    _reset_migration_state_for_tests()


def _app(lab_mode="standalone", mode="required", **auth):
    app = create_app(lab_mode=lab_mode, lab_token="worker-token")
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS, **auth)
    return app


def _bearer(user_id=1) -> dict[str, str]:
    with connection() as conn:
        token, _row = create_token(conn, user_id, "test")
    return {"Authorization": f"Bearer {token}"}


def _behind_the_gate(app) -> TestClient:
    app.user_middleware.append(Middleware(_Reached))
    return TestClient(app)


def _served(app) -> list[tuple[str, str]]:
    """Every ``(method, path)`` the app serves; ``WS`` for sockets and mounts too."""
    found: set[tuple[str, str]] = set()

    def walk(routes, prefix):
        for route in routes:
            inner = getattr(route, "original_router", None)
            if inner is not None:
                walk(inner.routes, prefix + (route.include_context.prefix or ""))
                continue
            path = prefix + route.path
            methods = getattr(route, "methods", None)
            if hasattr(route, "app") and hasattr(route, "routes"):
                path, methods = path + "/package/anything", {"GET", "POST", "WS"}
            for method in methods or {"WS"}:
                found.add((method, re.sub(r"\{[^}]+\}", "x", path)))

    walk(app.routes, "")
    return sorted(found)


def _ask(client, method, path, headers=None):
    """The status, body and login challenge a request or handshake is answered with."""
    if method == "WS":
        with pytest.raises(WebSocketDenialResponse) as denied:
            with client.websocket_connect(path, headers=headers or {}):
                pass
        answer = denied.value
    else:
        answer = client.request(method, path, headers=headers)
    body = answer.json() if method != "HEAD" else None
    return answer.status_code, body, answer.headers.get("x-auth-required")


@pytest.mark.parametrize("lab_mode", ["standalone", "lab-host"])
class TestEveryRoute:
    def test_anonymous_callers_are_refused(self, accounts, lab_mode):
        app = _app(lab_mode)
        served = _served(app)
        # The walk itself must see REST, sockets and mounted package apps.
        assert {
            ("GET", "/api/sessions/active"),
            ("POST", "/api/files/write"),
            ("WS", "/ws/runtime/graph"),
            ("WS", "/api/ext/package/anything"),
        } <= set(served)
        client = _behind_the_gate(app)
        open_paths = {
            path
            for method, path in served
            if _ask(client, method, path) != (401, REFUSAL, "user")
        }
        assert open_paths == PUBLIC | OUTSIDE

    def test_a_signed_in_user_passes_everywhere(self, accounts, lab_mode):
        app = _app(lab_mode)
        served = _served(app)
        client = _behind_the_gate(app)
        assert [r for r in served if _ask(client, *r, _bearer())[0] != 299] == []

    @pytest.mark.parametrize("mode", ["optional", "off"])
    def test_other_modes_refuse_nobody(self, accounts, lab_mode, mode):
        app = _app(lab_mode, mode)
        served = _served(app)
        client = _behind_the_gate(app)
        assert [r for r in served if _ask(client, *r)[0] != 299] == []


class TestCredentials:
    PATH = "/api/files/read"

    def test_wrong_credentials_are_refused(self, accounts):
        client = _behind_the_gate(_app(admin_token="admin"))
        for headers in (
            {"Authorization": "Bearer nobody"},
            {"X-Admin-Token": "wrong"},
            {"Cookie": "kt_session=stale"},
        ):
            assert _ask(client, "GET", self.PATH, headers) == (401, REFUSAL, "user")

    def test_the_admin_token_passes_only_when_one_is_set(self, accounts):
        header = {"X-Admin-Token": "admin"}
        client = _behind_the_gate(_app(admin_token="admin"))
        assert _ask(client, "GET", self.PATH, header)[0] == 299
        client = _behind_the_gate(_app())
        for supplied in (header, {"X-Admin-Token": ""}):
            assert _ask(client, "GET", self.PATH, supplied)[0] == 401

    def test_a_browser_session_opens_requests_and_sockets(self, accounts):
        app = _app()
        client = TestClient(app)
        login = {"username": "ann", "password": "x"}
        session = client.post("/api/auth/login", json=login).cookies["kt_session"]
        cookie = {"Cookie": f"kt_session={session}"}
        client = _behind_the_gate(_app())
        for method, path in (("GET", self.PATH), ("WS", "/ws/runtime/graph")):
            assert _ask(client, method, path, cookie)[0] == 299

    def test_only_a_signed_package_file_needs_no_login(self, accounts):
        app = _app()
        token, _expires = mint_asset_token(app.state.ui_asset_secret, "pkg")
        client = _behind_the_gate(app)
        assert _ask(client, "GET", f"/api/ext/pkg/ui/{token}/main.js")[0] == 299
        for path in ("/api/ext/pkg/ui/forged/main.js", "/api/ext/pkg/data"):
            assert _ask(client, "GET", path)[0] == 401

    def test_public_paths_match_exactly(self, accounts):
        client = _behind_the_gate(_app())
        assert _ask(client, "POST", "/api/auth/login")[0] == 299
        assert _ask(client, "POST", "/api/auth/login/x")[0] == 401


class _MultiNodeService:
    """Any service that is not the local one is treated as multi-node."""


@pytest.mark.parametrize("mode", ["required", "optional", "off"])
def test_a_multi_node_service_is_not_handed_to_anonymous_callers(accounts, mode):
    """``get_service`` checks on its own, for apps mounted without the gate."""
    service = _MultiNodeService()
    set_service(service)
    app = FastAPI()
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS)

    @app.get("/probe")
    def probe(found=Depends(get_service)):
        return {"shared": found is service}

    client = TestClient(app)
    assert client.get("/probe", headers=_bearer()).json() == {"shared": True}
    anonymous = _ask(client, "GET", "/probe")
    if mode == "required":
        assert anonymous == (401, REFUSAL, "user")
    else:
        assert anonymous == (200, {"shared": True}, None)


@pytest.mark.parametrize(
    ("lab_mode", "mode", "warnings"),
    [
        ("lab-host", "required", 1),
        ("lab-host", "optional", 1),
        ("lab-host", "off", 0),
        ("standalone", "required", 0),
    ],
)
def test_start_warns_when_accounts_do_not_separate_users(
    accounts, monkeypatch, lab_mode, mode, warnings
):
    said = []
    monkeypatch.setattr(app_mod.logger, "warning", lambda text, **_: said.append(text))
    app = _app(lab_mode, mode)
    app.state.lab_bind = "127.0.0.1:0"
    with TestClient(app):
        pass
    assert sum("do not separate users" in text for text in said) == warnings
