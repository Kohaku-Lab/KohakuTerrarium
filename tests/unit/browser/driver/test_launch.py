"""Which browser a launch tries, with which arguments, on which event loop."""

import asyncio
import sys
from pathlib import Path

import pytest

from kohakuterrarium.browser.driver.launch import (
    Candidate,
    check_event_loop,
    plan_launch,
)
from kohakuterrarium.browser.errors import BrowserUnavailableError
from kohakuterrarium.browser.options import BrowserOptions
from kohakuterrarium.browser.program.installed import program_of

PROXY = "http://127.0.0.1:4567"
BUNDLED = Candidate("bundled chromium")
EXPLICIT = {"channel": "chrome", "executable_path": "/opt/chrome"}


@pytest.mark.parametrize(
    "options,bundled_only,expected",
    [
        (
            {},
            False,
            (
                BUNDLED,
                Candidate("system chrome", channel="chrome"),
                Candidate("system msedge", channel="msedge"),
            ),
        ),
        (
            EXPLICIT,
            False,
            (Candidate("executable_path", executable_path="/opt/chrome"),),
        ),
        (
            {"channel": "msedge"},
            False,
            (Candidate("channel msedge", channel="msedge"),),
        ),
        ({}, True, (BUNDLED,)),
        (EXPLICIT, True, (BUNDLED,)),
    ],
    ids=["default", "executable", "channel", "bundled_only", "bundled_only_explicit"],
)
def test_the_browsers_a_launch_tries(options, bundled_only, expected):
    chosen = BrowserOptions.from_mapping(options)
    plan = plan_launch(chosen, PROXY, bundled_only=bundled_only)
    assert plan.candidates == expected


def test_a_browser_only_this_user_of_the_mac_has_is_found(tmp_path, monkeypatch):
    """Playwright knows only the Applications of all users."""
    app = tmp_path / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    app.parent.mkdir(parents=True)
    app.touch()
    # Whatever this computer has for all users.
    monkeypatch.setattr(Path, "is_file", lambda path: path == app)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert program_of("chrome") == app
    chosen = BrowserOptions.from_mapping({"channel": "chrome"})
    [candidate] = plan_launch(chosen, PROXY).candidates
    assert candidate == Candidate("channel chrome", str(app), "chrome")


def test_no_traffic_of_the_browser_goes_past_the_proxy():
    plan = plan_launch(BrowserOptions(), PROXY)
    kwargs = plan.launch_kwargs(plan.candidates[0])
    assert kwargs["proxy"] == {"server": PROXY}
    assert set(kwargs["args"]) == {
        "--disable-quic",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--proxy-bypass-list=<-loopback>",
    }


def test_what_the_user_set_reaches_the_browser():
    options = BrowserOptions.from_mapping(
        {"headless": False, "viewport": "1024x700", "profile_dir": "/tmp/profile"}
    )
    plan = plan_launch(options, PROXY)
    assert plan.persistent and plan.profile_dir == "/tmp/profile"
    assert not plan_launch(BrowserOptions(), PROXY).persistent
    given = plan.launch_kwargs(Candidate("one", executable_path="/x", channel="chrome"))
    assert (given["executable_path"], given["channel"]) == ("/x", "chrome")
    # Ctrl+C belongs to KT, which closes the browser itself.
    assert given["headless"] is given["handle_sigint"] is False
    assert given["timeout"] == plan.timeout_s * 1000 > 1000
    assert plan.context_kwargs() == {
        "viewport": {"width": 1024, "height": 700},
        "device_scale_factor": 1.0,
        "accept_downloads": True,
        "service_workers": "allow",
    }


async def test_only_a_windows_loop_without_subprocesses_is_refused():
    check_event_loop()
    selector = asyncio.SelectorEventLoop()
    try:
        check_event_loop(selector, platform="linux")
        with pytest.raises(BrowserUnavailableError, match="Proactor event loop"):
            check_event_loop(selector, platform="win32")
    finally:
        selector.close()
