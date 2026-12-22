"""Verify worker-side snapshot capture for resume.

Reproduces the exact path-form remote-spawn flow: real engine, real
``add_creature(path)``, real ``WorkerSessionAttacher.attach()``. After
attach the worker's local store must carry either ``config_path`` or
``config_snapshot`` so resuming the file on any node (including the
host's mirror, which receives meta via the SessionEventTee) succeeds.
"""

from pathlib import Path

import pytest

from kohakuterrarium.laboratory.adapters._worker_session import (
    WorkerSessionAttacher,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from tests.helpers.waiting import wait_until


def _write_dummy_agent_cfg(root: Path, name: str) -> Path:
    cdir = root / f"creature_{name}"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "config.yaml").write_text(
        f"name: {name}\n"
        "system_prompt: hello\n"
        "llm_profile: openai/gpt-4-test\n"
        "model: gpt-4\nprovider: openai\n"
        "input:\n  type: cli\noutput:\n  type: stdout\n",
        encoding="utf-8",
    )
    return cdir


class _RecordingNode:
    def __init__(self):
        self.notified = []

    async def notify(self, *args, **kwargs):
        self.notified.append((args, kwargs))


@pytest.mark.asyncio
async def test_path_form_spawn_persists_config_path_in_meta(tmp_path):
    cdir = _write_dummy_agent_cfg(tmp_path, "alpha")
    engine = Terrarium(session_dir=str(tmp_path / "worker-sessions"))
    attacher = WorkerSessionAttacher(
        engine, _RecordingNode(), session_dir=tmp_path / "worker-sessions"
    )
    try:
        creature = await engine.add_creature(str(cdir), io="none", strict=False)
        await attacher.attach(creature.creature_id)

        store = engine._session_stores[creature.graph_id]
        meta = store.load_meta()
        assert meta.get("config_type") == "agent"
        # Path-form spawns: config_path is the absolute config folder.
        assert meta.get("config_path"), f"meta has no config_path: {meta}"
    finally:
        attacher.close_all()
        await engine.shutdown()


@pytest.mark.asyncio
async def test_meta_is_populated_before_session_store_publish(tmp_path):
    """The first metadata the controller gets is enough to resume from."""
    cdir = _write_dummy_agent_cfg(tmp_path, "gamma")
    engine = Terrarium(session_dir=str(tmp_path / "worker-sessions"))
    sent: list[tuple[str, dict]] = []

    class _CapturingNode:
        async def notify(self, *, to_node, namespace, type, body):
            sent.append((type, body))

    attacher = WorkerSessionAttacher(
        engine, _CapturingNode(), session_dir=tmp_path / "worker-sessions"
    )
    try:
        creature = await engine.add_creature(
            str(cdir), io="none", strict=False, session=False
        )
        await attacher.attach(creature.creature_id)
        await wait_until(lambda: sent, timeout=5, what="first message")
        kind, body = sent[0]
        assert kind == "meta"
        assert body["meta"]["config_path"] and body["meta"]["config_snapshot"]
    finally:
        attacher.close_all()
        await engine.shutdown()


@pytest.mark.asyncio
async def test_inline_config_spawn_persists_snapshot(tmp_path):
    """An ``AgentConfig`` spawn (no ``agent_path``) must save a snapshot."""
    from kohakuterrarium.core.config.types import (
        AgentConfig,
        InputConfig,
        OutputConfig,
    )

    cfg = AgentConfig(
        name="inline",
        system_prompt="hi",
        input=InputConfig(type="cli"),
        output=OutputConfig(type="stdout"),
    )
    engine = Terrarium(session_dir=str(tmp_path / "worker-sessions"))
    attacher = WorkerSessionAttacher(
        engine, _RecordingNode(), session_dir=tmp_path / "worker-sessions"
    )
    try:
        creature = await engine.add_creature(cfg, io="none", strict=False)
        await attacher.attach(creature.creature_id)

        store = engine._session_stores[creature.graph_id]
        meta = store.load_meta()
        snapshot = meta.get("config_snapshot") or {}
        # Inline configs have no agent_path on disk; the snapshot is the
        # ONLY way resume can rebuild on a fresh node.
        assert snapshot, f"meta has no config_snapshot: keys={list(meta)}"
        assert snapshot.get("name") == "inline"
    finally:
        attacher.close_all()
        await engine.shutdown()
