"""E2E journey: a person brings an agent from outside into a session, in the page.

The page is opened with an address ``kt tui`` wrote in 2.2.7. The search finds the
invitation, the text of the invitation brings in the agent, which is the ``kt-link``
program run by the test. It writes while the person reads another conversation, is asked
to stop, and is sent away. Addresses of sessions that are gone say so.

Needs the built page, Playwright and a Chromium, as ``test_page.py``.
"""

import re
import subprocess
import sys

import pytest

from tests.e2e._kt import SOURCE, Kt

pytestmark = pytest.mark.timeout(240)

SHOWN = 30_000
CLIENT = SOURCE / "kohakuterrarium" / "link" / "client" / "__main__.py"


def test_an_agent_from_outside_is_invited_stopped_and_sent_away(tmp_path, browser):
    creature = tmp_path / "helper"
    creature.mkdir()
    (creature / "config.yaml").write_text(
        "name: helper\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    kt = Kt(tmp_path / "home", ["Hello."])
    env = {**kt.env, "KT_LINK_HOME": str(tmp_path / "links")}
    errors = []

    def link(*words: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(CLIENT), *words],
            env=env,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )

    with kt.serve() as server:
        session = server.post(
            "/api/sessions/active/creature",
            {"config_path": str(creature), "pwd": str(kt.work)},
        )
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="en-US")
        page.on("pageerror", lambda error: errors.append(str(error)))

        def part(name: str):
            return page.locator(f"[data-test='{name}']:visible")

        # What the terminal page of 2.2.7 wrote for "open in the browser".
        page.goto(f"{server.url}/?tabs=attach:{session['session_id']}&active=0")
        part("switch-helper").wait_for(timeout=SHOWN)

        page.keyboard.press("Control+k")
        page.keyboard.type("codex")
        page.get_by_text("Connect Claude Code").first.click(timeout=SHOWN)
        part("connect-session").click()
        part("invite-create").click()
        part("invite-copy").wait_for(timeout=SHOWN)
        button = part("invite-copy").bounding_box()
        assert button["y"] + button["height"] < page.viewport_size["height"]
        text = part("invite-text").inner_text()
        code, address = re.search(r"kt-link join (\S+) --at (\S+)", text).groups()
        joined = link("join", code, "--at", address, "--name", "claude")
        assert joined.returncode == 0, joined.stderr
        # The page to connect leads back to the session, where the agent is now.
        part("invite-talk").click(timeout=SHOWN)
        # It opens at the conversation with that agent.
        part("guest-presence").wait_for(timeout=SHOWN)
        part("switch-helper").click(timeout=SHOWN)

        # Only what is meant for the person counts as unread, and only until it is read.
        row = part("switch-claude")
        assert link("send", "helper", "Good morning").returncode == 0
        assert link("send", "user", "I have looked at it.").returncode == 0
        row.get_by_text("1", exact=True).wait_for(timeout=SHOWN)
        row.click()
        part("v2-chat-column-host").get_by_text("I have looked at it.").wait_for(
            timeout=SHOWN
        )
        part("switch-helper").click()
        part("guest-presence").wait_for(state="hidden", timeout=SHOWN)
        assert row.get_by_text("1", exact=True).count() == 0

        row.click()
        part("guest-presence").click(timeout=SHOWN)
        part("guest-stop").click()
        # Nothing of it listens: that stands under the words until it has read them.
        note = part("unheard-note")
        note.wait_for(timeout=SHOWN)
        assert "claude has not been listening since" in note.inner_text()
        heard = link("wait", "--for", "20")
        assert "Stop what you are doing" in heard.stdout, heard.stderr
        note.wait_for(state="hidden", timeout=SHOWN)

        # A client that is killed: nobody says for long that it still waits.
        presence = part("guest-presence")
        waits = subprocess.Popen(
            [sys.executable, str(CLIENT), "wait"], env=env, cwd=tmp_path
        )
        presence.get_by_text("waiting for messages").wait_for(timeout=SHOWN)
        waits.kill()
        presence.get_by_text("not listening since").wait_for(timeout=12_000)

        presence.click()
        part("guest-leave").click()
        row.wait_for(state="hidden", timeout=SHOWN)
        # Another conversation takes the place of the one that is gone.
        page.get_by_text("Good morning").first.wait_for(timeout=SHOWN)
        assert link("who").returncode == 1

        page.goto(f"{server.url}/instances/graph_of_long_ago")
        page.get_by_text("This session is not running any more.").wait_for(
            timeout=SHOWN
        )
        page.goto(f"{server.url}/sessions/deleted-long-ago")
        part("saved-gone").wait_for(timeout=SHOWN)
        page.close()
    assert errors == []
