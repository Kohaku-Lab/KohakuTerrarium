"""Who may call each route and socket once accounts are on.

The tables walk the routes ``create_app`` mounts, so a new one is covered as soon as
it exists. A route that answers without a login fails unless ``PUBLIC`` or ``OUTSIDE``
lists it, and one that changes something fails unless it is refused to users without
the admin role or ``FOR_USERS`` says why they may call it.
"""

import re

import fastapi.routing
import pytest
from fastapi import Depends, FastAPI, HTTPException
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

from tests.helpers.one_loop_client import one_loop_client

ROUNDS = 4
# The answer of a request that got past every check in front of its handler.
PASSED = 418
REFUSAL = {
    "detail": {"error": "auth_required", "message": "user authentication required"}
}
# What a client needs before it can log in, or to log out.
PUBLIC = {
    "/api/auth/capabilities",
    "/api/auth/host",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/register",
    # says "sign in" or "no administrator yet" and nothing else
    "/api/setup",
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


# Routes that change something and are open to users without the admin role. A path
# ending in ``/`` covers everything below it.
FOR_USERS = {
    # A session, project or saved session the caller names.
    "/api/sessions/": "session",
    "/api/persistence/": "session",
    "/api/projects": "session",
    "/api/projects/": "session",
    "/ws/files/": "session",
    # Work the caller started; nobody else knows its number.
    "/api/jobs/": "session",
    "/ws/sessions/": "session",
    # The caller's own account, preferences and package state.
    "/api/auth/login": "own account",
    "/api/auth/logout": "own account",
    "/api/auth/register": "own account",
    "/api/auth/me/password": "own account",
    "/api/auth/socket-ticket": "own account",
    "/api/auth/tokens": "own account",
    "/api/auth/tokens/": "own account",
    "/api/settings/ui-prefs": "own preferences",
    "/api/extensions/owner/": "own package state",
    "/api/extensions/ui/asset-token": "own package state",
    "/ws/extensions/owner": "own package state",
    # These handlers check the admin role themselves (test_admin_routes.py).
    "/api/auth/admin/": "checked in the handler",
    "/api/auth/invitations": "checked in the handler",
    "/api/auth/invitations/": "checked in the handler",
    "/api/auth/users": "checked in the handler",
    "/api/auth/users/": "checked in the handler",
    # Answers a question and stores nothing.
    "/api/app/check": "no change",
    "/api/app/feeds/probe": "no change",
    "/api/catalog/schema": "no change",
    "/api/catalog/templates/render": "no change",
    "/api/catalog/validate/": "no change",
    "/api/settings/drives/validate": "no change",
    "/api/studio/module_schema": "no change",
    "/api/studio/starters/preview": "no change",
    "/api/studio/templates/render": "no change",
    "/api/studio/validate/": "no change",
    "/ws/changes": "no change",
    "/ws/daemon/logs": "no change",
    "/ws/logs": "no change",
    "/ws/runtime/graph": "no change",
    # Files of the host: every user reaches what the server process reaches.
    "/api/files/": "files",
    "/api/catalog/creatures": "files",
    "/api/catalog/creatures/": "files",
    "/api/catalog/manifest/sync": "files",
    "/api/catalog/modules/": "files",
    "/api/catalog/workspace/": "files",
    "/api/studio/creatures": "files",
    "/api/studio/creatures/": "files",
    "/api/studio/modules/": "files",
    "/api/studio/workspace/": "files",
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
    app = create_app(
        lab_mode=lab_mode, lab_bind="127.0.0.1:0", lab_token="worker-token"
    )
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS, **auth)
    return app


def _bearer(user_id=1) -> dict[str, str]:
    with connection() as conn:
        token, _row = create_token(conn, user_id, "test")
    return {"Authorization": f"Bearer {token}"}


def _named_bearer(name, role) -> dict[str, str]:
    with connection() as conn:
        user = create_user(conn, name, "x", role=role, bcrypt_rounds=ROUNDS)
    return _bearer(user.id)


def _behind_the_gate(app, client=TestClient):
    app.user_middleware.append(Middleware(_Reached))
    return client(app)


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
        with _behind_the_gate(app, one_loop_client) as client:
            open_paths = {
                path
                for method, path in served
                if _ask(client, method, path) != (401, REFUSAL, "user")
            }
        assert open_paths == PUBLIC | OUTSIDE

    def test_a_signed_in_user_passes_everywhere(self, accounts, lab_mode):
        app = _app(lab_mode)
        served = _served(app)
        user = _bearer()
        with _behind_the_gate(app, one_loop_client) as client:
            assert [r for r in served if _ask(client, *r, user)[0] != 299] == []

    @pytest.mark.parametrize("mode", ["optional", "off"])
    def test_other_modes_refuse_nobody(self, accounts, lab_mode, mode):
        app = _app(lab_mode, mode)
        served = _served(app)
        with _behind_the_gate(app, one_loop_client) as client:
            assert [r for r in served if _ask(client, *r)[0] != 299] == []


def _for_users(path) -> str | None:
    """The ``FOR_USERS`` entry that covers ``path``."""
    return next(
        (e for e in FOR_USERS if path == e or e.endswith("/") and path.startswith(e)),
        None,
    )


def _changing(app) -> list[tuple[str, str]]:
    """Every route that may change something; package apps check on their own."""
    return [
        (method, path)
        for method, path in _served(app)
        if method not in ("GET", "HEAD", "OPTIONS") and "/package/" not in path
    ]


@pytest.fixture
def stop_before_handlers(monkeypatch):
    """End every request once its dependencies ran, so no handler does anything."""
    solve = fastapi.routing.solve_dependencies

    async def solve_and_stop(**kwargs):
        await solve(**kwargs)
        raise HTTPException(PASSED)

    monkeypatch.setattr(fastapi.routing, "solve_dependencies", solve_and_stop)


def _refusal(client, method, path, headers) -> tuple[int, str] | None:
    """Status and error of a refusal, ``None`` when the caller got to the handler."""
    if method == "WS":
        with pytest.raises(WebSocketDenialResponse) as denied:
            with client.websocket_connect(path, headers=headers):
                pass
        answer = denied.value
    else:
        answer = client.request(method, path, headers=headers)
    if answer.status_code in (401, 403):
        return answer.status_code, answer.json()["detail"]["error"]
    # 409: a workspace route without an open workspace, also before its handler.
    assert answer.status_code in (PASSED, 409), (method, path, answer.status_code)
    return None


@pytest.mark.usefixtures("stop_before_handlers")
class TestHostWideRoutes:
    """Only operators change the host when accounts are on."""

    LAB = ("POST", "/api/lab/pairing-tokens/rotate")

    @pytest.mark.parametrize("mode", ["required", "optional"])
    def test_a_changing_route_is_refused_to_users_or_declared(self, accounts, mode):
        app = _app("lab-host", mode)
        routes = _changing(app)
        with one_loop_client(app, raise_server_exceptions=False) as client:
            user, admin = _bearer(), _named_bearer("boss", "admin")
            refused = {r for r in routes if _refusal(client, *r, user) is not None}
            # The walk must see the lab, deploy, update and settings routes.
            assert {
                self.LAB,
                ("POST", "/api/nodes/x/deploy/creature"),
                ("WS", "/ws/app/update"),
                ("POST", "/api/settings/keys"),
                ("POST", "/api/catalog/packages/install"),
            } <= refused
            undeclared = [
                r for r in routes if r not in refused and not _for_users(r[1])
            ]
            assert (
                undeclared == []
            ), "refuse these to users, or declare them in FOR_USERS"
            assert [r for r in refused if _for_users(r[1])] == []
            used = {_for_users(path) for _method, path in routes}
            assert set(FOR_USERS) - used == set()

            assert {_refusal(client, *r, user) for r in refused} == {
                (403, "admin_only")
            }
            assert {_refusal(client, *r, {}) for r in refused} == {
                (401, "auth_required")
            }
            assert [r for r in routes if _refusal(client, *r, admin)] == []

    def test_an_admin_token_stands_in_for_the_role(self, accounts):
        app = _app("lab-host", admin_token="secret")
        routes = _changing(app)
        with one_loop_client(app, raise_server_exceptions=False) as client:
            user = _bearer()
            refused = {r for r in routes if _refusal(client, *r, user) is not None}
            assert {_refusal(client, *r, user) for r in refused} == {
                (401, "admin_required")
            }
            token = {"X-Admin-Token": "secret"}
            left = {r: _refusal(client, *r, user | token) for r in refused}
            # Package UI asks for the role as well.
            assert {r for r, refusal in left.items() if refusal} == {
                ("PUT", "/api/extensions/ui/x")
            }
            # Without a login the token opens what needs no user's engine.
            alone = {r: _refusal(client, *r, token) for r in refused}
            assert alone[self.LAB] is None and alone[("WS", "/ws/app/update")] is None
            assert alone[("POST", "/api/catalog/packages/install")] is None
            assert alone[("POST", "/api/nodes/x/deploy/creature")] == (
                401,
                "auth_required",
            )

    @pytest.mark.parametrize("admin_token", ["", "secret"])
    def test_without_accounts_only_the_token_routes_ask(self, accounts, admin_token):
        app = _app("lab-host", "off", admin_token=admin_token)
        routes = _changing(app)
        with one_loop_client(app, raise_server_exceptions=False) as client:
            asked = {
                r for r in routes if _refusal(client, *r, {}) == (401, "admin_required")
            }
            assert self.LAB not in asked and ("WS", "/ws/app/update") not in asked
            assert (("POST", "/api/settings/keys") in asked) == bool(admin_token)
            assert bool(asked) == bool(admin_token)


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

    def test_a_page_of_another_origin_can_ask_and_read_the_refusal(self, accounts):
        client = _behind_the_gate(_app())
        origin = {"Origin": "http://elsewhere.test"}
        preflight = client.options(
            self.PATH,
            headers=origin
            | {
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        assert preflight.status_code == 200
        for answer in (preflight, client.get(self.PATH, headers=origin)):
            assert answer.headers["access-control-allow-origin"] == "*"
        assert answer.status_code == 401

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
    with TestClient(app):
        pass
    assert sum("do not separate users" in text for text in said) == warnings
