"""E2E: a test that fails says which requests of its server wait, and what its pages show.

Without it a red of another computer shows a page that waits, and nobody learns for what.
"""

import threading
import time
from contextlib import suppress

import httpx

from tests.e2e import _words
from tests.e2e._kt import Kt
from tests.helpers.waiting import wait_until_sync

SLOW = {"response": "Slowly.", "delay_per_chunk": 30}


def test_a_request_that_waits_is_named_and_nothing_secret_is(tmp_path):
    creature = tmp_path / "moss"
    creature.mkdir()
    (creature / "config.yaml").write_text("name: moss\nsystem_prompt: You help.\n")
    kt = Kt(tmp_path / "home", [SLOW])
    with kt.serve() as server:
        body = {"config_path": str(creature), "pwd": str(kt.work)}
        made = server.post("/api/sessions/active/creature", body)
        there = f"/api/sessions/active/{made['session_id']}/creatures"
        [moss] = server.get(there)
        one = f"/api/sessions/{made['session_id']}/creatures/{moss['creature_id']}"
        chat = f"{one}/chat?token=aB3dE6gH9kL2mN5pQ8sT1vW4"

        def ask() -> None:
            with suppress(httpx.HTTPError):
                server.http.post(chat, json={"message": "my-words"})

        asking = threading.Thread(target=ask, daemon=True)
        asking.start()
        wait_until_sync(
            lambda: server.get(there)[0]["is_processing"], what="the turn to begin"
        )
        time.sleep(1)
        with open(server.log, "a", encoding="utf-8") as log:
            log.write(f"\nGET {chat} code: abcd-efgh-ijkl\nthe last line\n")
        said = dict(_words.last_words())
        server.kill()
        asking.join(20)
    [asked] = [
        text for title, text in said.items() if title.startswith("open requests")
    ]
    [line] = [one for one in asked.splitlines() if " POST " in one]
    assert "/{creature_id}/chat" in line and float(line.split()[0]) >= 1
    assert " in " in asked, "the lines of KT it waits in"
    [log] = [text for title, text in said.items() if title.startswith("end of")]
    assert log.rstrip().endswith("the last line")
    for hidden in ("aB3dE6gH9kL2mN5pQ8sT1vW4", "my-words", "abcd-efgh"):
        assert hidden not in asked + log


def test_a_page_is_told_as_it_was_before_its_server_ended(
    tmp_path, browser, monkeypatch
):
    monkeypatch.setenv(_words.PICTURES, str(tmp_path / "pages"))
    page = browser.new_page()
    page.set_content("<p>It waits for tea.</p><p>code: abcd-efgh-ijkl</p>")
    kt = Kt(tmp_path / "home", [])
    with suppress(LookupError), kt.serve():
        raise LookupError
    page.set_content("<p>Nobody answers.</p>")
    [shown] = [
        text for title, text in _words.last_words() if title.startswith("page 1 of 1")
    ]
    assert "It waits for tea." in shown and "abcd-efgh" not in shown
    assert len(list((tmp_path / "pages").glob("*.png"))) == 1
