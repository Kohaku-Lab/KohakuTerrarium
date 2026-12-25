"""Tests for the ``image_gen`` tool and its input-image helpers."""

import base64
import io
from types import SimpleNamespace

import pytest
from PIL import Image

from kohakuterrarium.builtins.tools.canvas.tool import CanvasTool
from kohakuterrarium.builtins.tools.media.image_gen import ImageGenTool, _client_for
from kohakuterrarium.builtins.tools.media.image_inputs import (
    ImageInputError,
    file_data_url,
    recent_image_references,
)
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.llm.message import ImagePart, Message
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.read import list_pearls
from kohakuterrarium.session.store import SessionStore
from tests.helpers.pearl_agents import RecordedAgent

PNG = "data:image/png;base64,iVBORw0KGgo="


class _Client:
    base_url = "https://images.example/v1"

    def __init__(self):
        self.calls = []
        self.picture = PNG

    async def generate(self, prompt, told=None, **options):
        self.calls.append(("generate", prompt, options))
        return [ImagePart(url=self.picture)]

    async def edit(self, prompt, images, told=None, **options):
        self.calls.append(("edit", prompt, images, options))
        return [ImagePart(url=self.picture)]


class _Conversation:
    def __init__(self, messages):
        self._messages = messages

    def get_messages(self):
        return list(self._messages)


def _context(tmp_path, messages=()):
    controller = type("C", (), {"conversation": _Conversation(messages)})()
    agent = type("A", (), {"controller": controller})()
    return ToolContext(agent_name="a", session=None, working_dir=tmp_path, agent=agent)


def _png(path, size=(8, 8)):
    Image.new("RGB", size, (200, 30, 30)).save(path)
    return path


class TestSchema:
    def test_arguments_follow_the_codex_tool(self):
        schema = ImageGenTool().get_parameters_schema()
        assert list(schema["properties"]) == [
            "prompt",
            "title",
            "pearl",
            "transparent_background",
            "referenced_image_paths",
            "num_last_images_to_include",
        ]
        assert schema["required"] == ["prompt"]

    def test_runtime_option_schema_defaults_to_sunburst_model(self):
        tool = ImageGenTool()
        schema = tool.runtime_option_schema()
        assert schema["model"]["default"] == "gpt-image-2.6-sunburst"
        assert tool.model == "gpt-image-2.6-sunburst"

    def test_gif_is_offered_only_when_the_option_is_on(self):
        tool = ImageGenTool()
        tool.refresh_runtime_options({"gif": True})
        assert "gif" in tool.get_parameters_schema()["properties"]

    def test_the_tool_runs_locally_and_carries_guidance(self):
        tool = ImageGenTool()
        assert not tool.is_provider_native
        assert "referenced_image_paths" in tool.prompt_contribution()

    def test_guidance_leads_with_creating_a_new_image(self):
        guidance = ImageGenTool().prompt_contribution()
        assert guidance.startswith("For a new image")
        assert guidance.index("short title") < guidance.index("referenced_image_paths")


class TestExecute:
    @pytest.mark.asyncio
    async def test_a_prompt_alone_generates(self, tmp_path):
        client = _Client()
        result = await ImageGenTool(client=client).execute(
            {"prompt": "frog", "transparent_background": True}, _context(tmp_path)
        )
        assert result.success and result.has_images()
        assert client.calls == [
            (
                "generate",
                "frog",
                {
                    "model": "gpt-image-2.6-sunburst",
                    "transparent_background": True,
                    "gif": None,
                },
            )
        ]
        assert result.metadata["_image_artifact_subdir"] == "generated_images"

    @pytest.mark.asyncio
    async def test_runtime_model_option_overrides_default_model(self, tmp_path):
        client = _Client()
        tool = ImageGenTool(client=client)
        tool.refresh_runtime_options({"model": "gpt-image-2.5"})
        result = await tool.execute({"prompt": "frog"}, _context(tmp_path))
        assert result.success and client.calls[0][2]["model"] == "gpt-image-2.5"

    @pytest.mark.asyncio
    async def test_referenced_paths_become_inline_images_for_an_edit(self, tmp_path):
        _png(tmp_path / "a.png")
        client = _Client()
        result = await ImageGenTool(client=client).execute(
            {"prompt": "hat", "referenced_image_paths": ["a.png"]}, _context(tmp_path)
        )
        assert result.success
        kind, _, images, _ = client.calls[0]
        assert kind == "edit" and images[0].startswith("data:image/png;base64,")

    @pytest.mark.asyncio
    async def test_recent_conversation_images_feed_an_edit(self, tmp_path):
        messages = [
            Message(role="tool", content=[ImagePart(url=PNG)], tool_call_id="t"),
            Message(role="user", content="more"),
        ]
        client = _Client()
        result = await ImageGenTool(client=client).execute(
            {"prompt": "blue", "num_last_images_to_include": 1},
            _context(tmp_path, messages),
        )
        assert result.success and client.calls[0][2] == [PNG]

    @pytest.mark.asyncio
    async def test_images_come_from_the_folder_of_the_agents_session(
        self, tmp_path, monkeypatch
    ):
        """A user's session is outside the shared folder, which may use its names."""
        own, shared = tmp_path / "users/1/sessions", tmp_path / "sessions"
        monkeypatch.setenv("KT_SESSION_DIR", str(shared))
        for folder, names, color in (
            (own, ("s",), (200, 0, 0)),
            (shared, ("s", "other"), (0, 0, 200)),
        ):
            for name in names:
                (folder / f"{name}.artifacts").mkdir(parents=True)
                image = Image.new("RGB", (4, 4), color)
                image.save(folder / f"{name}.artifacts" / f"{name}.png")
        client, executor = _Client(), Executor()
        executor.register_tool(ImageGenTool(client=client))

        async def edit(name):
            url = f"/api/sessions/{name}/artifacts/{name}.png"
            message = Message(role="user", content=[ImagePart(url=url)])
            executor._agent = _context(tmp_path, [message]).agent
            executor._agent.session_store = SimpleNamespace(
                path=str(own / "s.kohakutr")
            )
            args = {"prompt": "blue", "num_last_images_to_include": 1}
            job = await executor.submit("image_gen", args, is_direct=True)
            return await executor.wait_for(job)

        assert (await edit("s")).error is None
        mine = (own / "s.artifacts" / "s.png").read_bytes()
        sent = client.calls[0][2][0].split(",", 1)[1]
        assert base64.b64decode(sent) == mine
        assert "could not be loaded" in (await edit("other")).error
        assert len(client.calls) == 1

    @pytest.mark.asyncio
    async def test_no_conversation_image_explains_create_and_edit(self, tmp_path):
        client = _Client()
        result = await ImageGenTool(client=client).execute(
            {"prompt": "frog", "num_last_images_to_include": 1}, _context(tmp_path)
        )
        assert not result.success and client.calls == []
        assert result.error == (
            "the conversation holds no images to edit (1 requested). To create a "
            "new image, call image_gen again without "
            "num_last_images_to_include; to edit a file, pass "
            "referenced_image_paths."
        )

    @pytest.mark.asyncio
    async def test_too_few_conversation_images_name_the_count_available(self, tmp_path):
        messages = [Message(role="user", content=[ImagePart(url=PNG)])]
        client = _Client()
        result = await ImageGenTool(client=client).execute(
            {"prompt": "blue", "num_last_images_to_include": 3},
            _context(tmp_path, messages),
        )
        assert not result.success and client.calls == []
        assert result.error == (
            "the conversation holds only 1 image(s) (3 requested). Pass "
            "num_last_images_to_include of at most 1, or list the files in "
            "referenced_image_paths."
        )
        assert "create a new image" not in result.error

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("args", "message"),
        [
            ({"num_last_images_to_include": 6}, "from 1 to 5"),
            (
                {"referenced_image_paths": [f"i_{n:016x}" for n in range(6)]},
                "at most 5",
            ),
            ({"referenced_image_paths": ["missing.png"]}, "not found"),
            ({"num_last_images_to_include": 2}, "holds no images to edit"),
            ({"gif": {}}, "not enabled"),
        ],
    )
    async def test_bad_arguments_return_an_error_and_send_nothing(
        self, tmp_path, args, message
    ):
        client = _Client()
        result = await ImageGenTool(client=client).execute(
            {"prompt": "x", **args}, _context(tmp_path)
        )
        assert not result.success and message in result.error
        assert client.calls == []


class TestInputs:
    def test_a_large_local_image_is_downscaled(self, tmp_path):
        path = _png(tmp_path / "big.png", size=(4096, 1024))
        url = file_data_url(path)
        data = base64.b64decode(url.split(",", 1)[1])
        assert max(Image.open(io.BytesIO(data)).size) == 2048

    def test_a_file_that_is_not_an_image_is_refused(self, tmp_path):
        path = tmp_path / "x.png"
        path.write_text("nope")
        with pytest.raises(ImageInputError, match="not a readable image"):
            file_data_url(path)

    def test_recent_images_come_newest_first_across_messages(self):
        old, new = "data:image/png;base64,AA", "data:image/png;base64,BB"
        messages = [
            Message(role="user", content=[ImagePart(url=old)]),
            Message(role="tool", content=[ImagePart(url=new)], tool_call_id="t"),
        ]
        assert recent_image_references(messages, 2) == [new, old]

    def test_no_images_without_a_hint_points_at_files_and_attachments(self):
        with pytest.raises(ImageInputError) as info:
            recent_image_references([Message(role="user", content="hi")], 1)
        assert str(info.value) == (
            "the conversation holds no images to edit (1 requested). Pass "
            "referenced_image_paths or ask the user to attach them."
        )

    def test_no_images_uses_the_caller_hint(self):
        with pytest.raises(ImageInputError) as info:
            recent_image_references([], 2, none_hint="Do X.")
        assert str(info.value) == (
            "the conversation holds no images to edit (2 requested). Do X."
        )


class TestBackendSelection:
    def test_a_custom_codex_backend_supplies_the_endpoint_and_key(self, tmp_path):
        llm = type(
            "L", (), {"image_endpoint": ("https://corp.example/codex", "sk-1")}
        )()
        context = _context(tmp_path)
        context.agent.llm = llm
        client = _client_for(context)
        assert (client.base_url, client.api_key) == (
            "https://corp.example/codex",
            "sk-1",
        )

    def test_other_providers_use_the_chatgpt_login(self, tmp_path):
        context = _context(tmp_path)
        context.agent.llm = object()
        client = _client_for(context)
        assert client.api_key is None and client.base_url.endswith("/backend-api/codex")


class TestPearls:
    async def test_a_picture_is_kept_and_its_edit_is_the_next_version(self, tmp_path):
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            agent = RecordedAgent(store)
            executor = Executor()
            executor._agent = agent
            executor._working_dir = tmp_path
            client = _Client()
            executor.register_tool(ImageGenTool(client=client))

            async def call(**args):
                job = await executor.submit(
                    "image_gen", {"prompt": "a fox", **args}, is_direct=True
                )
                result = await executor.wait_for(job)
                assert result.error is None
                assert not [key for key in result.metadata if key.startswith("_made")]
                await agent.recorder.drain()
                return result, list_pearls(store, "alice")

            result, (pearl,) = await call()
            made = result.metadata["artifacts"][0]["relative_path"]
            assert pearl["versions"][0]["artifact"] == made
            assert pearl["title"] == "a fox"
            local = _png(tmp_path / "fox.png")
            canvas = CanvasTool()
            context = ToolContext(
                agent_name="a", session=None, working_dir=tmp_path, agent=agent
            )
            edit = {"action": "edit", "pearl": pearl["pearl_id"], "version": 1}
            assert (await canvas._execute({**edit, "path": "fox.png"}, context)).success
            _, pearls = await call(referenced_image_paths=[str(local)])
            assert [len(p["versions"]) for p in pearls] == [3]
            # The logo is put on the first version, which it takes by its id.
            client.picture = "data:image/png;base64,iVBORw0KGgoB"
            logo = _png(tmp_path / "logo.png", (4, 4))
            told, pearls = await call(
                pearl=f"{pearl['pearl_id']}@2",
                referenced_image_paths=[str(logo)],
                title="Fox with logo",
            )
            assert [len(p["versions"]) for p in pearls] == [4]
            assert len(client.calls[-1][2]) == 2
            assert "version 4" in str(told.output[0].text)
            _, pearls = await call(
                referenced_image_paths=[f"{pearl['pearl_id']}@2"], title="Hare"
            )
            assert [p["title"] for p in pearls] == ["Fox with logo", "Hare"]
            made = pearls[-1]["versions"][0]["artifact"]
            assert made.endswith("/Hare.png")
        finally:
            store.close()
