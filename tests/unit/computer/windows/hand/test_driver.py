"""What the driver's answers mean; the texts are those of cua-driver 0.79.3."""

import asyncio
import base64
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.computer.windows.hand import driver as module
from kohakuterrarium.computer.windows.hand.driver import Driver


class Native:
    def __init__(self, answer=None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.answer = answer

    async def call_tool(self, tool, values):
        self.calls.append((tool, json.loads(values)))
        if self.answer is None:
            await asyncio.sleep(30)
        return self.answer


def said(text="", about=None, error=False, images=()):
    about = json.dumps(about) if about is not None else None
    return SimpleNamespace(
        text=text, structured_json=about, is_error=error, images=list(images)
    )


async def test_it_is_never_told_to_come_to_the_front():
    native = Native(said("Sent"))
    assert (await Driver(native).act("click", 7, 9, x=1, y=2)).ok
    ((tool, values),) = native.calls
    assert tool == "click" and values["delivery_mode"] == "background"
    assert (values["pid"], values["window_id"], values["x"]) == (7, 9, 1)


@pytest.mark.parametrize(
    ("effect", "refused"), [("refused", True), ("unverifiable", False)]
)
async def test_not_sent_and_not_known_are_two_things(effect, refused):
    about = {"code": "background_unavailable", "effect": effect}
    native = Native(said("First line.\nNext: …", about, error=True))
    answer = await Driver(native).act("click", 7, 9)
    assert (answer.ok, answer.refused, answer.text) == (False, refused, "First line.")


async def test_no_answer_at_all_is_not_known_either(monkeypatch):
    monkeypatch.setattr(module, "ANSWER_S", 0.02)
    monkeypatch.setattr(module, "PICTURE_S", 0.02)
    driver = Driver(Native())
    answer = await driver.act("click", 7, 9)
    assert not answer.ok and not answer.refused
    assert await driver.picture(7, 9) is None


async def test_a_picture_comes_in_full_size_and_without_the_controls():
    out = io.BytesIO()
    Image.new("RGB", (30, 20), "blue").save(out, "PNG")
    data = SimpleNamespace(data_base64=base64.b64encode(out.getvalue()).decode())
    native = Native(said(images=[data]))
    assert (await Driver(native).picture(7, 9)).size == (30, 20)
    values = native.calls[0][1]
    assert values["max_image_dimension"] == 0
    assert values["include_accessibility_tree"] is False
