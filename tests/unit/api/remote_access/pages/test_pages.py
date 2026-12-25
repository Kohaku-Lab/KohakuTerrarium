"""The code with a link, and how often pages hear about refusals."""

import pytest
from starlette.datastructures import State

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.public_requests import PublicRequests
from kohakuterrarium.api.remote_access.pages import desk as desk_module
from kohakuterrarium.api.remote_access.pages import pages as pages_module
from kohakuterrarium.api.remote_access.pages.pages import ForeignPages
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.api.remote_access.ways.base import WayError

HERE = "http://localhost:8001"


@pytest.fixture
def pages(tmp_path):
    changes = []
    public = PublicRequests(State({"auth_config": AuthConfig()}))
    made = ForeignPages(
        DeviceStore(tmp_path / "devices.json"), public, lambda: changes.append(1)
    )
    made.changes = changes
    return made


def test_the_address_of_the_page_is_not_needed_and_adds_a_link(pages):
    pages.new_code("", HERE, "127.0.0.1")
    plain = pages.status()["code"]
    assert len(plain["text"]) == 9 and plain["link"] is plain["qr"] is None
    pages.new_code("kt.example.com", HERE, "127.0.0.1")
    linked = pages.status()["code"]
    assert linked["text"].replace("-", "") in linked["link"]
    assert linked["link"].startswith("https://kt.example.com/#connect=")
    assert linked["only_here"] and linked["qr"]["path"].startswith("M")
    # A newer code without an address does not keep the link of the last one.
    pages.new_code("", HERE, "127.0.0.1")
    assert pages.status()["code"]["link"] is None


def test_a_wrong_address_leaves_the_shown_code_alone(pages):
    pages.new_code("", HERE, "127.0.0.1")
    code = pages.desk.code
    with pytest.raises(WayError) as wrong:
        pages.new_code("two words", HERE, "127.0.0.1")
    assert wrong.value.reason == "page_invalid" and pages.desk.code == code


def test_many_refusals_are_told_seldom(pages, monkeypatch):
    now = 1000.0
    monkeypatch.setattr(pages_module.time, "time", lambda: now)
    for _ in range(50):
        pages.note_refused("https://evil.example")
        pages.note_refused("null")
    assert len(pages.changes) == 1
    now += 2
    pages.note_refused("https://" + "a" * 5000)
    refused = pages.status()["refused"]
    assert len(pages.changes) == 2 and refused["count"] == 1
    assert len(refused["name"]) == 253


def test_websites_without_end_do_not_fill_the_memory(pages, monkeypatch):
    monkeypatch.setattr(desk_module, "_MAX_WEBSITES", 10)
    pages.new_code("", HERE, "127.0.0.1")
    for number in range(100):
        assert pages.desk.claim("WRONG", "", f"https://{number}.example") is None
    assert len(pages.desk._wrong) <= 10
    assert pages.desk.claim(pages.desk.code, "", "https://kt.example.com") is not None
