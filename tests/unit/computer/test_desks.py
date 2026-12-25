"""The desks that are kept: only places that were used are asked."""

import pytest

from kohakuterrarium.computer.desks import (
    clear_place,
    delete_desks_of,
    desks_of,
    has_owner,
    kept_desks,
    note_owner,
    note_used,
    used_places,
)
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places import known
from kohakuterrarium.computer.places.protocol import Desk
from kohakuterrarium.computer.session import ComputerSession
from tests.helpers.computer.fake_computer import FakePlace


@pytest.fixture
def place(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    place = FakePlace()
    monkeypatch.setitem(known._PLACES, place.id, place)
    return place


async def test_a_place_counts_from_its_first_desk_on(place):
    assert used_places() == [] and await desks_of({"s1"}) == []
    await ComputerSession(place, Desk("s1", "alice")).look()
    assert used_places() == [place]
    note_used(place.id)
    note_used("a.place.of.a.later.version")
    assert used_places() == [place]
    assert [desk.creature for desk in await desks_of({"s1"})] == ["alice"]


async def test_only_the_desks_of_the_session_are_deleted(place):
    note_used(place.id)
    for desk in (Desk("s1", "alice"), Desk("s1", "bob"), Desk("s2", "alice")):
        await place.open(desk)
    assert await delete_desks_of({"s1"}) == 0
    assert [desk.session for desk in await place.desks()] == ["s2"]


async def test_a_desk_is_of_the_session_it_moved_to(place):
    session = ComputerSession(place, Desk("s1", "alice", key="k"))
    await session.look()
    session.belongs_to("s2", "ann")
    note_owner(session.desk)
    (desk,) = await kept_desks([place])
    assert (desk.session, desk.creature) == ("s2", "ann")
    assert await desks_of({"s1"}) == []
    # the note goes with the desk, so its name can be given again
    assert has_owner(session.desk)
    assert await delete_desks_of({"s2"}) == 0
    assert place.desktops == {} and not has_owner(session.desk)


async def test_a_place_deleted_whole_forgets_whose_its_desks_were(place):
    session = ComputerSession(place, Desk("s1", "alice"))
    await session.look()
    assert has_owner(session.desk)
    await clear_place(place)
    assert place.desktops == {} and not has_owner(session.desk)


async def test_what_could_not_be_deleted_is_counted(place, monkeypatch):
    note_used(place.id)
    await place.open(Desk("s1", "alice"))

    async def refuse(desk_id):
        raise PlaceUnavailableError("Docker does not answer")

    monkeypatch.setattr(place, "remove", refuse)
    assert await delete_desks_of({"s1"}) == 1
    assert len(await place.desks()) == 1


async def test_a_place_that_does_not_answer_hides_no_other(place, monkeypatch):
    away = FakePlace("away")

    async def refuse(sizes=True):
        raise PlaceUnavailableError("off")

    monkeypatch.setattr(away, "desks", refuse)
    await place.open(Desk("s1", "alice"))
    assert len(await kept_desks([away, place])) == 1
