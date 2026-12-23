"""Whether a browser opened here appears before the user."""

import webbrowser

import pytest

from kohakuterrarium.llm.sign_in import browser

NAMES = ("SSH_CONNECTION", "SSH_TTY", "DISPLAY", "WAYLAND_DISPLAY")


@pytest.mark.parametrize(
    "platform, env, installed, expected",
    [
        ("win32", {}, True, True),
        ("darwin", {}, True, True),
        ("win32", {"SSH_CONNECTION": "a b"}, True, False),
        ("linux", {}, True, False),
        ("linux", {"DISPLAY": ":0"}, True, True),
        ("linux", {"WAYLAND_DISPLAY": "w"}, True, True),
        ("linux", {"DISPLAY": ":0"}, False, False),
        ("linux", {"DISPLAY": ":0", "SSH_TTY": "/dev/pts/1"}, True, False),
    ],
)
def test_has_browser(monkeypatch, platform, env, installed, expected):
    def get():
        if not installed:
            raise webbrowser.Error("could not locate runnable browser")

    for name in NAMES:
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(browser.sys, "platform", platform)
    monkeypatch.setattr(browser.webbrowser, "get", get)
    assert browser.has_browser() is expected


async def test_open_page_hands_the_address_to_the_browser(monkeypatch):
    opened = []
    monkeypatch.setattr(browser.webbrowser, "open", opened.append)
    await browser.open_page("https://x")
    assert opened == ["https://x"]
