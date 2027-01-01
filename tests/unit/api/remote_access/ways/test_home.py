import asyncio

from kohakuterrarium.api.remote_access.ways import home
from kohakuterrarium.api.remote_access.ways.home import FIRST_PORT, HomeWay


class _Listener:
    host, port, beside = "192.168.1.5", 9123, False


async def test_the_address_is_this_computers_and_its_port_stays(tmp_path):
    way = HomeWay(tmp_path, lambda: "192.168.1.5")
    assert way.missing() is None
    assert way.listen_at() == ("192.168.1.5", FIRST_PORT)
    line = await way.connect(_Listener())
    assert (line.origin, line.place) == ("http://192.168.1.5:9123", "home")
    await line.close()
    assert HomeWay(tmp_path, lambda: "10.0.0.2").listen_at() == ("10.0.0.2", 9123)
    # Ports it gets while another program has its own are for that time; the last one is
    # tried again, so that two programs side by side keep their two ports.
    for spare in (9200, 9300):
        _Listener.port = spare
        await (await way.connect(_Listener())).close()
        assert way.listen_at() == ("192.168.1.5", 9123, spare)
    _Listener.port = 9123
    await (await way.connect(_Listener())).close()
    assert way.listen_at() == ("192.168.1.5", 9123, 9300)


async def test_the_way_ends_when_the_computer_has_its_address_no_more(
    tmp_path, monkeypatch
):
    """A VPN that takes over the way to the internet ends nothing."""
    monkeypatch.setattr(home, "LOOK_SECONDS", 0.01)
    here, outwards = ["192.168.1.5"], ["192.168.1.5"]
    way = HomeWay(tmp_path, lambda: outwards[-1], lambda address: address in here)
    line = await way.connect(_Listener())
    outwards.append("198.18.0.1")
    ended = asyncio.ensure_future(line.wait_ended())
    await asyncio.sleep(0.05)
    assert not ended.done()
    here.clear()
    assert await asyncio.wait_for(ended, 30) == "network_changed"
    await line.close()
