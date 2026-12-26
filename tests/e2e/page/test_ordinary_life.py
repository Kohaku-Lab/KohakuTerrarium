"""E2E journey: the power goes while a creature writes, and at the next start the drive
with the sessions is not connected yet.

The page says which session waits and why. Once the drive is there the session comes back
by itself, with everything that was said, and the creature goes on.
"""

import os
from pathlib import Path

import pytest

from tests.e2e._kt import Kt, wait_until_free
from tests.helpers.waiting import not_in_use, wait_until_sync

pytestmark = pytest.mark.timeout(240)

STORY = [f"line {n} of the story. " for n in range(400)]


def _history(server, place) -> str:
    path = f"/api/sessions/{place[0]}/creatures/{place[1]}/history"
    answer = server.http.get(path, params={"stream": "snapshot"})
    return answer.text if answer.status_code == 200 else ""


def test_a_session_waits_for_its_drive(tmp_path):
    kt = Kt(
        tmp_path / "home",
        [{"response": "".join(STORY), "delay_per_chunk": 0.02}, *["Noted."] * 10],
    )
    folder = kt.home / "writer"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: writer\nsystem_prompt: You help.\ntool_format: bracket\n",
        encoding="utf-8",
    )
    sessions = Path(kt.env["KT_SESSION_DIR"])

    def type_to(server, place, text: str) -> None:
        path = f"/api/sessions/{place[0]}/creatures/{place[1]}/input"
        answer = server.http.post(path, json={"content": text, "event_id": text})
        assert answer.status_code == 200, answer.text + server.said()[-1500:]

    with kt.serve("--dev") as server:
        body = {"config_path": str(folder), "pwd": str(kt.work)}
        made = server.post("/api/sessions/active/creature", body)
        place = made["session_id"], made["creatures"][0]["creature_id"]
        type_to(server, place, "Tell me a story")
        wait_until_sync(
            lambda: STORY[3] in _history(server, place), what="some of the story"
        )
        assert STORY[-1] not in _history(server, place), "it was done too early"
    # Leaving the block ended it at once.
    (file,) = kt.sessions(".kohakutr")
    wait_until_free(file)
    away = sessions.with_name("not connected")
    move = not_in_use(lambda: sessions.rename(away))
    wait_until_sync(move, what="the folder to be free", timeout=30)

    with kt.serve("--dev", port=server.port) as server:

        def rows():
            return server.get("/api/sessions/restore-state")["rows"]

        def waits() -> bool:
            return any(row["failed"] for row in rows())

        wait_until_sync(waits, what="the reason", timeout=60)
        [row] = rows()
        assert file.name in row["failed"] and "drive" in row["failed"]

        sessions.mkdir(exist_ok=True)
        for name in sorted(os.listdir(away), reverse=True):
            # The session last, so that it never is there without what is beside it.
            if not name.startswith(".kt-"):
                (away / name).rename(sessions / name)
        wait_until_sync(
            lambda: [r["restored_this_boot"] for r in rows()] == [True],
            what="the session",
            timeout=60,
        )
        # The server hears a moment later what the process of the sessions brought back.
        wait_until_sync(lambda: _history(server, place), what="its history")
        told = _history(server, place)
        assert "Tell me a story" in told and STORY[0] in told and STORY[3] in told
        assert STORY[-1] not in told, "nobody asked it to go on"
        type_to(server, place, "Are you there?")
        # The model of this server begins its answers anew, with the story.
        wait_until_sync(
            lambda: STORY[3] in _history(server, place).partition("Are you there?")[2],
            what="an answer",
        )
