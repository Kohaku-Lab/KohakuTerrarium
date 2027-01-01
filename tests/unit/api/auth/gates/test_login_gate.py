"""Who may call each route and socket once accounts are on.

The tables walk the routes ``create_app`` mounts, so a new one is covered as soon as
it exists. A route that answers without a login fails unless ``PUBLIC`` or ``OUTSIDE``
lists it, and one that changes something fails unless it is refused to users without
the admin role or ``FOR_USERS`` says why they may call it.
"""

import fastapi.routing
import pytest
from fastapi import Depends, FastAPI, HTTPException, WebSocket
from fastapi.testclient import TestClient
from starlette.middleware import Middleware
from starlette.responses import JSONResponse
from starlette.testclient import WebSocketDenialResponse

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.dependencies import login_required_error
from kohakuterrarium.api.auth.gates.asset_token import mint_asset_token
from kohakuterrarium.api.deps import get_service, set_service

from tests.helpers.network.one_loop_client import one_loop_client
from tests.helpers.network.served_routes import served_routes

ROUNDS = 4
# The answer of a request that got past every check in front of its handler.
PASSED = 418
REFUSAL = {"detail": login_required_error().detail}
# What a client needs before it can log in, or to log out.
PUBLIC = {
    "/api/auth/capabilities",
    # makes the first administrator, for somebody at the computer or with a token
    "/api/auth/first-admin",
    "/api/auth/host",
    "/api/auth/login",
    "/api/auth/logout",
    "/api/auth/register",
    # says "sign in" or "no administrator yet" and nothing else
    "/api/setup",
    # An invitation or the key it gave is checked by the route itself.
    "/api/link/join",
    "/api/link/call",
    "/api/link/kt-link.py",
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
    "/api/pearls/": "session",
    "/api/projects": "session",
    "/api/projects/": "session",
    # Who may run commands here may run them elsewhere; an account with limits is refused
    # but for a look at a place that is open to it (test_account_kinds.py).
    "/api/places": "own work",
    "/api/places/": "own work",
    "/ws/files/": "session",
    # Work the caller started; nobody else knows its number.
    "/api/jobs/": "session",
    "/ws/sessions/": "session",
    # The caller's own account, preferences, package state and Gems.
    "/api/node/start": "own creatures",
    "/api/node/restart": "own creatures",
    "/api/gems": "own Gems",
    "/api/gems/": "own Gems",
    "/api/given/": "own account",
    "/api/looks": "own pictures",
    "/api/looks/": "own pictures",
    # Only the one pack KT names, checked by its checksum.
    "/api/stickers/": "own stickers",
    "/api/symbionts/": "own Symbionts",
    # What the caller has seen of the lessons, kept with their preferences.
    "/api/lessons/": "own preferences",
    "/api/auth/login": "own account",
    "/api/auth/first-admin": "own account",
    "/api/auth/logout": "own account",
    "/api/auth/register": "own account",
    "/api/auth/me/password": "own account",
    "/api/auth/socket-ticket": "own account",
    "/api/auth/logins/": "own account",
    "/api/auth/tokens": "own account",
    "/api/auth/tokens/": "own account",
    "/api/remote-access/self/leave": "own device",
    "/api/remote-access/self/elsewhere": "own device",
    "/api/remote-access/mine/": "own phone",
    "/api/push/devices": "own device",
    "/api/push/devices/": "own device",
    "/api/settings/ui-prefs": "own preferences",
    # The model and its key are those of the administrator, the words the caller's own.
    "/api/voice/hear": "own recording",
    # A device of the caller tells it, and only their own creatures and Gems hear of it.
    "/api/happenings": "own devices",
    "/api/voice/say": "own answer",
    "/api/settings/voice/words": "own words",
    "/api/extensions/owner/": "own package state",
    "/api/extensions/ui/asset-token": "own package state",
    "/ws/extensions/owner": "own package state",
    # These handlers check the admin role themselves (test_admin_routes.py).
    "/api/auth/admin/": "checked in the handler",
    "/api/auth/invitations": "checked in the handler",
    "/api/auth/invitations/": "checked in the handler",
    "/api/auth/users": "checked in the handler",
    "/api/auth/users/": "checked in the handler",
    # Installs a package only for who may change the host, and else says whom to ask.
    "/api/programs/x/prepare": "checked in the handler",
    # Answers a question and stores nothing.
    "/api/app/check": "no change",
    "/api/app/feeds/probe": "no change",
    "/api/catalog/schema": "no change",
    "/api/catalog/templates/render": "no change",
    "/api/catalog/validate/": "no change",
    "/api/settings/drives/validate": "no change",
    "/api/studio/module_schema": "no change",
    # Asks the sources of the packages what is newer, and installs nothing.
    "/api/studio/packages/look": "no change",
    "/api/studio/starters/preview": "no change",
    "/api/studio/templates/render": "no change",
    "/api/studio/validate/": "no change",
    "/ws/changes": "no change",
    "/ws/logs": "no change",
    "/ws/runtime/graph": "no change",
    # Where the user is in their own page, for the managers of their account.
    "/ws/page": "own account",
    # An agent outside KT, in the session its invitation names.
    "/api/link/": "session",
    # Files of the host: every user reaches what the server process reaches.
    "/api/files/": "files",
    "/api/catalog/creatures": "files",
    "/api/catalog/creatures/": "files",
    "/api/catalog/manifest/sync": "files",
    "/api/catalog/modules/": "files",
    "/api/catalog/teams/": "files",
    # Their own shelf, and back only into a folder they may write in.
    "/api/catalog/deleted/": "files",
    "/api/catalog/workspace/open": "files",
    "/api/catalog/workspace/close": "files",
    "/api/registry/x/copy": "files",
    "/api/catalog/packages/x/copy": "files",
    "/api/studio/creatures": "files",
    "/api/studio/creatures/": "files",
    "/api/studio/modules/": "files",
    "/api/studio/teams/": "files",
    # Their own shelf, and back only into a folder they may write in.
    "/api/studio/deleted/": "files",
    "/api/studio/raise/": "files",
    "/api/studio/workspace/open": "files",
    "/api/studio/workspace/close": "files",
    "/api/studio/workspace/manifest/sync": "files",
}
# Under one of these prefixes, but for operators.
FOR_OPERATORS = {
    # The key store is of the whole KT.
    "/api/studio/raise/x/x/values",
    # How long deleted sessions are kept, also those of the other accounts.
    "/api/sessions/deleted/days",
}


# What the admin token protects also where nobody has an account.
HOST_SETTINGS = (
    "/api/settings/keys",
    "/api/settings/backends",
    "/api/settings/profiles",
    "/api/settings/default-model",
    "/api/settings/mcp",
    "/api/settings/config-files/",
    "/api/registry/",
    "/api/extensions/ui/",
)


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


class TestEveryRoute:
    @pytest.mark.parametrize("lab_mode", ["standalone", "lab-host"])
    def test_anonymous_callers_are_refused(self, accounts, lab_mode):
        app = _app(lab_mode)
        served = served_routes(app)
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

    @pytest.mark.parametrize("mode", ["required", "optional", "off"])
    def test_nobody_else_is_refused(self, accounts, mode):
        """A signed-in user with accounts on, anybody where they are not required."""
        app = _app("lab-host", mode)
        served = served_routes(app)
        login = _bearer() if mode == "required" else {}
        with _behind_the_gate(app, one_loop_client) as client:
            assert [r for r in served if _ask(client, *r, login)[0] != 299] == []


def _for_users(path) -> str | None:
    """The ``FOR_USERS`` entry that covers ``path``."""
    if path in FOR_OPERATORS:
        return None
    return next(
        (e for e in FOR_USERS if path == e or e.endswith("/") and path.startswith(e)),
        None,
    )


def _changing(app) -> list[tuple[str, str]]:
    """Every route that may change something; package apps check on their own."""
    return [
        (method, path)
        for method, path in served_routes(app)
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
    # Before the handler too: no workspace is open, or no Gem has that name.
    missing = 404 if path.startswith("/api/gems/") else 409
    assert answer.status_code in (PASSED, missing), (method, path, answer.status_code)
    return None


def _at_the_computer(app):
    """A client on the server's own machine: some routes answer nobody else."""
    return one_loop_client(
        app,
        raise_server_exceptions=False,
        base_url="http://127.0.0.1",
        client=("127.0.0.1", 5000),
    )


@pytest.mark.usefixtures("stop_before_handlers")
class TestHostWideRoutes:
    """Only operators change the host when accounts are on."""

    LAB = ("POST", "/api/lab/pairing-tokens/rotate")

    @pytest.mark.parametrize("mode", ["required", "optional"])
    def test_a_changing_route_is_refused_to_users_or_declared(self, accounts, mode):
        app = _app("lab-host", mode)
        routes = _changing(app)
        with _at_the_computer(app) as client:
            user, admin = _bearer(), _named_bearer("boss", "admin")
            refused = {r for r in routes if _refusal(client, *r, user) is not None}
            # The walk must see the lab, deploy, update and settings routes.
            assert {
                self.LAB,
                ("POST", "/api/nodes/x/deploy/creature"),
                ("WS", "/ws/app/update"),
                ("POST", "/api/settings/keys"),
                ("POST", "/api/catalog/packages/install"),
                ("POST", "/api/programs/x/kept"),
                ("DELETE", "/api/programs/x/sign-in"),
                ("WS", "/ws/programs/x/sign-in"),
            } <= refused
            undeclared = [
                r for r in routes if r not in refused and not _for_users(r[1])
            ]
            assert (
                undeclared == []
            ), "refuse these to users, or declare them in FOR_USERS"
            assert [r for r in refused if _for_users(r[1])] == []
            assert FOR_OPERATORS <= {path for _method, path in refused}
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
        # Without a login the workers are those of the first administrator.
        with connection() as conn:
            create_user(conn, "boss", "x", role="admin", bcrypt_rounds=ROUNDS)
        routes = _changing(app)
        with _at_the_computer(app) as client:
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
        with _at_the_computer(app) as client:
            asked = {
                r for r in routes if _refusal(client, *r, {}) == (401, "admin_required")
            }
            assert self.LAB not in asked and ("WS", "/ws/app/update") not in asked
            settings = {
                r
                for r in routes
                if r[1].startswith(HOST_SETTINGS) and not _for_users(r[1])
            }
            assert len(settings) > 15
            assert settings - asked == (set() if admin_token else settings)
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

    def test_only_a_signed_package_file_needs_no_login(self, accounts):
        app = _app()
        token, _expires = mint_asset_token(app.state.ui_asset_secret, "pkg")
        client = _behind_the_gate(app)
        assert _ask(client, "GET", f"/api/ext/pkg/ui/{token}/main.js")[0] == 299
        for path in ("/api/ext/pkg/ui/forged/main.js", "/api/ext/pkg/data"):
            assert _ask(client, "GET", path)[0] == 401

    @pytest.mark.parametrize("auth", [{}, {"mode": "off", "host_token": "t"}])
    def test_a_page_of_another_origin_can_ask_and_read_the_refusal(
        self, accounts, auth
    ):
        client = _behind_the_gate(_app(**auth))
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


@pytest.mark.parametrize("path", ["login", "register", "first-admin"])
def test_who_signs_in_sends_no_more_than_a_name_and_a_password(accounts, path):
    """Anybody may send there, and all of it was kept in memory and compared."""
    client = TestClient(_app(), client=("127.0.0.1", 5))

    def answers(**changed) -> int:
        body = {"username": "ann", "password": "wrong", **changed}
        return client.post(f"/api/auth/{path}", json=body).status_code

    assert answers() not in (413, 422)
    assert answers(username="a" * 300) == answers(password="a" * 5000) == 422
    assert answers(password="a" * 100_000) == 413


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

    @app.websocket("/probe")
    async def socket(websocket: WebSocket, found=Depends(get_service)):
        await websocket.accept()
        await websocket.send_json({"shared": found is service})

    client = TestClient(app)
    assert client.get("/probe", headers=_bearer()).json() == {"shared": True}
    if mode == "required":
        for method in ("GET", "WS"):
            assert _ask(client, method, "/probe") == (401, REFUSAL, "user")
    else:
        assert client.get("/probe").json() == {"shared": True}
        with client.websocket_connect("/probe") as opened:
            assert opened.receive_json() == {"shared": True}
