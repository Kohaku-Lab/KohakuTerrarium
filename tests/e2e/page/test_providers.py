"""E2E journey: somebody who works with one model adds a second provider, and removes it.

On a desktop and on a phone. They look in Settings for a company under the name they know,
find every company there by its name, and add a server of their own: first with a wrong key,
then one of its models. The page says that it is connected, and the model of new sessions
stays the one they chose. After the removal it is gone from the page, and the default is
still there. Both servers are of the test.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import fake_model_server

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
DEFAULT = "/api/settings/default-model"
DESKTOP = {"viewport": {"width": 1280, "height": 860}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}


@pytest.mark.parametrize("screen", [DESKTOP, PHONE], ids=["1280", "390"])
def test_a_second_provider_comes_and_goes_beside_the_default(tmp_path, browser, screen):
    kt = Kt(tmp_path / "home", None)
    with fake_model_server() as first, fake_model_server() as second:
        second.key, second.models = "sk-right", ["large", "small"]
        with kt.serve() as server:
            server.post(
                "/api/settings/backends",
                {"name": "first", "backend_type": "openai", "base_url": first.base_url},
            )
            server.post("/api/settings/keys", {"provider": "first", "key": "sk-first"})
            model = {"name": "mine", "model": "test-model", "provider": "first"}
            server.post("/api/settings/profiles", model)
            assert kt.run("model", "default", "first/mine").returncode == 0

            context = browser.new_context(**screen, locale="zh-TW")
            page = context.new_page()
            page.set_default_timeout(SHOWN)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def part(name):
                return page.locator(f"[data-test='{name}']:visible")

            def rows():
                places = "els => els.map((one) => one.dataset.place)"
                return page.locator("[data-provider-state]").evaluate_all(places)

            page.goto(f"{server.url}/?open=settings")
            field = page.locator("[data-settings-search]:visible")
            field.locator("input").or_(field).last.fill("矽基流動")
            page.get_by_text("供應商", exact=True).first.click()
            for company in ("moonshot", "zai", "siliconflow", "deepseek", "mistral"):
                part(f"company-{company}").wait_for()
            assert rows() == ["provider:first"]

            page.locator("[data-control='setup.way:address']:visible").click()
            part("setup-value-address").fill(second.base_url)
            part("setup-value-key").fill("sk-wrong")
            part("setup-value-send").click()
            part("setup-act-edit_key").click()
            part("setup-value-key").fill("sk-right")
            part("setup-value-send").click()
            part("setup-pick-small").click()
            part("setup-approvals-ask").click()
            part("provider-added").wait_for()
            assert part("provider-added").is_visible()
            assert server.get(DEFAULT)["default_model"] == "first/mine"
            assert [chat["model"] for chat in second.chats] == ["small"]
            [added] = [one for one in rows() if one != "provider:first"]

            row = page.locator(f"[data-provider-state][data-place='{added}']")
            row.locator("[data-provider-menu]").click()
            page.locator("[data-provider-do=remove]:visible").click()
            page.locator(".el-message-box .el-button--primary").click()
            row.wait_for(state="detached")
            assert rows() == ["provider:first"]
            assert server.get(DEFAULT)["default_model"] == "first/mine"
            assert not errors
            context.close()
