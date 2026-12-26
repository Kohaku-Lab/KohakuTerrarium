"""What a setup refuses, and that the saved one stays."""

import base64
import json
import sys

import pytest

from kohakuterrarium.mcp_server.setup import SetupSession

ORIGIN = {"public_origin": "https://example.com"}
TUNNEL_ID = "f28d5968-1e07-4a79-8055-0c7e58f38341"
CREDENTIALS = {
    "TunnelID": TUNNEL_ID,
    "TunnelSecret": base64.b64encode(b"x" * 32).decode(),
    "AccountTag": "account",
}


def _set_up(store, **options):
    session = SetupSession.open(store)
    return session.save(session.prepare(**options))


@pytest.fixture
def cloudflare(tmp_path, store):
    """An endpoint set up with a named Cloudflare tunnel; yields its credentials file."""
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps(CREDENTIALS))
    result = _set_up(
        store,
        **ORIGIN,
        tunnel="cloudflare",
        port=9123,
        cloudflared_bin=sys.executable,
        cloudflare_tunnel_id=TUNNEL_ID,
        cloudflare_credentials=path,
    )
    assert CREDENTIALS["TunnelSecret"] not in str(result)
    return path


@pytest.mark.parametrize(
    "options, error",
    [
        ({"ngrok_bin": "kt-missing-test-binary"}, ValueError),
        ({"ngrok_config": "missing.yml"}, OSError),
        ({"public_origin": "http://example.com"}, ValueError),
        ({"public_origin": "https://user:secret@example.com"}, ValueError),
        ({"public_origin": "https://example.com/path"}, ValueError),
        ({"tunnel": "external", "ngrok_bin": sys.executable}, ValueError),
        ({"ngrok_config": "missing.yml", "clear_ngrok_config": True}, ValueError),
    ],
    ids=[
        "no such program",
        "no such file",
        "not https",
        "credentials in the address",
        "a path in the address",
        "other mode",
        "set and clear",
    ],
)
def test_a_refused_change_leaves_the_saved_record(store, options, error):
    _set_up(store, **ORIGIN, ngrok_bin=sys.executable)
    initial = store.load()
    with pytest.raises(error):
        SetupSession.open(store).prepare(**options)
    assert store.load() == initial


@pytest.mark.parametrize(
    "change",
    [
        {"AccountTag": None},
        {"TunnelSecret": "broken"},
        {"TunnelID": "00000000-0000-0000-0000-000000000000"},
    ],
    ids=lambda change: next(iter(change)),
)
def test_invalid_cloudflare_credentials_are_refused(store, cloudflare, change):
    cloudflare.write_text(json.dumps({**CREDENTIALS, **change}))
    with pytest.raises(ValueError, match="Invalid Cloudflare"):
        _set_up(store, port=1234)
    assert store.load().port == 9123


@pytest.mark.parametrize(
    "proxy",
    [
        "http://user:secret@127.0.0.1:7897",
        "http://example.com:7897",
        "http://localhost:7897",
        "socks5://127.0.0.1:7897",
        "http://127.0.0.1",
        "http://127.0.0.1:0",
        "http://127.0.0.1:7897/path",
        "http://127.0.0.\t1:7897",
        "http://127.0.0.1:7897\n",
    ],
)
def test_a_probe_proxy_elsewhere_or_with_credentials_is_refused(store, proxy):
    with pytest.raises(ValueError):
        SetupSession.open(store).prepare(**ORIGIN, tunnel="external", probe_proxy=proxy)
