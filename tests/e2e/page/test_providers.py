"""E2E journey: somebody who works with one model adds a second provider, and removes it.

On a desktop and on a phone. They look in Settings for a company under the name they know,
find every company there by its name, and add a server of their own: first with a wrong key,
then one of its models. The page says that it is connected, and the model of new sessions
stays the one they chose. After the removal it is gone from the page, and the default is
still there. Both servers are of the test.

Then a program they are signed in to, whose package KT fetches: what is connected stands
above, and no longer among what can be added, here and on a page that was open meanwhile.

Last KT is updated while two pages stand open: the list of a provider's models is the new
one without loading the page again.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import os

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.packages.market import market

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
DEFAULT = "/api/settings/default-model"
DESKTOP = {"viewport": {"width": 1280, "height": 860}}
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
# The package of a program, whose model says one thing.
CLAUDE = {
    "kohaku.yaml": json.dumps(
        {
            "name": "kt-claude-code",
            "version": "1.0.0",
            "llm_backends": [
                {
                    "name": "claude-code",
                    "module": "claude_of_the_test.provider",
                    "class": "Provider",
                    "credentials": "external",
                }
            ],
            "llm_presets": [
                {
                    "name": "claude-code-sonnet",
                    "provider": "claude-code",
                    "model": "sonnet",
                    "max_context": 200_000,
                }
            ],
        }
    ),
    "claude_of_the_test/__init__.py": "",
    "claude_of_the_test/provider.py": """from kohakuterrarium.testing.llm import ScriptedLLM


class Provider(ScriptedLLM):
    @classmethod
    def from_profile(cls, profile):
        return cls()
""",
}

# Two providers of one package, which keeps account of who was asked for its models.
OFFERS = """from pathlib import Path

from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.testing.llm import ScriptedLLM

MODELS = {models}


class Provider(ScriptedLLM):
    @classmethod
    def from_profile(cls, profile):
        return cls()

    @classmethod
    async def discover_models(cls, backend):
        with open({asked!r}, "a", encoding="utf-8") as told:
            told.write(backend.name + "\\n")
        return [DiscoveredModel(id=name) for name in MODELS]
"""
# Remembers whether the model that stays was ever missing in the open list.
WATCHES = """() => {
    window.gaps = 0;
    const list = document.querySelector("[data-control='model.found']");
    new MutationObserver(() => list.textContent.includes("steady") || window.gaps++)
        .observe(list, {childList: true, subtree: true, characterData: true}) }"""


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


@pytest.mark.parametrize("screen", [DESKTOP, PHONE], ids=["1280", "390"])
def test_a_provider_with_several_keys(tmp_path, browser, screen):
    """Somebody adds two keys behind the first one, sees which of them still work while a
    creature uses them, reads in the conversation that KT changed the key, and has this
    conversation use another one."""
    first, second, third = "sk-first-00000001", "sk-second-0000002", "sk-third-00000003"
    spent = Answer(status=429, error={"message": "No", "code": "insufficient_quota"})
    limited = Answer(status=429, error={}, headers={"Retry-After": "900"})
    creature = tmp_path / "clerk"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: clerk\nsystem_prompt: You help.\nllm: acme/think\n", encoding="utf-8"
    )
    kt = Kt(tmp_path / "home", None)
    with fake_model_server() as service, kt.serve() as server:
        address = {"name": "acme", "backend_type": "openai"}
        server.post("/api/settings/backends", {**address, "base_url": service.base_url})
        server.post("/api/settings/keys", {"provider": "acme", "key": first})
        model = {"name": "think", "model": "m", "provider": "acme"}
        server.post("/api/settings/profiles", model)
        body = {"config_path": str(creature), "name": "clerk"}
        session = server.post("/api/sessions/active/agents", body)
        at = f"/api/sessions/{session['session_id']}/creatures/{session['agent_id']}"

        context = browser.new_context(**screen, locale="en-US")
        page = context.new_page()
        page.set_default_timeout(SHOWN)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings")
        page.get_by_text("Providers", exact=True).first.click()
        row = page.locator("[data-provider-state][data-place='provider:acme']")
        keys = row.locator("[data-key]")

        def add(name, key):
            row.locator("form input").first.fill(name)
            row.locator("form input").last.fill(key)
            row.locator("form input").last.press("Enter")

        def rows(told):
            shown = """(els, told) => told === JSON.stringify(els.map((one) =>
                [one.querySelector('[data-key-name]').textContent.trim(),
                 one.dataset.keyState]))"""
            page.wait_for_function(
                f"(told) => ({shown})([...document.querySelectorAll('[data-key]')], told)",
                arg=json.dumps(told, separators=(",", ":")),
            )

        row.locator("[data-provider-menu]").click()
        page.locator("[data-provider-do=add-key]:visible").click()
        add("Private", second)
        rows([["Key 1", "used"], ["Private", ""]])
        page.locator("[data-test=key-add]").click()
        add("Team", third)
        rows([["Key 1", "used"], ["Private", ""], ["Team", ""]])
        keys.nth(2).locator("[data-key-do=up]").click()
        rows([["Key 1", "used"], ["Team", ""], ["Private", ""]])

        # Whoever has the page open sees what becomes of the keys.
        service.refuses |= {first: spent, third: limited}
        server.post(f"{at}/chat", {"message": "Hello"})
        rows([["Key 1", "spent"], ["Team", "limited"], ["Private", "used"]])
        for key in (first, second, third):
            assert key not in page.content()

        # The conversation says it, once.
        server.post(f"{at}/chat", {"message": "And now?"})
        page.goto(f"{server.url}/?open=session/{session['session_id']}")
        note = page.get_by_text("KT goes on with the key “Private”.")
        note.wait_for()
        assert note.count() == 1

        # This conversation is to use one key, whatever the order in Settings is.
        model = page.locator("[data-control='session.model']:visible")
        model.and_(page.locator("button")).or_(model.locator("button")).first.click()
        page.locator("[data-test=key-choice]:visible").click()
        with page.expect_response(lambda one: one.request.method == "PUT"):
            page.locator(
                ".el-select-dropdown__item:visible", has_text="Private"
            ).click()
        assert server.get(f"{at}/keys")["whose"] == "here"
        assert not errors
        context.close()


def _signed_in_program(folder, name):
    """A program that says it is signed in, whatever it is asked."""
    folder.mkdir()
    said = '{"loggedIn": true}'
    if os.name == "nt":
        (folder / f"{name}.cmd").write_text(f"@echo {said}\n")
    else:
        (folder / name).write_text(f"#!/bin/sh\necho '{said}'\n")
        (folder / name).chmod(0o755)


@pytest.mark.parametrize("screen", [DESKTOP, PHONE], ids=["1280", "390"])
def test_a_connected_program_is_no_longer_offered(tmp_path, browser, screen):
    kt = Kt(tmp_path / "home", None)
    _signed_in_program(tmp_path / "bin", "claude")
    # The login of another program was found too, and is not connected.
    (kt.home / ".codex").mkdir()
    (kt.home / ".codex" / "auth.json").write_text('{"tokens": {}}')
    with market(tmp_path, "kt-claude-code", CLAUDE) as address:
        kt.env |= {
            "PATH": os.pathsep.join((str(tmp_path / "bin"), kt.env["PATH"])),
            "CODEX_HOME": str(kt.home / ".codex"),
            "KT_MARKETPLACE_SOURCES": address,
            # Offered until something is connected: then it is a provider that is there.
            "DEEPSEEK_API_KEY": "not-a-key",
        }
        with kt.serve() as server:
            context = browser.new_context(**screen, locale="zh-TW", color_scheme="dark")
            page, other = context.new_page(), context.new_page()
            errors, searches = [], []
            for one in (page, other):
                one.set_default_timeout(SHOWN)
                one.on("pageerror", lambda error: errors.append(str(error)))
                one.goto(f"{server.url}/?open=settings")
                one.get_by_text("供應商", exact=True).first.click()
            program = "[data-test='setup-source-program:claude-code']:visible"
            login = "[data-test='setup-source-codex-cli:codex']:visible"
            key = "[data-test='setup-source-env:deepseek']:visible"
            row = "[data-provider-state=ready][data-place='provider:claude-code']"
            for one in (page, other):
                one.locator(program).wait_for()
                one.locator(login).wait_for()
                one.locator(key).wait_for()
                one.on(
                    "request",
                    lambda asked: "/setup/detect" in asked.url and searches.append(1),
                )

            page.locator(f"{program} button").click()
            page.locator("[data-test=setup-approvals-ask]:visible").click()
            page.locator("[data-test=provider-added]:visible").wait_for()

            for one in (page, other):
                one.locator(row).wait_for()
                one.locator(key).wait_for(state="detached")
                assert one.locator(program).count() == 0
                assert one.locator(login).count() == 1
            assert searches == []

            # Once its package is gone it can be connected again.
            assert kt.run("uninstall", "kt-claude-code", lines="y\n").returncode == 0
            for one in (page, other):
                one.locator(program).wait_for()
            assert not errors
            context.close()


def test_an_open_list_follows_an_update_of_kt(tmp_path, browser):
    """Fault: after an update and a restart the page and the server both still show the
    list of the version before, or the open list empties, or KT asks every provider."""
    asked = tmp_path / "asked.txt"
    package = tmp_path / "offers"
    (package / "offers_of_the_test").mkdir(parents=True)
    (package / "offers_of_the_test" / "__init__.py").write_text("")

    def publish(version, *models):
        backends = [
            {
                "name": name,
                "module": "offers_of_the_test.provider",
                "class": "Provider",
                "credentials": "none",
                "model_discovery": True,
            }
            for name in ("shown", "unseen")
        ]
        manifest = {"name": "offers", "version": version, "llm_backends": backends}
        (package / "kohaku.yaml").write_text(json.dumps(manifest))
        (package / "offers_of_the_test" / "provider.py").write_text(
            OFFERS.format(models=models, asked=str(asked))
        )
        done = kt.run("install", str(package))
        assert done.returncode == 0, done.stdout + done.stderr

    def asked_for():
        told = asked.read_text().split() if asked.exists() else []
        asked.unlink(missing_ok=True)
        return told

    kt = Kt(tmp_path / "home", None)
    publish("1.0.0", "steady", "opus-old")
    with kt.serve() as server:
        port = server.port
        context = browser.new_context(**DESKTOP, locale="en-US", color_scheme="dark")
        page = context.new_page()
        page.set_default_timeout(SHOWN)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=settings/models")
        page.locator("[data-control='model.new']:visible").click()
        found = page.locator("[data-control='model.found']:visible")

        def choose(provider):
            found.locator("[data-control='model.from'] .el-select").click()
            page.locator(".el-select-dropdown__item:visible", has_text=provider).click()

        for provider in ("unseen", "shown"):
            choose(provider)
            found.get_by_text("opus-old").wait_for()
        assert set(asked_for()) == {"shown", "unseen"}
        # In a low window the title and the keys at the end stay in sight.
        whole = page.viewport_size
        for height in (360, 260):
            page.set_viewport_size({"width": 1100, "height": height})
            for part in ("header", "footer"):
                box = page.locator(f".el-dialog__{part}:visible").bounding_box()
                assert box["y"] >= 0 and box["y"] + box["height"] <= height, part
        page.set_viewport_size(whole)
        page.evaluate(WATCHES)

    publish("1.1.0", "steady", "opus-new")
    with kt.serve(port=port):
        found.get_by_text("opus-new").wait_for()
        assert found.get_by_text("opus-old").count() == 0
        assert page.evaluate("window.gaps") == 0
        assert set(asked_for()) == {"shown"}
        choose("unseen")
        found.get_by_text("opus-new").wait_for()
        assert not errors
        context.close()
