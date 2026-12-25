"""cua-driver, which reaches a window without the user's mouse, keyboard and focus."""

import asyncio
import base64
import io
import json
import re
from dataclasses import dataclass, field
from importlib import import_module
from typing import Any

from PIL import Image

ANSWER_S = 25.0
PICTURE_S = 6.0
SESSION = "kt"
# Names of the driver's own tools and values, which no step of a creature has.
OF_THE_DRIVER = re.compile(
    r"delivery_mode|element_token|window_id|type_text|set_value|hotkey|press_key"
    r"|bring_to_front|invoke_menu|get_window_state"
)
SENTENCE_ENDS = re.compile(r"(?<=\.)\s+(?=[A-Z])")


@dataclass(frozen=True)
class Answer:
    """What the driver said of one action.

    ``refused`` is an action that was not sent at all. One that is neither ``ok`` nor
    ``refused`` was sent, and the driver does not know what came of it. ``about`` is
    what it said besides, by name.
    """

    ok: bool
    refused: bool = False
    text: str = ""
    about: dict[str, Any] = field(default_factory=dict, compare=False)


class Driver:
    """The driver, only ever told to work in the background."""

    def __init__(self, native: Any) -> None:
        self._native = native

    @classmethod
    async def start(cls) -> "Driver":
        # it lies in the config folder and not among the installed packages
        driver = cls(import_module("cua_driver").CuaDriver.create())
        await driver._ask("set_agent_cursor_enabled", {"enabled": False})
        return driver

    async def act(self, tool: str, process: int, window: int, **values: Any) -> Answer:
        target = {"pid": process, "window_id": window, "delivery_mode": "background"}
        return await self.ask(tool, **target, **values)

    async def ask(self, tool: str, **values: Any) -> Answer:
        """Use a tool of the driver that is not about one window."""
        try:
            said = await asyncio.wait_for(self._ask(tool, values), ANSWER_S)
        except asyncio.TimeoutError:
            return Answer(False, text=f"no answer within {ANSWER_S:g} s")
        about = json.loads(said.structured_json or "{}")
        if not said.is_error:
            return Answer(True, text=said.text, about=about)
        refused = about.get("effect") != "unverifiable"
        return Answer(False, refused, without_advice(said.text), about)

    async def picture(
        self, process: int, window: int, *, aside: bool = False
    ) -> Image.Image | None:
        """The window as it is, also when others cover it; ``None`` without an answer.

        Points of an action count in the last picture that was not taken ``aside``.
        """
        values = {"pid": process, "window_id": window}
        values |= {"include_accessibility_tree": False, "include_screenshot": True}
        # in full size, as points of an action count in pixels of the last picture
        values["max_image_dimension"] = 0
        if aside:
            values["display_only"] = True
        try:
            said = await asyncio.wait_for(
                self._ask("get_window_state", values), PICTURE_S
            )
        except asyncio.TimeoutError:
            return None
        if said.is_error or not said.images:
            return None
        data = base64.b64decode(said.images[0].data_base64)
        return Image.open(io.BytesIO(data)).convert("RGB")

    async def stop(self) -> None:
        await self._native.shutdown()

    async def _ask(self, tool: str, values: dict[str, Any]) -> Any:
        return await self._native.call_tool(
            tool, json.dumps({"session": SESSION, **values})
        )


def without_advice(said: str) -> str:
    """What the driver says of a failure, without the sentences for its own callers."""
    sentences = SENTENCE_ENDS.split(said.partition("\n")[0].strip())
    return " ".join(one for one in sentences if not OF_THE_DRIVER.search(one))
