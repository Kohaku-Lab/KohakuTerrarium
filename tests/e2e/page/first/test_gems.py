"""E2E journeys: a new user gets from the first start to a Gem in their chat app; a person
lives with one.

A phone, a KT without a key or a package, a person who comes by a link to a page of KT and
reads it in their language. They look for "gem" in the search and get to the setup of a
Gem. It needs a model: they connect their own server, and are back at the setup with the name
they had typed, and nothing of the way there behind it. They have the Gem remember earlier
things, so the package for that comes by itself and brings the chat app they want
too. They read the steps in their language, are told in it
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
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.testing.chat_app import FakeChat, FakeChatApp

class Keeps(BasePlugin):
    name = "agentic_memory"

    @classmethod
    def option_schema(cls):
        return {"identity": {"type": "string", "default": "auto"}}

class HelloChat(FakeChatApp):
    chat = FakeChat()

HelloChat.chat.bot("its-token", "Hellobot", "")
"""
APP = {"name": "hello", "title": "Hello", "module": "hello_chat", "class": "HelloChat"}
KEEPS = {"name": "agentic_memory", "module": "hello_chat", "class": "Keeps"}
PACKAGE = {
    "kohaku.yaml": json.dumps(
        {"name": "kt-biome", "chat_apps": [APP], "plugins": [KEEPS]}
    ),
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
            assert server.get("/api/gems/options")["memory"] == "missing"
            part("gem-next").tap()
            part("gem-memory").get_by_text("kt-biome").wait_for()
            part("gem-memory").locator(".el-switch").tap()
            part("gem-next").tap()
            part("gem-wants-chat").tap()
            part("gem-start").tap()

            # The package is on its way, and the chat app is offered when it is here.
            steps = part("gem-chat-connect").locator("li")
            steps.first.wait_for()
            assert steps.all_inner_texts() == ["建立機器人。", "複製它的 token。"]
            part("gem-chat-token").fill("no-token")
            part("gem-chat-send").tap()
            part("gem-chat-error").get_by_text("不認得這個 token").wait_for()
            part("gem-chat-token").fill("its-token")
            part("gem-chat-send").tap()
            part("gem-chat-connected").wait_for()

            assert server.get("/api/gems/options")["memory"] == "ready"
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


def test_a_person_talks_with_a_gem_among_its_wakes(tmp_path, browser):
    """One press and they write. Its wake and its question stand in the same stream, the other
    creatures of its session do not, and the diary leaves out the talk."""
    hello = "Hello, I am Ruby."
    trains = "\n\n".join(f"{hour}:20, one seat at the window" for hour in range(40))
    train = {"title": "Which train?", "options": [{"name": "7:20"}, {"name": "8:50"}]}
    train["text"] = trains
    table = (
        '<ui><table columns={["Train", "Price"]} rows={[["7:20", "738"]]}/>'
        '<button send="I take the first">The first</button></ui>'
    )
    roses = {"page": "Mum", "text": "Likes roses"}
    for name in ("ruby", "mina"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "config.yaml").write_text(
            f"name: {name}\nsystem_prompt: You help.\n"
            "tools:\n  - {name: ask, type: builtin}\n",
            encoding="utf-8",
        )
    kt = Kt(
        tmp_path / "home",
        [
            {"match": "How is the shop", "response": "Two orders came in."},
            {"match": "Pack the orders", "response": "Both are packed."},
            {"match": "Mum likes roses", "response": "", "calls": [["kt_book", roses]]},
            {
                "match": '"Likes lilies" (due 05-09) instead of',
                "response": "Lilies it is.",
            },
            {"match": "first wake-up", "response": hello, "calls": [["ask", train]]},
            {"match": "I take the first", "response": "The first it is."},
            {"response": f"I looked at the trains.\n\n{table}"},
        ],
    )
    with kt.serve() as server:
        made = {"name": "Ruby", "creature": str(tmp_path / "ruby")}
        ruby = f"/api/gems/{server.post('/api/gems', made)['id']}"

        def settled():
            return (
                server.get(f"{ruby}/diary")["entries"]
                and server.get(ruby)["state"] != "working"
            )

        wait_until_sync(settled, what="the first wake to end", timeout=60)
        session = server.get(ruby)["session_id"]
        server.post(
            f"/api/sessions/active/{session}/creatures",
            {"config_path": str(tmp_path / "mina"), "name": "Mina"},
        )

        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.set_default_timeout(SHOWN)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def part(name):
            return page.locator(f"[data-test={name}]:visible")

        page.goto(server.url)
        page.locator("[data-test^=gem-row-]:visible").first.click()
        page.wait_for_function("document.activeElement?.tagName === 'TEXTAREA'")
        # It opens at the hello, which stays above a card that is longer than the page.
        part("diary-hello").get_by_text(hello, exact=True).wait_for()
        page.wait_for_function(
            "document.querySelector('[data-test=diary-hello]')"
            ".getBoundingClientRect().top > 0"
        )
        page.keyboard.type("How is the shop?")
        page.keyboard.press("Enter")
        said = page.get_by_text("Two orders came in.", exact=True)
        said.wait_for()

        part("diary-wake").get_by_text("I looked at the trains.").wait_for()
        # What it draws at a wake is drawn, and a press of its button is said to it.
        drawn = part("diary-said")
        drawn.locator("table").get_by_text("738").wait_for()
        drawn.get_by_role("button", name="The first").click()
        page.get_by_text("The first it is.", exact=True).wait_for()
        option, answered = part("question-option-1"), part("question-end")

        def answers():
            # A question that has just come takes no press for a moment.
            option.is_visible() and option.click()
            return answered.is_visible()

        wait_until_sync(answers, interval=0.3, what="the question to be answered")
        assert "7:20" in answered.inner_text()
        wait_until_sync(lambda: not server.get(ruby)["questions"], what="the answer")

        # The creature beside it is spoken to in the page, and not in the talk with Ruby.
        part("gem-panel-teams").get_by_text("Mina").click()
        team = part("gem-team")
        team.locator("[data-test=graph-node-chat] textarea").last.fill(
            "Pack the orders"
        )
        page.keyboard.press("Enter")
        team.get_by_text("Both are packed.", exact=True).wait_for()
        page.keyboard.press("Escape")
        team.wait_for(state="hidden")
        said.wait_for()
        assert page.get_by_text("Both are packed.", exact=True).count() == 0

        # What it writes down is corrected here, and it is told so when it wakes.
        page.locator("[data-test=v2-composer-area]:visible textarea").fill(
            "Mum likes roses"
        )
        page.keyboard.press("Enter")
        part("gem-book").get_by_text("Likes roses").hover()
        part("book-edit").click()
        page.keyboard.press("Control+a")
        page.keyboard.type("Likes lilies")
        part("book-add-day").click()
        part("book-day").fill("2027-05-09")
        part("book-yearly").click()
        part("book-save").click()
        part("book-due").get_by_text("every year on May 9").wait_for()
        [mum] = server.get("/api/gems/book")["pages"]
        [line] = mum["lines"]
        assert (line["text"], line["due"]) == ("Likes lilies", "05-09")
        part("book-before").click()
        assert part("book-before-text").inner_text() == "Likes roses"
        wait_until_sync(settled, what="the turn to end", timeout=30)
        server.post(f"{ruby}/wake", {})
        page.get_by_text("Lilies it is.").first.wait_for()

        part("gem-menu").click()
        part("gem-diary-only").click()
        part("gem-diary").get_by_text("I looked at the trains.").wait_for()
        assert not said.is_visible()
        part("gem-back-to-chat").click()
        said.wait_for()

        # A link to its session leads to the same page, which offers the whole session.
        page.goto(f"{server.url}/?open=session/{session}")
        part("gem-menu").click()
        part("gem-whole").click()
        part("gem-page").wait_for(state="hidden")
        page.get_by_text("Mina").first.wait_for()

        # The search leads there too, with the cursor in the field once its dialog is gone.
        page.keyboard.press("Control+k")
        page.keyboard.type("Ruby")
        page.locator("[data-find='gem:ruby']").click()
        part("gem-page").wait_for()
        page.wait_for_function(
            "document.activeElement?.closest('[data-test=gem-page] textarea')"
        )

        # The menu at its picture leads to a second one.
        part("gem-menu").click()
        part("gem-another").click()
        part("gem-start-now").click()
        part("gem-setup").wait_for(state="hidden")
        wait_until_sync(lambda: len(server.get("/api/gems")) == 2, what="a second one")
        assert not errors
