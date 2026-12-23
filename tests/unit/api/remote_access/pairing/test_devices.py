import json
import os
import stat

import pytest

from kohakuterrarium.api.remote_access.pairing.devices import (
    TOUCH_SECONDS,
    UNUSED_DAYS,
    DeviceStore,
)

DAY = 24 * 3600


class _Clock:
    now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    return _Clock()


@pytest.fixture
def store(tmp_path, clock):
    return DeviceStore(tmp_path / "remote" / "devices.json", clock)


def test_a_device_is_known_by_its_secret_at_its_own_address(store, tmp_path):
    device, cookie = store.add("iPhone, Safari", "home")
    other, _ = store.add("Android, Chrome", "home")
    assert store.find(cookie, "home") == device
    secret = cookie.partition(".")[2]
    for wrong in ("", ".", device.id, f"{device.id}.", f"{device.id}.x", secret):
        assert store.find(wrong, "home") is None
    assert store.find(f"{other.id}.{secret}", "home") is None
    assert store.find(cookie, "https://kt.example") is None

    path = tmp_path / "remote" / "devices.json"
    assert secret not in path.read_text(encoding="utf-8")
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_two_servers_of_one_folder_share_the_list(store, tmp_path, clock):
    beside = DeviceStore(tmp_path / "remote" / "devices.json", clock)
    assert beside.all() == []
    device, cookie = store.add("iPad, Safari", "home")
    assert beside.find(cookie, "home") == device
    mine, _ = beside.add("Mac, Safari", "home")
    assert [d.id for d in store.all()] == [device.id, mine.id]
    assert beside.remove(device.id) and not beside.remove(device.id)
    assert store.find(cookie, "home") is None


def test_an_unused_device_is_dropped_and_use_keeps_it(store, clock):
    device, cookie = store.add("iPhone, Safari", "home")
    assert not store.needs_touch(device)
    clock.now += TOUCH_SECONDS
    assert store.needs_touch(device)
    clock.now += (UNUSED_DAYS - 1) * DAY
    store.touch(device.id)
    clock.now += (UNUSED_DAYS - 1) * DAY
    assert store.find(cookie, "home") is not None
    clock.now += DAY
    assert store.find(cookie, "home") is None and store.all() == []
    # Being late to note a use does not bring it back.
    store.touch(device.id)
    assert store.all() == []


def test_the_devices_of_an_address_that_is_gone_go_with_it(store):
    store.add("one", "https://a.example")
    kept, _ = store.add("two", "home")
    store.remove_place("https://a.example")
    store.remove_place("https://never.example")
    assert store.all() == [kept]


@pytest.mark.parametrize("text", ["", "{", "[]", '{"devices": [{"id": "x"}]}'])
def test_a_damaged_list_lets_nobody_in_and_can_be_used_again(store, tmp_path, text):
    _, cookie = store.add("iPhone, Safari", "home")
    path = tmp_path / "remote" / "devices.json"
    path.write_text(text, encoding="utf-8")
    assert store.find(cookie, "home") is None
    device, _ = store.add("iPhone, Safari", "home")
    assert [d["id"] for d in json.loads(path.read_text())["devices"]] == [device.id]
