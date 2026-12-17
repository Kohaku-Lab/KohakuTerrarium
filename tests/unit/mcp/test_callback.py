"""Unit tests for ``mcp/callback.py``: the loopback browser OAuth callback."""

import asyncio
import gc
import logging
import os
import socket
import threading
from urllib.parse import urlencode, urlsplit

import pytest

from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.mcp import callback
from kohakuterrarium.mcp.callback import BrowserCallback

STATE = "expected-state"
CODE = "accepted-code"


@pytest.fixture(autouse=True)
def _refuse_real_browser(monkeypatch):
    def refuse(url):
        raise AssertionError(f"unexpected browser open: {url}")

    monkeypatch.setattr(callback.webbrowser, "open", refuse)


class _Browser:
    def __init__(self, *, result=True, error=None, block=None, daemon=None):
        self.result = result
        self.error = error
        self.block = block
        self.daemon = daemon
        self.urls = []
        self.opened = threading.Event()

    def __call__(self, url):
        self.urls.append(url)
        if self.daemon is not None:
            self.daemon.append(threading.current_thread().daemon)
        self.opened.set()
        if self.block is not None:
            self.block.wait(5)
        if self.error is not None:
            raise self.error
        return self.result


def _install_browser(monkeypatch, **kwargs):
    browser = _Browser(**kwargs)
    monkeypatch.setattr(callback.webbrowser, "open", browser)
    return browser


async def _wait_opened(browser):
    assert await asyncio.to_thread(browser.opened.wait, 2), "browser not opened"


def _auth_url(cb, *, state=STATE, base="https://auth.example/authorize", **params):
    query = {"redirect_uri": cb.uri, "state": state, **params}
    return f"{base}?{urlencode(query)}"


async def _callback_request(
    uri, *, state=STATE, code=CODE, error=None, path=None, method="GET"
):
    parts = urlsplit(uri)
    reader, writer = await asyncio.open_connection(parts.hostname, parts.port)
    params = {"state": state}
    if error is not None:
        params["error"] = error
    elif code is not None:
        params["code"] = code
    target = f"{path if path is not None else parts.path}?{urlencode(params)}"
    request = f"{method} {target} HTTP/1.1\r\nHost: localhost\r\n\r\n"
    writer.write(request.encode())
    await writer.drain()
    try:
        return await asyncio.wait_for(reader.read(), 2)
    finally:
        writer.close()


async def _assert_not_listening(uri):
    parts = urlsplit(uri)
    with pytest.raises(OSError):
        await asyncio.wait_for(asyncio.open_connection(parts.hostname, parts.port), 2)


async def _finish(task):
    if not task.done():
        task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def test_fresh_uri_reserves_loopback_port_until_discarded():
    cb = BrowserCallback()
    parts = urlsplit(cb.uri)
    assert (parts.scheme, parts.hostname, parts.path) == (
        "http",
        "127.0.0.1",
        "/callback",
    )
    assert parts.port
    with socket.socket() as probe:
        with pytest.raises(OSError):
            probe.bind(("127.0.0.1", parts.port))
    del cb
    gc.collect()
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", parts.port))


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
    "uri",
    ["http://[::1]:4321/callback", "http://localhost:4321/callback"],
)
def test_loopback_saved_uri_is_accepted(uri):
    assert BrowserCallback(uri).uri == uri


async def test_saved_loopback_uri_is_reused(monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    uri = f"http://127.0.0.1:{port}/oauth/cb"
    cb = BrowserCallback(uri)
    assert cb.uri == uri
    browser = _install_browser(monkeypatch)
    task = asyncio.create_task(cb.redirect(_auth_url(cb)))
    try:
        await _wait_opened(browser)
        response = await _callback_request(uri)
        await asyncio.wait_for(task, 2)
    finally:
        await _finish(task)
    assert b"200 OK" in response
    assert await cb.wait() == (CODE, STATE)


async def test_first_redirect_keeps_reserved_socket_against_competing_bind(
    monkeypatch,
):
    cb = BrowserCallback()
    port = urlsplit(cb.uri).port
    real_start_server = asyncio.start_server
    stolen = []

    async def start_server(handler, *args, **kwargs):
        if kwargs.get("sock") is None:
            thief = socket.socket()
            try:
                thief.bind(("127.0.0.1", port))
                thief.listen(1)
            except OSError:
                thief.close()
            else:
                stolen.append(True)
                try:
                    return await real_start_server(handler, *args, **kwargs)
                finally:
                    thief.close()
        return await real_start_server(handler, *args, **kwargs)

    monkeypatch.setattr(callback.asyncio, "start_server", start_server)
    browser = _install_browser(monkeypatch)
    task = asyncio.create_task(cb.redirect(_auth_url(cb)))
    try:
        await _wait_opened(browser)
        response = await _callback_request(cb.uri)
        await asyncio.wait_for(task, 2)
    finally:
        await _finish(task)
    assert not stolen
    assert b"200 OK" in response
    assert await cb.wait() == (CODE, STATE)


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
async def test_unsafe_authorization_endpoint_rejected(base):
    cb = BrowserCallback()
    query = urlencode({"redirect_uri": cb.uri, "state": STATE})
    with pytest.raises(MCPConfigError, match="OAuth"):
        await cb.redirect(f"{base}?{query}")


@pytest.mark.parametrize(
    "base",
    [
        "https://auth.example/authorize",
        "http://127.0.0.1:9000/authorize",
        "http://[::1]:9000/authorize",
        "http://localhost:9000/authorize",
    ],
)
async def test_valid_authorization_endpoints_accepted(monkeypatch, base):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback()
    task = asyncio.create_task(cb.redirect(_auth_url(cb, base=base)))
    try:
        await _wait_opened(browser)
        response = await _callback_request(cb.uri)
        await asyncio.wait_for(task, 2)
    finally:
        await _finish(task)
    assert b"200 OK" in response
    assert await cb.wait() == (CODE, STATE)


async def test_redirect_rejects_missing_or_mismatched_callback():
    cb = BrowserCallback()
    state = urlencode({"state": STATE})
    redirect_uri = urlencode({"redirect_uri": cb.uri})
    wrong_uri = urlencode(
        {"state": STATE, "redirect_uri": "http://127.0.0.1:9/callback"}
    )
    for url in (
        _auth_url(cb, state=""),
        f"https://auth.example/authorize?{redirect_uri}",
        f"https://auth.example/authorize?{state}",
        f"https://auth.example/authorize?{wrong_uri}",
    ):
        with pytest.raises(MCPConfigError, match="Invalid OAuth callback"):
            await cb.redirect(url)
    port = urlsplit(cb.uri).port
    with socket.socket() as probe:
        with pytest.raises(OSError):
            probe.bind(("127.0.0.1", port))


async def test_redirect_waits_for_matching_callback_and_wait_returns_pair(monkeypatch):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback()
    url = _auth_url(cb)
    task = asyncio.create_task(cb.redirect(url))
    try:
        await _wait_opened(browser)
        assert not task.done()
        assert await _callback_request(cb.uri, state="wrong") == b""
        assert await _callback_request(cb.uri, path="/other") == b""
        assert await _callback_request(cb.uri, method="POST") == b""
        assert await _callback_request(cb.uri, code=None) == b""
        assert not task.done()
        response = await _callback_request(cb.uri)
        await asyncio.wait_for(task, 2)
    finally:
        await _finish(task)
    assert b"HTTP/1.1 200 OK" in response
    assert b"Cache-Control: no-store" in response
    assert b"Referrer-Policy: no-referrer" in response
    assert browser.urls == [url]
    assert await cb.wait() == (CODE, STATE)


async def test_authorization_denied_fails_redirect(monkeypatch):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback()
    task = asyncio.create_task(cb.redirect(_auth_url(cb)))
    try:
        await _wait_opened(browser)
        response = await _callback_request(cb.uri, error="access_denied")
        with pytest.raises(MCPConfigError, match="denied"):
            await asyncio.wait_for(task, 2)
    finally:
        await _finish(task)
    assert b"200 OK" in response


@pytest.mark.parametrize(
    "kwargs",
    [{"result": False}, {"error": OSError("failed")}],
)
async def test_browser_unavailable_fails_and_cleans_up(monkeypatch, kwargs):
    _install_browser(monkeypatch, **kwargs)
    cb = BrowserCallback()
    with pytest.raises(MCPConfigError, match="browser"):
        await asyncio.wait_for(cb.redirect(_auth_url(cb)), 2)
    await _assert_not_listening(cb.uri)


async def test_idle_preconnect_does_not_block_and_browser_thread_is_daemon(
    monkeypatch,
):
    release = threading.Event()
    daemon = []
    browser = _install_browser(monkeypatch, block=release, daemon=daemon)
    cb = BrowserCallback()
    parts = urlsplit(cb.uri)
    task = asyncio.create_task(cb.redirect(_auth_url(cb)))
    idle_writer = None
    try:
        await _wait_opened(browser)
        idle_reader, idle_writer = await asyncio.open_connection(
            parts.hostname, parts.port
        )
        response = await _callback_request(cb.uri)
        await asyncio.wait_for(task, 1)
        assert await asyncio.wait_for(idle_reader.read(), 2) == b""
    finally:
        release.set()
        if idle_writer is not None:
            idle_writer.close()
        await _finish(task)
    assert b"200 OK" in response
    assert daemon == [True]
    assert await cb.wait() == (CODE, STATE)


async def test_timeout_cleans_up_server_and_idle_connection(monkeypatch):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback(timeout=0.05)
    parts = urlsplit(cb.uri)
    task = asyncio.create_task(cb.redirect(_auth_url(cb)))
    idle_writer = None
    try:
        await _wait_opened(browser)
        idle_reader, idle_writer = await asyncio.open_connection(
            parts.hostname, parts.port
        )
        with pytest.raises(asyncio.TimeoutError, match="Timed out"):
            await asyncio.wait_for(task, 2)
        assert await asyncio.wait_for(idle_reader.read(), 2) == b""
    finally:
        if idle_writer is not None:
            idle_writer.close()
        await _finish(task)
    await _assert_not_listening(cb.uri)


async def test_cancellation_cleans_up_server_and_idle_connection(monkeypatch):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback()
    parts = urlsplit(cb.uri)
    task = asyncio.create_task(cb.redirect(_auth_url(cb)))
    idle_writer = None
    try:
        await _wait_opened(browser)
        idle_reader, idle_writer = await asyncio.open_connection(
            parts.hostname, parts.port
        )
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert await asyncio.wait_for(idle_reader.read(), 2) == b""
    finally:
        if idle_writer is not None:
            idle_writer.close()
        await _finish(task)
    await _assert_not_listening(cb.uri)


@pytest.mark.skipif(os.name != "posix", reason="POSIX listener reuse")
def test_first_listener_allows_rebind_after_close():
    cb = BrowserCallback()
    assert cb._reserved.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR)


async def test_same_callback_serves_sequential_authorizations(monkeypatch):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback()
    for code, state in (("one", "state-one"), ("two", "state-two")):
        browser.opened.clear()
        task = asyncio.create_task(cb.redirect(_auth_url(cb, state=state)))
        try:
            try:
                await _wait_opened(browser)
            except AssertionError:
                if task.done():
                    task.result()
                raise
            response = await _callback_request(cb.uri, code=code, state=state)
            await asyncio.wait_for(task, 2)
        finally:
            await _finish(task)
        assert b"200 OK" in response
        assert await cb.wait() == (code, state)


async def test_wait_without_redirect_rejected():
    with pytest.raises(MCPConfigError, match="No browser authorization"):
        await BrowserCallback().wait()


async def test_secrets_are_not_logged(monkeypatch, caplog):
    browser = _install_browser(monkeypatch)
    cb = BrowserCallback()
    state, code = "state-secret-9f3a", "code-secret-7c1b"
    url = _auth_url(cb, state=state)
    with caplog.at_level(logging.DEBUG):
        task = asyncio.create_task(cb.redirect(url))
        try:
            await _wait_opened(browser)
            await _callback_request(cb.uri, state=state, code=code)
            await asyncio.wait_for(task, 2)
        finally:
            await _finish(task)
    assert await cb.wait() == (code, state)
    assert state not in caplog.text
    assert code not in caplog.text
    assert url not in caplog.text
