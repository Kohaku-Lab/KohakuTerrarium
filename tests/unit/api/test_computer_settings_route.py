"""``/api/settings/computer``: choosing, setting up and clearing places."""

import asyncio

import httpx
import pytest
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity.computer import router
from kohakuterrarium.computer.desks import note_used
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    READY,
    Desk,
    Licence,
    PlaceState,
)
from kohakuterrarium.computer.settings import load_settings
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.computer.fake_computer import FakePlace

URL = "/api/settings/computer"


@pytest.fixture
def place(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    place = FakePlace()
    monkeypatch.setattr(known, "_PLACES", {place.id: place})
    return place


@pytest.fixture
async def http():
    operations.load()
    app = FastAPI()
    app.include_router(router, prefix="/api/settings")
    service = LocalTerrariumService(Terrarium())
    app.dependency_overrides[get_service] = lambda: service
    transport = httpx.ASGITransport(app)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as client:
        yield client


async def test_choosing_a_place_is_all_there_is_to_it(place, http):
    before = (await http.get(URL)).json()
    assert (before["places"], before["known"][0]["chosen"]) == ([], False)
    after = (await http.put(URL, json={"places": [place.id], "x": 1})).json()
    assert after["known"][0] == {
        "id": place.id,
        "chosen": True,
        "walled": True,
        "installs": True,
        "keeps": True,
        "shared": False,
        "licensed": False,
        "deaf": "",
        "status": READY,
        "reason": "",
        "detail": "",
        "size_mb": None,
        "usable": True,
    }
    assert load_settings().places == (place.id,)
    wrong = await http.put(URL, json={"network": "maybe"})
    assert wrong.status_code == 400 and "network" in wrong.json()["detail"]
    assert load_settings().network is True


async def test_a_place_with_controls_of_its_own_shows_and_takes_them(
    place, http, monkeypatch
):
    address = f"{URL}/places/{place.id}/control"
    assert (await http.post(address, json={"name": "a", "value": 1})).status_code == 400

    class WithSound(FakePlace):
        muted = False

        async def controls(self):
            return {"muted": self.muted}

        async def control(self, name, value):
            setattr(self, name, value)

    loud = WithSound()
    loud.status = PlaceState(READY, told_creature="only for a creature")
    monkeypatch.setattr(known, "_PLACES", {loud.id: loud})
    shown = (await http.get(URL)).json()["known"][0]
    assert shown["controls"] == {"muted": False} and "told_creature" not in shown
    answer = await http.post(address, json={"name": "muted", "value": True})
    assert answer.json()["known"][0]["controls"] == {"muted": True}


async def test_setting_up_goes_on_after_the_answer(place, http, monkeypatch):
    place.status, going = PlaceState(CAN_SET_UP, "system_missing", "", 2500), []
    done = asyncio.Event()

    async def set_up(report):
        going.append(1)
        await done.wait()
        place.status = PlaceState(READY)

    monkeypatch.setattr(place, "set_up", set_up)
    answer = await http.post(f"{URL}/places/{place.id}/set-up")
    assert answer.status_code == 200 and going == [1]
    done.set()
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert (await http.get(URL)).json()["known"][0]["status"] == READY
    cleared = await http.delete(f"{URL}/places/{place.id}")
    assert cleared.json()["known"][0]["status"] == CAN_SET_UP
    assert (await http.post(f"{URL}/places/nowhere/set-up")).status_code == 404


async def test_licences_are_shown_first_and_accepted_with_the_set_up(place, http):
    url = f"{URL}/places/{place.id}"
    assert (await http.get(f"{url}/licences")).json() == []
    open_ones, accepted = [Licence("sdk", "1. One", "f1")], []

    async def open_licences():
        return open_ones

    async def accept(fingerprints):
        accepted.extend(fingerprints)

    place.open_licences, place.accept = open_licences, accept
    assert (await http.get(URL)).json()["known"][0]["licensed"] is True
    assert (await http.get(f"{url}/licences")).json() == [
        {"id": "sdk", "text": "1. One", "fingerprint": "f1"}
    ]
    assert (await http.post(f"{url}/set-up")).status_code == 200 and accepted == []
    await http.post(f"{url}/set-up", json={"accepted": ["f1"]})
    assert accepted == ["f1"]

    async def refuse():
        raise PlaceUnavailableError("could not get the list")

    place.open_licences = refuse
    failed = await http.get(f"{url}/licences")
    assert failed.status_code == 409 and "the list" in failed.json()["detail"]


async def test_kept_desks_are_listed_and_deleted(place, http, monkeypatch):
    note_used(place.id)
    await place.open(Desk("s1", "alice"))
    (desk,) = (await http.get(f"{URL}/desks")).json()
    assert (desk["session"], desk["creature"], desk["size_bytes"]) == (
        "s1",
        "alice",
        2_500_000,
    )
    assert desk["about"] == ""
    url = f"{URL}/desks/{place.id}/{desk['id']}"
    remove = place.remove

    async def refuse(desk_id):
        raise PlaceUnavailableError("Docker does not answer")

    monkeypatch.setattr(place, "remove", refuse)
    refused = await http.delete(url)
    assert refused.status_code == 409 and "Docker" in refused.json()["detail"]
    monkeypatch.setattr(place, "remove", remove)
    assert (await http.delete(url)).json() == {"deleted": True}
    assert (await http.get(f"{URL}/desks")).json() == []
