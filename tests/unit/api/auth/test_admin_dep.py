"""Unit tests for :func:`verify_admin_token`.

The dependency is a thin admin gate.  Off when ``admin_token`` empty and
there are no accounts; on, requires the ``X-Admin-Token`` header to
constant-time-equal the configured secret, or a user with the admin role;
raises 401 with a structured detail body on miss.
The 401 carries ``X-Auth-Required: admin`` so the frontend can
distinguish "needs admin pswd" from "needs login."
"""

import pytest
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY, verify_admin_token
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.ext import caller_is_admin, require_admin


def _make_app(config: AuthConfig) -> FastAPI:
    app = FastAPI()
    app.state.auth_config = config
    router = APIRouter()

    @router.post("/mutate", dependencies=[Depends(verify_admin_token)])
    def mutate() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/read")
    def read() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)
    return app


class TestAdminDepOff:
    def test_no_admin_token_lets_mutate_through(self):
        cfg = AuthConfig()  # admin_token = ""
        with TestClient(_make_app(cfg)) as client:
            resp = client.post("/mutate")
        assert resp.status_code == 200

    def test_no_admin_token_lets_read_through(self):
        # Sanity — read route never had the dep; should also pass.
        cfg = AuthConfig()
        with TestClient(_make_app(cfg)) as client:
            resp = client.get("/read")
        assert resp.status_code == 200


class TestAdminDepOn:
    def test_mutate_without_header_is_401(self):
        cfg = AuthConfig(admin_token="secret")
        with TestClient(_make_app(cfg)) as client:
            resp = client.post("/mutate")
        assert resp.status_code == 401
        body = resp.json()
        assert body["detail"]["error"] == "admin_required"

    def test_mutate_with_wrong_header_is_401(self):
        cfg = AuthConfig(admin_token="secret")
        with TestClient(_make_app(cfg)) as client:
            resp = client.post("/mutate", headers={"X-Admin-Token": "wrong"})
        assert resp.status_code == 401

    def test_mutate_with_correct_header_passes(self):
        cfg = AuthConfig(admin_token="secret")
        with TestClient(_make_app(cfg)) as client:
            resp = client.post("/mutate", headers={"X-Admin-Token": "secret"})
        assert resp.status_code == 200

    def test_401_carries_distinguishing_header(self):
        # X-Auth-Required: admin lets the frontend's connection state
        # machine raise the admin-password modal instead of re-prompting
        # login.  Critical UX contract.
        cfg = AuthConfig(admin_token="secret")
        with TestClient(_make_app(cfg)) as client:
            resp = client.post("/mutate")
        lower_keys = {k.lower(): v for k, v in resp.headers.items()}
        assert lower_keys.get("x-auth-required") == "admin"

    def test_read_route_unaffected(self):
        # Read route doesn't carry the dep — even with admin on, GET
        # /read should always pass.
        cfg = AuthConfig(admin_token="secret")
        with TestClient(_make_app(cfg)) as client:
            resp = client.get("/read")
        assert resp.status_code == 200


class TestConstantTimeCompare:
    @pytest.mark.parametrize("wrong", ["", "s", "se", "secre", "secrett", "zzzz"])
    def test_all_wrong_get_identical_rejection_shape(self, wrong):
        cfg = AuthConfig(admin_token="secret")
        with TestClient(_make_app(cfg)) as client:
            resp = client.post("/mutate", headers={"X-Admin-Token": wrong})
        assert resp.status_code == 401


class TestConfigSnapshotEffective:
    def test_flipping_config_at_runtime_takes_effect(self):
        app = _make_app(AuthConfig())
        with TestClient(app) as client:
            # No admin token → mutate passes.
            assert client.post("/mutate").status_code == 200
            # Flip on → 401.
            app.state.auth_config = AuthConfig(admin_token="secret")
            assert client.post("/mutate").status_code == 401
            # With correct header → pass.
            assert (
                client.post("/mutate", headers={"X-Admin-Token": "secret"}).status_code
                == 200
            )


class TestAccounts:
    """With accounts on, the admin role and the admin token open the same gate."""

    @pytest.mark.parametrize("token", ["", "secret"])
    @pytest.mark.parametrize(
        ("role", "sent", "gate", "package"),
        [
            ("admin", "", 200, 200),
            ("admin", "wrong", 200, 200),
            ("user", "", 403, 403),
            ("user", "secret", 403, 403),
            (None, "", 401, 401),
        ],
    )
    def test_who_may_change_the_host(self, token, role, sent, gate, package):
        config = AuthConfig(multi_user="required", admin_token=token)
        user = role and User(1, "ann", role, True, "", None)
        app = _make_app(config)

        @app.middleware("http")
        async def sign_in(request, call_next):
            request.scope[USER_SCOPE_KEY] = user
            request.scope["said"] = caller_is_admin(request, user)
            return await call_next(request)

        @app.post("/package", dependencies=[Depends(require_admin)])
        def of_a_package(request: Request) -> dict[str, bool]:
            return {"said": request.scope["said"]}

        headers = {"X-Admin-Token": sent} if sent else {}
        with TestClient(app) as client:
            answers = [client.post(p, headers=headers) for p in ("/mutate", "/package")]
        if token and role != "admin":
            gate = 200 if sent == token else 401
            package = 403 if sent == token else 401
        assert [a.status_code for a in answers] == [gate, package]
        if package == 200:
            assert answers[1].json() == {"said": True}
