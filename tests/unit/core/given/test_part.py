"""How a file of this machine goes into a message."""

import base64
import io

import pytest
from PIL import Image

from kohakuterrarium.core.given import part as given
from kohakuterrarium.core.given.part import part_of
from tests.helpers.system.type_registry import written_types  # noqa: F401


def _picture(path, size=(300, 200)):
    Image.effect_noise(size, 90).convert("RGB").save(path, "PNG")
    return path


@pytest.mark.usefixtures("written_types")
def test_a_picture_is_one_whatever_the_registry_says(tmp_path):
    part = part_of(_picture(tmp_path / "a.png"))
    assert part.url.startswith("data:image/png;base64,")


def test_a_large_picture_is_shown_smaller(tmp_path, monkeypatch):
    path = _picture(tmp_path / "a.png")
    size = path.stat().st_size
    monkeypatch.setattr(given, "PICTURE_BYTES", size - 1)
    part = part_of(path)
    assert part.path == str(path)
    raw = base64.b64decode(given.smaller_picture(path).url.split(",", 1)[1])
    assert len(raw) < size and Image.open(io.BytesIO(raw)).size == (300, 200)
