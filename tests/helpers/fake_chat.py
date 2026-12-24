"""Install the chat app in memory as a package, and wait for what happens in it."""

import io
from typing import Any, Callable

import yaml
from PIL import Image

from kohakuterrarium.studio.chat.apps import chat_app_class
from kohakuterrarium.testing.chat_app import FakeChat, FakeChatApp
from kohakuterrarium.utils.config_dir import config_dir

from tests.helpers.waiting import wait_until


def install_fake_chat(monkeypatch: Any) -> FakeChat:
    """A package with the chat app ``fake``; its server starts empty."""
    chat = FakeChat()
    monkeypatch.setattr(FakeChatApp, "chat", chat)
    root = config_dir() / "packages" / "chat-package"
    root.mkdir(parents=True, exist_ok=True)
    entry = {
        "name": "fake",
        "title": "Fake",
        "module": "kohakuterrarium.testing.chat_app",
        "class": "FakeChatApp",
    }
    manifest = {"name": "chat-package", "version": "1.0", "chat_apps": [entry]}
    (root / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return chat


DRUM = """\
from kohakuterrarium.modules.chat_app import REPLY, ChatAction
from kohakuterrarium.testing.chat_app import FakeChat, FakeChatApp


class Drum(FakeChatApp):
    chat = FakeChat()
    can = frozenset({REPLY})
    actions = (
        ChatAction(
            "smoke",
            "to call everybody to the hill",
            {"colour": "green or red", "puffs": "how many, 3 as a rule"},
            optional=("puffs",),
        ),
    )

    async def act(self, place, name, arguments):
        if arguments["colour"] == "pink":
            raise RuntimeError("there is no pink wood")
        self.chat.places[place + "/" + name] = arguments
        return f"{arguments['colour']} smoke stands over the hill."
"""


def install_drum() -> FakeChat:
    """A package with an app of its own kind: no files, no reactions, one action."""
    root = config_dir() / "packages" / "drum-package"
    root.mkdir(parents=True, exist_ok=True)
    (root / "drum_chat.py").write_text(DRUM, encoding="utf-8")
    entry = {
        "name": "drum",
        "title": "Drums",
        "module": "drum_chat",
        "class": "Drum",
    }
    manifest = {"name": "drum-package", "version": "1.0", "chat_apps": [entry]}
    (root / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return chat_app_class("drum").chat


def picture_bytes(frames: int = 1, size: tuple[int, int] = (44, 42)) -> bytes:
    """A PNG, or a GIF whose frames have different colours."""
    rows = [Image.new("RGB", size, (40 * i, 90, 200)) for i in range(frames)]
    out = io.BytesIO()
    if frames == 1:
        rows[0].save(out, "PNG")
    else:
        rows[0].save(out, "GIF", save_all=True, append_images=rows[1:])
    return out.getvalue()


async def until(what: Callable[[], Any], seconds: float = 10) -> Any:
    """Wait until ``what`` is true, and return it."""
    return await wait_until(what, timeout=seconds)
