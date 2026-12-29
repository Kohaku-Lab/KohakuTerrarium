"""Where the workers of this computer live when it joins a host in another network."""

from dataclasses import replace

import httpx
import pytest
from starlette.requests import Request

from kohakuterrarium.api.remote_access.pairing.body import read_small_json
from kohakuterrarium.hosting.at_login.worker import LoginStart
from kohakuterrarium.laboratory.pairing.earlier import shown_of
from kohakuterrarium.laboratory.pairing.joined import Joined
from kohakuterrarium.laboratory.pairing.keys import new_key, public_of
from kohakuterrarium.machines.joined.places import keep, known_as, pairings, places
from tests.helpers.system.login_starts import use_system

HOST = Joined("id1", "https://a.example", "studio", "host key", "key")
OTHER = Joined("id2", "https://b.example", "office", "other key", "key")


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    use_system(monkeypatch, "win32")
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    return tmp_path / "kt"


def test_a_worker_with_a_pass_code_keeps_its_folder_and_its_start(home):
    code = {"host_url": "ws://h", "host_token": "code", "client_name": "desk"}
    before = LoginStart(home)
    before.on(code, {})
    entry = before.order()
    alone = set(known_as())
    first, second = keep(HOST, "desk"), keep(OTHER, "desk")
    assert len({before.home, first.home, second.home}) == 3
    assert LoginStart(home).settings() == code and before.order() == entry
    assert len(alone) == 1 and alone < set(known_as())

    # Pairing with the same host again is the same worker.
    again = keep(
        Joined("id3", "https://c.example", "studio", "host key", "new"), "desk"
    )
    assert again.home == first.home
    assert sorted(one.file.read().id for one in places()) == ["id2", "id3"]


def test_a_computer_that_left_can_still_show_who_it_was(home):
    """Else it comes back under another name, without its conversations. No worker comes
    in with a pairing that it left."""
    keep(OTHER, "desk")
    keep(HOST, "desk").leave()
    assert [one.file.read() for one in places()] == [OTHER]
    assert pairings() == [OTHER, HOST]
    new = Joined("id3", "https://c.example", "studio", "host key", "new")
    keep(new, "desk")
    assert [one.id for one in pairings() if one.host_key == "host key"] == [
        "id3",
        "id1",
    ]


async def test_what_a_computer_with_many_workers_shows_is_read_by_a_host():
    """Else no code is right for it."""
    pairings = [replace(HOST, id=f"{n:016}", key=new_key()) for n in range(20)]
    broken, ids = replace(HOST, key="damaged"), [f"{n:032}" for n in range(20)]
    key = public_of(new_key())
    sent = {"code": "ABCD-EFGH", "name": "電" * 64, "key": key}
    sent |= shown_of(sent["code"], key, [broken, *pairings], ids, ids)
    content = httpx.Request("POST", "http://here", json=sent).content

    async def receive():
        return {"type": "http.request", "body": content}

    headers = [(b"content-type", b"application/json")]
    request = Request({"type": "http", "headers": headers}, receive)
    assert await read_small_json(request) == sent and len(sent["proofs"]) > 5


def test_the_start_at_login_is_the_choice_of_the_user(home):
    place = keep(HOST, "desk")
    assert place.row()["login"] == {"supported": True, "on": False, "gone": ""}
    place.switch_login(True)
    assert place.row()["login"]["on"]
    order = place.start.order()
    place.switch_login(False)
    # What keeps the one that runs at work still knows what to start.
    assert not place.row()["login"]["on"] and place.start.order() == order
    place.leave()
    assert places() == [] and place.start.order() == {}
