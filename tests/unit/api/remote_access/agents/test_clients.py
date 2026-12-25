"""Who a program says it is: return addresses, and identities at an https address."""

import json
import socket

import httpx
import pytest
from mcp.shared.auth import InvalidRedirectUriError
from pydantic import AnyUrl

from kohakuterrarium.api.remote_access.agents.signin.clients import (
    Client,
    Clients,
    NoDocumentError,
    fetch_document,
    is_document_address,
    read_document,
)

URL = "https://chatgpt.com/oauth/client.json"
IDENTITY = {"client_id": URL, "redirect_uris": ["https://chatgpt.com/back"]}


@pytest.mark.parametrize(
    "known, asked, fits",
    [
        ("https://a.example/back", "https://a.example/back", True),
        ("https://a.example/back", "https://a.example/back/more", False),
        ("https://a.example/back", "https://a.example:8443/back", False),
        ("https://a.example/back", "http://a.example/back", False),
        # A program on a computer listens on whatever port is free.
        ("http://localhost:1/back", "http://localhost:50123/back", True),
        ("http://127.0.0.1/back", "http://127.0.0.1:50123/back", True),
        ("http://127.0.0.1/back", "http://127.0.0.1:50123/other", False),
        ("http://127.0.0.1/back", "http://evil.example:50123/back", False),
        ("http://127.0.0.1/back", "http://x@127.0.0.1:50123/back", False),
        ("cursor://anysphere/back", "cursor://anysphere/back", True),
        # These would run in the page that shows the number.
        ("javascript:alert(1)", "javascript:alert(1)", False),
        ("data:text/html,x", "data:text/html,x", False),
    ],
)
def test_a_browser_goes_back_only_where_the_program_said(known, asked, fits):
    client = Client(client_id="c", redirect_uris=[known])
    if fits:
        assert str(client.validate_redirect_uri(AnyUrl(asked))) == str(AnyUrl(asked))
    else:
        with pytest.raises(InvalidRedirectUriError):
            client.validate_redirect_uri(AnyUrl(asked))


@pytest.mark.parametrize(
    "address, may",
    [
        (URL, True),
        ("http://chatgpt.com/oauth/client.json", False),
        ("https://chatgpt.com/", False),
        ("https://chatgpt.com:8443/client.json", False),
        ("https://me:secret@chatgpt.com/client.json", False),
        ("https://chatgpt.com/client.json#part", False),
        ("0123456789", False),
    ],
)
def test_only_a_plain_https_address_holds_an_identity(address, may):
    assert (is_document_address(address) is not None) is may


@pytest.mark.parametrize(
    "change",
    [
        {"client_id": "https://evil.example/client.json"},
        {"client_secret": "x"},
        {"token_endpoint_auth_method": "client_secret_post"},
        {"redirect_uris": "https://chatgpt.com/back"},
    ],
)
def test_an_identity_that_is_not_its_own_or_needs_a_secret_counts_for_nothing(change):
    assert read_document(URL, json.dumps(IDENTITY).encode()).client_id == URL
    with pytest.raises(NoDocumentError):
        read_document(URL, json.dumps({**IDENTITY, **change}).encode())


@pytest.mark.parametrize(
    "found",
    [
        ["127.0.0.1"],
        ["192.168.1.1"],
        ["169.254.169.254"],
        ["::1"],
        ["::ffff:10.0.0.1"],
        # One address of a name is enough to lead into the network.
        ["93.184.216.34", "10.0.0.1"],
    ],
)
async def test_an_identity_is_never_read_from_the_users_network(monkeypatch, found):
    async def lookup(self, host, port, **_):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in found]

    loop = "asyncio.base_events.BaseEventLoop.getaddrinfo"
    monkeypatch.setattr(loop, lookup)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: pytest.fail("asked"))
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    clients = "kohakuterrarium.api.remote_access.agents.signin.clients"
    monkeypatch.setattr(f"{clients}.proxy_for", lambda url: "")
    with pytest.raises(NoDocumentError, match="not on the internet"):
        await fetch_document(URL)


async def test_a_program_that_was_allowed_is_known_while_its_site_is_silent():
    fetched = []

    async def fetch(url):
        fetched.append(url)
        if len(fetched) > 1:
            raise httpx.ConnectError("no network")
        return json.dumps({**IDENTITY, "client_name": "ChatGPT"}).encode()

    now = [0.0]
    known = {URL: {**IDENTITY, "client_name": "as it was allowed"}}
    clients = Clients(known.get, fetch, lambda: now[0])
    names = []
    for now[0] in (0.0, 60.0, 4000.0):
        names.append((await clients.get(URL)).client_name)
    assert names == ["ChatGPT", "ChatGPT", "as it was allowed"]
    assert len(fetched) == 2
    assert await clients.get("https://unknown.example/id.json") is None
