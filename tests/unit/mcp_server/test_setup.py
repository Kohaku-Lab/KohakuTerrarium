"""Configuration sessions validate candidates and reject stale commits."""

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
    candidate = session.prepare(**options)
    return candidate, session.save(candidate)


@pytest.fixture
def cloudflare(tmp_path, store):
    """An endpoint set up with a named Cloudflare tunnel; yields its credentials file."""
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps(CREDENTIALS))
    _, result = _set_up(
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


def test_partial_updates_clear_fields_and_concurrent_save(tmp_path, store):
    config = tmp_path / "tools.yaml"
    config.write_text("tools: [{name: read}]\n")
    first, _ = _set_up(
        store,
        public_origin="https://old.example",
        tunnel="external",
        tools_config=config,
    )
    earlier = SetupSession.open(store)
    _set_up(store, public_origin="https://new.example", clear_tools_config=True)
    saved = store.load()
    assert saved.secret == first.secret and saved.tools_config is None
    with pytest.raises(ValueError, match="changed"):
        earlier.save(earlier.prepare(port=9001))
    assert store.load() == saved and saved.public_origin == "https://new.example"


@pytest.mark.parametrize(
    "options, error",
    [
        ({"ngrok_bin": "kt-missing-test-binary"}, ValueError),
        ({"ngrok_config": "missing.yml"}, OSError),
        ({"public_origin": "http://example.com"}, ValueError),
        ({"tunnel": "external", "ngrok_bin": sys.executable}, ValueError),
        ({"ngrok_config": "missing.yml", "clear_ngrok_config": True}, ValueError),
    ],
    ids=["no such program", "no such file", "not https", "other mode", "set and clear"],
)
def test_a_refused_change_leaves_the_saved_record(store, options, error):
    initial, _ = _set_up(store, **ORIGIN, ngrok_bin=sys.executable)
    with pytest.raises(error):
        SetupSession.open(store).prepare(**options)
    assert store.load() == initial


def test_another_mode_forgets_the_settings_of_ngrok(tmp_path, store):
    config = tmp_path / "ngrok.yml"
    config.write_text("version: '3'\n")
    _set_up(store, **ORIGIN, ngrok_bin=sys.executable, ngrok_config=config)
    _set_up(store, tunnel="external")
    assert (store.load().ngrok_bin, store.load().ngrok_config) == ("ngrok", None)


def test_another_mode_forgets_the_settings_of_cloudflare(store, cloudflare):
    assert store.load().cloudflare_credentials == str(cloudflare.resolve())
    _set_up(store, tunnel="external")
    assert not [key for key in json.loads(store.record_path.read_text()) if "cl" in key]
    with pytest.raises(ValueError, match="Cloudflare settings"):
        _set_up(store, tunnel="external", cloudflare_credentials=cloudflare)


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


def test_a_local_probe_proxy_is_saved_and_cleared(store):
    _set_up(store, **ORIGIN, tunnel="external", probe_proxy="http://127.0.0.1:7897")
    assert store.load().probe_proxy == "http://127.0.0.1:7897"
    _set_up(store, clear_probe_proxy=True)
    assert "probe_proxy" not in json.loads(store.record_path.read_text())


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
