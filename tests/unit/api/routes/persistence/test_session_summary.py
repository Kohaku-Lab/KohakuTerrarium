"""The words of a session in the list: its title, its summary and what was said last."""

from contextlib import closing

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.persistence import summary_edit
from kohakuterrarium.api.routes.persistence.viewer.cluster_merge import merge_exchanges
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import get_session_index_default


def test_a_session_of_several_machines_is_told_by_the_part_asked_for():
    def part(user, **about):
        return {"exchanges": [{"user": user}] if user else [], **about}

    far = part("on the attic", summary="The whole", summary_source="llm")
    parts = [("far", far), ("near", part("here", summary=""))]
    told = merge_exchanges(parts, "near")
    assert told["exchanges"] == [{"user": "here"}]
    assert (told["summary"], told["summary_source"]) == ("The whole", "llm")
    silent = [("far", far), ("near", part(""))]
    assert merge_exchanges(silent, "near") == far


def test_an_empty_text_takes_the_own_words_away(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    with closing(SessionStore(tmp_path / "saved.kohakutr")) as store:
        store.init_meta("saved", "agent", "", str(tmp_path), ["main"])
    app = FastAPI()
    app.include_router(summary_edit.router)
    client, index = TestClient(app), get_session_index_default(tmp_path)
    for said, kept in ((" Importer \n perf ", "Importer perf"), ("", "")):
        assert client.put("/saved/title", json={"title": said}).json() == {
            "title": kept
        }
        told = client.put("/saved/summary/text", json={"text": said}).json()["summary"]
        assert told.get("text", "") == kept
        row = index.get("saved.kohakutr")
        assert (row["title"], row["summary"]) == (kept, kept)
