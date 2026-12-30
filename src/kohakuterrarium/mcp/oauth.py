"""Streamable HTTP authentication shared by clients on one event loop."""

import asyncio
import hashlib
import json
import threading
from contextlib import aclosing
from urllib.request import parse_http_list
from weakref import WeakValueDictionary

from mcp.client.auth import OAuthClientProvider
from mcp.client.auth.utils import extract_field_from_www_auth
from mcp.shared.auth import (
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthMetadata,
    OAuthToken,
    ProtectedResourceMetadata,
)

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp.callback import BrowserCallback
from kohakuterrarium.mcp.sdk import http
from kohakuterrarium.utils.config_dir import config_dir

try:
    import keyring
except ImportError:
    keyring = None

_SERVICE = "KohakuTerrarium.MCP.SDK.v1"
_live = WeakValueDictionary()
_writes = threading.Lock()


def _key(config):
    identity = [
        str(config_dir().resolve()),
        config.name,
        config.url,
        sorted(config.headers.items()),
    ]
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def logout(config):
    """Forget this server's local registration and tokens."""
    if keyring is None:
        raise MCPConfigError("MCP logout requires keyring")
    key = _key(config)
    with _writes:
        if keyring.get_password(_SERVICE, key) is not None:
            keyring.delete_password(_SERVICE, key)


def _allowed(url, local):
    return not (url.userinfo or url.fragment) and (
        url.scheme == "https"
        or (
            local
            and url.scheme == "http"
            and url.host in ("localhost", "127.0.0.1", "::1")
        )
    )


class _Store:
    """SDK TokenStorage with the absolute expiry and issuer needed after restart."""

    def __init__(self, key):
        self.key = key
        self.raw = None
        self.client = None
        self.token = None
        self.refresh = None

    async def get_tokens(self):
        return self.token

    async def get_client_info(self):
        return self.client

    async def set_client_info(self, client_info):
        self.client = client_info
        self.token = None
        await self.save()

    async def set_tokens(self, tokens):
        if self.refresh and not tokens.refresh_token:
            tokens.refresh_token = self.refresh
        self.token = tokens
        await self.save()

    def load(self):
        try:
            self.raw = keyring.get_password(_SERVICE, self.key)
        except Exception:
            self.unavailable = True
            return
        self.unavailable = False
        if not self.raw:
            return
        data = json.loads(self.raw)
        client = OAuthClientInformationFull.model_validate(data["client"])
        metadata = OAuthMetadata.model_validate(data["metadata"])
        if not client.issuer or http.URL(str(client.issuer)) != http.URL(
            str(metadata.issuer)
        ):
            raise MCPConfigError("Mismatched MCP issuer")
        self.client = client
        self.context.oauth_metadata = metadata
        self.context.auth_server_url = str(client.issuer)
        if (resource := data.get("protected_resource_metadata")) is not None:
            self.context.protected_resource_metadata = (
                ProtectedResourceMetadata.model_validate(resource)
            )
        if data.get("token"):
            # A grant that 1.x kept does not name its issuer, without which 2.x drops it.
            of = {
                "bound_issuer": str(metadata.issuer),
                "bound_client_id": client.client_id,
            }
            self.token = OAuthToken.model_validate({**of, **data["token"]})
            self.context.token_expiry_time = data["expires"]

    async def save(self):
        metadata = self.context.oauth_metadata
        if (
            not self.client.issuer
            or not metadata
            or http.URL(str(self.client.issuer)) != http.URL(str(metadata.issuer))
        ):
            raise MCPConfigError("MCP registration has no verified issuer")
        data = dict(
            client=self.client.model_dump(mode="json"),
            metadata=metadata.model_dump(mode="json"),
            token=self.token.model_dump(mode="json") if self.token else None,
            expires=self.context.token_expiry_time,
        )
        if (resource := self.context.protected_resource_metadata) is not None:
            data["protected_resource_metadata"] = resource.model_dump(
                mode="json", exclude_none=True
            )
        await asyncio.to_thread(self._write, json.dumps(data))

    def _write(self, value):
        with _writes:
            if keyring.get_password(_SERVICE, self.key) != self.raw:
                raise MCPConfigError("MCP authorization changed; reconnect")
            keyring.set_password(_SERVICE, self.key, value)
            self.raw = value


def _requires_auth(response):
    if response.status_code == 401:
        challenge = response.headers.get("www-authenticate", "").strip()
        return not challenge or any(
            item.split(maxsplit=1)[0].lower() == "bearer"
            for item in parse_http_list(challenge)
            if item.strip()
        )
    return (
        response.status_code == 403
        and extract_field_from_www_auth(response, "error") == "insufficient_scope"
    )


class _Provider(OAuthClientProvider):
    """Defer the loopback socket until the server requests authorization."""

    def __init__(self, url, key):
        self.resource = url
        self.callback = None
        metadata = OAuthClientMetadata(
            client_name="KohakuTerrarium",
            redirect_uris=None,
            grant_types=["authorization_code", "refresh_token"],
            token_endpoint_auth_method="none",
        )
        store = _Store(key)
        super().__init__(str(url), metadata, store)
        store.context = self.context

    async def _initialize(self):
        await asyncio.to_thread(self.context.storage.load)
        await super()._initialize()

    async def async_auth_flow(self, request):
        """Keep public requests parallel and session termination non-interactive."""
        if request.method == "DELETE":
            if self.context.is_token_valid():
                self._add_auth_header(request)
            yield request
            return

        if not self._initialized:
            async with self.context.lock:
                if not self._initialized:
                    await self._initialize()

        challenge = None
        if self.context.current_tokens is None:
            challenge = yield request
            if not _requires_auth(challenge):
                return

        async with aclosing(super().async_auth_flow(request)) as flow:
            try:
                outgoing = await anext(flow)
                # Supply the original challenge unless another request obtained a grant.
                if (
                    challenge is not None
                    and outgoing is request
                    and "authorization" not in outgoing.headers
                ):
                    outgoing = await flow.asend(challenge)
                while True:
                    response = yield outgoing
                    if (
                        outgoing is request
                        and response.status_code == 401
                        and not _requires_auth(response)
                    ):
                        return
                    outgoing = await flow.asend(response)
            except StopAsyncIteration:
                return

    async def check_request(self, request):
        if not _allowed(request.url, self.resource.scheme == "http"):
            raise MCPConfigError("Insecure MCP authorization endpoint")

    async def on_response(self, response):
        if (
            response.request.method == "DELETE"
            or not _requires_auth(response)
            or str(response.request.url).rstrip("/") != str(self.resource).rstrip("/")
        ):
            return
        response.request.extensions["kt_mcp_challenge"] = (
            response.status_code,
            response.headers.get("www-authenticate", ""),
        )
        if self.context.storage.unavailable:
            response.raise_for_status()
        if self.callback is not None:
            return
        client = self.context.client_info
        uri = str(client.redirect_uris[0]) if client and client.redirect_uris else None
        self.callback = BrowserCallback(uri)
        self.context.client_metadata.redirect_uris = OAuthClientMetadata(
            redirect_uris=[self.callback.uri]
        ).redirect_uris
        self.context.redirect_handler = self.callback.redirect
        self.context.callback_handler = self.callback.wait

    async def _handle_refresh_response(self, response):
        # SDK 1.x discards an unrotated refresh token when the response omits it.
        store = self.context.storage
        store.refresh = self.context.current_tokens.refresh_token
        try:
            return await super()._handle_refresh_response(response)
        finally:
            store.refresh = None


def auth_for(config):
    """Return the live SDK provider for this grant, leaving explicit credentials alone."""
    if keyring is None or any(
        k.lower().strip() in ("authorization", "host", "cookie", "x-api-key")
        for k in config.headers
    ):
        return None
    url = http.URL(config.url)
    if not _allowed(url, True) or url.query:
        return None
    key = _key(config)
    identity = (asyncio.get_running_loop(), key)
    provider = _live.get(identity)
    if provider is None:
        provider = _Provider(url, key)
        _live[identity] = provider
    return provider
