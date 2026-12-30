"""``mcp/callback.py``: the loopback address a browser returns to after a sign-in."""

import asyncio
import gc
import os
import socket
import threading
import webbrowser
from contextlib import asynccontextmanager
from urllib.parse import urlencode, urlsplit

import psutil
import pytest

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp import callback
from kohakuterrarium.mcp.callback import BrowserCallback
from kohakuterrarium.mcp.sdk import signed_in
from kohakuterrarium.utils.network.staying import end_stays
from kohakuterrarium.utils.timing.work_clock import WorkClock, counting

STATE = "expected-state"
CODE = "accepted-code"
SITE = "https://auth.example/authorize"
ISSUER = "https://auth.example"


class _Browser:
    """What ``webbrowser.open`` does; ``block`` keeps its thread until it is set."""

    def __init__(self):
        self.result = True
        self.error = None
        self.block = None
        self.urls = []
        self.daemon = None
        self.opened = threading.Event()

    def __call__(self, url):
        self.urls.append(url)
        self.daemon = threading.current_thread().daemon
        self.opened.set()
        if self.block is not None:
            self.block.wait(30)
        if self.error is not None:
            raise self.error
        return self.result


@pytest.fixture
def browser(monkeypatch):
    opened = _Browser()
    monkeypatch.setattr(webbrowser, "open", opened)
    return opened


def _auth_url(cb, *, state=STATE, base=SITE):
    return f"{base}?{urlencode({'redirect_uri': cb.uri, 'state': state})}"


@asynccontextmanager
async def _signing_in(cb, browser, **query):
    """A redirect that waits for its callback, with the browser opened."""
    browser.opened.clear()
    task = asyncio.create_task(cb.redirect(_auth_url(cb, **query)))
    try:
        assert await asyncio.to_thread(browser.opened.wait, 2), "browser not opened"
        yield task
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _return(uri, *, path=None, method="GET", state=STATE, **params):
    """Send the browser's request to the callback address; the whole answer."""
    parts = urlsplit(uri)
    reader, writer = await asyncio.open_connection(parts.hostname, parts.port)
    target = f"{path or parts.path}?{urlencode({'state': state, **params})}"
    writer.write(f"{method} {target} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
    await writer.drain()
    try:
        return await asyncio.wait_for(reader.read(), 30)
    finally:
        writer.close()


def _bind(uri):
    """Take the port of ``uri``, as a program does that starts to listen there."""
    with socket.socket() as probe:
        if os.name == "posix":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", urlsplit(uri).port))


def _listens(uri):
    """Whether this program, and no other one, listens at the port of ``uri``."""
    ours = psutil.Process().net_connections("tcp")
    at = [one.laddr.port for one in ours if one.status == psutil.CONN_LISTEN]
    return urlsplit(uri).port in at


def _is_given_back(uri):
    """Whether the port of ``uri`` can be taken; another program may be the first."""
    try:
        _bind(uri)
    except OSError:
        return False
    return True


def test_fresh_uri_reserves_loopback_port_until_discarded():
    kept = [BrowserCallback() for _ in range(5)]
    uris = [cb.uri for cb in kept]
    for uri in uris:
        parts = urlsplit(uri)
        assert (parts.scheme, parts.hostname, parts.path) == (
            "http",
            "127.0.0.1",
            "/callback",
        )
        with socket.socket() as probe, pytest.raises(OSError):
            probe.bind(("127.0.0.1", parts.port))
    del kept
    gc.collect()
    assert any(map(_is_given_back, uris))


@pytest.mark.parametrize(
    "uri",
    [
        "https://127.0.0.1:1234/callback",
        "http://example.com:1234/callback",
        "http://127.0.0.1/callback",
        "http://127.0.0.1:0/callback",
        "http://127.0.0.1:70000/callback",
        "http://user@127.0.0.1:1234/callback",
        "http://127.0.0.1:1234/callback?x=1",
        "http://127.0.0.1:1234/callback#fragment",
        "http://127.0.0.1:1234",
    ],
)
def test_invalid_saved_uri_rejected(uri):
    with pytest.raises(MCPConfigError):
        BrowserCallback(uri)


@pytest.mark.parametrize(
    "uri", ["http://[::1]:4321/callback", "http://localhost:4321/callback"]
)
def test_loopback_saved_uri_is_accepted(uri):
    assert BrowserCallback(uri).uri == uri


async def test_saved_loopback_uri_is_reused(browser):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        uri = f"http://127.0.0.1:{probe.getsockname()[1]}/oauth/cb"
    cb = BrowserCallback(uri)
    async with _signing_in(cb, browser) as task:
        assert b"200 OK" in await _return(uri, code=CODE)
        await asyncio.wait_for(task, 30)
    assert await cb.wait() == signed_in(CODE, STATE, None)


async def test_no_other_program_gets_the_port_before_the_listener(monkeypatch, browser):
    cb = BrowserCallback()
    start_server = asyncio.start_server
    refused = []

    async def start_after_a_thief(*args, **kwargs):
        with socket.socket() as thief:
            try:
                thief.bind(("127.0.0.1", urlsplit(cb.uri).port))
            except OSError:
                refused.append(True)
        return await start_server(*args, **kwargs)

    monkeypatch.setattr(callback.asyncio, "start_server", start_after_a_thief)
    async with _signing_in(cb, browser):
        assert refused == [True]


@pytest.mark.parametrize(
    "base",
    [
        "http://auth.example/authorize",
        "ftp://127.0.0.1/authorize",
        "https://user:pass@auth.example/authorize",
        "https://auth.example/authorize#fragment",
        "https:///authorize",
        "http://127.0.0.1:99999/authorize",
    ],
)
async def test_unsafe_authorization_endpoint_rejected(browser, base):
    cb = BrowserCallback()
    with pytest.raises(MCPConfigError, match="OAuth"):
        await cb.redirect(_auth_url(cb, base=base))
    assert browser.urls == []


@pytest.mark.parametrize("host", ["127.0.0.1", "[::1]", "localhost"])
async def test_loopback_authorization_endpoints_are_opened(browser, host):
    async with _signing_in(
        BrowserCallback(), browser, base=f"http://{host}:9000/authorize"
    ):
        assert browser.urls[0].startswith(f"http://{host}:9000/authorize?")


@pytest.mark.parametrize(
    "query",
    [
        {"redirect_uri": None, "state": ""},
        {"redirect_uri": None},
        {"state": STATE},
        {"redirect_uri": "http://127.0.0.1:9/callback", "state": STATE},
    ],
    ids=["empty state", "no state", "no address", "other address"],
)
async def test_redirect_rejects_missing_or_mismatched_callback(browser, query):
    cb = BrowserCallback()
    query = {key: cb.uri if value is None else value for key, value in query.items()}
    with pytest.raises(MCPConfigError, match="Invalid OAuth callback"):
        await cb.redirect(f"{SITE}?{urlencode(query)}")
    assert browser.urls == []


async def test_only_the_matching_return_ends_the_wait(browser):
    cb = BrowserCallback()
    with pytest.raises(MCPConfigError, match="No browser authorization"):
        await cb.wait()
    clock = WorkClock()
    with counting(clock):
        async with _signing_in(cb, browser) as task:
            assert clock.paused, "time limits stand still while the person signs in"
            for wrong in (
                {"state": "wrong", "code": CODE},
                {"path": "/other", "code": CODE},
                {"method": "POST", "code": CODE},
                {},
            ):
                assert await _return(cb.uri, **wrong) == b"", wrong
            assert not task.done()
            response = await _return(cb.uri, code=CODE)
            await asyncio.wait_for(task, 30)
    assert b"HTTP/1.1 200 OK" in response
    assert b"Cache-Control: no-store" in response
    assert b"Referrer-Policy: no-referrer" in response
    assert browser.urls == [_auth_url(cb)]
    assert await cb.wait() == signed_in(CODE, STATE, None)

    async with _signing_in(cb, browser, state="state-two") as task:
        await _return(cb.uri, code="two", state="state-two", iss=ISSUER)
        await asyncio.wait_for(task, 30)
    assert await cb.wait() == signed_in("two", "state-two", ISSUER)


async def test_the_page_can_be_loaded_again_after_the_sign_in(browser):
    cb = BrowserCallback()
    async with _signing_in(cb, browser) as task:
        first = await _return(cb.uri, code=CODE)
        await asyncio.wait_for(task, 30)
    assert b"Return to KT." in first
    assert await _return(cb.uri, code=CODE) == first
    assert await _return(cb.uri, code="another", state="wrong") == b""
    assert await cb.wait() == signed_in(CODE, STATE, None)


async def test_authorization_denied_fails_redirect(browser):
    cb = BrowserCallback()
    async with _signing_in(cb, browser) as task:
        assert b"200 OK" in await _return(cb.uri, error="access_denied")
        with pytest.raises(MCPConfigError, match="denied"):
            await asyncio.wait_for(task, 30)


@pytest.mark.parametrize("answer", [False, OSError("failed")], ids=["none", "error"])
async def test_browser_unavailable_fails_and_cleans_up(browser, answer):
    browser.result = answer
    browser.error = answer or None
    cb = BrowserCallback()
    with pytest.raises(MCPConfigError, match="browser"):
        await asyncio.wait_for(cb.redirect(_auth_url(cb)), 30)
    assert not _listens(cb.uri)


@pytest.mark.parametrize("end", ["return", "timeout", "cancel"])
async def test_an_idle_connection_neither_blocks_nor_outlives_the_wait(browser, end):
    browser.block = threading.Event()
    cb = BrowserCallback(timeout=3 if end == "timeout" else 300)
    try:
        async with _signing_in(cb, browser) as task:
            assert browser.daemon, "a browser that hangs does not keep KT open"
            parts = urlsplit(cb.uri)
            idle, writer = await asyncio.open_connection(parts.hostname, parts.port)
            assert _listens(cb.uri)
            # An answer to a later connection shows that the idle one was taken.
            assert b"200 OK" not in await _return(cb.uri, path="/elsewhere")
            match end:
                case "return":
                    assert b"200 OK" in await _return(cb.uri, code=CODE)
                    await asyncio.wait_for(task, 30)
                case "timeout":
                    with pytest.raises(asyncio.TimeoutError, match="Timed out"):
                        await asyncio.wait_for(task, 30)
                case "cancel":
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
            # After a sign-in the page can be loaded again, until the next one begins.
            await end_stays()
            assert await asyncio.wait_for(idle.read(), 30) == b""
            writer.close()
    finally:
        browser.block.set()
    assert not _listens(cb.uri)
