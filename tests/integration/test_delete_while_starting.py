"""Integration test for a user who presses Delete before a session has started.

Its creature takes long to start, as one whose server of tools does not answer. All goes
over HTTP as the page does it, with the creatures in this process and in their own.
"""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.studio.persistence.session_index import close_session_index
from tests.helpers.slow_start import SlowCreature
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(120)

DELETED = (409, "deleted")


@pytest.fixture(params=["same", "separate"])
def server(request, tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_NODE_PROCESS", request.param)
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"script": ["fine"]}), encoding="utf-8")
    monkeypatch.setenv("KT_TEST_LLM_SCRIPT", str(script))
    monkeypatch.chdir(tmp_path)
    set_service(None)
    yield lambda: TestClient(create_app())
    set_service(None)
    close_session_index()


def test_delete_ends_a_start(server, tmp_path):
    """a first start → a session that is opened again → the session of a Gems → a Gems
    in its first start → a Gems whose session is running → one that comes back."""
    snail = SlowCreature(tmp_path / "snail", "snail")
    others = ThreadPoolExecutor()

    def saved() -> list[str]:
        found = client.get("/api/sessions", params={"refresh": True}).json()
        return [row["name"] for row in found["sessions"]]

    def halfway(work):
        """``work``, once the creature that it starts is halfway."""
        going = others.submit(work)
        wait_until_sync(snail.is_halfway, what="the start of the creature")
        return going

    def start():
        body = {"config_path": str(snail.folder), "pwd": str(tmp_path)}
        return client.post("/api/sessions/active/creature", json=body)

    def delete(what: str) -> None:
        gone = client.delete(f"/api/{what}")
        assert gone.status_code == 200, gone.text

    def nothing_is_left() -> bool:
        files = [*(tmp_path / "sessions").glob("*.kohakutr")]
        return (files, saved(), client.get("/api/sessions/active").json()) == (
            [],
            [],
            [],
        )

    def told(answer) -> tuple[int, str]:
        said = answer.result(30)
        return said.status_code, "deleted" if "was deleted" in said.text else said.text

    def gem(name: str) -> None:
        made = client.post(
            "/api/gems", json={"name": name, "creature": str(snail.folder)}
        )
        assert made.status_code == 200, made.text

    with others, server() as client:
        starting = halfway(start)
        (name,) = saved()
        delete(f"sessions/{name}")
        assert told(starting) == DELETED and nothing_is_left()

        snail.let_go()
        session = start().json()["session_id"]
        (name,) = saved()
        delete(f"sessions/active/{session}")
        snail.hold()
        coming = halfway(lambda: client.post(f"/api/sessions/{name}/resume"))
        delete(f"sessions/{name}")
        assert told(coming) == DELETED and nothing_is_left()

        snail.hold()
        halfway(lambda: gem("Ruby"))
        (name,) = saved()
        delete(f"sessions/{name}")
        assert nothing_is_left()
        delete("gems/ruby")

        snail.hold()
        halfway(lambda: gem("Beryl"))
        delete("gems/beryl")
        assert nothing_is_left() and client.get("/api/gems").json() == []

        snail.let_go()
        gem("Opal")
        assert client.post("/api/gems/opal/open").status_code == 200
        (name,) = saved()
        delete(f"sessions/{name}")
        assert nothing_is_left()
        assert client.post("/api/gems/opal/open").status_code == 200
        (name,) = saved()

    others = ThreadPoolExecutor()
    snail.hold()
    with others, server() as client:
        halfway(lambda: client.post("/api/gems/opal/open"))
        delete("gems/opal")
        # Its session stays, and is one of the user's like every other.
        assert saved() == [name] and client.get("/api/sessions/active").json() == []
        delete(f"sessions/{name}")
        assert nothing_is_left()
