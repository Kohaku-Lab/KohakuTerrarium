"""Which proxy leads to an address, and what kept a connection from it."""

import pytest

from kohakuterrarium.launcher.outside.desktop import read
from kohakuterrarium.launcher.outside.proxies import known_proxy, spared, usable
from kohakuterrarium.launcher.outside.told import says_status, why

GNOME = """org.gnome.system.proxy autoconfig-url ''
org.gnome.system.proxy ignore-hosts ['localhost', '10.0.0.0/8', '*.firm.example']
org.gnome.system.proxy mode '{mode}'
org.gnome.system.proxy.http host 'proxy.firm.example'
org.gnome.system.proxy.http port 3128
org.gnome.system.proxy.https host ''
org.gnome.system.proxy.https port 0
org.gnome.system.proxy.socks host 'socks.firm.example'
org.gnome.system.proxy.socks port 1080"""


@pytest.mark.parametrize(
    ("host", "names", "free"),
    [
        ("git.firm.example", "firm.example", True),
        ("git.firm.example", ".firm.example", True),
        ("git.firm.example", "*.firm.example", True),
        ("otherfirm.example", "firm.example", False),
        ("10.2.3.4", "10.0.0.0/8", True),
        ("11.2.3.4", "10.0.0.0/8", False),
        ("git.example", "10.0.0.0/8", False),
        ("git.example", "a.example, git.example", True),
        ("git.example", "git.example:443", True),
        ("git.example", "git.example:8443", False),
        ("git.example", "*", True),
        ("git.example", "", False),
    ],
)
def test_a_host_is_spared_as_other_programs_spare_it(host, names, free):
    assert spared(host, 443, names) is free


@pytest.mark.parametrize(
    ("given", "url", "proxy"),
    [
        ({"HTTPS_PROXY": "p:1"}, "https://a.example/", "http://p:1"),
        ({"HTTPS_PROXY": "http://p:1"}, "wss://a.example/", "http://p:1"),
        ({"HTTP_PROXY": "http://p:1"}, "https://a.example/", ""),
        ({"ALL_PROXY": "socks5://p:1"}, "https://a.example/", "socks5h://p:1"),
        ({"HTTPS_PROXY": "p:1", "ALL_PROXY": "p:1"}, "https://127.0.0.2:8001/", ""),
        ({"HTTP_PROXY": "p:1"}, "http://localhost:11434/", ""),
        ({"HTTPS_PROXY": "p:1", "NO_PROXY": "a.example"}, "https://a.example/", ""),
    ],
)
def test_the_environment_says_which_proxy(monkeypatch, given, url, proxy):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    for name, value in given.items():
        monkeypatch.setenv(name, value)
    assert known_proxy(url) == proxy


def test_the_proxy_of_a_linux_desktop_is_read():
    found = read(GNOME.format(mode="manual"))
    assert found["http"] == "http://proxy.firm.example:3128"
    assert "https" not in found
    assert found["all"] == "socks5h://socks.firm.example:1080"
    assert spared("git.firm.example", 443, found["no"])
    assert read(GNOME.format(mode="none")) == {}
    assert usable("socks://a:1") == "socks5h://a:1"


@pytest.mark.parametrize(
    ("said", "proxy", "kind", "whose"),
    [
        (
            "fatal: unable to access 'https://git.example/x/': CONNECT tunnel failed, "
            "response 407",
            "http://ann:secret@p.example:3128",
            "proxy_sign_in",
            "p.example:3128",
        ),
        (
            "fatal: unable to access 'https://git.example/x/': server certificate "
            "verification failed. CAfile: none CRLfile: none",
            "",
            "untrusted",
            "git.example",
        ),
        (
            "fatal: unable to access 'https://git.example/x/': server verification "
            "failed: certificate signer not trusted. (CAfile: /etc/ssl/certs/x.crt "
            "CRLfile: none)",
            "",
            "untrusted",
            "git.example",
        ),
        (
            "error: Request failed\n  Caused by: invalid peer certificate: UnknownIssuer",
            "http://p.example:3128",
            "untrusted",
            "git.example",
        ),
        (
            "fatal: unable to access 'https://git.example/x/': Could not resolve host: "
            "git.example",
            "",
            "unreached",
            "git.example",
        ),
        (
            "curl: (7) Failed to connect to p.example port 3128: Connection refused",
            "http://p.example:3128",
            "proxy",
            "p.example:3128",
        ),
        (
            "Cloning into '/home/ann/packages/plant-shop.tmp-1e407bf2'...\n"
            "fatal: unable to access 'https://git.example/x/': CONNECT tunnel failed, "
            "response 403",
            "http://p.example:3128",
            "proxy",
            "p.example:3128",
        ),
    ],
)
def test_what_a_program_wrote_names_whose_fault_it_is(said, proxy, kind, whose):
    way = why(said, "https://git.example/x", proxy)
    assert (way.kind, way.service) == (kind, whose)
    assert "secret" not in way.plain()


@pytest.mark.parametrize(
    ("said", "names_it"),
    [
        ("Tunnel connection failed: 407 Proxy Authentication Required", True),
        ("curl: (56) CONNECT tunnel failed, response 407", True),
        ("Received HTTP code 407 from proxy after CONNECT", True),
        ("HTTP/1.1 407", True),
        ("Proxy response (407) !== 200 when HTTP Tunneling", True),
        ("tunneling socket could not be established, statusCode=407", True),
        ("Failed to connect to 10.0.0.1 port 3128 after 407 ms", False),
        ("Failed to connect to 10.0.0.1:407", False),
        ("fatal: '/srv/407/x-407' does not appear to be a git repository", False),
        ("<HTTPSConnection object at 0x0000021407f0>", False),
        ('File "connection.py", line 407, in connect', False),
    ],
)
def test_a_status_is_told_from_other_numbers(said, names_it):
    assert says_status(said, 407) is names_it
