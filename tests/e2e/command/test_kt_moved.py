"""A person takes everything KT keeps to another home folder and goes on there."""

import json
from pathlib import Path

import pytest

from tests.e2e._kt import Kt
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.waiting import wait_until_sync

pytestmark = pytest.mark.timeout(300)


def _creature(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True)
    config = {
        "name": name,
        "system_prompt": "You help.",
        "tools": ["read", "memory"],
        "input": {"type": "none"},
        "output": {"type": "none"},
    }
    (folder / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
    return folder


def _package(folder: Path) -> Path:
    _creature(folder / "creatures" / "helper", "helper")
    offers = {"name": "helper", "path": "creatures/helper"}
    manifest = {"name": "tools", "version": "1.0.0", "creatures": [offers]}
    (folder / "kohaku.yaml").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def _open_sessions(server) -> dict[str, dict]:
    """The sessions that run, by the name of their first creature."""
    rows = server.http.get("/api/sessions/open", params={"running": True}).json()
    return {row["creatures"][0]["name"]: row for row in rows if row["creatures"]}


def test_sessions_projects_packages_memory_and_gems_go_along(tmp_path):
    """alice works in a project, with a kept note, a linked package and a Gems → her
    home folder becomes bob's: what ran runs, in bob's folders, with the note → the Gems
    wakes in the session it had → the project and the package go elsewhere: KT says what
    is missing → told where they are, it finds them, and the note of the project."""
    kt = Kt(tmp_path / "alice", None)
    shop, linked = kt.home / "code" / "shop", _package(kt.home / "dev" / "tools")
    shop.mkdir(parents=True)
    clerk = _creature(kt.home / "creatures" / "clerk", "clerk")
    assert kt.run("install", str(linked), "-e").returncode == 0
    port = None

    with fake_model_server() as model:
        provider = {
            "name": "acme",
            "backend_type": "openai",
            "base_url": model.base_url,
        }
        profile = {"name": "think", "model": "acme-think", "provider": "acme"}
        with kt.serve() as server:
            port = server.port
            server.post("/api/settings/backends", provider)
            server.post("/api/settings/keys", {"provider": "acme", "key": "k"})
            server.post("/api/settings/profiles", {**profile, "max_context": 128000})
            assert kt.run("model", "default", "acme/think").returncode == 0
            server.post("/api/projects", {"path": str(shop), "name": "The shop"})
            made = server.post(
                "/api/sessions/active/agents",
                {"config_path": str(clerk), "pwd": str(shop), "name": "ann"},
            )
            note = {"action": "write", "name": "colour", "where": "kept"}
            note["content"] = "The door is ultramarine."
            model.script.append(Answer(call=("memory", note)))
            at = f"/api/sessions/{made['session_id']}/creatures/{made['agent_id']}/chat"
            server.post(at, {"message": "The door is ultramarine."})
            gem = server.post(
                "/api/gems",
                {"name": "Ruby", "creature": str(clerk), "looks_after": [str(shop)]},
            )
            diary = f"/api/gems/{gem['id']}/diary"
            wait_until_sync(
                lambda: server.http.get(diary).json()["entries"],
                what="the first wake-up",
                timeout=60,
            )
            before = {row["name"] for row in _saved(server)}

        kt.move(tmp_path / "bob")
        shop, linked = kt.home / "code" / "shop", kt.home / "dev" / "tools"
        with kt.serve(port=port) as server:
            wait_until_sync(
                lambda: "ann" in _open_sessions(server), what="ann", timeout=60
            )
            ann = _open_sessions(server)["ann"]
            assert ann["pwd"] == str(shop)
            assert _projects(server) == {"The shop": (str(shop), True)}
            said = _ask(server, model, ann, "What colour is the door?")
            assert f"Working folder: {shop.as_posix()}." in said
            assert "ultramarine" in said

            entries = len(server.http.get(diary).json()["entries"])
            assert server.http.post(f"/api/gems/{gem['id']}/wake", json={}).is_success
            wait_until_sync(
                lambda: len(server.http.get(diary).json()["entries"]) > entries,
                what="a wake-up at the new place",
                timeout=60,
            )
            now = server.http.get(f"/api/gems/{gem['id']}").json()
            assert (now["error"], now["looks_after"]) == ("", [str(shop)])
            assert {row["name"] for row in _saved(server)} == before
            assert _packages(server) == {"tools": (str(linked), False)}

            far = tmp_path / "far"
            far.mkdir()
            linked.rename(far / "tools")
            shop.rename(far / "shop")
            ((_, is_missing),) = _packages(server).values()
            assert is_missing
            assert _projects(server) == {"The shop": (str(shop), False)}
            for name, old in (("tools", linked), ("shop", shop)):
                told = kt.run("config", "moved", str(old), str(far / name))
                assert told.returncode == 0, told.stdout
            assert _packages(server) == {"tools": (str(far / "tools"), False)}
            assert _projects(server) == {"The shop": (str(far / "shop"), True)}
            again = server.post(
                "/api/sessions/active/agents",
                {
                    "config_path": str(kt.home / "creatures" / "clerk"),
                    "pwd": str(far / "shop"),
                    "name": "eve",
                },
            )
            eve = {"runtime_id": again["session_id"], "creatures": [{"name": "eve"}]}
            said = _ask(server, model, eve, "Which door?")
            assert "ultramarine" in said
            assert (tmp_path / "alice").as_posix() not in said.replace("\\\\", "/")


def _saved(server) -> list[dict]:
    return server.get("/api/sessions", refresh=True)["sessions"]


def _projects(server) -> dict[str, tuple[str, bool]]:
    found = server.http.get("/api/projects").json()["projects"]
    return {one["name"]: (one["path"], one["exists"]) for one in found}


def _packages(server) -> dict[str, tuple[str, bool]]:
    asked = {"with_missing": True}
    found = server.http.get("/api/studio/packages", params=asked).json()
    return {one["name"]: (one["path"], bool(one.get("missing"))) for one in found}


def _ask(server, model, session: dict, text: str) -> str:
    """Everything the model was sent for ``text``."""
    creature = session["creatures"][0]["name"]
    at = f"/api/sessions/{session['runtime_id']}/creatures/{creature}/chat"
    server.post(at, {"message": text})
    sent = [json.dumps(body, ensure_ascii=False) for body in model.chats]
    return next(body for body in reversed(sent) if text in body)
