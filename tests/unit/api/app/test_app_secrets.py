"""``/api/app/secret-store``: API keys in the system keychain, opt in."""

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

keyring = pytest.importorskip("keyring")
from keyring.backend import KeyringBackend  # noqa: E402
from keyring.backends import fail  # noqa: E402

from kohakuterrarium.api.routes.app import secrets as app_secrets  # noqa: E402
from kohakuterrarium.llm.profiles import api_keys  # noqa: E402

URL = "/api/app/secret-store"


class MemoryKeyring(KeyringBackend):
    priority = 5

    def __init__(self):
        super().__init__()
        self.items = {}

    def get_password(self, service, username):
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        self.items[(service, username)] = password

    def delete_password(self, service, username):
        del self.items[(service, username)]


@pytest.fixture
def vault():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def client():
    api_keys.save_api_key("openai", "sk-route-secret")
    app = FastAPI()
    app.include_router(app_secrets.router, prefix="/api/app")
    return TestClient(app)


def test_switching_moves_the_keys_and_back(vault, client):
    assert client.get(URL).json() == {
        "mode": "file",
        "active": False,
        "available": True,
        "backend": "MemoryKeyring",
        "locked_by": "",
    }
    on = client.post(URL, json={"mode": "keychain"}).json()
    assert (on["mode"], on["active"], on["moved"]) == ("keychain", True, 1)
    assert vault.items[("KohakuTerrarium", "openai")] == "sk-route-secret"
    off = client.post(URL, json={"mode": "file"}).json()
    assert (off["mode"], off["active"], off["moved"]) == ("file", False, 1)
    assert vault.items == {}
    assert api_keys.get_api_key("openai") == "sk-route-secret"


@pytest.mark.parametrize(
    "why, available, locked_by, told",
    [
        # Run from its source, KT shares the keychain with the installed one.
        ("source", False, "", "source mode"),
        ("no keychain", False, "", "no system keychain"),
        ("environment", True, "KT_SECRET_STORE", "KT_SECRET_STORE"),
    ],
)
def test_where_it_cannot_be_switched_no_key_moves(
    vault, client, monkeypatch, why, available, locked_by, told
):
    if why == "source":
        client.app.state.desktop_source = True
    elif why == "no keychain":
        keyring.set_keyring(fail.Keyring())
    else:
        monkeypatch.setenv("KT_SECRET_STORE", "file")
    now = client.get(URL).json()
    assert (now["available"], now["locked_by"]) == (available, locked_by)
    answer = client.post(URL, json={"mode": "keychain"})
    assert answer.status_code == 409 and told in answer.json()["detail"]
    assert vault.items == {} and api_keys.get_api_key("openai") == "sk-route-secret"
    # A value that means nothing decides nothing.
    monkeypatch.setenv("KT_SECRET_STORE", "cloud")
    assert client.get(URL).json()["locked_by"] == ""
