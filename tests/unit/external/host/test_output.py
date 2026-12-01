"""``external/host/output.py``: harness sinks feed the router and the session."""

import pytest

from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build, events_of

PNG = "data:image/png;base64,iVBORw0KGgo="


class Plain(ScriptedExternalCreature):
    interfaces = frozenset({"converse"})


class TestText:
    async def test_text_streams_to_outputs_and_the_session(self, store):
        creature, _ = build(turns=[[("text", "hel"), ("text", "lo")]])
        creature.attach_session_store(store)
        async with creature:
            result = await creature.run("x")
        assert result.text == "hello"
        types = [e["type"] for e in events_of(store)]
        assert "user_input" in types and "processing_end" in types
        text = "".join(
            e.get("content", "") for e in events_of(store) if e["type"] == "text_chunk"
        )
        assert text == "hello"


class TestThoughts:
    async def test_thoughts_flush_as_one_reasoning_record_before_text(self, store):
        creature, out = build(
            turns=[[("thought", "let me "), ("thought", "think"), ("text", "ok")]]
        )
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        [reasoning] = out.of("assistant_reasoning")
        assert reasoning["reasoning_content"] == "let me think"
        order = [e["type"] for e in events_of(store)]
        assert order.index("assistant_reasoning") < order.index("text_chunk")
        recorded = [e for e in events_of(store) if e["type"] == "assistant_reasoning"]
        assert recorded[0]["reasoning_content"] == "let me think"

    async def test_undeclared_thoughts_are_dropped(self):
        creature, out = build(Plain, turns=[[("thought", "secret"), ("text", "ok")]])
        async with creature:
            await creature.run("x")
        assert out.of("assistant_reasoning") == []


class TestActivity:
    async def test_builtin_tool_activity_is_recorded_like_a_kt_tool(self, store):
        creature, out = build(turns=[[("builtin", "bash", {"command": "ls"}, "a b")]])
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        [start] = out.of("tool_start")
        [done] = out.of("tool_done")
        assert start["tool_name"] == "bash" and start["args"] == {"command": "ls"}
        assert done["job_id"] == start["job_id"] and done["output"] == "a b"
        events = events_of(store)
        [call] = [e for e in events if e["type"] == "tool_call"]
        [result] = [e for e in events if e["type"] == "tool_result"]
        assert call["name"] == "bash" and result["output"] == "a b"

    async def test_tool_error_and_update(self):
        async def step(creature, inputs):
            host = creature.host
            await host.emit_activity("tool_start", {"id": "1", "name": "web"})
            await host.emit_activity(
                "tool_update", {"id": "1", "name": "web", "detail": "50%"}
            )
            await host.emit_activity(
                "tool_error", {"id": "1", "name": "web", "error": "404"}
            )

        creature, out = build(turns=[[step]])
        async with creature:
            await creature.run("x")
        [update] = out.of("tool_update")
        [error] = out.of("tool_error")
        assert update["detail"] == "50%"
        assert error["error"] == "404" and error["final_state"] == "error"

    async def test_unknown_activity_kind_fails_the_turn(self):
        async def step(creature, inputs):
            await creature.host.emit_activity("token_usage", {})

        creature, out = build(turns=[[step]])
        async with creature:
            with pytest.raises(Exception, match="Unknown external activity"):
                await creature.run("x")

    async def test_undeclared_activity_and_compaction_are_dropped(self):
        async def step(creature, inputs):
            await creature.host.emit_activity("tool_start", {"id": "1", "name": "x"})
            await creature.host.emit_activity("compact_done", {"detail": "c"})

        creature, out = build(Plain, turns=[[step]])
        async with creature:
            await creature.run("x")
        assert out.of("tool_start") == [] and out.of("harness_compact_done") == []

    async def test_compaction_reports_show_when_declared(self):
        async def step(creature, inputs):
            await creature.host.emit_activity("compact_done", {"detail": "shrunk"})

        creature, out = build(turns=[[step]])
        async with creature:
            await creature.run("x")
        assert out.of("harness_compact_done") == [{"detail": "shrunk"}]


class TestUsage:
    async def test_usage_updates_tokens_and_context_size(self, store):
        creature, out = build(
            turns=[
                [
                    (
                        "usage",
                        {
                            "context_used": 900,
                            "completion_tokens": 20,
                            "context_size": 4000,
                        },
                    )
                ]
            ]
        )
        creature.attach_session_store(store)
        async with creature:
            result = await creature.run("x")
        [usage] = out.of("token_usage")
        assert usage["prompt_tokens"] == 900 and usage["context_tokens"] == 900
        assert usage["total_tokens"] == 920
        info = out.of("session_info")[-1]
        assert info["max_context"] == 4000
        assert result.usage["prompt_tokens"] == 900
        assert any(e["type"] == "token_usage" for e in events_of(store))

    async def test_undeclared_usage_is_dropped(self):
        creature, out = build(Plain, turns=[[("usage", {"prompt_tokens": 5})]])
        async with creature:
            result = await creature.run("x")
        assert out.of("token_usage") == [] and result.usage is None


class TestImages:
    async def test_declared_images_reach_the_session(self, store):
        creature, _ = build(turns=[[("image", PNG)]])
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        assert any(
            e["type"] == "assistant_image" and e.get("url") == PNG
            for e in events_of(store)
        )

    async def test_undeclared_images_are_dropped(self, store):
        creature, _ = build(Plain, turns=[[("image", PNG)]])
        creature.attach_session_store(store)
        async with creature:
            await creature.run("x")
        assert not any(e["type"] == "assistant_image" for e in events_of(store))
