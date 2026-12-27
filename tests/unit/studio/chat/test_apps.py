"""The chat apps that packages bring, and what is said of one that cannot be used."""

import pytest
import yaml

from kohakuterrarium.errors import ConfigError, InvalidRequestError
from kohakuterrarium.studio.chat.apps import chat_app_class, chat_apps
from kohakuterrarium.utils.config_dir import config_dir


def _package(package, name, module, **entry):
    root = config_dir() / "packages" / package
    root.mkdir(parents=True)
    app = {"name": name, "module": module, **entry}
    manifest = {"name": package, "chat_apps": [app]}
    (root / "kohaku.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return root


def test_what_the_setup_is_told_of_an_app(chat):
    root = _package("own", "own", "own_chat_mod", **{"class": "App"})
    (root / "own_chat_mod.py").write_text(
        "from kohakuterrarium.modules.chat_app import ChatApp\n"
        "class App(ChatApp): ...\n",
        encoding="utf-8",
    )
    apps = {app["name"]: app for app in chat_apps()}
    assert apps["fake"] == {
        "name": "fake",
        "title": "Fake",
        "package": "chat-package",
        "steps": ["Make a bot.", "Copy its token."],
        "token_parts": [],
        "catches_up": True,
        "steps_i18n": {"zh-TW": ["建立機器人。", "複製它的 token。"]},
        "errors_i18n": {"zh-TW": {"token": "{app} 不認得這個 token。再複製一次。"}},
    }
    # Without a history it loses what is written while KT is off.
    assert (apps["own"]["title"], apps["own"]["catches_up"]) == ("Own", False)


def test_an_app_that_no_package_brings(chat):
    with pytest.raises(InvalidRequestError, match="kt install @kt-biome"):
        chat_app_class("discord")


@pytest.mark.parametrize(
    "name, module, entry, words",
    [
        ("bad", "kohakuterrarium.errors", {}, "needs a 'module' and a 'class'"),
        ("bad", "no_such_mod_x", {"class": "A"}, "second.*cannot be loaded"),
        ("bad", "kohakuterrarium.errors", {"class": "KTError"}, "is not a ChatApp"),
        ("fake", "x", {"class": "Y"}, "chat-package and second"),
    ],
    ids=["no class", "not there", "another class", "twice"],
)
def test_a_package_whose_app_cannot_be_used(chat, name, module, entry, words):
    _package("second", name, module, **entry)
    with pytest.raises(ConfigError, match=words):
        chat_app_class(name)
