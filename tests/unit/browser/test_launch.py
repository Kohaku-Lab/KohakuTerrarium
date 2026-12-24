"""Which browser a launch tries, with which arguments, on which event loop."""

import asyncio

import pytest

from kohakuterrarium.browser.errors import BrowserUnavailableError
from kohakuterrarium.browser.launch import Candidate, check_event_loop, plan_launch
from kohakuterrarium.browser.options import BrowserOptions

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


def test_no_traffic_of_the_browser_goes_past_the_proxy():
    plan = plan_launch(BrowserOptions(), PROXY)
    kwargs = plan.launch_kwargs(plan.candidates[0])
    assert kwargs["proxy"] == {"server": PROXY}
    assert set(kwargs["args"]) == {
        "--disable-quic",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--proxy-bypass-list=<-loopback>",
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
