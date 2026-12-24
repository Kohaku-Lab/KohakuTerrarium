"""What a script gets from the parts of a Studio over a real engine."""

import pytest

from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.studio import Studio
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


@pytest.fixture
async def studio_engine():
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice", responses=["hello-from-alice"])
        .with_creature("bob")
        .build()
    )
    try:
        yield Studio(engine=engine), engine
    finally:
        await engine.shutdown()


async def test_a_script_works_with_running_creatures(studio_engine):
    studio, engine = studio_engine
    alice = engine.get_creature("alice")
    sink = await studio.sessions.wire_output_sink("alice", OutputRecorder())
    # The answer comes by ``async for`` with no ``await`` before it.
    parts = [
        part async for part in studio.sessions.chat.chat(alice.graph_id, "alice", "hi")
    ]
    assert "".join(parts) == "hello-from-alice"
    assert await studio.sessions.unwire_output_sink("alice", sink) is True
    assert await studio.sessions.unwire_output_sink("alice", sink) is False

    joined = await studio.sessions.connect("alice", "bob", channel="link")
    assert joined["channel"] == "link" and "link" in alice.send_channels
    assert "link" in (await studio.sessions.disconnect("alice", "bob"))["channels"]


def test_a_script_writes_and_removes_a_module(tmp_path):
    studio, workspace = Studio(), LocalWorkspace(tmp_path)
    modules, kinds = studio.editors.modules, workspace.module_kind_dir("tools")
    path = modules.scaffold(kinds, "tools", "mytool", None)
    modules.save_doc(path, "## how to use mytool")
    assert studio.catalog.modules.get(workspace, "tools", "mytool")["name"] == "mytool"
    doc = studio.catalog.modules.doc(workspace, "tools", "mytool")
    assert doc["exists"] and "how to use mytool" in doc["content"]
    source = {"mode": "raw", "raw_source": "# edited\n"}
    saved = modules.save(
        "tools", "mytool", source, existing_path=path, fallback_path=path
    )
    assert saved.read_text(encoding="utf-8") == "# edited\n"
    modules.delete("tools", "mytool", path)
    assert not path.exists()


def test_a_script_sets_the_model_and_the_mcp_servers():
    identity = Studio().identity
    identity.llm.save_profile("mine", "gpt-4o", "openai")
    identity.llm.set_default("mine")
    assert identity.llm.get_default() == "mine"
    identity.mcp.upsert({"name": "old"})
    identity.mcp.save_all([{"name": "one"}, {"name": "two"}])
    assert {row["name"] for row in identity.mcp.list()} == {"one", "two"}
