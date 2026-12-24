"""What ktui makes of an attached file."""

import base64
import io
import os
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.builtins.ktui import attach
from kohakuterrarium.builtins.ktui.dropped import dropped_images
from kohakuterrarium.core.pointing import is_pointing, pointing_text
from tests.helpers.type_registry import written_types  # noqa: F401


def _picture(path, size=(300, 200)):
    Image.effect_noise(size, 90).convert("RGB").save(path, "PNG")
    return path


def test_a_large_text_file_goes_by_path(tmp_path, monkeypatch):
    note = tmp_path / "note.txt"
    note.write_text("hello")
    assert attach.to_part(note).content == "hello"
    monkeypatch.setattr(attach, "INLINE_ATTACHMENT_BYTES", 4)
    part = attach.to_part(note)
    assert (part.path, part.content, part.name) == (str(note), None, "note.txt")


def test_a_large_image_is_made_smaller(tmp_path, monkeypatch):
    path = _picture(tmp_path / "a.png")
    size = path.stat().st_size
    monkeypatch.setattr(attach, "INLINE_IMAGE_BYTES", size - 1)
    part = attach.to_part(path)
    header, data = part.url.split(",", 1)
    raw = base64.b64decode(data)
    picture = Image.open(io.BytesIO(raw))
    assert len(raw) < size and picture.size == (300, 200)
    assert header == f"data:{picture.get_format_mimetype()};base64"


def test_an_image_that_cannot_be_made_smaller_goes_by_path(tmp_path, monkeypatch):
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not a picture")
    monkeypatch.setattr(attach, "INLINE_IMAGE_BYTES", 4)
    part = attach.to_part(broken)
    assert (part.path, part.mime) == (str(broken), "image/png")


def test_a_picture_is_one_whatever_the_registry_says(
    tmp_path, written_types  # noqa: F811
):
    part = attach.to_part(_picture(tmp_path / "a.png"))
    assert part.url.startswith("data:image/png;base64,")


def test_a_named_file_sends_its_place_and_an_attached_one_its_text(tmp_path):
    root = tmp_path / "work"
    (root / "src").mkdir(parents=True)
    named, elsewhere = root / "src/cart.py", tmp_path / "other.txt"
    named.write_text("NAMED", "utf-8")
    elsewhere.write_text("ELSEWHERE", "utf-8")
    (root / "both.txt").write_text("BOTH", "utf-8")
    helper = attach.ComposerHelper(SimpleNamespace(composer=None))
    helper.add(root / "both.txt")
    entry = SimpleNamespace(
        agent=SimpleNamespace(workspace=SimpleNamespace(get=lambda: str(root)))
    )
    text = f"fix @src/cart.py, like @{elsewhere} and @both.txt, not @none.py"
    said, attached, *places = helper.content(text, entry)
    assert (said.text, attached.content) == (text, "BOTH")
    assert all(map(is_pointing, places))
    assert [pointing_text(part.content) for part in places] == [
        "[file] The user points at src/cart.py",
        f"[file] The user points at {elsewhere.as_posix()}",
    ]
    assert helper.content("hello @none.py", entry) == "hello @none.py"


@pytest.fixture
def pictures(tmp_path):
    """The path of a picture, of one with a space in its name, and of a text."""
    paths = tmp_path / "one.png", tmp_path / "a shot.png", tmp_path / "note.txt"
    for path in paths:
        path.write_bytes(b"x")
    return paths


def test_the_path_of_a_picture_becomes_the_picture(pictures):
    one, shot, _note = pictures
    for written, found in (
        (str(one), [one]),
        (str(shot), [shot]),
        (f'"{shot}"', [shot]),
        (f"'{shot}' ", [shot]),
        (shot.as_uri(), [shot]),
        (f'"{shot}" {one}', [shot, one]),
        (f"{one}\n'{shot}'", [one, shot]),
    ):
        assert dropped_images("", written) == (found, ""), written
    assert dropped_images("look here", f"look {one}here") == ([one], "look here")
    assert dropped_images("look ", f"look {one}") == ([one], "look")


@pytest.mark.skipif(os.name == "nt", reason="a backslash is part of a path there")
def test_a_terminal_that_escapes_a_space(pictures):
    shot = pictures[1]
    written = str(shot).replace(" ", "\\ ")
    assert dropped_images("", written) == ([shot], "")


def test_other_text_with_a_path_in_it_stays_text(pictures, tmp_path):
    one, _shot, note = pictures
    for written in (
        str(note),
        "one.png",
        str(tmp_path / "gone.png"),
        f"open {one}",
        f"{one} {note}",
        str(tmp_path),
        "'",
    ):
        assert dropped_images("", written) == ([], written)
    assert dropped_images(f"{one}", f"{one}!") == ([], f"{one}!")
