"""E2E journey: a person chooses the model that new sessions start with, and its options.

They set it in the terminal, with a reasoning effort and a context length; Settings
shows both, and the provider of a new session gets them. They choose others in
Settings, then in the model menu of a session, and each time the next session starts
with those. An option written into the settings file by hand is shown in full, and
one that the model does not have is told, where another choice repairs it. Last they
set what another model usually does on its page, and make that one the default.

The provider is a server of the test on this machine, so what is checked is what a
real provider is asked for. Needs the built page, Playwright and a Chromium, as
``test_page.py``.
"""

import pytest
from playwright.sync_api import expect

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import fake_model_server
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
DEFAULT = "/api/settings/default-model"
EFFORTS = {
    level: {"extra_body.reasoning_effort": level} for level in ("low", "medium", "high")
}

# The options of a model that are seen on the button of the model menu.
OPTIONS_SHOWN = """(pill) => [...pill.querySelectorAll('.model-pill-options, .model-pill-options-short')]
    .filter((one) => one.getClientRects().length)
    .map((one) => one.textContent.trim()).join()"""
NAME_CUT = """(pill) => [...pill.querySelectorAll('[data-test=model-pill-name] span')]
    .some((one) => one.scrollWidth > one.clientWidth)"""


def test_new_sessions_start_with_the_chosen_model_and_its_options(tmp_path, browser):
    creature = tmp_path / "clerk"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\n", encoding="utf-8"
    )
    kt = Kt(tmp_path / "home", None)
    errors = []

    def starts_with(effort, context):
        """A new session runs with these: the provider and the session both say so."""
        body = {"config_path": str(creature), "name": "clerk"}
        session = server.post("/api/sessions/active/agents", body)
        at = f"/api/sessions/{session['session_id']}/creatures/{session['agent_id']}"
        before = len(provider.chats)
        server.post(f"{at}/chat", {"message": "Hello"})
        wait_until_sync(lambda: len(provider.chats) > before, what="the request")
        assert provider.chats[before]["reasoning_effort"] == effort
        (now,) = server.get(f"/api/sessions/active/{session['session_id']}/creatures")
        assert now["max_context"] == context

    def is_default(selector):
        wait_until_sync(
            lambda: server.get(DEFAULT)["default_model"] == selector,
            what=f"{selector} to be the default",
        )

    def choose(effort, context=None):
        """In the open model menu."""
        menu = page.locator(".model-switcher-drawer:visible")
        options = menu.locator("[data-test=model-variations]")
        options.get_by_role("button", name=effort, exact=True).click(timeout=SHOWN)
        if context:
            menu.locator("[data-test=model-context-input]").fill(context)
        return menu

    with fake_model_server() as provider, kt.serve() as server:
        backend = {
            "name": "acme",
            "backend_type": "openai",
            "base_url": provider.base_url,
        }
        server.post("/api/settings/backends", backend)
        for name in ("think", "small"):
            model = {
                "name": name,
                "model": f"acme-{name}",
                "provider": "acme",
                "max_context": 128000,
                "variation_groups": {"reasoning": EFFORTS},
            }
            server.post("/api/settings/profiles", model)
        said = kt.run("model", "default", "acme/think@reasoning=high,context=64000")
        assert said.returncode == 0, said.stdout + said.stderr
        starts_with("high", 64_000)

        # Settings shows both, and changes both.
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/models")
        chosen = page.locator("[data-place=default-model] .model-pill")
        chosen.get_by_text("Context 64k · Reasoning high").wait_for(timeout=SHOWN)
        chosen.click()
        menu = choose("low", "32k")
        menu.get_by_role("button", name="Use this model").click()
        is_default("acme/think@context=32k,reasoning=low")
        starts_with("low", 32_000)

        # The model menu of a session keeps its choice for new ones where it is asked to.
        page.locator("[data-test=rail-new-session]").click()
        page.locator("[data-test=new-config-path-input]").fill(str(creature))
        page.locator("[data-test=new-submit]").click()
        page.locator("[data-test=v2-composer-model] .model-pill").click(timeout=SHOWN)
        choose("medium").get_by_role("button", name="Switch", exact=True).click()
        menu.wait_for(state="hidden", timeout=SHOWN)
        is_default("acme/think@context=32k,reasoning=low")
        # In a narrow row first the titles of the options give way, then the options; the name of the model does not.
        pill = page.locator("[data-test=v2-composer-model] .model-pill")
        for width, options in (
            (760, "Reasoning medium · Context 32k"),
            (700, "medium · 32k"),
            (250, ""),
        ):
            page.locator("[data-test=v2-chat-column-host]:visible").evaluate(
                "(e, width) => Object.assign(e.style, {flex: 'none', width})",
                f"{width}px",
            )
            wait_until_sync(
                lambda: pill.evaluate(OPTIONS_SHOWN) == options,
                what=f"{options or 'no options'} at {width}",
            )
            assert not pill.evaluate(NAME_CUT)
        page.locator("[data-test=v2-composer-model] .model-pill").click()
        for_new = menu.locator("[data-test=model-for-new]").get_by_role("checkbox")
        expect(for_new).not_to_be_checked()
        menu.locator("[data-test=model-for-new]").click()
        menu.get_by_role("button", name="Save", exact=True).click()
        is_default("acme/think@context=32k,reasoning=medium")
        starts_with("medium", 32_000)
        # Opened again it tells the truth, also of another choice; a press says why it stays.
        menu.wait_for(state="hidden", timeout=SHOWN)
        page.locator("[data-test=v2-composer-model] .model-pill").click()
        expect(for_new).to_be_checked(timeout=SHOWN)
        menu.locator("[data-test=model-for-new]").click()
        menu.locator("[data-test=model-for-new-stays]").wait_for()
        expect(for_new).to_be_checked()
        choose("low")
        expect(for_new).not_to_be_checked()
        menu.get_by_role("button", name="Cancel", exact=True).click()
        menu.wait_for(state="hidden", timeout=SHOWN)
        is_default("acme/think@context=32k,reasoning=medium")

        # Written by hand: the short form is read in full, a wrong option is told.
        file = kt.home / "kt" / "llm_profiles.yaml"

        def write(options):
            lines = file.read_text(encoding="utf-8").splitlines()
            lines = [
                (
                    f"default_model: acme/think@{options}"
                    if line.startswith("default_model:")
                    else line
                )
                for line in lines
            ]
            file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            page.goto(f"{server.url}/?open=settings/models")

        write("high")
        chosen.get_by_text("Reasoning high").wait_for(timeout=SHOWN)
        starts_with("high", 128_000)
        write("reasoning=huge")
        gone = page.get_by_text("does not have this option any more")
        gone.wait_for(timeout=SHOWN)
        body = {"config_path": str(creature), "name": "clerk"}
        assert server.http.post("/api/sessions/active/agents", json=body).is_error
        chosen.click()
        choose("low").get_by_role("button", name="Use this model").click()
        is_default("acme/think@reasoning=low")
        gone.wait_for(state="hidden", timeout=SHOWN)
        starts_with("low", 128_000)

        # What a model usually does goes along when it becomes the default.
        page.locator('[data-control="model.pick:acme/small"]').click()
        page.locator("[data-usual=reasoning] [data-option=medium]").click()
        page.locator("[data-action=set-default]").click()
        is_default("acme/small")
        starts_with("medium", 128_000)
        assert errors == []
