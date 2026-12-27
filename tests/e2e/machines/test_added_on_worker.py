"""Creatures are added to and removed from a session that runs on a worker."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.testing.llm import ScriptEntry
from tests.e2e.machines._lab_harness import (
    OP_TIMEOUT,
    RealLabHost,
    RealLabWorker,
    install_scripted_llm,
)

pytestmark = pytest.mark.timeout(180)


def _write_cfg(root: Path, name: str) -> Path:
    cdir = root / f"creature_{name}"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "config.yaml").write_text(
        f"name: {name}\n"
        f"system_prompt: 'You are {name}.'\n"
        "model: gpt-4\n"
        "provider: openai\n"
        "input:\n  type: cli\n"
        "output:\n  type: stdout\n",
        encoding="utf-8",
    )
    return cdir


class TestApiLocalRemoteAudit:
    """The routes that change a session's creatures, for a session on a worker."""

    async def test_a_creature_is_added_to_a_session_on_a_worker(
        self, tmp_path, monkeypatch
    ):
        """A creature added to a session on a worker runs there, in the same graph."""
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
        install_scripted_llm(monkeypatch, script=[ScriptEntry(response="ack")])
        cfg_a = _write_cfg(tmp_path, "alpha")
        cfg_b = _write_cfg(tmp_path, "bravo")

        async with RealLabHost(tmp_path) as host:
            async with RealLabWorker("w1", host.lab_ws_url, tmp_path / "w1") as worker:
                await asyncio.sleep(0.3)

                # Spawn alpha on w1 to get a remote-hosted session id.
                spawn = await host.http.post(
                    "/api/sessions/active/creature",
                    json={
                        "config_path": str(cfg_a),
                        "on_node": "w1",
                        "pwd": str(tmp_path),
                    },
                )
                assert spawn.status_code == 200, spawn.text
                sid = spawn.json()["session_id"]

                # Hot-plug another creature into that remote session.
                # The route accepts a ``CreatureAdd`` body — fields
                # match the schemas.CreatureAdd contract used by the
                # frontend graph editor.
                resp = await host.http.post(
                    f"/api/sessions/active/{sid}/creatures",
                    json={
                        "name": "scout",
                        "config_path": str(cfg_b / "config.yaml"),
                        "listen_channels": [],
                        "send_channels": [],
                    },
                    timeout=OP_TIMEOUT,
                )
                assert resp.status_code == 200, resp.text
                added = worker.engine.get_creature(resp.json()["creature_id"])
                assert added.name == "scout"
                assert Path(added.agent.executor.working_folder) == tmp_path
                assert added.is_running
                # Nothing connects it, and a change elsewhere leaves it in the session.
                channels = f"/api/sessions/topology/{sid}/channels"
                for change in (
                    host.http.post(channels, json={"name": "news"}),
                    host.http.delete(f"{channels}/news"),
                ):
                    changed = await change
                    assert changed.status_code == 200, changed.text
                assert added.graph_id == sid

    async def test_a_creature_is_removed_from_a_session_on_a_worker(
        self, tmp_path, monkeypatch
    ):
        """Remove only the requested remote session's own creature."""
        monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
        install_scripted_llm(monkeypatch, script=[ScriptEntry(response="ack")])
        cfg_a = _write_cfg(tmp_path, "alpha")
        cfg_b = _write_cfg(tmp_path, "bravo")

        async with RealLabHost(tmp_path) as host:
            async with RealLabWorker("w1", host.lab_ws_url, tmp_path / "w1") as worker:
                await asyncio.sleep(0.3)

                spawn = await host.http.post(
                    "/api/sessions/active/creature",
                    json={"config_path": str(cfg_a), "on_node": "w1"},
                )
                assert spawn.status_code == 200, spawn.text
                payload = spawn.json()
                sid = payload["session_id"]
                cid = payload["creatures"][0]["creature_id"]

                foreign = await host.http.post(
                    "/api/sessions/active/creature",
                    json={"config_path": str(cfg_b), "on_node": "w1"},
                )
                assert foreign.status_code == 200, foreign.text
                foreign_payload = foreign.json()
                foreign_sid = foreign_payload["session_id"]
                foreign_cid = foreign_payload["creatures"][0]["creature_id"]
                rejected = await host.http.delete(
                    f"/api/sessions/active/{sid}/creatures/{foreign_cid}",
                    timeout=OP_TIMEOUT,
                )
                assert rejected.status_code == 404, rejected.text
                for graph_id, creature_id in ((sid, cid), (foreign_sid, foreign_cid)):
                    creature = worker.engine.get_creature(creature_id)
                    assert creature.graph_id == graph_id
                    assert creature.is_running

                resp = await host.http.delete(
                    f"/api/sessions/active/{sid}/creatures/{cid}",
                    timeout=OP_TIMEOUT,
                )
                assert resp.status_code == 200, resp.text
                assert resp.json() == {"status": "removed", "waiting": [], "copies": []}
                with pytest.raises(KeyError):
                    worker.engine.get_creature(cid)
                survivor = worker.engine.get_creature(foreign_cid)
                assert survivor.graph_id == foreign_sid
                assert survivor.is_running
