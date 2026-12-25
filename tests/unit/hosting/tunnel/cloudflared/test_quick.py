import asyncio
import json

import pytest

from kohakuterrarium.hosting.tunnel.cloudflared.quick import (
    _ADDRESS,
    QuickReader,
    quick_command,
)
from kohakuterrarium.hosting.tunnel.running import Tunnel, TunnelError

from tests.helpers.network.fake_tunnel_programs import NAME, launcher


def _tunnel(folder, on_connected=lambda: None):
    program = launcher(folder, "cloudflared")
    command = quick_command(program, 8123, folder / "config.json")
    return Tunnel(command, QuickReader(), on_connected)


async def test_the_address_comes_once_connected_and_later_connections_are_told(
    tmp_path,
):
    again = []
    tunnel = _tunnel(tmp_path, lambda: again.append(1))
    address = await tunnel.address()
    assert address == f"https://{NAME}.trycloudflare.com"
    assert again == []
    (tmp_path / "again").touch()
    for _ in range(500):
        if again:
            break
        await asyncio.sleep(0.02)
    assert again == [1]
    await tunnel.stop()
    await asyncio.wait_for(tunnel.wait_ended(), 10)
    # A config of the user's own could lead elsewhere; ours is empty.
    args = json.loads((tmp_path / "about.json").read_text())["args"]
    config = args[args.index("--config") + 1]
    assert json.loads(open(config, encoding="utf-8").read()) == {}
    assert args[-1] == "http://127.0.0.1:8123" and "--no-autoupdate" in args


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
