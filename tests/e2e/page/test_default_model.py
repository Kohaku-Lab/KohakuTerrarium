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

import re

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
TO_WIDTH = "(e, width) => Object.assign(e.style, {flex: 'none', width})"
# What the button shows of the model's name.
NAME_SHOWN = """(pill) => { const name = pill.querySelector('[data-test=model-pill-name]');
    return name.dataset.short || name.textContent }"""
# How many pixels wider than its box the short name is, once the page's own font is there.
NAME_OVER = """(name) => {
    const wide = (e) => e.getBoundingClientRect().width;
    const letter = wide(name.querySelector('.kt-model-whole')) / name.textContent.length;
    const come = [...document.fonts].some((f) => f.family.includes('Mono') && f.status === 'loaded');
    return come ? letter * name.dataset.short.length - wide(name) : 999 }"""
# How often the width of the button changes in ten frames in which nothing happens.
CHANGES = """(pill) => new Promise((done) => {
    let [left, last, changes] = [10, pill.getBoundingClientRect().width, 0];
    const look = () => {
        const now = pill.getBoundingClientRect().width;
        if (now !== last) changes++;
        last = now;
        if (left--) requestAnimationFrame(look); else done(changes) };
    look() })"""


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
        for name in ("claude-think-5.6", "small"):
            model = {
                "name": name,
                "model": f"acme-{name}",
                "provider": "acme",
                "max_context": 128000,
                "variation_groups": {"reasoning": EFFORTS},
            }
            server.post("/api/settings/profiles", model)
        said = kt.run(
            "model", "default", "acme/claude-think-5.6@reasoning=high,context=64000"
        )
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
        is_default("acme/claude-think-5.6@context=32k,reasoning=low")
        starts_with("low", 32_000)

        # The model menu of a session keeps its choice for new ones where it is asked to.
        page.locator("[data-test=rail-new-session]").click()
        page.locator("[data-test=new-config-path-input]").fill(str(creature))
        page.locator("[data-test=new-submit]").click()
        page.locator("[data-test=v2-composer-model] .model-pill").click(timeout=SHOWN)
        choose("medium").get_by_role("button", name="Switch", exact=True).click()
        menu.wait_for(state="hidden", timeout=SHOWN)
        is_default("acme/claude-think-5.6@context=32k,reasoning=low")
        # In a narrow row first the titles of the options give way, then the options; the name of the model does not.
        pill = page.locator("[data-test=v2-composer-model] .model-pill")
        name = pill.locator("[data-test=model-pill-name]")
        column = page.locator("[data-test=v2-chat-column-host]:visible")
        for width, options in (
            (850, "Context 32k · Reasoning medium"),
            (790, "32k · medium"),
            (250, ""),
        ):
            column.evaluate(TO_WIDTH, f"{width}px")
            wait_until_sync(
                lambda: pill.evaluate(OPTIONS_SHOWN) == options,
                what=f"{options or 'no options'} at {width}",
            )
            shown = pill.evaluate(NAME_SHOWN)
            assert shown == "claude-think-5.6" or (width == 250 and "5.6" in shown)
        # At no width between them the name loses its version, nor its family before 320.
        for width in range(620, 240, -10):
            column.evaluate(TO_WIDTH, f"{width}px")
            page.wait_for_timeout(60)
            shown = pill.evaluate(NAME_SHOWN)
            told = r"thi\w*[-…]5\.6" if width >= 320 else r"5\.6"
            assert re.search(told, shown), (width, shown)
            # The button is as wide as what it shows, and stays so.
            if shown != "claude-think-5.6":
                assert -1.5 < name.evaluate(NAME_OVER) < 0.5, (width, shown)
                assert pill.evaluate(CHANGES) == 0, width
        # With room again the whole name is back.
        column.evaluate(TO_WIDTH, "850px")
        wait_until_sync(
            lambda: pill.evaluate(NAME_SHOWN) == "claude-think-5.6", what="all of it"
        )
        # On a page whose fonts come late it is measured again with them.
        running = server.get("/api/sessions/active")[0]["session_id"]
        late = browser.new_page(viewport={"width": 1280, "height": 860})
        fonts = []
        late.route("**/*.woff2", fonts.append)
        late.goto(f"{server.url}/?open=session/{running}", wait_until="commit")
        late.locator("[data-test=v2-chat-column-host]:visible").evaluate(
            TO_WIDTH, "330px"
        )
        chip = late.locator("[data-test=v2-composer-model] [data-test=model-pill-name]")
        late.locator("[data-test=model-pill-name][data-short]").wait_for(timeout=SHOWN)
        assert fonts
        for font in list(fonts):
            font.continue_()
        late.unroute("**/*.woff2")
        wait_until_sync(
            lambda: -1.5 < chip.evaluate(NAME_OVER) < 0.5, what="a name that has room"
        )
        late.close()
        page.locator("[data-test=v2-composer-model] .model-pill").click()
        for_new = menu.locator("[data-test=model-for-new]").get_by_role("checkbox")
        expect(for_new).not_to_be_checked()
        menu.locator("[data-test=model-for-new]").click()
        menu.get_by_role("button", name="Save", exact=True).click()
        is_default("acme/claude-think-5.6@context=32k,reasoning=medium")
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
        is_default("acme/claude-think-5.6@context=32k,reasoning=medium")

        # Written by hand: the short form is read in full, a wrong option is told.
        file = kt.home / "kt" / "llm_profiles.yaml"

        def write(options):
            lines = file.read_text(encoding="utf-8").splitlines()
            lines = [
                (
                    f"default_model: acme/claude-think-5.6@{options}"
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
        is_default("acme/claude-think-5.6@reasoning=low")
        gone.wait_for(state="hidden", timeout=SHOWN)
        starts_with("low", 128_000)

        # What a model usually does goes along when it becomes the default.
        page.locator('[data-control="model.pick:acme/small"]').click()
        with page.expect_response(lambda one: one.url.endswith("/profiles")):
            page.locator("[data-usual=reasoning] [data-option=medium]").click()
        page.locator("[data-action=set-default]").click()
        is_default("acme/small")
        starts_with("medium", 128_000)
        assert errors == []
