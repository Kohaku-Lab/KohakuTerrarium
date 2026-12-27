import asyncio
import json

import pytest

from kohakuterrarium.hosting.tunnel.cloudflared.named import NamedReader
from kohakuterrarium.hosting.tunnel.cloudflared.quick import (
    _ADDRESS,
    QuickReader,
    quick_command,
)
from kohakuterrarium.hosting.tunnel.running import Tunnel, TunnelError

from tests.helpers.network.fake_tunnel_programs import NAME, launcher


def _tunnel(folder, on_connected=lambda _: None):
    program = launcher(folder, "cloudflared")
    command = quick_command(program, 8123, folder / "config.json")
    return Tunnel(command, QuickReader(), on_connected)


async def test_the_address_comes_once_connected_and_later_changes_are_told(tmp_path):
    told = []
    tunnel = _tunnel(tmp_path, told.append)
    address = await tunnel.address()
    assert address == f"https://{NAME}.trycloudflare.com"
    assert told == []
    for number, news in enumerate(("lost", "again"), 1):
        (tmp_path / news).touch()
        async with asyncio.timeout(10):
            while len(told) < number:
                await asyncio.sleep(0.02)
    assert told == [False, True]
    await tunnel.stop()
    await asyncio.wait_for(tunnel.wait_ended(), 10)
    # A config of the user's own could lead elsewhere; ours is empty.
    args = json.loads((tmp_path / "about.json").read_text())["args"]
    config = args[args.index("--config") + 1]
    assert json.loads(open(config, encoding="utf-8").read()) == {}
    assert args[-1] == "http://127.0.0.1:8123" and "--no-autoupdate" in args


REGISTERED = "2026-12-27T17:10:47Z INF Registered tunnel connection"
AT = "event=0 ip=198.41.192.7"


def test_it_is_connected_while_one_connection_stands():
    """What cloudflared 2026.12.2 prints, with quic and with http2."""
    reader = NamedReader("kt.example.com")
    for line, connected in (
        ("2026-12-27T17:10:46Z INF Initial protocol quic", None),
        (f"{REGISTERED} connIndex=0 connection=a {AT} protocol=quic", True),
        (f"{REGISTERED} connIndex=1 connection=b {AT} protocol=quic", True),
        # A request that KT did not answer is no lost connection.
        (f'2026-12-27T17:10:59Z ERR error="Unable to reach" connIndex=1 {AT}', None),
        (
            '2026-12-27T17:11:04Z ERR Serve tunnel error error="accept stream listener '
            f'error: timeout: no recent network activity" connIndex=0 {AT}',
            True,
        ),
        (
            f"2026-12-27T17:12:08Z INF Retrying connection in up to 2s connIndex=1 {AT}",
            False,
        ),
        (
            '2026-12-27T17:12:10Z ERR Connection terminated error="Error shutting down '
            'control stream: context canceled" connIndex=1',
            False,
        ),
        (
            '2026-12-27T17:11:09Z ERR Failed to dial a quic connection error="failed to '
            f'dial to edge with quic: timeout" connIndex=0 {AT}',
            False,
        ),
        (f"{REGISTERED} connIndex=0 connection=c {AT} protocol=http2", True),
    ):
        assert reader.read(line) is connected, line


async def test_a_refusal_of_the_service_is_an_error_with_its_words(tmp_path):
    (tmp_path / "refuse").touch()
    tunnel = _tunnel(tmp_path)
    with pytest.raises(TunnelError, match="failed to request quick Tunnel"):
        await tunnel.address()
    await tunnel.stop()


@pytest.mark.parametrize(
    "line, found",
    [
        ("INF |  https://a-b-c.trycloudflare.com   |", True),
        ('{"message":"|  https://a-b-c.trycloudflare.com  |"}', True),
        ('Post "https://api.trycloudflare.com/tunnel": timeout', False),
        ("Requesting new quick Tunnel on trycloudflare.com...", False),
        ("https://a.trycloudflare.com.evil.test", False),
        ("https://evil.test/https://a.trycloudflare.com/x", False),
    ],
)
def test_only_the_announced_address_counts(line, found):
    assert bool(_ADDRESS.search(line)) == found
