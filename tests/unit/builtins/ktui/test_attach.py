"""What ktui makes of an attached file."""

import base64
import io

from PIL import Image

from kohakuterrarium.builtins.ktui import attach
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
