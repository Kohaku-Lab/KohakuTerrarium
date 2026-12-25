import asyncio

from kohakuterrarium.api.remote_access.ways import home
from kohakuterrarium.api.remote_access.ways.home import FIRST_PORT, HomeWay


class _Listener:
    host, port = "192.168.1.5", 9123


async def test_the_address_is_this_computers_and_its_port_stays(tmp_path):
    way = HomeWay(tmp_path, lambda: "192.168.1.5")
    assert way.missing() is None
    assert way.listen_at() == ("192.168.1.5", FIRST_PORT)
    line = await way.connect(_Listener())
    assert (line.origin, line.place) == ("http://192.168.1.5:9123", "home")
    await line.close()
    assert HomeWay(tmp_path, lambda: "10.0.0.2").listen_at() == ("10.0.0.2", 9123)


async def test_another_network_address_ends_the_way(tmp_path, monkeypatch):
    monkeypatch.setattr(home, "LOOK_SECONDS", 0.01)
    addresses = ["192.168.1.5"]
    line = await HomeWay(tmp_path, lambda: addresses[-1]).connect(_Listener())
    ended = asyncio.ensure_future(line.wait_ended())
    await asyncio.sleep(0.05)
    assert not ended.done()
    addresses.append(None)
    assert await asyncio.wait_for(ended, 10) == "network_changed"
    await line.close()
