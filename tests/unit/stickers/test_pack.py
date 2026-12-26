"""What a sticker pack somebody made may hold: only its own pictures are ever served."""

import pytest

from kohakuterrarium.stickers.pack import read_pack

from tests.helpers.packages.stickers import write_pack


@pytest.mark.parametrize(
    "bad",
    [
        {"file": "../secret.png", "says": "Out"},
        {"file": "/secret.png", "says": "Out"},
        {"file": "C:/secret.png", "says": "Out"},
        {"file": "notes.txt", "says": "No picture"},
        {"file": "gone.webp", "says": "Not there"},
        {"file": "cat.webp", "says": "]["},
        {"file": "cat.webp"},
        "cat.webp",
    ],
)
def test_a_sticker_that_is_not_whole_is_left_out_and_the_others_stay(tmp_path, bad):
    good = {"file": "dog.webp", "says": "Dog"}
    write_pack(tmp_path / "pack", stickers=[bad, good])
    (tmp_path / "secret.png").write_bytes(b"x")
    (tmp_path / "pack" / "notes.txt").write_text("x")

    pack = read_pack(tmp_path / "pack", "mine")

    assert [one.key for one in pack.stickers] == ["mine/dog"]


@pytest.mark.parametrize("text", ["", "{", "[]", '{"stickers": 3}'])
def test_a_damaged_pack_is_none(tmp_path, text):
    (tmp_path / "stickers.json").write_text(text)
    assert read_pack(tmp_path, "mine") is None


def test_only_a_licence_with_a_name_counts_and_its_link_is_a_web_address(tmp_path):
    good = {"license": "CC BY-NC-SA 4.0", "link": "https://example.org/nc"}
    licenses = {
        "cat": good,
        "dog": {"license": "Mine", "link": "javascript:alert(1)"},
        "bird": "CC0",
        "fish": {"link": "https://example.org"},
    }
    write_pack(tmp_path / "pack", licenses=licenses)

    pack = read_pack(tmp_path / "pack", "mine")

    assert pack.licenses == {"cat": good, "dog": {"license": "Mine", "link": ""}}


def test_names_that_are_no_text_leave_the_others(tmp_path):
    names = {"cat": {"en": "Mimi", "de": 3}, "dog": "Rex", "bird": 3}
    write_pack(tmp_path / "pack", names=names)

    pack = read_pack(tmp_path / "pack", "mine")

    assert pack.names == {"cat": {"en": "Mimi"}, "dog": {"en": "Rex"}}
