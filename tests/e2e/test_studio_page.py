"""E2E journey: a person changes a creature of an installed package in their own copy.

They open the package in Studio, start to change its creature, read there that an update
would replace their changes, and take a copy. What they had typed is in the copy, which
they save and can choose for a new session. They copy a tool of it too, and on a phone,
in the files of the Library, the creature once more. The package stays as installed.

Another one makes a creature with a tool of its own in the page, and takes both to a
second computer as a package.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json
import shutil

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
TOOL = 'class Knock:\n    """Knocks."""\n'
CONFIG = "name: helper\ndescription: Helps the crew.\nsystem_prompt: You help.\n"


def _read(file):
    """What ``file`` holds; nothing while Windows has it closed for being replaced."""
    try:
        return file.read_text("utf-8")
    except PermissionError:
        return ""


def _renamed(path, new) -> bool:
    """Whether ``path`` has its new name; Windows refuses while somebody reads it."""
    try:
        path.rename(new)
    except PermissionError:
        return False
    return True


def test_a_creature_of_a_package_is_changed_in_a_copy(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Nothing to do."}])
    package = tmp_path / "home" / "kt" / "packages" / "crew"
    helper = package / "creatures" / "helper"
    helper.mkdir(parents=True)
    (package / "kohaku.yaml").write_text("name: crew\nversion: 1.0.0\n", "utf-8")
    (package / ".kt_install_info.json").write_text(
        json.dumps({"source": "https://example.invalid/crew", "spec": "@crew"}), "utf-8"
    )
    (helper / "config.yaml").write_text(CONFIG, "utf-8")
    tool = package / "modules" / "tools" / "knock.py"
    tool.parent.mkdir(parents=True)
    tool.write_text(TOOL, "utf-8")
    (tool.parent / "ring.py").write_text("from .knock import Knock\n", "utf-8")
    project = tmp_path / "home" / "kt" / "project"
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=studio-ws-switch]").click(timeout=SHOWN)
        page.locator("[data-test=studio-ws-pkg-crew]").click()
        page.get_by_text("helper", exact=True).first.click(timeout=SHOWN)
        note = page.locator("[data-test=package-note]")
        note.get_by_text("An update of the package replaces your changes").wait_for(
            timeout=SHOWN
        )

        # In a narrow window the middle column stays wide enough to work in.
        page.set_viewport_size({"width": 768, "height": 860})
        page.wait_for_function(
            "() => document.querySelector('[data-test=package-note]').clientWidth > 280"
        )
        page.set_viewport_size({"width": 1280, "height": 860})

        about = page.get_by_placeholder("(no description)")
        assert about.input_value() == "Helps the crew."
        about.fill("Helps me.")
        page.locator("[data-test=creature-copy]").click()
        note.wait_for(state="hidden", timeout=SHOWN)
        page.get_by_role("button", name="Save", exact=True).click(timeout=SHOWN)

        mine = project / "creatures" / "helper"
        wait_until_sync(
            lambda: "Helps me." in _read(mine / "config.yaml"),
            what="the saved copy",
            timeout=SHOWN / 1000,
        )

        # A save the disk refuses is said, and nothing typed is lost.
        config, kept = mine / "config.yaml", mine / "kept"
        wait_until_sync(
            lambda: _renamed(config, kept), what="the file, let go by the server"
        )
        config.mkdir()
        about.fill("Helps us all.")
        save = page.get_by_role("button", name="Save", exact=True)
        save.click(timeout=SHOWN)
        refused = page.get_by_text("Not saved, your changes are still here")
        refused.wait_for(timeout=SHOWN)
        assert about.input_value() == "Helps us all."
        config.rmdir()
        kept.rename(config)
        save.click(timeout=SHOWN)
        refused.wait_for(state="hidden", timeout=SHOWN)
        wait_until_sync(
            lambda: "Helps us all." in _read(config),
            what="the second save",
            timeout=SHOWN / 1000,
        )

        page.goto(f"{server.url}/?open=history")
        page.locator("[data-test=rail-new-session]").click(timeout=SHOWN)
        own = page.locator("[data-test=add-config-helper]").filter(
            has_text="@/creatures/helper"
        )
        own.get_by_text("Helps us all.").click(timeout=SHOWN)

        page.goto(f"{server.url}/?open=studio")
        page.locator("[data-test=studio-ws-switch]").click(timeout=SHOWN)
        page.locator("[data-test=studio-ws-pkg-crew]").click()
        page.get_by_text("ring", exact=True).first.click(timeout=SHOWN)
        note.get_by_text("A copy of this file alone does not work").wait_for(
            timeout=SHOWN
        )
        page.get_by_text("knock", exact=True).first.click(timeout=SHOWN)
        note.get_by_text("alone does not work").wait_for(state="hidden", timeout=SHOWN)
        page.locator("[data-test=module-copy]").click(timeout=SHOWN)
        note.wait_for(state="hidden", timeout=SHOWN)
        page.get_by_text("module: @/modules/tools/knock.py").wait_for(timeout=SHOWN)
        assert (project / "modules/tools/knock.py").read_text("utf-8") == TOOL

        phone = browser.new_context(**PHONE, is_mobile=True, locale="en-US").new_page()
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.goto(f"{server.url}/?open=library/installed")
        phone.locator("[data-test=edit-files]").click(timeout=SHOWN)
        phone.get_by_text("creatures/helper/config.yaml").click(timeout=SHOWN)
        text = phone.locator("textarea:visible")
        phone.wait_for_function(
            "() => [...document.querySelectorAll('textarea')]"
            ".some((area) => area.value.includes('Helps the crew.'))"
        )
        text.fill(CONFIG.replace("the crew", "on the way"))
        phone.locator("[data-test=part-copy]").click()
        phone.get_by_text("creatures/helper-2/config.yaml").last.wait_for(timeout=SHOWN)
        wait_until_sync(
            lambda: "on the way" in text.input_value(),
            what="the typed text in the copy",
            timeout=SHOWN / 1000,
        )
        phone.get_by_role("button", name="Save", exact=True).click()
        phone.get_by_text("Saved creatures/helper-2").wait_for(timeout=SHOWN)
        third = project / "creatures" / "helper-2" / "config.yaml"
        assert "on the way" in third.read_text("utf-8")

        assert (helper / "config.yaml").read_text("utf-8") == CONFIG
        assert tool.read_text("utf-8") == TOOL
        assert not errors


def test_an_own_creature_goes_to_another_computer(tmp_path, browser):
    kt = Kt(tmp_path / "home", [{"response": "Nothing to do."}])
    errors = []
    with kt.serve() as server:
        page = browser.new_page(viewport={"width": 1280, "height": 860}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{server.url}/?open=studio")

        def click(name: str) -> None:
            page.locator(f"[data-test={name}]").first.click(timeout=SHOWN)

        click("studio-starter-blank")
        page.locator("[data-test=create-name]").fill("clerk")
        click("create-submit")

        # From the creature: the new tool is plugged into it without being asked.
        click("pool-make-own")
        click("create-kind-tools")
        page.locator("[data-test=create-name]").fill("reserve")
        assert page.locator("[data-test=create-plug-clerk]").is_checked()
        click("create-submit")
        page.get_by_text("module: @/modules/tools/reserve.py").wait_for(timeout=SHOWN)

        click("studio-rail-overview")
        click("studio-make-package")
        page.locator("[data-test=package-name]").fill("plant-shop")
        page.locator("[data-test=package-folder-input]").fill(str(kt.work))
        click("package-submit")
        click("package-open")
        page.get_by_text("@plant-shop/creatures/clerk").first.wait_for(timeout=SHOWN)
        assert not errors

    wanted = {"response": "", "calls": [["reserve", {"text": "three ferns"}]]}
    other = Kt(tmp_path / "other", [wanted, {"response": "Reserved."}])
    shutil.copytree(kt.work / "plant-shop", other.work / "plant-shop")
    installed = other.run("install", "./plant-shop")
    assert installed.returncode == 0, installed.stdout + installed.stderr
    done = other.run("run", "@plant-shop/creatures/clerk", "--task", "Three ferns.")
    assert done.returncode == 0 and "Reserved." in done.stdout, (
        done.stdout + done.stderr
    )
