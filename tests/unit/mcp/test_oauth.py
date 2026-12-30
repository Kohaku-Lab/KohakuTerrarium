"""SDK provider lifetime, restore, and challenge behavior."""

import asyncio
import json
from urllib.parse import parse_qs

import pytest
from mcp.shared.auth import (
    OAuthClientInformationFull,
    OAuthMetadata,
    OAuthToken,
    ProtectedResourceMetadata,
)

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp import oauth
from kohakuterrarium.mcp.client import MCPServerConfig
from kohakuterrarium.mcp.diagnose import HandshakeObserver
from kohakuterrarium.mcp.sdk import http

URL = "https://resource.example/mcp"
ISSUER = "https://issuer.example/"


class Memory:
    value = None

    def get_password(self, *args):
        return self.value

    def set_password(self, service, key, value):
        self.value = value

    def delete_password(self, *args):
        self.value = None


@pytest.fixture
def memory(monkeypatch):
    db = Memory()
    monkeypatch.setattr(oauth, "keyring", db)
    return db


def config(**kwargs):
    return MCPServerConfig.from_entry(
        dict(name="example", url=URL, transport="streamable_http") | kwargs
    )


async def test_sharing_and_static_credentials(memory, monkeypatch):
    p = oauth.auth_for(config())
    assert p is oauth.auth_for(config(oauth=False))
    assert p is not oauth.auth_for(config(name="other"))
    for header in ["Authorization", "HOST", "Cookie", "x-api-key"]:
        assert oauth.auth_for(config(headers={header: "static"})) is None
    assert oauth.auth_for(config(url="http://remote.example/mcp")) is None
    monkeypatch.setattr(oauth, "keyring", None)
    assert oauth.auth_for(config()) is None


async def test_public_without_backend(memory, monkeypatch):
    def locked(*args):
        raise RuntimeError("locked")

    monkeypatch.setattr(memory, "get_password", locked)
    p = oauth.auth_for(config())

    async def send(self, request):
        return http.Response(200, json={"ok": True})

    monkeypatch.setattr(http.AsyncHTTPTransport, "handle_async_request", send)
    async with HandshakeObserver("streamable_http").client_factory(auth=p) as c:
        assert (await c.post(URL)).json() == {"ok": True}
    assert p.callback is None


@pytest.mark.parametrize("resource", [None, "https://resource.example/"])
async def test_refresh_and_logout(memory, monkeypatch, resource):
    p = oauth.auth_for(config())
    await p._initialize()
    ctx = p.context
    ctx.oauth_metadata = OAuthMetadata(
        issuer=ISSUER,
        authorization_endpoint=ISSUER + "auth",
        token_endpoint=ISSUER + "custom",
        response_types_supported=["code"],
    )
    if resource:
        ctx.protected_resource_metadata = ProtectedResourceMetadata(
            resource=resource, authorization_servers=[ISSUER]
        )
    await ctx.storage.set_client_info(
        OAuthClientInformationFull(
            client_id="client",
            issuer=ISSUER,
            redirect_uris=["http://127.0.0.1:5050/callback"],
        )
    )
    ctx.token_expiry_time = 1
    await ctx.storage.set_tokens(
        OAuthToken(
            access_token="expired", token_type="Bearer", refresh_token="retained"
        )
    )
    monkeypatch.setattr(oauth, "_live", {})
    cold = oauth.auth_for(config())
    calls = []

    async def send(self, request):
        calls.append(str(request.url))
        if request.url.path == "/custom":
            assert b"refresh_token=retained" in request.content
            assert parse_qs(request.content.decode()).get("resource") == (
                [resource] if resource else None
            )
            await asyncio.sleep(0)
            return http.Response(
                200, json=dict(access_token="new", token_type="Bearer", expires_in=3600)
            )
        assert request.headers["authorization"] == "Bearer new"
        return http.Response(200)

    monkeypatch.setattr(http.AsyncHTTPTransport, "handle_async_request", send)
    async with HandshakeObserver("streamable_http").client_factory(auth=cold) as c:
        await asyncio.gather(c.post(URL), c.post(URL))
    assert calls == [ISSUER + "custom", URL, URL]
    assert json.loads(memory.value)["token"]["refresh_token"] == "retained"
    assert cold.context.current_tokens.refresh_token == "retained"
    await cold.context.storage.set_tokens(
        OAuthToken(access_token="relogin", token_type="Bearer")
    )
    assert json.loads(memory.value)["token"]["refresh_token"] is None
    oauth.logout(config())
    with pytest.raises(MCPConfigError, match="changed"):
        await cold.context.storage.save()
    assert memory.value is None


@pytest.mark.skipif(
    "bound_issuer" not in OAuthToken.model_fields,
    reason="this version of the library always asks for a sign-in after a 401",
)
async def test_a_grant_kept_by_the_first_version_is_refreshed_after_a_401(
    memory, monkeypatch
):
    """Fault: the library drops a grant without an issuer, and the user signs in again."""
    about = dict(
        issuer=ISSUER,
        authorization_endpoint=ISSUER + "auth",
        token_endpoint=ISSUER + "token",
        response_types_supported=["code"],
    )
    client = dict(
        client_id="client",
        issuer=ISSUER,
        redirect_uris=["http://127.0.0.1:5050/callback"],
    )
    kept = dict(access_token="old", token_type="Bearer", refresh_token="kept")
    grant = dict(client=client, metadata=about, token=kept, expires=None)
    memory.value = json.dumps(grant)
    home = URL.removesuffix("/mcp") + "/"

    async def send(self, request):
        path = request.url.path
        if "oauth-protected-resource" in path:
            found = dict(resource=home, authorization_servers=[ISSUER])
            return http.Response(200, json=found)
        if ".well-known" in path:
            return http.Response(200, json=about)
        if path == "/token":
            assert b"refresh_token=kept" in request.content
            return http.Response(
                200, json=dict(access_token="new", token_type="Bearer")
            )
        taken = request.headers["authorization"] == "Bearer new"
        return http.Response(200 if taken else 401)

    monkeypatch.setattr(http.AsyncHTTPTransport, "handle_async_request", send)
    auth = oauth.auth_for(config())
    async with HandshakeObserver("streamable_http").client_factory(auth=auth) as c:
        assert (await c.post(URL)).status_code == 200


@pytest.mark.parametrize("separate_clients", [False, True])
async def test_public_requests_overlap(memory, monkeypatch, separate_clients):
    started = asyncio.Event()
    release = asyncio.Event()

    async def send(self, request):
        if request.content == b"first":
            started.set()
            await release.wait()
        return http.Response(200)

    monkeypatch.setattr(http.AsyncHTTPTransport, "handle_async_request", send)
    factory = HandshakeObserver("streamable_http").client_factory
    async with (
        factory(auth=oauth.auth_for(config())) as a,
        factory(auth=oauth.auth_for(config())) as b,
    ):
        first = asyncio.create_task(a.post(URL, content=b"first"))
        try:
            await asyncio.wait_for(started.wait(), 30)
            second = await asyncio.wait_for(
                (b if separate_clients else a).post(URL), 30
            )
            assert second.status_code == 200
        finally:
            release.set()
            await first


@pytest.mark.parametrize(
    "expiry,expected", [(None, None), (1, None), (float("inf"), "Bearer existing")]
)
async def test_delete_never_authorizes(memory, monkeypatch, expiry, expected):
    p = oauth.auth_for(config())
    await p._initialize()
    if expiry is not None:
        p.context.current_tokens = OAuthToken(
            access_token="existing", token_type="Bearer", refresh_token="unused"
        )
        p.context.token_expiry_time = expiry
    calls = []

    async def send(self, request):
        calls.append((request.method, request.headers.get("authorization")))
        return http.Response(401, headers={"WWW-Authenticate": "Bearer"})

    monkeypatch.setattr(http.AsyncHTTPTransport, "handle_async_request", send)
    async with HandshakeObserver("streamable_http").client_factory(auth=p) as c:
        assert (await c.delete(URL)).status_code == 401
    assert calls == [("DELETE", expected)]
    assert p.callback is None


@pytest.mark.parametrize("cached", [False, True])
async def test_basic_challenge_stops_at_resource(memory, monkeypatch, cached):
    p = oauth.auth_for(config())
    await p._initialize()
    if cached:
        p.context.current_tokens = OAuthToken(access_token="old", token_type="Bearer")
    calls = []

    async def send(self, request):
        calls.append(str(request.url))
        return http.Response(
            401, headers={"WWW-Authenticate": 'Basic realm="internal"'}
        )

    monkeypatch.setattr(http.AsyncHTTPTransport, "handle_async_request", send)
    async with HandshakeObserver("streamable_http").client_factory(auth=p) as c:
        assert (await c.post(URL)).status_code == 401
    assert calls == [URL]
    assert p.callback is None


@pytest.mark.parametrize(
    "status,headers",
    [
        (401, {}),
        (401, {"WWW-Authenticate": 'Basic realm="local", Bearer realm="remote"'}),
        (403, {"WWW-Authenticate": 'Bearer error="insufficient_scope"'}),
    ],
)
async def test_challenge_handoff_and_cancellation(memory, status, headers):
    p = oauth.auth_for(config())
    request = http.Request("POST", URL)
    flow = p.async_auth_flow(request)
    assert await anext(flow) is request
    response = http.Response(
        status,
        request=request,
        headers=headers,
    )
    discovery = await flow.asend(response)
    assert discovery.method == "GET"
    await flow.aclose()
    assert not p.context.lock.locked()


async def test_callback_for_delayed_challenge(memory):
    p = oauth.auth_for(config())
    await p._initialize()
    await p.on_response(http.Response(200, request=http.Request("POST", URL)))
    assert p.callback is None
    await p.on_response(http.Response(401, request=http.Request("POST", URL + "/")))
    assert p.callback.uri.startswith("http://127.0.0.1:")
    with pytest.raises(MCPConfigError):
        await p.check_request(http.Request("POST", "http://unsafe.example/token"))
