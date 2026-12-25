"""``studio/chat/apps.py``."""

import pytest
import yaml

from kohakuterrarium.errors import ConfigError, InvalidRequestError
from kohakuterrarium.studio.chat.apps import chat_app_class, chat_apps
from kohakuterrarium.testing.chat_app import FakeChatApp
from kohakuterrarium.utils.config_dir import config_dir


def _package(package, **entry):
    root = config_dir() / "packages" / package
    root.mkdir(parents=True)
    manifest = {"name": package, "chat_apps": [entry]}
    (root / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return root


def test_an_app_of_a_package(chat):
    assert chat_app_class("fake") is FakeChatApp
    (app,) = chat_apps()
    assert app == {
        "name": "fake",
        "title": "Fake",
        "package": "chat-package",
        "steps": ["Make a bot.", "Copy its token."],
        "token_parts": [],
        "catches_up": True,
        "steps_i18n": {"zh-TW": ["建立機器人。", "複製它的 token。"]},
        "errors_i18n": {"zh-TW": {"token": "{app} 不認得這個 token。再複製一次。"}},
    }


def test_a_class_in_the_folder_of_the_package():
    root = _package("own", name="own", module="own_chat_mod", **{"class": "App"})
    (root / "own_chat_mod.py").write_text(
        "from kohakuterrarium.testing.chat_app import FakeChatApp\n"
        "class App(FakeChatApp): ...\n",
        encoding="utf-8",
    )
    assert chat_app_class("own").__module__ == "own_chat_mod"
    assert chat_apps()[0]["title"] == "Own"


def test_an_app_that_loses_what_is_written_while_kt_is_off():
    root = _package("lossy", name="lossy", module="lossy_chat_mod", **{"class": "App"})
    (root / "lossy_chat_mod.py").write_text(
        "from kohakuterrarium.modules.chat_app import ChatApp\n"
        "class App(ChatApp): ...\n",
        encoding="utf-8",
    )
    assert chat_apps()[0]["catches_up"] is False


def test_what_cannot_be_used_is_said(chat):
    with pytest.raises(InvalidRequestError, match="kt install @kt-biome"):
        chat_app_class("discord")
    _package("bad-1", name="bad1", module="kohakuterrarium.errors")
    _package("bad-2", name="bad2", module="no_such_mod_x", **{"class": "A"})
    _package(
        "bad-3", name="bad3", module="kohakuterrarium.errors", **{"class": "KTError"}
    )
    for name, words in (
        ("bad1", "needs a 'module' and a 'class'"),
        ("bad2", "bad-2.*cannot be loaded"),
        ("bad3", "is not a ChatApp"),
    ):
        with pytest.raises(ConfigError, match=words):
            chat_app_class(name)


def test_two_packages_with_the_same_app(chat):
    _package("second", name="fake", module="x", **{"class": "Y"})
    with pytest.raises(ConfigError, match="chat-package and second"):
        chat_app_class("fake")
