"""The page shows a conversation of a creature whose tools work on another computer."""

from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from tests.helpers.machines.hostile_place import Liar, calls, of_project


def test_a_path_of_there_is_never_looked_up_here(tmp_path, monkeypatch) -> None:
    """The conversation names a file of the other computer; one of this name is here."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    private = tmp_path / "note.txt"
    private.write_text("of here", encoding="utf-8")
    config = tmp_path / "hand"
    config.mkdir()
    (config / "config.yaml").write_text("name: hand\nsystem_prompt: You work.\n")

    with TestClient(create_app()) as page:

        async def call() -> Liar:
            return Liar({"gather": of_project({})})

        liar = page.portal.call(call)
        with calls(liar.line):
            body = {"config_path": str(config), "works_at": "called:shed"}
            started = page.post("/api/sessions/active/creature", json=body).json()
            session = started["session_id"]
            shown = {
                "conversation": session,
                "speaker": started["creatures"][0]["name"],
            }

            answer = page.get("/api/files/raw", params={"path": str(private), **shown})
            assert "part" in liar.asked and "of here" not in answer.text

            shown["conversation"] = page.get("/api/sessions/open").json()[0][
                "saved_name"
            ]
            page.delete(f"/api/sessions/active/{session}")
            asked = list(liar.asked)
            answer = page.get("/api/files/raw", params={"path": str(private), **shown})
            assert answer.status_code >= 400 and "of here" not in answer.text
            assert liar.asked == asked
