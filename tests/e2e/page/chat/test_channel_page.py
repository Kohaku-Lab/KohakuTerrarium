"""E2E journey: a person reads a channel in the chat, with its members beside it.

The dock at the bottom right belongs to the conversation: it stays left of the list
of members at every width, and is back in its corner when the list is closed. An open
window still covers the list first.

Needs what ``test_page.py`` needs.
"""

import pytest

from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(120)

TEAM = """terrarium:
  name: writers
  creatures:
    - {name: Mika, base_config: ../creature, channels: {listen: [plan], can_send: [plan]}}
    - {name: Otto, base_config: ../creature, channels: {listen: [plan], can_send: [plan]}}
  channels:
    plan: {description: What we do next}
"""


def test_the_dock_stands_beside_the_members_of_a_channel(tmp_path, browser):
    for name, file, text in (
        ("creature", "config.yaml", "name: writer\nsystem_prompt: You write.\n"),
        ("team", "terrarium.yaml", TEAM),
    ):
        (tmp_path / name).mkdir()
        (tmp_path / name / file).write_text(text, encoding="utf-8")
    kt = Kt(tmp_path / "home", ["Hello."])
    with kt.serve() as server:
        session = server.post(
            "/api/sessions/active/terrarium",
            {"config_path": str(tmp_path / "team"), "pwd": str(kt.work)},
        )
        page = browser.new_page(
            viewport={"width": 1440, "height": 860}, locale="en-US", color_scheme="dark"
        )
        page.goto(f"{server.url}/?tabs=attach:{session['session_id']}&active=0")

        def box(name: str) -> dict:
            return page.locator(f"[data-test={name}]:visible").bounding_box()

        page.locator("[data-test='switch-ch:plan']:visible").click(timeout=30_000)
        page.locator("[data-test=channel-members]:visible").wait_for()

        def apart() -> bool:
            dock, members = box("v2-dock-slot"), box("channel-members")
            return 0 <= members["x"] - dock["x"] - dock["width"] < 200

        for width in (1000, 1240, 1440, 1900):
            page.set_viewport_size({"width": width, "height": 860})
            wait_until_sync(apart, what=f"the dock left of the members at {width}")

        page.locator("[data-test=v2-dock-more]").click()
        page.locator("[data-test=v2-more-agents]").click()

        def covers() -> bool:
            window, members = box("v2-widget-agents"), box("channel-members")
            return window["x"] + window["width"] > members["x"] + 50

        wait_until_sync(covers, what="the window over the members")
        page.locator("[data-test=v2-window-close]").click()

        page.locator("[data-test=channel-members-hide]").click()
        wait_until_sync(
            lambda: 1900 - box("v2-dock-slot")["x"] - box("v2-dock-slot")["width"] < 40,
            what="the dock in the corner",
        )
        page.close()
