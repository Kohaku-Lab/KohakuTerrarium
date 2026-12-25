"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.pages.work.items`."""

from types import SimpleNamespace

from kohakuterrarium.terminal.ktui.pages.work.items import (
    MEDIA_SHOWN,
    groups,
    media,
)


def _shell(**artifacts):
    entries = {
        cid: SimpleNamespace(view=SimpleNamespace(name=cid, artifacts=found))
        for cid, found in artifacts.items()
    }
    return SimpleNamespace(entries=entries)


def test_media_are_named_and_numbered_as_the_conversation_keeps_them():
    data = "data:image/png;base64,iVBORw0KGgo/abc"
    listed = media(
        _shell(
            coder=[("image", data, ""), ("video", "/files/clip.mp4", "")],
            lead=[("audio", "x/y.wav", "the song")],
        )
    )
    assert [(e.name, e.about, e.kind, e.action) for e in listed] == [
        ("clip.mp4", "coder", "video", "art:coder:1"),
        ("image", "coder", "image", "art:coder:0"),
        ("the song", "lead", "audio", "art:lead:0"),
    ]


def test_one_conversation_full_of_pictures_leaves_room_for_the_others():
    many = [("image", f"/p/{i}.png", "") for i in range(MEDIA_SHOWN + 5)]
    listed = media(_shell(coder=many, lead=many[:1]))
    assert len(listed) == MEDIA_SHOWN + 1
    assert listed[0].action == f"art:coder:{MEDIA_SHOWN + 4}"
    assert listed[-1].action == "art:lead:0"


def test_with_nothing_at_all_the_list_still_has_a_row_to_be_on():
    here = _shell()
    here.interactions = here.elsewhere = SimpleNamespace(items=[], cut_off=[])
    ((_, entries),) = groups(here, [])
    assert [e.action for e in entries] == ["none:"]
