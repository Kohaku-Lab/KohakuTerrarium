"""Unit tests for ``api/ext/routes.py`` — listing, enable toggle, asset tokens."""

from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig


def _client(auth: AuthConfig | None = None) -> TestClient:
    app = create_app()
    if auth is not None:
        app.state.auth_config = auth
    return TestClient(app)


def _by_name(resp):
    return {p["package"]: p for p in resp.json()["packages"]}


def test_listing_reports_contributions_enable_state_and_dev_url(
    ui_package, monkeypatch, reset_service
):
    ui_package("alpha")
    ui_package("broken", ui={"entry": "../x.js"})
    monkeypatch.setenv("KT_UI_DEV", "alpha=http://localhost:5174/src/index.js, junk")
    with _client() as client:
        listing = _by_name(client.get("/api/extensions/ui"))
    alpha = listing["alpha"]
    assert alpha["enabled"] is True
    assert alpha["choice"] is None
    assert alpha["dev_url"] == "http://localhost:5174/src/index.js"
    assert [c["owner"] for c in alpha["contributes"]] == [
        "package:alpha",
        "plugin:counter",
    ]
    assert alpha["has_handler"] and alpha["has_api"]
    assert listing["broken"]["enabled"] is False
    assert "without '..'" in listing["broken"]["error"]


def test_a_choice_holds_at_once_and_null_restores_the_default(
    ui_package, reset_service
):
    ui_package("alpha")
    with _client() as client:
        resp = client.put("/api/extensions/ui/alpha", json={"enabled": False})
        assert resp.status_code == 200
        assert _by_name(resp)["alpha"]["enabled"] is False
        assert _by_name(client.get("/api/extensions/ui"))["alpha"]["choice"] is False
        token = client.post("/api/extensions/ui/asset-token", json={"package": "alpha"})
        assert token.status_code == 404
        assert client.get("/api/ext/alpha/hello").status_code == 404
        resp = client.put("/api/extensions/ui/alpha", json={"enabled": None})
        assert _by_name(resp)["alpha"]["enabled"] is True
        assert (
            client.put("/api/extensions/ui/nope", json={"enabled": True}).status_code
            == 404
        )


def test_multi_user_hosts_show_package_ui_and_need_a_user(ui_package, reset_service):
    ui_package("alpha")
    with _client(AuthConfig(multi_user="required")) as client:
        assert client.get("/api/extensions/ui").status_code == 401
        resp = client.post("/api/extensions/ui/asset-token", json={"package": "alpha"})
        assert resp.status_code == 401
        # Anonymous callers never reach the toggle under required L4 either.
        assert (
            client.put("/api/extensions/ui/alpha", json={"enabled": True}).status_code
            == 401
        )
    with _client(AuthConfig(multi_user="optional")) as client:
        alpha = _by_name(client.get("/api/extensions/ui"))["alpha"]
        assert alpha["enabled"] is True and alpha["choice"] is None
        # Anonymous users are not admins.
        assert (
            client.put("/api/extensions/ui/alpha", json={"enabled": False}).status_code
            == 401
        )
