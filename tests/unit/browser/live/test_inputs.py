"""What the user types and presses on a live browser, as steps for the page."""

import pytest

from kohakuterrarium.browser.live.inputs import checked
from kohakuterrarium.screen.errors import InputLeftOutError

SIZE = (1280, 800)
AT = {"x": 10, "y": 20.5}


@pytest.mark.parametrize(
    ("typed", "url"),
    [
        ("example.com/a?b=c:d", "https://example.com/a?b=c:d"),
        (" https://example.com ", "https://example.com"),
        ("localhost:3000/x", "http://localhost:3000/x"),
        ("127.0.0.1", "http://127.0.0.1"),
        ("example.com:8443", "https://example.com:8443"),
        ("about:blank", "about:blank"),
        ("localhost", "http://localhost"),
        ("localhost.example.com", "https://localhost.example.com"),
        ("[::1]:8001/a", "http://[::1]:8001/a"),
        ("192.168.1.20:8001", "https://192.168.1.20:8001"),
        ("例え.jp", "https://例え.jp"),
        ("example.com/a b", "https://example.com/a b"),
        ("example.com?q=a b", "https://example.com?q=a b"),
    ],
)
def test_an_address_is_completed_as_a_browser_does(typed, url):
    assert checked({"do": "go", "url": typed}, SIZE)["url"] == url


@pytest.mark.parametrize(
    ("typed", "asked"),
    [
        ("weather", "weather"),
        (" amber & jade ", "amber+%26+jade"),
        ("example.com reviews", "example.com+reviews"),
        ("is http://example.com down", "is+http%3A%2F%2Fexample.com+down"),
        ("site:example.com cats", "site%3Aexample.com+cats"),
        ("琥珀", "%E7%90%A5%E7%8F%80"),
        ("python 3.14", "python+3.14"),
        ("3.14", "3.14"),
        ("e.g.", "e.g."),
        ("what?", "what%3F"),
        ("javascript:alert(1)", "javascript%3Aalert%281%29"),
    ],
)
def test_words_become_a_search(typed, asked):
    url = checked({"do": "go", "url": typed}, SIZE)["url"]
    assert url == f"https://duckduckgo.com/?q={asked}"


@pytest.mark.parametrize(
    ("keys", "pressed"),
    [
        ("ctrl+shift+arrowleft", "ControlOrMeta+Shift+ArrowLeft"),
        ("ctrl++", "ControlOrMeta++"),
        ("ctrl+a", "ControlOrMeta+a"),
        ("backspace", "Backspace"),
        ("f12", "F12"),
        ("space", "Space"),
    ],
)
def test_keys_get_the_names_the_browser_knows(keys, pressed):
    assert checked({"do": "key", "keys": keys}, SIZE)["keys"] == pressed


@pytest.mark.parametrize(
    "step",
    [
        None,
        {"do": "evaluate", "code": "1"},
        {"do": "key", "keys": "hyper+a"},
        {"do": "key", "keys": "volumeup"},
        {"do": "click", "x": 1280, "y": 0},
        {"do": "click", "x": float("nan"), "y": 0},
        {"do": "down", **AT, "button": "fourth"},
        {"do": "scroll", **AT, "dy": 1.5},
        {"do": "type", "text": ""},
        {"do": "choose", "index": -1},
        {"do": "choose", "index": True},
        {"do": "history", "step": "home"},
        {"do": "file", "file": 0, "at": -1, "name": "a", "data": ""},
        {"do": "file", "file": 0, "at": 0, "name": "", "data": ""},
        {"do": "file", "file": 0, "at": 0, "name": "a", "data": "no base64!"},
        {"do": "files", "sizes": [None]},
    ],
)
def test_what_a_browser_does_not_know_is_left_out(step):
    with pytest.raises(InputLeftOutError):
        checked(step, SIZE)
