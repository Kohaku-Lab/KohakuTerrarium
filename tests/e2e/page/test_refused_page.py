"""E2E journey: the service of a model refuses a person's key, then their account.

``kt run --task`` and the page both say what is wrong and what helps. The page leads
to the provider in Settings, where the person enters the right key; back in the
conversation the creature goes on with the message it has. Then the credit is used up:
the box offers another model, and still says so after a reload. A web search without a
key says so in its row, and its button leads to the place where the key is entered.

The provider is a server of the test on this machine. Needs the built page, Playwright
and a Chromium, as ``test_page.py``.
"""

import re

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import not_in_use, wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000


def test_a_person_goes_on_after_their_provider_said_no(tmp_path, browser):
    creature = tmp_path / "clerk"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    kt = Kt(tmp_path / "home", None)
    errors = []

    with fake_model_server() as provider, kt.serve() as server:
        provider.key = "sk-right"
        server.post(
            "/api/settings/backends",
            {"name": "acme", "backend_type": "openai", "base_url": provider.base_url},
        )
        model = {"name": "think", "model": "acme-think", "provider": "acme"}
        server.post("/api/settings/profiles", {**model, "max_context": 128000})
        server.post("/api/settings/keys", {"provider": "acme", "key": "sk-old"})
        assert kt.run("model", "default", "acme/think").returncode == 0

        said = kt.run("run", str(creature), "--task", "Hello")
        assert said.returncode == 1 and "Incorrect API key" in said.stderr
        assert re.search(r"kt(\.exe)?\b.* login acme", said.stderr), said.stderr
        assert "Error code" not in said.stderr
        with (creature / "config.yaml").open("a", encoding="utf-8") as config:
            config.write("tools: [{name: web_search, options: {backend: deepseek}}]\n")

        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        # The list of a provider's models is not what is looked at here.
        no_models = {"models": [], "fetched_at": None, "stale": False}
        page.route(
            "**/settings/backends/*/models*", lambda r: r.fulfill(json=no_models)
        )
        page.goto(server.url)
        page.locator("[data-test=rail-new-session]").click(timeout=SHOWN)
        page.locator("[data-test=new-config-path-input]").fill(str(creature))
        page.locator("[data-test=new-submit]").click()
        composer = page.locator("[data-test=v2-composer-area] textarea")
        composer.fill("Write the plan.", timeout=SHOWN)
        composer.press("Enter")

        refused = page.locator("[data-test=refused]:visible")
        refused.get_by_text("Incorrect API key provided").wait_for(timeout=SHOWN)
        refused.locator("[data-action=refused-open]").click()
        row = page.locator("[data-place='provider:acme']")
        row.locator("[data-control='key.edit:acme']").click(timeout=SHOWN)
        key = row.locator("input")
        key.fill("sk-right", timeout=SHOWN)
        key.press("Enter")
        keys = kt.home / "kt" / "api_keys.yaml"
        wait_until_sync(
            not_in_use(lambda: "sk-right" in keys.read_text("utf-8")),
            what="the new key",
        )

        # The message was kept: it is not typed again.
        provider.script.append(Answer("Here is the plan."))
        page.go_back()
        page.locator("[data-test=turn-go-on]").click(timeout=SHOWN)
        page.get_by_text("Here is the plan.").first.wait_for(timeout=SHOWN)
        users = [
            [str(m["content"]) for m in chat["messages"] if m["role"] == "user"]
            for chat in provider.chats
        ]
        assert max(sum("Write the plan." in m for m in said) for said in users) == 1

        provider.script.extend(
            [Answer(call=("web_search", {"query": "vue"})), Answer("No search today.")]
        )
        composer.fill("What is new in Vue?")
        composer.press("Enter")
        page.get_by_text("No search today.").first.wait_for(timeout=SHOWN)
        page.get_by_text("No key for DeepSeek is saved").first.click()
        refused.locator("[data-action=refused-open]").last.click()
        # It is not there yet, so the place for its key stands open among what can be added.
        page.locator("[data-test=company-key-deepseek] input").wait_for(timeout=SHOWN)
        page.go_back()

        provider.script.append(
            Answer(status=402, error={"message": "Insufficient Balance"})
        )
        composer.fill("And the budget?")
        composer.press("Enter")
        for again in (False, True):
            if again:
                page.reload()
            refused.get_by_text("Insufficient Balance").wait_for(timeout=SHOWN)
        refused.last.locator("[data-action=refused-model]").click()
        page.locator(".model-switcher-drawer:visible").wait_for(timeout=SHOWN)
        assert errors == []
