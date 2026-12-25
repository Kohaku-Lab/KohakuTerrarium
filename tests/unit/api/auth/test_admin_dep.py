"""Who may change what belongs to the whole server: the admin token or the admin role."""

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import USER_SCOPE_KEY, verify_admin_token
from kohakuterrarium.api.ext import caller_is_admin, require_admin


def _app(config: AuthConfig) -> FastAPI:
    app = FastAPI()
    app.state.auth_config = config

    @app.post("/mutate", dependencies=[Depends(verify_admin_token)])
    def mutate() -> dict[str, str]:
        return {"status": "ok"}

    return app


def test_without_accounts_the_token_alone_decides():
    app = _app(AuthConfig())
    with TestClient(app) as client:
        assert client.post("/mutate").status_code == 200
        app.state.auth_config = AuthConfig(admin_token="secret")
        for sent in (None, "", "s", "secre", "secrett"):
            headers = {} if sent is None else {"X-Admin-Token": sent}
            refused = client.post("/mutate", headers=headers)
            assert refused.status_code == 401
            assert refused.json()["detail"]["error"] == "admin_required"
            # The page asks for the admin token then, not for a login.
            assert refused.headers["x-auth-required"] == "admin"
        given = client.post("/mutate", headers={"X-Admin-Token": "secret"})
        assert given.status_code == 200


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
def test_with_accounts_the_role_and_the_token_open_the_same_gate(
    token, role, sent, gate, package
):
    config = AuthConfig(multi_user="required", admin_token=token)
    user = role and User(1, "ann", role, True, "", None)
    app = _app(config)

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
