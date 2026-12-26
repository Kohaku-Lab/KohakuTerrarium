"""Unit tests for :mod:`kohakuterrarium.core.controller.controller`."""

import asyncio
import base64
import copy
import json
from pathlib import Path

import pytest

from kohakuterrarium.core.controller.controller import (
    Controller,
    ControllerConfig,
)
from kohakuterrarium.errors import UnusableResponseError
from kohakuterrarium.core.conversation.elide import (
    ELISION_MARKER,
    TOOL_FEEDBACK_KIND,
)
from kohakuterrarium.core.events import (
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.modules.tool.base import ExecutionMode, ToolResult
from kohakuterrarium.parsing import AssistantImageEvent, ToolCallEvent
from kohakuterrarium.testing.agent import TestAgentBuilder
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.creatures.asked import asked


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
        await asked(
            env.controller, create_tool_complete_event("job1", "round1 output " + big)
        )
        await asked(
            env.controller, create_tool_complete_event("job2", "round2 output " + big)
        )

        feedback = [
            m
            for m in env.controller.conversation.get_messages()
            if (m.metadata or {}).get("kind") == TOOL_FEEDBACK_KIND
        ]
        assert len(feedback) == 2
        assert big in feedback[0].content
        assert ELISION_MARKER not in feedback[0].content
        assert big in feedback[1].content

    @pytest.mark.parametrize("mixed", [False, True])
    async def test_batched_completion_metadata_from_controller(self, mixed):
        env = TestAgentBuilder().with_llm_script(["ack"]).build()
        events = [
            create_tool_complete_event("job1", "first"),
            create_tool_complete_event("job2", "second"),
        ]
        if mixed:
            events.append(create_user_input_event("follow up"))
        await asked(env.controller, *events)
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


class TestErrorRecovery:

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
        with pytest.raises(type(error)) as caught:
            await asked(controller, create_user_input_event("hi"))
        assert caught.value is error
        assert controller.conversation.get_last_assistant_message() is None
        assert controller.answer is None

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
        with pytest.raises(UnusableResponseError):
            await asked(controller, create_user_input_event("request"))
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


class TestPendingInjections:

    async def test_pins_follow_system_and_injections_stand_beside_the_newest(self):
        env = TestAgentBuilder().with_llm_script(["resp", "again"]).build()
        c = env.controller
        c.pinned.pin("persona", "user", "PIN")
        c._pending_injections = [{"role": "user", "content": "INJECTED"}]
        await asked(c, create_user_input_event("hi"))
        sent = env.llm.call_log[-1]
        assert sent[0]["role"] == "system"
        assert [m["content"] for m in sent[1:]] == ["PIN", "INJECTED", "hi"]
        assert not any(m.metadata.get("pinned") for m in c.conversation.get_messages())
        assert all("metadata" not in m for m in sent)
        await asked(c, create_user_input_event("next"))
        contents = [m["content"] for m in env.llm.call_log[-1]]
        assert contents.count("PIN") == 1 and "INJECTED" not in contents
        c._pending_injections = [{"role": "user", "content": "LATER"}]
        await asked(c, create_user_input_event("last"))
        # Everything the provider has read stays in front of it.
        later = [m["content"] for m in env.llm.call_log[-1]]
        assert later[: len(contents)] == contents and later[-2:] == ["LATER", "last"]


class _NativeToolCall:
    """Mimic an LLM provider's ToolCall record."""

    def __init__(self, id, name, arguments):
        self.id = id
        self.name = name
        self.arguments = arguments

    def parsed_arguments(self):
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
        if isinstance(parts[-1], ImagePart):
            assert stored.content[-1] == parts[-1]
            assert request[-1]["content"][-1] == parts[-1].to_dict()
        else:
            assert stored.content[-1].content == "attachment contents"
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
        await asked(env.controller, event)
        assert [m for m in llm.call_log[-1] if m["role"] == "user"] == [
            {"role": "user", "content": "original request"}
        ]

    @pytest.mark.parametrize("native", [True, False])
    async def test_a_call_of_a_renamed_tool_carries_its_current_name(self, native):
        class Renamed(_DummyEchoTool):
            tool_name = "search_history"

        text, calls = "[/search_memory]\n@@query=x\n[search_memory/]", []
        if native:
            text = "Searching."
            calls = [_NativeToolCall("c1", "search_memory", '{"query": "x"}')]
        env = TestAgentBuilder().with_llm(_NativeScriptedLLM([(text, calls)])).build()
        env.controller.config.tool_format = "native" if native else "bracket"
        env.registry.register_tool(Renamed())
        events = await asked(env.controller, create_user_input_event("go"))
        (call,) = [event for event in events if isinstance(event, ToolCallEvent)]
        assert call.name == "search_history" and call.args["query"] == "x"


class TestWhatComesWithTheText:
    @pytest.mark.parametrize("tool_format", ["native", "bracket"])
    async def test_an_answer_keeps_its_picture_and_reasoning_behind_its_text(
        self, tool_format
    ):
        env = TestAgentBuilder().with_llm_script(["Here it is."]).build()
        env.controller.config.tool_format = tool_format
        picture = ImagePart(url="https://x/a.png", detail="high")
        env.llm.last_assistant_content_parts = [picture]
        env.llm.last_assistant_extra_fields = {"reasoning_content": "plan"}
        events = await asked(env.controller, create_user_input_event("draw"))
        shown = [event for event in events if isinstance(event, AssistantImageEvent)]
        assert [(one.url, one.detail) for one in shown] == [("https://x/a.png", "high")]
        answer = env.controller.answer
        assert answer.content == [TextPart("Here it is."), picture]
        assert answer.extra_fields == {"reasoning_content": "plan"}


class _DummyEchoTool:
    """A minimal tool just used for native call name resolution."""

    @property
    def tool_name(self):
        return "echo"

    @property
    def description(self):
        return "echo"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def execute(self, args, context=None):
        return ToolResult(output="ok")


class TestMessageOfAnEvent:
    @pytest.mark.parametrize("running", [False, True])
    def test_the_parts_stay_in_order_behind_the_running_jobs(self, running):
        c = TestAgentBuilder().with_llm_script(["x"]).build().controller
        if running:
            job = JobStatus(
                job_id="bash_y",
                job_type=JobType.TOOL,
                type_name="bash",
                state=JobState.RUNNING,
            )
            c.job_store.register(job)
        parts = [
            TextPart(text="before"),
            TextPart(text=""),
            FilePart(name="a.txt", content="A"),
            ImagePart(url="https://x/i.png"),
            TextPart(text="after"),
        ]
        [message] = c.messages_of([create_user_input_event(parts)])
        told = message.content[: -len(parts)]
        assert message.content[-len(parts) :] == parts
        assert ["bash_y" in one.text for one in told] == ([True] if running else [])


def _file_item(**file_fields):
    return {"type": "file", "file": dict(file_fields)}


def _joined_text(parts):
    return " ".join(p.get("text", "") for p in parts if p.get("type") == "text")


class TestResolveMessageFilesIdentity:
    def _ctrl(self):
        return TestAgentBuilder().with_llm_script(["x"]).build().controller

    @pytest.mark.parametrize(
        "ref, name",
        [
            ("zero.txt", "zero.txt"),
            ("²", "²"),
            ("00", "zero.txt"),
            ("٠٠", "zero.txt"),
            ("００", "zero.txt"),
            ("0٠０", "zero.txt"),
            ("٠" * 5000, "zero.txt"),
        ],
        ids="name digit-name ascii arabic fullwidth mixed long-zero".split(),
    )
    async def test_a_reference_becomes_the_file_it_names(self, ref, name):
        content = [
            _file_item(name=name, content="ZERO-FILE"),
            {"type": "text", "text": f"before [[file:{ref}]] after"},
        ]
        out = await self._ctrl().given.resolved([{"role": "user", "content": content}])
        text = _joined_text(out[0]["content"])
        assert text.index("before") < text.index("ZERO-FILE") < text.index("after")
        assert text.count("ZERO-FILE") == 1
        assert "[[file:" not in text

    @pytest.mark.parametrize("ref", ["nope", "9" * 5000], ids=["name", "oversized"])
    async def test_a_reference_to_no_file_stays_as_it_was_written(self, ref):
        content = [
            {"type": "text", "text": f"missing [[file:{ref}]] here"},
            _file_item(name="real.txt", content="REAL"),
        ]
        out = await self._ctrl().given.resolved([{"role": "user", "content": content}])
        text = _joined_text(out[0]["content"])
        assert f"[[file:{ref}]]" in text and "REAL" in text

    @pytest.mark.parametrize("path", [None, "dup.txt"])
    async def test_a_reference_to_two_files_leaves_both_in_the_message(self, path):
        """Raising would fail this turn and every later one of the conversation."""
        c = self._ctrl()
        name = "other.txt" if path else "dup.txt"
        content = [
            {"type": "text", "text": "see [[file:dup.txt]]"},
            _file_item(name="dup.txt", content="FILE-A"),
            _file_item(name=name, content="FILE-B", **({"path": path} if path else {})),
        ]
        out = await c.given.resolved([{"role": "user", "content": content}])
        text = _joined_text(out[0]["content"])
        assert "[[file:dup.txt]]" in text and "FILE-A" in text
        assert ("other.txt" if path else "FILE-B") in text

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
        out = await c.given.resolved(msgs)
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
        out = await c.given.resolved(msgs)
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

    async def test_repeat_refs_expand_many_times(self):
        c = self._ctrl()
        content = [
            {"type": "text", "text": "[[file:0]] and [[file:0]]"},
            _file_item(name="once.txt", content="ONCE"),
        ]
        out = await c.given.resolved([{"role": "user", "content": content}])
        assert _joined_text(out[0]["content"]).count("ONCE") == 2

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
        out = await c.given.resolved(msgs)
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
        await c.given.resolved(msgs)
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
        for replacement in ("FILE_B", "FILE_B_REPLACED"):
            parts[2]["file"]["content"] = replacement
            out = await c.given.resolved([{"role": "user", "content": parts}])
            text = _joined_text(out[0]["content"])
            assert (
                text.index("Read the referenced attachment:")
                < text.index(replacement)
                < text.index("FILE_A")
                < text.index("FILE_C")
            )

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
        out = await c.given.resolved(msgs)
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
            conversation.rebuild([0, len(conversation) - 1])

        env.controller.fit_context = fit
        await env.inject("second")
        assert fitted == ["second"]
        sent = [m["content"] for m in env.llm.last_messages if m["role"] != "system"]
        assert sent == ["second"]
