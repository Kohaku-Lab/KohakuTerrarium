"""Leaving a Codex sign-in ends both of its flows and frees the callback port."""

import asyncio
import socket
import threading
import urllib.error
import urllib.request

import pytest

from kohakuterrarium.llm.codex import auth

# the original: every test gets one that refuses in its place
from kohakuterrarium.llm.codex.auth import oauth_login


@pytest.fixture
def flows(monkeypatch):
    """A free callback port and a device flow that waits forever; nothing leaves the machine."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    ended: list[str] = []

    async def device(on_device_code=None):
        if on_device_code is not None:
            on_device_code("https://example.invalid/device", "ABCD-1234", 900)
        try:
            await asyncio.Event().wait()
        finally:
            ended.append("device")

    def no_browser(url):
        raise AssertionError("no test opens a browser")

    monkeypatch.setattr(auth, "REDIRECT_PORT", port)
    monkeypatch.setattr(auth, "_device_code_flow", device)
    monkeypatch.setattr(auth.webbrowser, "open", no_browser)
    return port, ended


def _threads() -> int:
    return sum(t.name == auth.CALLBACK_THREAD for t in threading.enumerate())


async def _until(check) -> None:
    for _ in range(300):
        if check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("never happened")


async def test_cancelling_ends_both_flows_and_frees_the_port(flows):
    port, ended = flows
    urls: list[str] = []
    login = asyncio.create_task(
        oauth_login(open_browser=False, on_browser_url=urls.append)
    )
    await _until(lambda: urls and _threads() == 1)
    assert urls[0].startswith(auth.AUTH_URL)
    login.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(login, 5)
    assert ended == ["device"]
    await _until(lambda: _threads() == 0)
    with socket.socket() as s:
        s.bind(("127.0.0.1", port))


async def test_the_callback_waits_past_requests_that_are_not_the_answer(
    flows, monkeypatch
):
    port, _ = flows
    urls: list[str] = []

    async def exchange(code, verifier, redirect=None):
        return code

    monkeypatch.setattr(auth, "_exchange_code", exchange)
    login = asyncio.create_task(
        oauth_login(open_browser=False, on_browser_url=urls.append)
    )
    await _until(lambda: urls)
    state = urls[0].partition("&state=")[2].partition("&")[0]

    def get(path):
        try:
            url = f"http://127.0.0.1:{port}{path}"
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            return exc.code

    assert await asyncio.to_thread(get, "/favicon.ico") == 404
    assert not login.done()
    answer = f"/auth/callback?code=c0de&state={state}"
    assert await asyncio.to_thread(get, answer) == 200
    assert await asyncio.wait_for(login, 5) == "c0de"
