"""The list of saved sessions and deleting one of them."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.persistence import saved as saved_mod
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.recently_deleted import days


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(saved_mod.router, prefix="/saved")
    return app


def test_the_list_says_which_folders_are_gone_and_has_bounds(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    folders = {"here": tmp_path, "gone": tmp_path / "gone", "none": "", "far": "/w"}
    for name, pwd in folders.items():
        store = SessionStore(tmp_path / f"{name}.kohakutr")
        store.init_meta(name, "agent", "", str(pwd), ["ann"])
        if name == "far":
            store.meta["on_node"] = "w1"
        store.close(update_status=False)
    client = TestClient(_app())
    listed = client.get("/saved", params={"limit": 10_000_000}).json()
    assert listed["limit"] == saved_mod.MAX_LIST_LIMIT
    # The disk of another machine is not looked at from here.
    known = {row["name"]: row.get("pwd_exists", "?") for row in listed["sessions"]}
    assert known == {"here": True, "gone": False, "none": True, "far": "?"}
    least = client.get("/saved", params={"limit": 0, "offset": -5}).json()
    assert (least["limit"], least["offset"], len(least["sessions"])) == (1, 0, 1)


@pytest.mark.parametrize("asked", [False, True])
def test_delete_success(monkeypatch, tmp_path, asked):
    """At once: its pictures and other files go only when the request says so."""
    monkeypatch.setattr(days, "DEFAULT_DAYS", 0)
    client, picture = _saved_with_picture(monkeypatch, tmp_path)
    about = client.get("/saved/foo/deletion")
    assert about.json() == {
        "files": 3,
        "bytes": 11,
        "shown_elsewhere": False,
        "pearls": 2,
        "joined": [],
        "desks": 0,
        "node": "",
        "node_away": False,
        "days": 0,
        "frees": 0,
    }
    resp = client.delete("/saved/foo" + ("?artifacts=true" if asked else ""))
    assert resp.status_code == 200
    body = resp.json()
    assert "foo.kohakutr" in body["files"]
    assert body["artifacts"] == ("deleted" if asked else "kept")
    assert (body["node"], body["node_waits"]) == ("", False)
    assert picture.exists() is (not asked)


def _saved_with_picture(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    store = SessionStore(str(tmp_path / "foo.kohakutr"))
    store.init_meta("foo", "agent", "/p", "/w", ["ann"])
    picture = store.write_artifact("generated_images/a.png", b"png")
    for kind in ("doc", "code"):
        store.write_artifact(f"pearls/{kind}s/a.txt", b"text")
        pearl = new_version(
            f"p-{kind}", kind, "A", f"pearls/{kind}s/a.txt", media_type="text/plain"
        )
        store.append_event("ann", "pearl_version", pearl, turn_index=1)
    store.close()
    return TestClient(_app()), picture
