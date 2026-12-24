"""Unit tests for :mod:`kohakuterrarium.core.controller.controller`."""

import asyncio
import base64
import copy
import types
from pathlib import Path

import pytest

from kohakuterrarium.core.controller import controller as controller_module
from kohakuterrarium.core.controller.controller import (
    Controller,
    ControllerConfig,
)
from kohakuterrarium.errors import (
    InvalidRequestError,
    LLMError,
    ResponseStreamError,
    UnusableResponseError,
)
from kohakuterrarium.core.conversation.elide import (
    ELISION_MARKER,
    TOOL_FEEDBACK_KIND,
)
from kohakuterrarium.core.events import (
    TriggerEvent,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.parsing.events import (
    TextEvent,
)
from kohakuterrarium.testing.agent import TestAgentBuilder
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.file.guard import PathBoundaryGuard

# ── ControllerConfig / ControllerContext ─────────────────────────


class TestControllerConfig:

    def test_native_schema_respects_tool_doc_mode(self):
        registry = Registry()
        registry.register_subagent(
            "explore", types.SimpleNamespace(description="finds")
        )
        controller = Controller(
            ScriptedLLM([]),
            ControllerConfig(
                tool_format="native",
                tool_doc_mode="brief",
            ),
            registry=registry,
        )
        schemas = controller._get_native_tool_schemas()
        # Sub-agents keep their one-clause task hint in every mode; without it
        # the parameter carries no guidance at all.
        task_description = schemas[0].parameters["properties"]["task"]["description"]
        assert task_description == "Complete, self-contained task description."
        assert "context-isolated" not in task_description


# ── End-to-end via TestAgentBuilder ──────────────────────────────


class TestStaleToolResultElision:
    async def test_prior_round_results_kept_even_when_window_is_full(self):
        # Elision moved out of the controller into the compact step: the
        # controller must never stub tool results on its own, even when the
        # window is crowded, so models keep full freedom to reference what
        # they read between compactions.
        env = TestAgentBuilder().with_llm_script(["r1", "r2"]).build()
        big = "X" * 2000
        # Simulate a crowded context window (78% of the 256k budget).
        env.controller._last_usage = {"prompt_tokens": 200_000}
        await env.controller.push_event(
            create_tool_complete_event("job1", "round1 output " + big)
        )
        async for _ in env.controller.run_once():
            pass
        await env.controller.push_event(
            create_tool_complete_event("job2", "round2 output " + big)
        )
        async for _ in env.controller.run_once():
            pass

        feedback = [
            m
            for m in env.controller.conversation.get_messages()
            if (m.metadata or {}).get("kind") == TOOL_FEEDBACK_KIND
        ]
        assert len(feedback) == 2
        assert big in feedback[0].content
        assert ELISION_MARKER not in feedback[0].content
        assert big in feedback[1].content

    async def test_prior_round_results_kept_when_context_is_spacious(self):
        env = TestAgentBuilder().with_llm_script(["r1", "r2"]).build()
        big = "X" * 2000
        # No usage recorded: the window is not crowded, so stale rounds
        # stay verbatim and the controller can reference what it read
        # without re-running tools.
        await env.controller.push_event(
            create_tool_complete_event("job1", "round1 output " + big)
        )
        async for _ in env.controller.run_once():
            pass
        await env.controller.push_event(
            create_tool_complete_event("job2", "round2 output " + big)
        )
        async for _ in env.controller.run_once():
            pass

        feedback = [
            m
            for m in env.controller.conversation.get_messages()
            if (m.metadata or {}).get("kind") == TOOL_FEEDBACK_KIND
        ]
        assert len(feedback) == 2
        assert big in feedback[0].content
        assert ELISION_MARKER not in feedback[0].content
        assert big in feedback[1].content

    async def test_elide_disabled_by_config(self):
        env = TestAgentBuilder().with_llm_script(["r1", "r2"]).build()
        env.controller.config.elide_tool_results = False
        env.controller._last_usage = {"prompt_tokens": 200_000}
        big = "X" * 2000
        await env.controller.push_event(
            create_tool_complete_event("job1", "round1 output " + big)
        )
        async for _ in env.controller.run_once():
            pass
        await env.controller.push_event(
            create_tool_complete_event("job2", "round2 output " + big)
        )
        async for _ in env.controller.run_once():
            pass

        feedback = [
            m
            for m in env.controller.conversation.get_messages()
            if (m.metadata or {}).get("kind") == TOOL_FEEDBACK_KIND
        ]
        assert big in feedback[0].content
        assert ELISION_MARKER not in feedback[0].content

    @pytest.mark.parametrize("mixed", [False, True])
    async def test_batched_completion_metadata_from_controller(self, mixed):
        env = TestAgentBuilder().with_llm_script(["ack"]).build()
        env.controller.push_event_sync(create_tool_complete_event("job1", "first"))
        env.controller.push_event_sync(create_tool_complete_event("job2", "second"))
        if mixed:
            env.controller.push_event_sync(create_user_input_event("follow up"))
        async for _ in env.controller.run_once():
            pass
        messages = [
            m for m in env.controller.conversation.get_messages() if m.role == "user"
        ]
        assert messages[0].content == (
            "[Tool job1 completed]\nfirst\n\n[Tool job2 completed]\nsecond"
        )
        assert messages[0].metadata == {
            **({"origin_known": False} if mixed else {}),
            "kind": TOOL_FEEDBACK_KIND,
            "job_ids": ["job1", "job2"],
            "tool_result_phase": "final",
        }
        assert [(m.content, m.metadata) for m in messages[1:]] == (
            [("follow up", {})] if mixed else []
        )

    async def test_real_user_input_is_never_tagged_or_elided(self):
        env = TestAgentBuilder().with_llm_script(["r1", "r2"]).build()
        long_input = "important spec " + "s" * 2000
        await env.inject(long_input)
        await env.inject("follow-up")
        msgs = env.controller.conversation.get_messages()
        user_msgs = [m for m in msgs if m.role == "user"]
        assert all(
            (m.metadata or {}).get("kind") != TOOL_FEEDBACK_KIND for m in user_msgs
        )
        assert any("s" * 2000 in (m.content or "") for m in user_msgs)


# ── error recovery ───────────────────────────────────────────────


class TestErrorRecovery:

    async def test_llm_exception_propagates_event_state(self):
        """When the LLM raises, the controller should not deadlock."""

        class _BadLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                if self.call_count == 0:
                    self.call_count += 1
                    raise RuntimeError("api error")
                async for chunk in super().chat(messages, **kwargs):
                    yield chunk

        bad = _BadLLM(["recovered"])
        env = TestAgentBuilder().with_llm(bad).build()
        await env.controller.push_event(create_user_input_event("hi"))
        with pytest.raises(RuntimeError, match="api error"):
            async for _ in env.controller.run_once():
                pass

    @pytest.mark.parametrize("tool_format", ["native", "bracket", "xml"])
    async def test_partial_response_is_retained_for_next_turn(self, tool_format):
        class _InterruptedLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                if self.call_count == 0:
                    self.call_count += 1
                    self.call_log.append(self._normalize_messages(messages))
                    self.last_usage = {}
                    yield "partial answer"
                    raise ResponseStreamError()
                async for chunk in super().chat(messages, **kwargs):
                    yield chunk

        llm = _InterruptedLLM(["continued answer"])
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = tool_format
        env.controller._last_usage = {"prompt_tokens": 100}
        await env.controller.push_event(create_user_input_event("first request"))
        events = []
        with pytest.raises(ResponseStreamError):
            async for event in env.controller.run_once():
                events.append(event)

        assert (
            "".join(event.text for event in events if isinstance(event, TextEvent))
            == "partial answer"
        )
        assert env.controller._last_usage == {}
        incomplete = env.controller.conversation.get_last_assistant_message()
        assert incomplete is not None
        assert incomplete.get_text_content() == "partial answer"
        assert incomplete.metadata == {
            "response_outcome": ResponseStreamError().response_outcome
        }

        await env.controller.push_event(create_user_input_event("continue"))
        async for _ in env.controller.run_once():
            pass
        assert any(
            message["role"] == "assistant" and message["content"] == "partial answer"
            for message in llm.last_messages
        )
        assert "metadata" not in next(
            message
            for message in llm.last_messages
            if message["role"] == "assistant" and message["content"] == "partial answer"
        )

    @pytest.mark.parametrize("tool_format", ["native", "bracket", "xml"])
    @pytest.mark.parametrize(
        "error", [RuntimeError("unrelated"), asyncio.CancelledError()]
    )
    async def test_unrelated_errors_do_not_create_incomplete_messages(
        self, tool_format, error
    ):
        class _FailingLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                yield "buffered text"
                raise error

        controller = Controller(
            _FailingLLM(), ControllerConfig(tool_format=tool_format, ephemeral=True)
        )
        await controller.push_event(create_user_input_event("hi"))
        with pytest.raises(type(error)) as caught:
            async for _ in controller.run_once():
                pass
        assert caught.value is error
        assert controller.conversation.get_last_assistant_message() is None
        assert controller._completed_assistant_message is None

    @pytest.mark.parametrize("tool_format", ["native", "bracket", "xml"])
    @pytest.mark.parametrize("keep_text", [True, False])
    async def test_text_of_an_unusable_answer_is_kept_when_the_error_says_so(
        self, tool_format, keep_text
    ):
        error = UnusableResponseError("no", reason="refusal", keep_text=keep_text)

        class _DecliningLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                yield "partial answer"
                raise error

        controller = Controller(
            _DecliningLLM(), ControllerConfig(tool_format=tool_format)
        )
        await controller.push_event(create_user_input_event("request"))
        with pytest.raises(UnusableResponseError):
            async for _ in controller.run_once():
                pass
        kept = controller.conversation.get_last_assistant_message()
        if not keep_text:
            assert kept is None
            return
        assert kept.get_text_content() == "partial answer"
        assert kept.metadata["response_outcome"] == {
            "code": "response_unusable",
            "outcome": "unusable",
            "reason": "refusal",
            "retry_safety": "no_retry",
        }

    @pytest.mark.parametrize("tool_format", ["bracket", "xml"])
    async def test_closing_failed_text_stream_cannot_append_after_flush(
        self, tool_format
    ):
        class _FailingLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                yield "buffered text"
                raise ResponseStreamError()

        controller = Controller(
            _FailingLLM(), ControllerConfig(tool_format=tool_format, ephemeral=True)
        )
        stream = controller._run_text_completion([{"role": "user", "content": "hi"}])
        try:
            event = await anext(stream)
            assert isinstance(event, TextEvent)
            assert event.text == "buffered text"
            controller.flush()
        finally:
            await stream.aclose()
        assert controller.conversation.get_last_assistant_message() is None


# ── pure helpers exercised directly ──────────────────────────────


class TestFormatEventsForContext:
    def _ctrl(self):
        return TestAgentBuilder().with_llm_script(["x"]).build().controller

    def test_tool_complete_text(self):
        c = self._ctrl()
        evt = create_tool_complete_event(job_id="bash_x", content="output", exit_code=0)
        out = c._format_events_for_context([evt])
        assert out == "[Tool bash_x completed]\noutput"

    def test_tool_failure_keeps_only_actionable_error(self):
        c = self._ctrl()
        evt = create_tool_complete_event(
            job_id="bash_x",
            content="partial output",
            exit_code=2,
            error=(
                "\x1b[31mTraceback (most recent call last):\n"
                '  File "worker.py", line 9, in run\n'
                "RuntimeError: background-kaboom\x1b[0m"
            ),
        )
        out = c._format_events_for_context([evt])
        assert out == (
            "[Tool bash_x failed, exit 2]\n"
            "Error: RuntimeError: background-kaboom\n"
            "partial output"
        )
        assert "Traceback" not in out
        assert "worker.py" not in out

    def test_tool_failure_error_is_bounded(self):
        c = self._ctrl()
        evt = create_tool_complete_event(job_id="bash_x", content="", error="x" * 600)
        out = c._format_events_for_context([evt])
        summary = out.split("Error: ", 1)[1]
        assert len(summary) == 512
        assert summary.endswith("…")

    def test_interrupted_tool_is_cancelled_without_redundant_error(self):
        c = self._ctrl()
        evt = create_tool_complete_event(
            job_id="bash_x",
            content="",
            error="User manually interrupted this job.",
            interrupted=True,
            final_state="interrupted",
        )
        assert c._format_events_for_context([evt]) == "[Tool bash_x cancelled]"

    def test_subagent_output(self):
        from kohakuterrarium.core.events import EventType

        c = self._ctrl()
        evt = TriggerEvent(
            type=EventType.SUBAGENT_OUTPUT,
            content="sub result",
            job_id="agent_x",
        )
        out = c._format_events_for_context([evt])
        assert "Sub-agent agent_x" in out
        assert "sub result" in out

    def test_prompt_override(self):
        c = self._ctrl()
        evt = TriggerEvent(
            type="trigger_x",
            content="ignored body",
            prompt_override="rendered prompt",
        )
        out = c._format_events_for_context([evt])
        assert "rendered prompt" in out

    def test_default_fallback(self):
        c = self._ctrl()
        evt = TriggerEvent(type="unknown_kind", content="body")
        out = c._format_events_for_context([evt])
        # Default route shows ``[<type>] <content>``.
        assert "[unknown_kind]" in out
        assert "body" in out


class TestCollectEvents:

    async def test_pending_events_drained_first(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        c = env.controller
        pending = create_user_input_event("pending")
        c._pending_events = [pending]
        out = await c._collect_events()
        # Pending drained.
        assert pending in out
        assert c._pending_events == []


class TestLogTokenUsage:

    def test_records_last_usage(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        c = env.controller
        c.llm.last_usage = {"prompt_tokens": 5, "completion_tokens": 7}
        c._log_token_usage()
        assert c._last_usage == {"prompt_tokens": 5, "completion_tokens": 7}


class TestMaterializeInlineFile:

    async def test_base64_decoded_to_tempfile(self, tmp_path):
        from kohakuterrarium.llm.message import FilePart
        import base64

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(
            name="x.txt",
            data_base64=base64.b64encode(b"hello").decode(),
            is_inline=True,
        )
        path = await env.controller._materialize_inline_file(part)
        assert path is not None
        from pathlib import Path

        assert Path(path).read_bytes() == b"hello"

    async def test_text_content_encoded(self):
        from kohakuterrarium.llm.message import FilePart
        from pathlib import Path

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="x.txt", content="hello", is_inline=True)
        path = await env.controller._materialize_inline_file(part)
        assert path is not None
        assert Path(path).read_text(encoding="utf-8") == "hello"

    async def test_no_data_returns_none(self):
        from kohakuterrarium.llm.message import FilePart

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="x.txt", is_inline=True)
        path = await env.controller._materialize_inline_file(part)
        assert path is None

    async def test_same_upload_reuses_path_until_controller_cleanup(self):
        from pathlib import Path

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="notes.txt", content="stable", is_inline=True)

        first = await env.controller._materialize_inline_file(part)
        second = await env.controller._materialize_inline_file(part)

        assert first == second
        assert Path(first).is_file()

        env.controller.cleanup_inline_files()

        assert not Path(first).exists()

    @pytest.mark.parametrize("encoded", [False, True])
    async def test_changed_derived_upload_gets_fresh_path_without_overwrite(
        self, encoded
    ):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(
            name="note.txt",
            is_inline=True,
            **(
                {"data_base64": base64.b64encode(b"ORIGINAL").decode()}
                if encoded
                else {"content": "ORIGINAL"}
            ),
        )
        first = Path(await env.controller._materialize_inline_file(part))
        first.write_bytes(b"CHANGED")
        second = Path(await env.controller._materialize_inline_file(part))
        assert second.read_bytes() == b"ORIGINAL"
        assert first.read_bytes() == b"CHANGED"
        assert first != second
        assert await env.controller._materialize_inline_file(part) == str(second)
        env.controller.cleanup_inline_files()
        assert not first.exists()
        assert not second.exists()

    async def test_long_upload_name_still_materializes(self):
        from pathlib import Path

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(
            name=f"{'x' * 255}.txt",
            content="long name",
            is_inline=True,
        )

        path = await env.controller._materialize_inline_file(part)

        assert Path(path).read_text(encoding="utf-8") == "long name"
        assert len(Path(path).name.encode()) <= 255


class TestResolveFilePart:

    async def test_inline_content_returns_text(self):
        from kohakuterrarium.llm.message import FilePart

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="x.txt", content="hello inline")
        out = await env.controller._resolve_file_part(part)
        assert any(hasattr(p, "text") and "hello inline" in p.text for p in out)

    async def test_no_path_no_content_emits_placeholder(self):
        from kohakuterrarium.llm.message import FilePart

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="x.txt")
        out = await env.controller._resolve_file_part(part)
        assert any("missing" in p.text.lower() for p in out)

    async def test_path_resolution_via_read_tool(self, tmp_path):
        from kohakuterrarium.llm.message import FilePart

        f = tmp_path / "doc.txt"
        f.write_text("INLINE-DISK-CONTENT")
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="doc.txt", path=str(f))
        out = await env.controller._resolve_file_part(part)
        assert out
        joined = " ".join(getattr(p, "text", "") for p in out)
        assert "INLINE-DISK-CONTENT" in joined

    async def test_path_resolution_read_failure(self):
        from kohakuterrarium.llm.message import FilePart

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="doc.txt", path="/definitely/missing/file.xyz")
        out = await env.controller._resolve_file_part(part)
        joined = " ".join(getattr(p, "text", "") for p in out)
        assert "File read failed" in joined or "missing" in joined.lower()

    async def test_a_large_file_is_named_and_not_read(self, tmp_path, monkeypatch):
        big = tmp_path / "big.log"
        big.write_text("LINE\n" * 10)
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="big.log", path=str(big))
        monkeypatch.setattr(controller_module, "ATTACHMENT_READ_BYTES", 49)
        (named,) = await env.controller._resolve_file_part(part)
        assert named.text.startswith(f"Attached file: big.log\nPath: {big}\nSize: ")
        assert "LINE" not in named.text
        monkeypatch.setattr(controller_module, "ATTACHMENT_READ_BYTES", 60)
        (read,) = await env.controller._resolve_file_part(part)
        assert "LINE" in read.text

    async def test_a_file_that_cannot_be_shown_keeps_its_path(self, tmp_path):
        data = tmp_path / "data.bin"
        data.write_bytes(b"\0\1\2")
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        part = FilePart(name="data.bin", path=str(data))
        (out,) = await env.controller._resolve_file_part(part)
        assert "File read failed: data.bin" in out.text and str(data) in out.text

    async def test_inline_base64_allows_exact_live_session_copy(self, tmp_path):
        import base64
        from pathlib import Path

        from kohakuterrarium.builtins.tools.files.write import WriteTool
        from kohakuterrarium.utils.file.guard import FileReadState

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        env.executor._file_read_state = FileReadState()
        guard = PathBoundaryGuard(
            env.executor._build_tool_context().working_dir, mode="warn"
        )
        env.executor._path_guard = guard
        part = FilePart(
            name="x.txt",
            data_base64=base64.b64encode(b"hello world").decode(),
            is_inline=True,
        )
        out = await env.controller._resolve_file_part(part)
        joined = " ".join(getattr(p, "text", "") for p in out)
        assert "hello world" in joined
        path = joined.split("Path: ", 1)[1].split()[0]
        assert Path(path).is_file()
        assert guard.session_allowed_paths == frozenset({str(Path(path).resolve())})
        assert env.executor._build_tool_context().path_guard is guard

        written = await WriteTool().execute(
            {"path": path, "content": "updated attachment"},
            context=env.executor._build_tool_context(),
        )
        assert written.success
        reread = await env.controller._resolve_file_part(part)
        reread_text = " ".join(getattr(p, "text", "") for p in reread)
        assert "hello world" in reread_text
        rebuilt_path = reread_text.split("Path: ", 1)[1].split()[0]
        assert rebuilt_path != path
        assert Path(path).read_text(encoding="utf-8") == "updated attachment"
        dynamic = await env.controller._resolve_file_part(
            FilePart(name="working copy", path=path)
        )
        assert "updated attachment" in " ".join(p.text for p in dynamic)
        assert guard.session_allowed_paths == frozenset(
            {str(Path(path).resolve()), str(Path(rebuilt_path).resolve())}
        )

        unrelated = tmp_path / "outside.txt"
        unrelated.write_text("from elsewhere")
        named = await env.controller._resolve_file_part(
            FilePart(name="outside.txt", path=str(unrelated))
        )
        assert "from elsewhere" in " ".join(getattr(p, "text", "") for p in named)
        guard.mode = "block"
        blocked = await env.controller._resolve_file_part(
            FilePart(name="outside.txt", path=str(unrelated))
        )
        blocked_text = " ".join(getattr(p, "text", "") for p in blocked)
        assert "outside the working directory" in blocked_text
        assert "from elsewhere" not in blocked_text

        env.controller.cleanup_inline_files()
        assert not Path(path).exists()
        assert not Path(rebuilt_path).exists()
        assert guard.session_allowed_paths == frozenset()


# ── _resolve_message_files multiple files + dispatch ─────────────


class TestResolveMessageFilesExtras:
    async def test_multiple_files_resolved_with_placeholders(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "A [[file:a]] B [[file:b]] C"},
                    {"type": "file", "file": {"name": "a", "content": "AAA"}},
                    {"type": "file", "file": {"name": "b", "content": "BBB"}},
                ],
            }
        ]
        out = await env.controller._resolve_message_files(msgs)
        joined = " ".join(
            p.get("text", "") for p in out[0]["content"] if p.get("type") == "text"
        )
        assert "AAA" in joined
        assert "BBB" in joined

    async def test_file_part_appended_when_no_placeholder(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "no placeholder"},
                    {"type": "file", "file": {"name": "doc", "content": "X"}},
                ],
            }
        ]
        out = await env.controller._resolve_message_files(msgs)
        joined = " ".join(
            p.get("text", "") for p in out[0]["content"] if p.get("type") == "text"
        )
        # File content appended at the end since the placeholder was missing.
        assert "X" in joined


class TestProviderImagePartWithStore:

    def test_persists_data_url(self, tmp_path):
        import base64

        from kohakuterrarium.llm.message import ImagePart

        env = TestAgentBuilder().with_llm_script(["x"]).build()

        class _Store:
            def __init__(self, root):
                self.root = root
                self.session_id = "sess"

            def write_artifact(self, name, raw):
                p = self.root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
                return p

        env.controller.session_store = _Store(tmp_path)
        url = "data:image/png;base64," + base64.b64encode(b"PNG-RAW").decode()
        part = ImagePart(url=url, source_name="x.png")
        env.controller.llm.last_assistant_content_parts = [part]
        (new_part,) = env.controller._collect_structured_assistant_parts()
        # Rewritten URL points to served artifact.
        assert new_part.url != part.url


class TestControllerPublicHelpers:

    def test_flush_clears_non_system(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        c = env.controller
        c.conversation.append("user", "hi")
        c.flush()
        roles = [m.role for m in c.conversation.get_messages()]
        assert "user" not in roles
        assert roles == ["system"]


# ── run_once: pending_injections ─────────────────────────────────


class TestPendingInjections:

    async def test_pins_follow_system_and_injections_stand_beside_the_newest(self):
        env = TestAgentBuilder().with_llm_script(["resp", "again"]).build()
        c = env.controller
        c.pinned.pin("persona", "user", "PIN")
        c._pending_injections = [{"role": "user", "content": "INJECTED"}]
        await c.push_event(create_user_input_event("hi"))
        async for _ in c.run_once():
            pass
        sent = env.llm.call_log[-1]
        assert sent[0]["role"] == "system"
        assert [m["content"] for m in sent[1:]] == ["PIN", "INJECTED", "hi"]
        assert not any(m.metadata.get("pinned") for m in c.conversation.get_messages())
        assert all("metadata" not in m for m in sent)
        await c.push_event(create_user_input_event("next"))
        async for _ in c.run_once():
            pass
        contents = [m["content"] for m in env.llm.call_log[-1]]
        assert contents.count("PIN") == 1 and "INJECTED" not in contents
        c._pending_injections = [{"role": "user", "content": "LATER"}]
        await c.push_event(create_user_input_event("last"))
        async for _ in c.run_once():
            pass
        # Everything the provider has read stays in front of it.
        later = [m["content"] for m in env.llm.call_log[-1]]
        assert later[: len(contents)] == contents and later[-2:] == ["LATER", "last"]


# ── _handle_command ──────────────────────────────────────────────


class TestHandleCommand:
    async def test_unknown_command_error(self):
        from kohakuterrarium.parsing import CommandEvent

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        c = env.controller
        evt = CommandEvent(command="ghost", args="")
        result = await c._handle_command(evt)
        assert result.error is not None
        assert "Unknown command" in result.error


# ── native-mode completion ───────────────────────────────────────


class _NativeToolCall:
    """Mimic an LLM provider's ToolCall record."""

    def __init__(self, id, name, arguments):
        self.id = id
        self.name = name
        self.arguments = arguments

    def parsed_arguments(self):
        import json

        try:
            return json.loads(self.arguments) if self.arguments else {}
        except json.JSONDecodeError:
            return {}


class _NativeScriptedLLM(ScriptedLLM):
    """ScriptedLLM extension with native_tool_call support.

    Each turn yields the text chunks AND advertises ``last_tool_calls``
    via the standard provider-side attribute.
    """

    def __init__(self, script_with_calls):
        # script_with_calls: list of (text, [tool_calls]) tuples.
        text_only = [t for t, _ in script_with_calls]
        super().__init__(text_only)
        self._calls_per_round = [calls for _, calls in script_with_calls]
        self.last_tool_calls = []
        self.last_assistant_extra_fields: dict = {}
        self.last_usage: dict = {}

    async def chat(self, messages, **kwargs):
        idx = self.call_count
        async for chunk in super().chat(messages, **kwargs):
            yield chunk
        # call_count was incremented inside super.chat
        if idx < len(self._calls_per_round):
            self.last_tool_calls = list(self._calls_per_round[idx])


class TestNativeCompletion:
    @pytest.mark.parametrize(
        "parts",
        [
            [ImagePart(url="https://example.invalid/attachment.png")],
            [
                TextPart(text=" \n"),
                ImagePart(url="https://example.invalid/attachment.png"),
            ],
            [FilePart(name="notes.txt", content="attachment contents")],
        ],
        ids=["image-only", "image-with-whitespace", "file-only"],
    )
    async def test_attachment_without_text_reaches_native_request(self, parts):
        llm = _NativeScriptedLLM([("previous reply", []), ("attachment received", [])])
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = "native"
        await env.inject("previous question")
        await env.inject(parts)

        request = llm.call_log[-1]
        assert request[-1]["role"] == "user"
        stored = env.controller.conversation.get_messages()[-2]
        assert stored.role == "user"
        assert stored.content[-1] == parts[-1]
        if isinstance(parts[-1], ImagePart):
            assert request[-1]["content"][-1] == parts[-1].to_dict()
        else:
            assert "attachment contents" in request[-1]["content"][-1]["text"]

    @pytest.mark.parametrize(
        "event",
        [
            create_tool_complete_event(job_id="", content=""),
            create_user_input_event(
                [ImagePart(url="https://example.invalid/attachment.png")],
                rerun=True,
            ),
        ],
        ids=["empty-tool-wake", "unedited-rerun"],
    )
    async def test_native_continuation_reuses_existing_user_message(self, event):
        llm = _NativeScriptedLLM([("continued", [])])
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = "native"
        env.controller.conversation.append("user", "original request")
        await env.controller.push_event(event)
        async for _ in env.controller.run_once():
            pass
        assert [m for m in llm.call_log[-1] if m["role"] == "user"] == [
            {"role": "user", "content": "original request"}
        ]

    async def test_native_tool_call_emitted_as_event(self):
        llm = _NativeScriptedLLM(
            [
                ("I'll run a tool.", [_NativeToolCall("c1", "echo", '{"msg": "hi"}')]),
            ]
        )
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = "native"
        # Register the echo tool so name resolution succeeds.
        env.registry.register_tool(_DummyEchoTool())
        await env.controller.push_event(create_user_input_event("go"))
        events: list = []
        async for evt in env.controller.run_once():
            from kohakuterrarium.parsing import ToolCallEvent as TCE

            if isinstance(evt, TCE):
                # The provider's assistant call announcement must already be in
                # history before a background handler can append its tool result.
                assistant = env.controller.conversation.get_messages()[-1]
                assert assistant.role == "assistant"
                assert assistant.tool_calls is not None
                assert assistant.tool_calls[0]["id"] == "c1"
                env.controller.conversation.append(
                    "tool", "done", tool_call_id=evt.args["_tool_call_id"]
                )
            events.append(evt)
        # Yielded ToolCallEvent for the native call.
        from kohakuterrarium.parsing import ToolCallEvent as TCE

        assert any(isinstance(e, TCE) and e.name == "echo" for e in events)
        wire_messages = env.controller.conversation.to_messages()
        assert [message["role"] for message in wire_messages[-2:]] == [
            "assistant",
            "tool",
        ]

    @pytest.mark.parametrize("native", [True, False])
    async def test_a_call_of_a_renamed_tool_carries_its_current_name(self, native):
        from kohakuterrarium.parsing import ToolCallEvent

        class Renamed(_DummyEchoTool):
            tool_name = "search_history"

        text, calls = "[/search_memory]\n@@query=x\n[search_memory/]", []
        if native:
            text = "Searching."
            calls = [_NativeToolCall("c1", "search_memory", '{"query": "x"}')]
        env = TestAgentBuilder().with_llm(_NativeScriptedLLM([(text, calls)])).build()
        env.controller.config.tool_format = "native" if native else "bracket"
        env.registry.register_tool(Renamed())
        await env.controller.push_event(create_user_input_event("go"))
        events = [event async for event in env.controller.run_once()]
        (call,) = [event for event in events if isinstance(event, ToolCallEvent)]
        assert call.name == "search_history" and call.args["query"] == "x"

    async def test_native_subagent_call_emitted(self):
        llm = _NativeScriptedLLM(
            [
                ("Delegate.", [_NativeToolCall("c1", "explore", '{"task": "scout"}')]),
            ]
        )
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = "native"
        env.registry.register_subagent("explore", object())
        await env.controller.push_event(create_user_input_event("go"))
        events: list = []
        async for evt in env.controller.run_once():
            from kohakuterrarium.parsing import SubAgentCallEvent as SCE

            if isinstance(evt, SCE):
                assistant = env.controller.conversation.get_messages()[-1]
                assert assistant.role == "assistant"
                assert assistant.tool_calls is not None
                assert assistant.tool_calls[0]["id"] == "c1"
            events.append(evt)
        from kohakuterrarium.parsing import SubAgentCallEvent as SCE

        assert any(isinstance(e, SCE) and e.name == "explore" for e in events)

    async def test_all_native_calls_are_announced_before_first_dispatch(self):
        llm = _NativeScriptedLLM(
            [
                (
                    "Two calls.",
                    [
                        _NativeToolCall("c1", "echo", '{"msg": "left"}'),
                        _NativeToolCall("c2", "echo", '{"msg": "right"}'),
                    ],
                ),
            ]
        )
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = "native"
        env.registry.register_tool(_DummyEchoTool())
        await env.controller.push_event(create_user_input_event("go"))

        from kohakuterrarium.parsing import ToolCallEvent as TCE

        events = [event async for event in env.controller.run_once()]
        assistant = env.controller.conversation.get_messages()[-1]
        assert [call["id"] for call in assistant.tool_calls] == ["c1", "c2"]
        assert [
            event.args["_tool_call_id"] for event in events if isinstance(event, TCE)
        ] == [
            "c1",
            "c2",
        ]


class _DummyEchoTool:
    """A minimal tool just used for native call name resolution."""

    from kohakuterrarium.modules.tool.base import ExecutionMode

    @property
    def tool_name(self):
        return "echo"

    @property
    def description(self):
        return "echo"

    @property
    def execution_mode(self):
        from kohakuterrarium.modules.tool.base import ExecutionMode

        return ExecutionMode.DIRECT

    async def execute(self, args, context=None):
        from kohakuterrarium.modules.tool.base import ToolResult

        return ToolResult(output="ok")


# ── _collect_events stackable batching ──────────────────────────


class TestCollectEventsBatching:
    async def test_stackable_events_batched(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        c = env.controller
        evt1 = TriggerEvent(type="x", content="a", stackable=True)
        evt2 = TriggerEvent(type="x", content="b", stackable=True)
        evt3 = TriggerEvent(type="x", content="c", stackable=False)
        c.push_event_sync(evt1)
        c.push_event_sync(evt2)
        c.push_event_sync(evt3)
        out = await c._collect_events()
        # First two stackable batched together.
        assert len(out) >= 2
        # Non-stackable goes to _pending_events.
        assert evt3 in c._pending_events


class TestExecuteCommandEmpty:

    async def test_error_result(self):
        from kohakuterrarium.commands.base import BaseCommand, CommandResult
        from kohakuterrarium.parsing import CommandEvent

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        c = env.controller

        class _Err(BaseCommand):
            @property
            def command_name(self):
                return "err"

            @property
            def description(self):
                return "err"

            async def _execute(self, args, context):
                return CommandResult(error="bad input")

        c.register_command("err", _Err())
        evt = CommandEvent(command="err", args="")
        text, result_event = await c._execute_command_inline(evt)
        assert "Command Error" in text
        assert result_event.error == "bad input"


# ── _resolve_message_files when no executor (fallback path) ─────


class TestResolveMessageFilesNoExecutor:
    async def test_no_executor_emits_placeholder(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        env.controller.executor = None
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "hi [[file:a]]"},
                    {"type": "file", "file": {"name": "a", "path": "/tmp/missing"}},
                ],
            }
        ]
        out = await env.controller._resolve_message_files(msgs)
        joined = " ".join(
            p.get("text", "") for p in out[0]["content"] if p.get("type") == "text"
        )
        assert "Unable to resolve" in joined


class TestResolveFilePartRegistryReadTool:

    async def test_path_text_output_returned_as_single_part(self, tmp_path):
        from kohakuterrarium.builtins.tools.files.read import ReadTool
        from kohakuterrarium.llm.message import FilePart

        f = tmp_path / "a.txt"
        f.write_text("DISKDATA")
        env = TestAgentBuilder().with_llm_script(["x"]).with_tool(ReadTool()).build()
        part = FilePart(name="a.txt", path=str(f))
        out = await env.controller._resolve_file_part(part)
        joined = " ".join(getattr(p, "text", "") for p in out)
        assert "DISKDATA" in joined


# ── _format_events_for_context image / file in user_input (369, 371) ──


# ── _format_events_for_context tool_complete else branch (line 396) ──


# ── _run_native_completion interrupted in stream (lines 484-485) ──


# ── _run_native_completion structured assistant image (497-498) ──


class TestNativeCompletionStructuredImage:
    async def test_image_part_emitted_as_assistant_image_event(self):
        from kohakuterrarium.llm.message import ImagePart, TextPart
        from kohakuterrarium.parsing import AssistantImageEvent

        llm = _NativeScriptedLLM([("text", [])])
        llm.last_assistant_content_parts = [
            TextPart(text="x"),
            ImagePart(url="https://x/a.png"),
        ]
        env = TestAgentBuilder().with_llm(llm).build()
        env.controller.config.tool_format = "native"
        await env.controller.push_event(create_user_input_event("hi"))
        events = []
        async for evt in env.controller.run_once():
            events.append(evt)
        assert any(isinstance(e, AssistantImageEvent) for e in events)


class TestProviderImagePartWithoutStore:

    def test_no_session_store(self):
        from kohakuterrarium.llm.message import ImagePart

        env = TestAgentBuilder().with_llm_script(["x"]).build()
        env.controller.session_store = None
        part = ImagePart(url="data:image/png;base64,XYZ")
        env.controller.llm.last_assistant_content_parts = [part]
        (out,) = env.controller._collect_structured_assistant_parts()
        assert out is part


# ── _run_text_completion command-in-stream interrupted (636-638) ──


# ── _collect_structured_assistant_parts non-image part (lines 897-898) ──


# ── text-mode completion yields AssistantImageEvent (897-898) ───


class TestTextCompletionStructuredImage:
    async def test_image_part_yielded_in_text_mode(self):
        from kohakuterrarium.llm.message import ImagePart
        from kohakuterrarium.parsing import AssistantImageEvent

        env = TestAgentBuilder().with_llm_script(["text response"]).build()
        # Text mode (default) — set structured parts on the LLM.
        env.controller.llm.last_assistant_content_parts = [
            ImagePart(url="https://x/a.png"),
        ]
        await env.controller.push_event(create_user_input_event("hi"))
        events = []
        async for evt in env.controller.run_once():
            events.append(evt)
        # AssistantImageEvent emitted.
        assert any(isinstance(e, AssistantImageEvent) for e in events)


class TestTextCompletionInStreamCommand:

    async def test_interrupted_mid_stream(self):
        from kohakuterrarium.testing.llm import ScriptedLLM

        class _SlowLLM(ScriptedLLM):
            def __init__(self, parent):
                super().__init__(["interrupted text"])
                self.parent = parent

            async def chat(self, messages, **kwargs):
                first = True
                async for c in super().chat(messages, **kwargs):
                    if first:
                        # Set the interrupt flag mid-stream.
                        self.parent._interrupted = True
                        first = False
                    yield c

        env = TestAgentBuilder().with_llm_script(["dummy"]).build()
        env.controller.llm = _SlowLLM(env.controller)
        await env.controller.push_event(create_user_input_event("hi"))
        events = []
        async for evt in env.controller.run_once():
            events.append(evt)


class TestResolveFilePartReadToolReturnsList:
    """When the read tool returns a list (multimodal output), the
    helper passes it through (line 731)."""

    async def test_list_output_returned_directly(self, tmp_path):
        from kohakuterrarium.llm.message import FilePart, TextPart
        from kohakuterrarium.modules.tool.base import (
            BaseTool,
            ExecutionMode,
            ToolResult,
        )

        class _ListReadTool(BaseTool):
            @property
            def tool_name(self):
                return "read"

            @property
            def description(self):
                return "list-output read"

            @property
            def execution_mode(self):
                return ExecutionMode.DIRECT

            async def _execute(self, args, **kwargs):
                return ToolResult(
                    output=[
                        TextPart(text="multi-text-1"),
                        TextPart(text="multi-text-2"),
                    ]
                )

        env = (
            TestAgentBuilder().with_tool(_ListReadTool()).with_llm_script(["x"]).build()
        )
        f = tmp_path / "a.txt"
        f.write_text("ignored — tool returns list anyway")
        part = FilePart(name="a.txt", path=str(f))
        out = await env.controller._resolve_file_part(part)
        # List output passes through verbatim (line 731).
        assert any(getattr(p, "text", "") == "multi-text-1" for p in out)


# ── _format_events append_multimodal image/file paths (369, 371) ──


# ── Controller built without executor uses fresh JobStore (line 233) ──


# ── text completion: command-in-stream + interrupted (lines 621-638) ──


# We invoked the dispatcher path manually; success criterion is
# nothing crashed.


# ── _resolve_message_files ───────────────────────────────────────


class TestResolveMessageFiles:

    async def test_inline_content_replaces_file_part(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        msgs = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Please read [[file:doc]]",
                    },
                    {
                        "type": "file",
                        "file": {
                            "name": "doc",
                            "content": "INLINE-CONTENT",
                        },
                    },
                ],
            }
        ]
        out = await env.controller._resolve_message_files(msgs)
        parts = out[0]["content"]
        # The inline content surfaces as text inside the resolved message.
        joined = " ".join(p.get("text", "") for p in parts if p.get("type") == "text")
        assert "INLINE-CONTENT" in joined

    async def test_image_url_preserved(self):
        env = TestAgentBuilder().with_llm_script(["x"]).build()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "look"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "https://x.png", "detail": "low"},
                    },
                    {
                        "type": "file",
                        "file": {"name": "doc", "content": "hello"},
                    },
                ],
            }
        ]
        out = await env.controller._resolve_message_files(msgs)
        parts = out[0]["content"]
        # Image URL preserved through the resolution path.
        assert any(p.get("type") == "image_url" for p in parts)


# ── M1-A ordered turn context + attachment identity ──────────────


class TestBuildTurnContextPartOrder:
    def test_text_only_parts_keep_empty_boundary_through_real_turn_context(self):
        c = self._ctrl()
        parts = [TextPart(text="a"), TextPart(text=""), TextPart(text="b")]
        content, combined = c._build_turn_context([create_user_input_event(parts)])
        assert content == parts
        c.conversation.append("user", content)
        assert c.conversation.snapshot_messages()[-1]["content"] == [
            p.to_dict() for p in parts
        ]
        assert combined == "a\n\n\n\nb"

    def _ctrl(self):
        return TestAgentBuilder().with_llm_script(["x"]).build().controller

    def test_preserves_ordered_text_file_image_text(self):
        c = self._ctrl()
        ordered = [
            TextPart(text="before"),
            FilePart(name="a.txt", content="A-BYTES"),
            ImagePart(url="https://x/i.png"),
            TextPart(text="after"),
        ]
        c._format_events_for_context = lambda events: ordered  # type: ignore[method-assign]
        user_content, combined = c._build_turn_context(
            [create_user_input_event("ignored")]
        )
        assert isinstance(user_content, list)
        assert [type(p) for p in user_content] == [
            TextPart,
            FilePart,
            ImagePart,
            TextPart,
        ]
        assert user_content[0].text == "before"
        assert user_content[1].name == "a.txt"
        assert user_content[1].content == "A-BYTES"
        assert user_content[2].url == "https://x/i.png"
        assert user_content[3].text == "after"
        assert combined == "before\n\nafter"
        assert user_content[0].text != combined

    def test_job_status_prepended_without_regrouping(self):
        c = self._ctrl()
        c.job_store.register(
            JobStatus(
                job_id="bash_y",
                job_type=JobType.TOOL,
                type_name="bash",
                state=JobState.RUNNING,
            )
        )
        ordered = [
            TextPart(text="before"),
            FilePart(name="a.txt", content="A"),
            ImagePart(url="https://x/i.png"),
            TextPart(text="after"),
        ]
        c._format_events_for_context = lambda events: ordered  # type: ignore[method-assign]
        user_content, combined = c._build_turn_context(
            [create_user_input_event("ignored")]
        )
        assert isinstance(user_content, list)
        assert isinstance(user_content[0], TextPart)
        assert "bash_y" in user_content[0].text
        assert [type(p) for p in user_content[1:]] == [
            TextPart,
            FilePart,
            ImagePart,
            TextPart,
        ]
        assert "before" in combined and "after" in combined
        assert combined.startswith(user_content[0].text)


def _file_item(**file_fields):
    return {"type": "file", "file": dict(file_fields)}


def _joined_text(parts):
    return " ".join(p.get("text", "") for p in parts if p.get("type") == "text")


class TestResolveMessageFilesIdentity:
    def _ctrl(self):
        return TestAgentBuilder().with_llm_script(["x"]).build().controller

    async def test_same_name_files_keep_a_and_b_by_index(self):
        c = self._ctrl()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "first [[file:0]] second [[file:1]]"},
                    _file_item(name="dup.txt", content="FILE-A"),
                    _file_item(name="dup.txt", content="FILE-B"),
                ],
            }
        ]
        out = await c._resolve_message_files(msgs)
        joined = _joined_text(out[0]["content"])
        assert "FILE-A" in joined
        assert "FILE-B" in joined
        assert joined.index("FILE-A") < joined.index("FILE-B")
        assert joined.count("FILE-A") == 1
        assert joined.count("FILE-B") == 1

    @pytest.mark.parametrize(
        "ref",
        ["00", "٠٠", "００", "0٠０", "٠" * 5000],
        ids=["ascii", "arabic", "fullwidth", "mixed", "long-zero"],
    )
    async def test_decimal_ordinal_normalizes_leading_zeros(self, ref):
        c = self._ctrl()
        messages = [
            {
                "role": "user",
                "content": [
                    _file_item(name="zero.txt", content="ZERO-FILE"),
                    {"type": "text", "text": f"before [[file:{ref}]] after"},
                ],
            }
        ]
        out = await c._resolve_message_files(messages)
        text = _joined_text(out[0]["content"])
        assert text.index("before") < text.index("ZERO-FILE") < text.index("after")
        assert text.count("ZERO-FILE") == 1
        assert "[[file:" not in text

    async def test_unicode_digit_name_is_not_an_ordinal(self):
        c = self._ctrl()
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "[[file:²]]"},
                    _file_item(name="²", content="UNICODE-NAME"),
                ],
            }
        ]
        out = await c._resolve_message_files(messages)
        assert _joined_text(out[0]["content"]).count("UNICODE-NAME") == 1

    async def test_oversized_numeric_reference_stays_literal(self):
        c = self._ctrl()
        placeholder = "[[file:" + "9" * 5000 + "]]"
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": placeholder},
                    _file_item(name="real.txt", content="REAL"),
                ],
            }
        ]
        out = await c._resolve_message_files(messages)
        text = _joined_text(out[0]["content"])
        assert placeholder in text
        assert "REAL" in text

    async def test_ambiguous_duplicate_names_raise(self):
        c = self._ctrl()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "see [[file:dup.txt]]"},
                    _file_item(name="dup.txt", content="FILE-A"),
                    _file_item(name="dup.txt", content="FILE-B"),
                ],
            }
        ]
        with pytest.raises((InvalidRequestError, LLMError), match="[Aa]mbig"):
            await c._resolve_message_files(msgs)

    async def test_name_and_path_overlap_is_ambiguous(self):
        c = self._ctrl()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "see [[file:notes.txt]]"},
                    _file_item(name="notes.txt", content="NAME-HIT"),
                    _file_item(name="other.txt", path="notes.txt", content="PATH-HIT"),
                ],
            }
        ]
        with pytest.raises((InvalidRequestError, LLMError), match="[Aa]mbig"):
            await c._resolve_message_files(msgs)

    async def test_index_refs_are_file_ordinals_not_part_indexes(self):
        c = self._ctrl()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "head [[file:1]] tail"},
                    {
                        "type": "image_url",
                        "image_url": {"url": "https://x/i.png", "detail": "low"},
                    },
                    _file_item(name="a.txt", content="FILE-A"),
                    {"type": "text", "text": "mid"},
                    _file_item(name="b.txt", content="FILE-B"),
                ],
            }
        ]
        out = await c._resolve_message_files(msgs)
        parts = out[0]["content"]
        joined = _joined_text(parts)
        assert "FILE-B" in joined
        assert "FILE-A" in joined
        assert joined.index("FILE-B") < joined.index("FILE-A")
        assert any(p.get("type") == "image_url" for p in parts)
        assert "[[file:1]]" not in joined

    async def test_partial_refs_expand_unreferenced_in_place(self):
        c = self._ctrl()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "see [[file:0]]"},
                    _file_item(name="a.txt", content="FILE-A"),
                    {
                        "type": "image_url",
                        "image_url": {"url": "https://x/i.png", "detail": "low"},
                    },
                    _file_item(name="b.txt", content="FILE-B"),
                    {"type": "text", "text": "end"},
                ],
            }
        ]
        out = await c._resolve_message_files(msgs)
        parts = out[0]["content"]
        joined = _joined_text(parts)
        assert joined.count("FILE-A") == 1
        assert joined.count("FILE-B") == 1
        types = [p.get("type") for p in parts]
        assert "image_url" in types
        a_idx = next(
            i for i, p in enumerate(parts) if "FILE-A" in (p.get("text") or "")
        )
        img_idx = next(i for i, p in enumerate(parts) if p.get("type") == "image_url")
        b_idx = next(
            i for i, p in enumerate(parts) if "FILE-B" in (p.get("text") or "")
        )
        end_idx = next(i for i, p in enumerate(parts) if p.get("text") == "end")
        assert a_idx < img_idx < b_idx < end_idx

    async def test_repeat_refs_expand_many_times_materialize_once(self):
        c = self._ctrl()
        calls = {"n": 0}
        real = c._resolve_file_part

        async def _counted(part):
            calls["n"] += 1
            return await real(part)

        c._resolve_file_part = _counted  # type: ignore[method-assign]
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "[[file:0]] and [[file:0]]"},
                    _file_item(name="once.txt", content="ONCE"),
                ],
            }
        ]
        out = await c._resolve_message_files(msgs)
        joined = _joined_text(out[0]["content"])
        assert joined.count("ONCE") == 2
        assert calls["n"] == 1

    async def test_unknown_placeholder_kept_literal(self):
        c = self._ctrl()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "missing [[file:nope]] here"},
                    _file_item(name="real.txt", content="REAL"),
                ],
            }
        ]
        out = await c._resolve_message_files(msgs)
        joined = _joined_text(out[0]["content"])
        assert "[[file:nope]]" in joined
        assert "REAL" in joined

    async def test_file_expansion_preserves_image_extension_fields(self):
        c = self._ctrl()
        image = {
            "type": "image_url",
            "image_url": {"url": "https://x/i.png", "detail": "high", "extension": 7},
            "meta": {"custom": "keep"},
            "vendor": {"state": "opaque"},
        }
        text = {"type": "text", "text": "", "vendor": {"state": "caption"}}
        msgs = [
            {
                "role": "user",
                "content": [text, image, _file_item(name="x.txt", content="X")],
            }
        ]
        before = copy.deepcopy(msgs)
        out = await c._resolve_message_files(msgs)
        assert out[0]["content"][0] == text
        assert out[0]["content"][1] == image
        out[0]["content"][1]["vendor"]["state"] = "changed"
        assert msgs == before

    async def test_original_history_deepcopy_unchanged(self):
        c = self._ctrl()
        nested = {"path": None, "name": "a.txt", "content": "AAA", "extra": ["keep"]}
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "see [[file:0]]"},
                    {"type": "file", "file": nested},
                ],
                "custom": {"k": 1},
            }
        ]
        original = copy.deepcopy(msgs)
        await c._resolve_message_files(msgs)
        assert msgs == original
        assert nested["content"] == "AAA"
        assert nested["extra"] == ["keep"]

    async def test_replacing_referenced_occurrence_keeps_numeric_binding(self):
        c = self._ctrl()
        parts = [
            {"type": "text", "text": "Read the referenced attachment: [[file:1]]"},
            *[
                _file_item(name="same.txt", content=value)
                for value in ("FILE_A", "FILE_B", "FILE_C")
            ],
            {"type": "text", "text": "Another text block"},
        ]
        original = copy.deepcopy(parts)
        for replacement in ("FILE_B", "FILE_B_REPLACED"):
            parts[2]["file"]["content"] = replacement
            out = await c._resolve_message_files([{"role": "user", "content": parts}])
            text = _joined_text(out[0]["content"])
            assert (
                text.index("Read the referenced attachment:")
                < text.index(replacement)
                < text.index("FILE_A")
                < text.index("FILE_C")
            )
        assert original[2]["file"]["content"] == "FILE_B"

    async def test_same_name_different_bytes_use_distinct_tempfiles(self):
        c = self._ctrl()
        a = base64.b64encode(b"AAA-BYTES").decode()
        b = base64.b64encode(b"BBB-BYTES").decode()
        msgs = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "[[file:0]] [[file:1]]"},
                    _file_item(name="dup.txt", data_base64=a, is_inline=True),
                    _file_item(name="dup.txt", data_base64=b, is_inline=True),
                ],
            }
        ]
        out = await c._resolve_message_files(msgs)
        joined = _joined_text(out[0]["content"])
        paths = []
        for chunk in joined.split("Path: ")[1:]:
            paths.append(chunk.split()[0])
        assert len(paths) == 2
        p0, p1 = Path(paths[0]), Path(paths[1])
        assert p0.read_bytes() == b"AAA-BYTES"
        assert p1.read_bytes() == b"BBB-BYTES"
        assert p0 != p1


class TestFitContext:
    async def test_history_is_fitted_before_the_request_is_built(self):
        env = TestAgentBuilder().with_llm_script(["r1", "r2"]).build()
        await env.inject("first")
        fitted = []

        async def fit():
            conversation = env.controller.conversation
            fitted.append(conversation.get_last_message().content)
            conversation._messages[1:-1] = []

        env.controller.fit_context = fit
        await env.inject("second")
        assert fitted == ["second"]
        sent = [m["content"] for m in env.llm.last_messages if m["role"] != "system"]
        assert sent == ["second"]
