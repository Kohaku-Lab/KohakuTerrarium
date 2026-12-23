"""Install the chat app in memory as a package, and wait for what happens in it."""

from typing import Any, Callable

import yaml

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


async def until(what: Callable[[], Any], seconds: float = 10) -> Any:
    """Wait until ``what`` is true, and return it."""
    return await wait_until(what, timeout=seconds)
