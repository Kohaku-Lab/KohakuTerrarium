"""E2E journey: a person changes a creature of an installed package in their own copy.

They open the package in Studio, start to change its creature, read there that an update
would replace their changes, and take a copy. What they had typed is in the copy, which
they save; the package stays as it was installed.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import json

import pytest

from tests.e2e._kt import Kt

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
CONFIG = "name: helper\ndescription: Helps the crew.\nsystem_prompt: You help.\n"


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

        about = page.get_by_placeholder("(no description)")
        assert about.input_value() == "Helps the crew."
        about.fill("Helps me.")
        page.locator("[data-test=creature-copy]").click()
        note.wait_for(state="hidden", timeout=SHOWN)
        page.get_by_role("button", name="Save", exact=True).click(timeout=SHOWN)

        mine = tmp_path / "home" / "kt" / "project" / "creatures" / "helper"
        page.wait_for_function(
            "async () => (await (await fetch('/api/studio/creatures/helper')).json())"
            ".config?.description === 'Helps me.'",
            timeout=SHOWN,
        )
        assert "Helps me." in (mine / "config.yaml").read_text("utf-8")
        assert (helper / "config.yaml").read_text("utf-8") == CONFIG
        assert not errors
