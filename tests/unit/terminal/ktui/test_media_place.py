"""Where ktui looks for a picture that a conversation names by its path."""

from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    MediaPlace,
    given_cell,
    image_cell,
    media_cell,
    media_path,
)


def _creature(server, **info):
    session = SimpleNamespace(base_url=server, session_id="s1")
    return RemoteCreature(session, {"creature_id": "c", "graph_id": "g", **info})


def _links(cell):
    return [child.link for child in cell.children if getattr(child, "link", None)]


@pytest.fixture
def picture(tmp_path):
    path = tmp_path / "a b.png"
    path.write_bytes(b"x")
    return path


def test_a_picture_of_this_computer_is_read_from_its_disk(picture):
    for place in (MediaPlace(), _creature("http://127.0.0.1:8001").media_place()):
        assert media_path(picture.as_uri(), place) == picture


@pytest.mark.parametrize(
    "server, info",
    [
        ("http://127.0.0.1:8001", {"home_node": "w1"}),
        ("http://192.168.1.5:8001", {}),
    ],
)
def test_a_picture_of_another_machine_opens_from_the_server(picture, server, info):
    place = _creature(server, **info).media_place()
    assert media_path(picture.as_uri(), place) is None
    [link] = _links(image_cell(picture.as_uri(), place=place))
    assert link.startswith(f"{server}/api/files/raw?")
    assert parse_qs(urlsplit(link).query) == {
        "path": [picture.as_posix()],
        "conversation": ["g"],
        "speaker": ["c"],
    }


def test_a_given_file_opens_from_where_it_is_kept(picture):
    kept = "/api/sessions/s1/artifacts/given/plan.pdf"
    there = _creature("http://192.168.1.5:8001").media_place()
    assert _links(given_cell(kept, "plan.pdf", there)) == [
        f"http://192.168.1.5:8001{kept}"
    ]
    assert _links(given_cell(str(picture), "", MediaPlace())) == [picture.as_uri()]
    assert given_cell("gone.pdf", "gone.pdf", there) is None


@pytest.mark.parametrize(
    "url, shown",
    [
        ("/api/sessions/s1/given_files/0a1b2c/rain.mp3", "rain.mp3"),
        ("https://sounds.example/rain.mp3", "https://sounds.example/rain.mp3"),
    ],
)
def test_a_sound_of_a_session_is_called_by_its_name(url, shown):
    [line] = media_cell(
        url, "", "audio", MediaPlace(server="http://127.0.0.1:8001")
    ).children
    assert line.value.startswith(f"{shown} ")
    assert line.link.endswith(url)
