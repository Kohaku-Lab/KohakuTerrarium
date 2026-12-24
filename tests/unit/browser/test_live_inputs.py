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
    ],
)
def test_an_address_is_completed_as_a_browser_does(typed, url):
    assert checked({"do": "go", "url": typed}, SIZE)["url"] == url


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
    ],
)
def test_what_a_browser_does_not_know_is_left_out(step):
    with pytest.raises(InputLeftOutError):
        checked(step, SIZE)
