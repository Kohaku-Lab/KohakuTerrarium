"""E2E journey: a new user gets from the first start to a Gem in their chat app.

A phone, a KT without a key or a package, a person who comes by a link to a page of KT and
reads it in their language. They look for "gem" in the search and get to the setup of a
Gem. It needs a model: they connect their own server, and are back at the setup with the name
they had typed, and nothing of the way there behind it. They want a chat app, install the
package that brings it from where they stand, read the steps in their language, are told in it
that they pasted a wrong token, and connect a bot. The model server, the marketplace and the
chat app are of the test.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import fake_model_server
from tests.helpers.packages.look_files import EXAMPLE
from tests.helpers.packages.market import market
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
PHONE = {
    "viewport": {"width": 390, "height": 844},
    "has_touch": True,
    "is_mobile": True,
    "locale": "zh-TW",
}

CHAT = """\
from kohakuterrarium.testing.chat_app import FakeChat, FakeChatApp

class HelloChat(FakeChatApp):
    chat = FakeChat()

HelloChat.chat.bot("its-token", "Hellobot", "")
"""
APP = {"name": "hello", "title": "Hello", "module": "hello_chat", "class": "HelloChat"}
PACKAGE = {
    "kohaku.yaml": json.dumps({"name": "kt-biome", "chat_apps": [APP]}),
    "hello_chat.py": CHAT,
}


def test_a_new_user_sets_up_a_gem_with_a_chat_app(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Nothing to do."}])
    for known in ("api_keys.yaml", "ui_prefs.json"):
        (kt.home / "kt" / known).unlink()
    with (
        fake_model_server() as models,
        market(tmp_path, "kt-biome", PACKAGE) as offers,
    ):
        models.key, models.models = "key-of-nobody", ["small-model"]
        kt.env["KT_MARKETPLACE_SOURCES"] = offers
        with kt.serve() as server:
            page = browser.new_context(**PHONE).new_page()
            page.set_default_timeout(SHOWN)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def part(name):
                return page.locator(f"[data-test={name}]:visible")

            page.goto(server.url)
            part("setup-way-creature").wait_for()
            part("setup-way-gem").wait_for()
            assert part("setup-search").count() == 0, "one question at a time"

            # A link leads to Settings, whose search knows what is elsewhere.
            page.goto(f"{server.url}/?open=settings")
            search = page.locator("input[data-settings-search]:visible")
            search.tap()
            search.fill("discord")
            page.locator("[data-elsewhere='place:gemChat']:visible").wait_for()
            page.go_back()

            # An empty search shows how to begin; what they look for leads to the Gem.
            part("lab-search").tap()
            part("find-first").wait_for()
            part("palette-close").tap()

            def look_for_a_gem():
                part("lab-search").tap()
                part("palette-input").fill("gem")
                page.locator("[data-find='place:gemNew']").tap()

            look_for_a_gem()

            # Its setup sends them to get a model.
            name = page.locator("input:visible").first
            part("gem-name").first.wait_for()
            name.fill("Shiro")
            part("gem-connect").tap()
            server_of_mine = page.locator("[data-control='setup.way:address']:visible")
            address = part("setup-value-address")

            def open_with(button, field):
                # The page drops what comes as the second half of a double tap.
                def opened():
                    field.is_visible() or button.tap()
                    return field.is_visible()

                wait_until_sync(opened, interval=0.2, what="the form to open")

            open_with(server_of_mine, address)
            address.fill(models.base_url)
            part("setup-value-key").fill("sk-of-somebody-else")
            part("setup-value-send").tap()
            # What the service wrote stands there, and the first button leads on.
            part("setup-problem-said").get_by_text("Incorrect API key").wait_for()
            open_with(part("setup-act-edit_key"), part("setup-value-key"))
            part("setup-value-key").fill(models.key)
            part("setup-value-send").tap()
            part("setup-approvals-ask").tap()

            # Back where they were, with what they had typed.
            part("gem-setup").wait_for()
            assert name.input_value() == "Shiro"
            page.go_back()
            part("lab-search").wait_for()
            look_for_a_gem()
            part("gem-setup").wait_for()
            # They give it a picture of their own: the example of the page as it comes.
            part("look-choice-own").tap()
            page.locator("[data-test=look-file-still]").set_input_files(
                files={"name": "me.txt", "mimeType": "image/png", "buffer": b"hello"}
            )
            part("look-fault-still").get_by_text("不是 PNG、WebP 或 GIF").wait_for()
            page.locator("[data-test=look-zip-file]").set_input_files(EXAMPLE)
            page.locator("[data-test=look-preview] [data-playing=work]").wait_for()
            part("look-keep").tap()
            part("own-look").wait_for(state="detached")
            for _ in range(2):
                part("gem-next").tap()
            part("gem-wants-chat").tap()
            part("gem-start").tap()

            # The package with the chat apps is installed from here.
            part("gem-chat-install").tap()
            page.locator("[data-control='package.confirm']:visible").tap()
            steps = part("gem-chat-connect").locator("li")
            steps.first.wait_for()
            assert steps.all_inner_texts() == ["建立機器人。", "複製它的 token。"]
            part("gem-chat-token").fill("no-token")
            part("gem-chat-send").tap()
            part("gem-chat-error").get_by_text("不認得這個 token").wait_for()
            part("gem-chat-token").fill("its-token")
            part("gem-chat-send").tap()
            part("gem-chat-connected").wait_for()

            (gem,) = server.get("/api/gems")
            assert gem["name"] == "Shiro"
            links = server.get(f"/api/gems/{gem['id']}/chat")["links"]
            assert [(link["app"], link["name"]) for link in links] == [
                ("hello", "Hellobot")
            ]

            # Opened again, its row on the first page has the face they gave it.
            page.goto(server.url)
            part("touch-back").tap()
            part(f"gem-row-{gem['id']}").locator(
                "[data-look=own-kt-look-example] img[src]"
            ).wait_for()
            assert not errors
