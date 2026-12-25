"""Which URLs, hosts and addresses the network policy of the browser lets through."""

import pytest

from kohakuterrarium.browser.network.policy import (
    EVERYTHING,
    HostPattern,
    NetworkPolicy,
    classify_address,
    normalize_host,
)

ADDRESS_CLASSES = [
    # public
    ("93.184.216.34", None),
    ("8.8.8.8", None),
    ("192.0.2.10", None),
    ("198.51.100.7", None),
    ("203.0.113.9", None),
    ("2606:4700:4700::1111", None),
    ("2001:db8::5", None),
    # loopback
    ("127.0.0.1", "loopback"),
    ("127.255.255.254", "loopback"),
    ("::1", "loopback"),
    # private
    ("10.0.0.1", "private"),
    ("10.255.255.255", "private"),
    ("172.16.0.1", "private"),
    ("172.31.255.255", "private"),
    ("192.168.1.1", "private"),
    ("fec0::1", "private"),
    # just outside the private ranges
    ("172.15.255.255", None),
    ("172.32.0.0", None),
    ("11.0.0.1", None),
    ("192.169.0.1", None),
    # carrier-grade NAT
    ("100.64.0.1", "cgnat"),
    ("100.127.255.255", "cgnat"),
    ("100.63.255.255", None),
    ("100.128.0.0", None),
    # unique-local
    ("fc00::1", "unique_local"),
    ("fd12:3456::1", "unique_local"),
    # link-local (cloud metadata lives here)
    ("169.254.169.254", "link_local"),
    ("169.254.0.1", "link_local"),
    ("fe80::1", "link_local"),
    ("fe80::1%3", "link_local"),
    ("febf::1", "link_local"),
    # unspecified / this-network
    ("0.0.0.0", "unspecified"),
    ("0.1.2.3", "unspecified"),
    ("::", "unspecified"),
    # multicast
    ("224.0.0.1", "multicast"),
    ("239.255.255.250", "multicast"),
    ("ff02::1", "multicast"),
    # reserved
    ("240.0.0.1", "reserved"),
    ("255.255.255.255", "reserved"),
    ("192.0.0.8", "reserved"),
    ("100::1", "reserved"),
    ("2001::1", "reserved"),
    ("64:ff9b:1::1", "reserved"),
    ("4000::1", "reserved"),
    # embedded IPv4 is judged by the IPv4 address
    ("::ffff:127.0.0.1", "loopback"),
    ("::ffff:10.1.2.3", "private"),
    ("::ffff:169.254.169.254", "link_local"),
    ("::ffff:93.184.216.34", None),
    ("::127.0.0.1", "loopback"),
    ("::10.0.0.1", "private"),
    ("64:ff9b::7f00:1", "loopback"),
    ("64:ff9b::a9fe:a9fe", "link_local"),
    ("64:ff9b::5db8:d822", None),
    ("2002:7f00:1::1", "loopback"),
    ("2002:c0a8:101::1", "private"),
    ("2002:5db8:d822::1", None),
]


@pytest.mark.parametrize(("address", "expected"), ADDRESS_CLASSES)
def test_classify_address(address, expected):
    assert classify_address(address) == expected


FLAG_CASES = [
    # address, allow_loopback, allow_private, expected code
    ("127.0.0.1", False, True, "loopback"),
    ("127.0.0.1", True, False, "ok"),
    ("::1", True, False, "ok"),
    ("::ffff:127.0.0.1", True, False, "ok"),
    ("::ffff:127.0.0.1", False, True, "loopback"),
    ("10.0.0.1", True, False, "private"),
    ("10.0.0.1", False, True, "ok"),
    ("100.64.0.1", True, False, "cgnat"),
    ("100.64.0.1", False, True, "ok"),
    ("fd00::1", True, False, "unique_local"),
    ("fd00::1", False, True, "ok"),
    ("93.184.216.34", False, False, "ok"),
    ("169.254.169.254", True, True, "link_local"),
    ("fe80::1", True, True, "link_local"),
    ("::ffff:169.254.169.254", True, True, "link_local"),
    ("64:ff9b::a9fe:a9fe", True, True, "link_local"),
    ("0.0.0.0", True, True, "unspecified"),
    ("::", True, True, "unspecified"),
    ("224.0.0.1", True, True, "multicast"),
    ("240.0.0.1", True, True, "reserved"),
    ("not-an-ip", True, True, "malformed"),
]


@pytest.mark.parametrize(("address", "loopback", "private", "code"), FLAG_CASES)
def test_the_flags_open_only_their_own_classes(address, loopback, private, code):
    policy = NetworkPolicy(allow_loopback=loopback, allow_private=private)
    decision = policy.check_address(address)
    assert (decision.allowed, decision.code) == (code == "ok", code)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Example.COM", "example.com"),
        ("example.com.", "example.com"),
        ("bücher.example", "xn--bcher-kva.example"),
        ("BÜCHER.example.", "xn--bcher-kva.example"),
        ("xn--bcher-kva.example", "xn--bcher-kva.example"),
        ("[::1]", "::1"),
        ("::FFFF:7F00:1", "::ffff:127.0.0.1"),
        ("::ffff:127.0.0.1", "::ffff:127.0.0.1"),
        ("127.0.0.1", "127.0.0.1"),
        ("2130706433", "2130706433"),
    ],
)
def test_normalize_host(raw, expected):
    assert normalize_host(raw) == expected


@pytest.mark.parametrize(
    "raw", ["", ".", "a..b", "exa mple.com", "a/b", "a@b", "-" * 64 + ".com", "a\x00b"]
)
def test_normalize_host_rejects(raw):
    with pytest.raises(ValueError):
        normalize_host(raw)


PATTERN_CASES = [
    # pattern, host, port, matches
    ("example.com", "example.com", 443, True),
    ("example.com", "EXAMPLE.com.", 80, True),
    ("example.com", "www.example.com", 443, False),
    ("example.com", "badexample.com", 443, False),
    ("*.example.com", "www.example.com", 443, True),
    ("*.example.com", "a.b.example.com", 443, True),
    ("*.example.com", "example.com", 443, False),
    ("*.example.com", "badexample.com", 443, False),
    ("example.com:8080", "example.com", 8080, True),
    ("example.com:8080", "example.com", 443, False),
    ("*.example.com:443", "api.example.com", 443, True),
    ("*.example.com:443", "api.example.com", 80, False),
    ("bücher.example", "xn--bcher-kva.example", 443, True),
    ("xn--bcher-kva.example", "BÜCHER.example", 443, True),
    ("*.bücher.example", "shop.xn--bcher-kva.example", 443, True),
    ("Example.com.", "example.com", 443, True),
    ("10.0.0.5", "10.0.0.5", 80, True),
    ("10.0.0.5", "10.0.0.6", 80, False),
    ("[::1]:3000", "::1", 3000, True),
    ("[::1]:3000", "[::1]", 3001, False),
    ("::1", "0:0:0:0:0:0:0:1", 80, True),
    ("example.com", "exa mple.com", 80, False),
]


@pytest.mark.parametrize(("pattern", "host", "port", "matches"), PATTERN_CASES)
def test_host_pattern_matching(pattern, host, port, matches):
    assert HostPattern.parse(pattern).matches(host, port) is matches


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "*",
        "*.",
        "**.example.com",
        "a.*.example.com",
        "example.com:0",
        "example.com:70000",
        "example.com:http",
        "[::1",
        "exa mple.com",
        "*.10.0.0.1",
    ],
)
def test_a_wrong_pattern_is_an_error_not_a_rule_that_never_applies(raw):
    with pytest.raises(ValueError):
        NetworkPolicy(block_hosts=(raw,))


@pytest.mark.parametrize(
    ("allow", "block", "host", "port", "code"),
    [
        ((), (), "anything.test", 80, "ok"),
        ((), (), "exa mple.com", 80, "malformed"),
        (("example.com",), (), "example.com", 443, "ok"),
        (("example.com",), (), "other.com", 443, "not_allowed_host"),
        (("*.example.com",), ("evil.example.com",), "good.example.com", 443, "ok"),
        (
            ("*.example.com",),
            ("evil.example.com",),
            "evil.example.com",
            443,
            "blocked_host",
        ),
        ((), ("example.com:8080",), "example.com", 443, "ok"),
        ((), ("example.com:8080",), "example.com", 8080, "blocked_host"),
    ],
)
def test_host_lists(allow, block, host, port, code):
    decision = NetworkPolicy(allow_hosts=allow, block_hosts=block).check_host(
        host, port
    )
    assert (decision.allowed, decision.code) == (code == "ok", code)


def test_the_external_check_is_asked_after_the_lists_and_denies_when_it_fails():
    asked = []

    def external(host, port):
        asked.append((host, port))
        if host == "broken.test":
            raise RuntimeError("boom")
        return "sandbox says no" if host == "deny.test" else None

    policy = NetworkPolicy(block_hosts=("blocked.test",), external_check=external)
    codes = [
        policy.check_host(host, 443).code
        for host in ("Allow.TEST.", "deny.test", "broken.test", "blocked.test")
    ]
    assert codes == ["ok", "external", "external", "blocked_host"]
    assert asked == [("allow.test", 443), ("deny.test", 443), ("broken.test", 443)]


URL_CASES = [
    ("https://example.com/path?q=1", True, "ok"),
    ("http://example.com:8080/", True, "ok"),
    ("HTTPS://EXAMPLE.COM", True, "ok"),
    ("about:blank", True, "ok"),
    ("ABOUT:BLANK", True, "ok"),
    ("about:config", False, "scheme"),
    ("file:///etc/passwd", False, "scheme"),
    ("javascript:alert(1)", False, "scheme"),
    ("data:text/html,hi", False, "scheme"),
    ("chrome://settings", False, "scheme"),
    ("ftp://example.com/", False, "scheme"),
    ("example.com", False, "scheme"),
    ("http:///path", False, "malformed"),
    ("http://", False, "malformed"),
    ("http://user:pass@example.com/", False, "credentials"),
    ("http://user@example.com/", False, "credentials"),
    ("http://example.com:99999/", False, "malformed"),
    ("http://example.com:abc/", False, "malformed"),
    ("http://exa\tmple.com/", False, "control_char"),
    ("http://example.com/\r\nX: y", False, "control_char"),
    ("http://example.com/\x7f", False, "control_char"),
    ("http://exa mple.com/", False, "malformed"),
    ("http://[::1/", False, "malformed"),
    ("http://example.com:0/", False, "malformed"),
    ("http://[not-v6]/", False, "malformed"),
    ("http://127.0.0.1/", False, "loopback"),
    ("http://[::1]:8080/", False, "loopback"),
    ("http://169.254.169.254/latest/meta-data", False, "link_local"),
    ("http://2130706433/", True, "ok"),
]


@pytest.mark.parametrize(("url", "allowed", "code"), URL_CASES)
def test_check_url(url, allowed, code):
    decision = NetworkPolicy().check_url(url)
    assert (decision.allowed, decision.code) == (allowed, code)


@pytest.mark.parametrize(
    "url, code",
    [
        ("file:///C:/notes/a.html", "ok"),
        ("file:///home/kim/a.html", "ok"),
        ("file://localhost/home/kim/a.html", "ok"),
        ("file://C:/notes/a.html", "ok"),
        ("http://kim:pw@example.com/", "ok"),
        ("file://server/share/a.html", "share"),
        ("file:////server/share/a.html", "share"),
        ("file:///%5C%5Cserver/share/a.html", "share"),
        ("file:\\\\server\\share\\a.html", "share"),
        ("https://evil.test\\@example.com/", "malformed"),
        ("ftp://kim:pw@example.com/", "scheme"),
    ],
)
def test_files_of_this_computer_and_logins_where_they_are_open(url, code):
    assert NetworkPolicy(reach=lambda: EVERYTHING).check_url(url).code == code


@pytest.mark.parametrize(
    ("rules", "url", "code"),
    [
        ({"allow_hosts": ("example.com:443",)}, "https://example.com/", "ok"),
        ({"allow_hosts": ("example.com:443",)}, "http://example.com:443/", "ok"),
        (
            {"allow_hosts": ("example.com:443",)},
            "http://example.com/",
            "not_allowed_host",
        ),
        ({"allow_loopback": True}, "http://127.0.0.1:5173/", "ok"),
        (
            {"allow_loopback": True, "block_hosts": ("[::ffff:127.0.0.1]:8001",)},
            "http://127.0.0.1:8001/",
            "blocked_host",
        ),
        (
            {"allow_loopback": True, "block_hosts": ("[::ffff:127.0.0.1]:8001",)},
            "http://127.0.0.1:8002/",
            "ok",
        ),
    ],
)
def test_check_url_applies_the_rules_with_the_port_of_the_url(rules, url, code):
    assert NetworkPolicy(**rules).check_url(url).code == code


@pytest.mark.parametrize(
    ("pattern", "address", "port", "blocked"),
    [
        ("127.0.0.1:8001", "127.0.0.1", 8001, True),
        ("127.0.0.1:8001", "127.0.0.1", 8002, False),
        ("127.0.0.1:8001", "127.0.0.1", None, False),
        ("127.0.0.1", "127.0.0.1", None, True),
        ("127.0.0.1", "127.0.0.1", 9, True),
        ("127.0.0.1", "::ffff:127.0.0.1", 9, True),
        ("[::ffff:127.0.0.1]:80", "127.0.0.1", 80, True),
        ("[::1]", "::1", 443, True),
        ("10.0.0.5", "10.0.0.6", 80, False),
        ("example.test", "127.0.0.1", 80, False),
    ],
)
def test_a_blocked_address_applies_to_resolved_addresses(
    pattern, address, port, blocked
):
    policy = NetworkPolicy(
        block_hosts=(pattern,), allow_loopback=True, allow_private=True
    )
    assert policy.check_address(address, port).code == (
        "blocked_host" if blocked else "ok"
    )
