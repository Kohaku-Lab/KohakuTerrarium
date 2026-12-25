"""``llm/codex/image/gen.py``: the picture of an ``image_generation_call``."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.codex.image.gen import build_image_part


@pytest.mark.parametrize(
    ("format", "kind"), [("png", "png"), ("webp", "webp"), ("tiff", "png")]
)
def test_the_result_is_a_picture_with_its_name_and_prompt(format, kind):
    item = SimpleNamespace(result="QUJD", id="img-1", revised_prompt="better")
    part = build_image_part(item, format)
    assert part.url == f"data:image/{kind};base64,QUJD"
    assert (part.source_type, part.source_name) == ("image_gen", "img-1")
    assert part.revised_prompt == "better"


def test_a_call_without_a_result_has_no_picture():
    item = SimpleNamespace(result=None, id="img-1", revised_prompt=None)
    assert build_image_part(item, "png") is None
