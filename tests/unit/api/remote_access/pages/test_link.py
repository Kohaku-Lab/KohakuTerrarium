from urllib.parse import unquote

import pytest

from kohakuterrarium.api.remote_access.pages import link


@pytest.mark.parametrize(
    "text, origin",
    [
        ("kt.example.com", "https://kt.example.com"),
        (" https://KT.example.com/some/path?x#y ", "https://kt.example.com"),
        ("https://kt.example.com:443", "https://kt.example.com"),
        ("http://192.168.1.5:8001/", "http://192.168.1.5:8001"),
        ("http://[::1]:8001", "http://[::1]:8001"),
        ("", None),
        ("javascript:alert(1)", None),
        ("ftp://kt.example.com", None),
        ("https://user@kt.example.com", None),
        ("https://kt.example.com:99999", None),
        ("two words", None),
        ('https://a"b', None),
    ],
)
def test_an_address_somebody_typed(text, origin):
    assert link.web_origin(text) == origin


@pytest.mark.parametrize(
    "page, here, bound, found",
    [
        # Reached under a name of its own: that is where the page finds it too.
        (
            "https://a.example",
            "http://nas.lan:8001",
            "0.0.0.0",
            ("http://nas.lan:8001", False),
        ),
        # Only this computer is answered.
        (
            "http://a.example",
            "http://localhost:8001",
            "127.0.0.1",
            ("http://localhost:8001", True),
        ),
        # Other devices reach it at the address of the network ...
        (
            "http://a.example",
            "http://localhost:8001",
            "0.0.0.0",
            ("http://10.0.0.7:8001", False),
        ),
        # ... but an https page may not ask that one.
        (
            "https://a.example",
            "http://localhost:8001",
            "0.0.0.0",
            ("http://localhost:8001", True),
        ),
    ],
)
def test_where_the_page_finds_this_kt(monkeypatch, page, here, bound, found):
    monkeypatch.setattr(link, "lan_address", lambda: "10.0.0.7")
    assert link.address_for(page, here, bound) == found


def test_without_a_network_the_link_is_for_this_computer(monkeypatch):
    monkeypatch.setattr(link, "lan_address", lambda: None)
    here = "http://localhost:8001"
    assert link.address_for("http://a.example", here, "0.0.0.0") == (here, True)


def test_the_link_carries_address_and_code():
    made = link.connect_link("https://a.example", "http://10.0.0.7:8001", "ABCDEFGH")
    page, _, inner = made.partition("/#connect=")
    assert page == "https://a.example"
    assert unquote(inner) == "ktconnect://10.0.0.7:8001?scheme=http&code=ABCDEFGH"
