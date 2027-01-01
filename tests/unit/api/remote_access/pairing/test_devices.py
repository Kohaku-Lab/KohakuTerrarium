import json
import os
import stat
import time
from pathlib import Path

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


def test_a_device_has_a_secret_of_its_own_for_every_address(store, tmp_path):
    quick, own = "https://calm-owl.example", "https://kt.example"
    device, cookie = store.add("iPhone, Safari", quick)
    at_own, at_home = (store.take_along(device.id, p) for p in (own, "home"))
    assert store.take_along("unknown", own) is None
    for good, place in ((cookie, quick), (at_own, own), (at_home, "home")):
        for other in (quick, own, "home"):
            assert (store.find(good, other) is not None) == (other == place)
    # A KT that knows one address of a device reads the same file.
    path = tmp_path / "remote" / "devices.json"
    (row,) = json.loads(path.read_text(encoding="utf-8"))["devices"]
    known = {"id", "name", "place", "secret_hash", "added_at", "used_at"}
    assert set(row) == known and row["place"] == quick

    store.remove_place(quick)
    beside = DeviceStore(path)
    (left,) = beside.all()
    assert (left.id, left.places) == (device.id, [own, "home"])
    assert beside.find(cookie, quick) is None and beside.find(at_own, own)
    # A new ticket for the same address takes the place of the secret of before, once
    # its secret is used.
    again = store.take_along(device.id, own)
    store.touch(device.id, own, again)
    assert store.find(again, own) and store.find(at_own, own) is None
    for place in (own, "home"):
        store.remove_place(place)
    assert store.all() == []


@pytest.mark.parametrize("place", ["https://kt.example", "home"])
@pytest.mark.parametrize("kept", range(6))
def test_whatever_answer_of_its_tickets_a_device_kept_lets_it_in(
    store, tmp_path, place, kept
):
    """Answers are lost, or overtake each other: the device has any one of the last ones,
    or still the secret it used all the time."""
    device, paired = store.add("iPhone, Safari", "home")
    in_use = paired if place == "home" else store.take_along(device.id, place)
    store.touch(device.id, place, in_use)
    given = [in_use, *(store.take_along(device.id, place) for _ in range(5))]
    good = [in_use, *given[-3:]]
    # Another server of the folder reads the same.
    beside = DeviceStore(tmp_path / "remote" / "devices.json")
    assert [c for c in given if beside.find(c, place)] == good
    if given[kept] not in good:
        return
    beside.touch(device.id, place, given[kept])
    later = good[good.index(given[kept]) :]
    assert [c for c in given if store.find(c, place)] == later
    beside.touch(device.id, place, given[-1])
    assert [c for c in given if store.find(c, place)] == [given[-1]]
    assert store.find(paired, "home") or place == "home"


def test_temporary_addresses_never_push_out_one_that_stays(store, tmp_path):
    """Those of a KT that was ended at once are never closed, and add up."""
    device, _ = store.add("iPhone, Safari", "https://calm-owl.example")
    at_home = store.take_along(device.id, "home")
    words = [f"https://words-{n}.example" for n in range(9)]
    for place in words:
        # A server that starts anew reads the marks from the file.
        store = DeviceStore(tmp_path / "remote" / "devices.json")
        store.take_along(device.id, place, temporary=True)
    assert store.find(at_home, "home")
    (left,) = store.all()
    assert words[-1] in left.places and words[0] not in left.places


def test_two_servers_of_one_folder_share_the_list(store, tmp_path, clock):
    beside = DeviceStore(tmp_path / "remote" / "devices.json", clock)
    assert beside.all() == []
    device, cookie = store.add("iPad, Safari", "home")
    assert beside.find(cookie, "home") == device
    mine, _ = beside.add("Mac, Safari", "home")
    assert [d.id for d in store.all()] == [device.id, mine.id]
    assert beside.remove(device.id) and not beside.remove(device.id)
    assert store.find(cookie, "home") is None


def test_a_list_that_could_not_be_read_once_is_not_written_over(
    store, tmp_path, clock, monkeypatch
):
    path = tmp_path / "remote" / "devices.json"
    phone, cookie = store.add("iPhone, Safari", "home")
    beside, read = DeviceStore(path, clock), Path.open

    def held(self, *args, **kwargs):
        if self == path:
            raise PermissionError(13, "in use", str(self))
        return read(self, *args, **kwargs)

    with monkeypatch.context() as while_held:
        while_held.setattr(Path, "open", held)
        while_held.setattr(time, "sleep", lambda _seconds: None)
        with pytest.raises(PermissionError):
            beside.find(cookie, "home")
    mine, _ = beside.add("iPad, Safari", "home")
    assert [d.id for d in store.all()] == [phone.id, mine.id]
    assert beside.find(cookie, "home") == phone


def test_a_device_never_expires_and_long_unused_ones_are_marked(store, clock):
    device, cookie = store.add("iPhone, Safari", "home")
    assert not store.needs_touch(device) and not store.is_unused(device)
    clock.now += TOUCH_SECONDS
    assert store.needs_touch(device)
    clock.now += UNUSED_DAYS * DAY
    assert store.is_unused(device)
    clock.now += 2000 * DAY
    assert store.find(cookie, "home") == device
    store.touch(device.id)
    assert not store.is_unused(store.all()[0])


def test_the_devices_of_an_address_that_is_gone_go_with_it(store):
    store.add("one", "https://a.example")
    kept, _ = store.add("two", "home")
    store.remove_place("https://a.example")
    store.remove_place("https://never.example")
    assert store.all() == [kept]


DAMAGED = [
    "",
    "{",
    "[]",
    '{"devices": [{"id": "x"}]}',
    '{"devices": {"id": "x"}}',
]


@pytest.mark.parametrize("text", DAMAGED)
def test_a_damaged_list_forgets_nobody_while_kt_runs(store, tmp_path, text):
    phone, cookie = store.add("iPhone, Safari", "home")
    path = tmp_path / "remote" / "devices.json"
    path.write_text(text, encoding="utf-8")
    assert store.find(cookie, "home") == phone
    path.write_text(text + " ", encoding="utf-8")
    tablet, _ = store.add("iPad, Safari", "home")
    assert DeviceStore(path).ids() == [phone.id, tablet.id]


@pytest.mark.parametrize("text", DAMAGED)
def test_a_list_that_is_damaged_at_a_start_lets_nobody_in_and_is_kept(tmp_path, text):
    path = tmp_path / "devices.json"
    path.write_text(text, encoding="utf-8")
    store = DeviceStore(path)
    assert store.all() == []
    device, _ = store.add("iPhone, Safari", "home")
    assert [d["id"] for d in json.loads(path.read_text())["devices"]] == [device.id]
    aside = [p.read_text(encoding="utf-8") for p in tmp_path.glob("*.damaged-*")]
    assert aside == ([text] if text else [])


def test_what_a_later_kt_writes_beside_what_is_known_forgets_nobody(store, tmp_path):
    phone, cookie = store.add("iPhone, Safari", "home")
    path = tmp_path / "remote" / "devices.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    content["devices"][0]["passkey"] = "new"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert DeviceStore(path).find(cookie, "home") == phone


def test_a_config_folder_that_is_away_forgets_nobody(store, tmp_path):
    """As on a network share; a list that somebody deleted is empty."""
    phone, cookie = store.add("iPhone, Safari", "home")
    away = tmp_path.with_name(tmp_path.name + "-away")
    tmp_path.rename(away)
    assert store.find(cookie, "home") == phone
    away.rename(tmp_path)
    assert store.find(cookie, "home") == phone
    (tmp_path / "remote" / "devices.json").unlink()
    assert store.find(cookie, "home") is None
