from urllib.parse import urlencode

import pytest

from kohakuterrarium.api.remote_access.pages.rule import foreign_page, page_after_share

SITE = "https://evil.example"


def _scope(host, *origins):
    headers = [(b"host", host.encode())] if host else []
    headers += [(b"origin", origin.encode("latin-1")) for origin in origins]
    return {"type": "http", "method": "GET", "path": "/api/x", "headers": headers}


@pytest.mark.parametrize(
    "host, origin",
    [
        ("localhost:8001", "https://evil.example"),
        ("localhost:8001", "https://EVIL.example."),
        ("localhost:8001", "https://localhost.evil.example"),
        ("localhost:8001", "https://127.0.0.1.nip.io"),
        ("localhost:8001", "http://8.8.8.8:80"),
        ("localhost:8001", "http://[2606:4700::1111]"),
        ("localhost:8001", "null"),
        # What no browser sends is not trusted either.
        ("localhost:8001", "http://[broken"),
        ("", "http://[broken"),
        ("null", "null"),
        ("evil.example", "https://kt.example.com"),
    ],
)
def test_a_website_on_the_internet_is_foreign(host, origin):
    assert foreign_page(_scope(host, origin)) == origin


@pytest.mark.parametrize(
    "host, origin",
    [
        ("localhost:8001", "http://localhost:5173"),
        ("127.0.0.1:8001", "http://192.168.1.9:8001"),
        ("127.0.0.1:8001", "http://nas.fritz.lan"),
        ("127.0.0.1:8001", "vscode-webview://0a1b"),
        ("127.0.0.1:8001", "tauri://localhost"),
        ("127.0.0.1:8001", "http://tauri.localhost"),
        ("8.8.8.8:8001", "http://8.8.8.8:8001"),
        ("8.8.8.8", "http://8.8.8.8:8443"),
    ],
)
def test_own_pages_and_the_own_network_are_not(host, origin):
    assert foreign_page(_scope(host, origin)) is None


def test_every_origin_counts_and_none_is_no_page():
    assert foreign_page(_scope("localhost")) is None
    two = _scope("localhost", "http://localhost", "https://evil.example")
    assert foreign_page(two) == "https://evil.example"


def test_a_forwarded_name_does_not_make_a_page_the_own_one():
    scope = _scope("localhost:8001", "https://evil.example")
    scope["headers"].append((b"x-forwarded-host", b"evil.example"))
    assert foreign_page(scope) == "https://evil.example"


@pytest.mark.parametrize(
    "value, headers, page",
    [
        (r"\\far\share\a.png", {}, "null"),
        ("//far/share/a.png", {"referer": "https://evil.example/x"}, SITE),
        ("file://far/share/a.png", {}, "null"),
        ("file:////far/share/a.png", {}, "null"),
        # Its own page at another address, a program, and what lies on this computer.
        (r"\\far\share\a.png", {"referer": "http://127.0.0.1:5173/"}, None),
        (r"\\far\share\a.png", {"sec-fetch-site": "same-origin"}, None),
        ("C:/a.png", {}, None),
        ("/home/a.png", {}, None),
        ("file:///C:/a.png", {}, None),
    ],
)
def test_a_picture_of_a_website_opens_no_network_folder(value, headers, page):
    scope = _scope("localhost:8001")
    sent = {"sec-fetch-site": "cross-site", **headers}
    scope["headers"] += [(k.encode(), v.encode()) for k, v in sent.items()]
    scope["query_string"] = urlencode({"path": value}).encode()
    assert page_after_share(scope) == page
