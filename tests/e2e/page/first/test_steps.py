"""E2E journey: the first steps let go, on a desktop and on a phone.

Somebody new asks for the ready-made creatures, which cannot be fetched yet, and adds their
own server meanwhile. The page is loaded again while the model thinks: both are still there.
Once connected they stay with what is left, try it again and finish. How to begin is an offer
on the ordinary start page. One takes it, and says in which folder; the other just writes
into the box. The offer never comes back to either. The model server and the marketplace are
of the test.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import threading

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import fake_model_server
from tests.helpers.packages.git_tree import Tree
from tests.helpers.packages.market import announce, offers
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
DESKTOP = {"viewport": {"width": 1280, "height": 860}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
GENERAL = {"name": "general", "system_prompt": "Help."}


def _published(folder) -> dict:
    """The entry of a marketplace for a small kt-biome."""
    package = Tree(folder / "kt-biome.git")
    package.write("kohaku.yaml", json.dumps({"name": "kt-biome", "version": "1.0.0"}))
    package.write("creatures/general/config.yaml", json.dumps(GENERAL))
    package.commit()
    package.git("tag", "v1.0.0")
    versions = [{"tag": "v1.0.0"}]
    return {"name": "kt-biome", "repo": package.root.as_uri(), "versions": versions}


@pytest.mark.parametrize("screen", [DESKTOP, PHONE], ids=["1280", "390"])
def test_the_first_steps_let_go(tmp_path, browser, screen):
    kt = Kt(tmp_path / "home", None)
    entry = _published(tmp_path)
    with fake_model_server() as models, offers(tmp_path, []) as address:
        models.models, models.reply = ["small-model"], "Two files are here."
        kt.env |= {
            "KT_MARKETPLACE_SOURCES": address,
            "KT_MARKETPLACE_CACHE_TTL": "0",
        }
        with kt.serve() as server:
            page = browser.new_context(**screen).new_page()
            page.set_default_timeout(SHOWN)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def part(name):
                return page.locator(f"[data-test='{name}']:visible")

            page.goto(server.url)
            part("setup-way-creature").click()
            part("offer-take-kt-biome").click()
            part("install-again-kt-biome").wait_for()

            models.hold = threading.Event()
            page.locator("[data-control='setup.way:address']:visible").click()
            part("setup-value-address").fill(models.base_url)
            part("setup-value-send").click()
            part("setup-attempt").wait_for()
            wait_until_sync(lambda: models.chats, what="the request to the model")
            page.reload()
            part("setup-attempt").wait_for()
            models.hold.set()

            # Connected, and what else was asked for has not gone away.
            part("setup-finish").wait_for()
            row = page.locator("[data-test=install-kt-biome]:visible")
            assert row.get_attribute("data-state") == "failed"
            announce(tmp_path, [entry])
            part("install-again-kt-biome").click()
            row.wait_for(state="detached")
            assert len(models.chats) == 1, "the reload asked nothing again"
            part("setup-finish").click()
            part("setup-approvals-ask").click()
            part("begin-offer").wait_for()
            assert part("lab-empty").count() == 0

            if screen is DESKTOP:
                part("setup-start-ready").click()
                part("new-missing").wait_for()
                assert part("new-submit").is_disabled()
                part("new-practice").click()
                part("new-submit").click()
                said = page.locator("textarea:visible")
                wait_until_sync(said.input_value, what="the suggested first message")
                said.press("Enter")
            else:
                part("lab-new").click()
                sheet = part("new-session-sheet")
                sheet.get_by_text("general").first.wait_for()
                sheet.locator("textarea").fill("What is here?")
                sheet.locator(".kt-chat-composer__primary").click()
            page.get_by_text("Two files are here.").first.wait_for()
            assert not server.get("/api/setup")["beginning"]
            page.goto(f"{server.url}/?open=lab")
            page.reload()
            assert part("begin-offer").count() == 0
            assert not errors
