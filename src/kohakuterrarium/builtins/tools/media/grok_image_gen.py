"""Generate and edit Grok Imagine images through the official Images API."""

import asyncio
from typing import Any

from kohakuterrarium.builtins.tools.media.image_inputs import (
    ImageInputError,
    local_file,
    pearl_picture,
    size_of,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.grok.auth import XAI_HOST, GrokAuthError
from kohakuterrarium.llm.grok.image_gen import (
    DEFAULT_GROK_IMAGE_MODEL,
    GROK_IMAGE_MODEL_SUGGESTIONS,
    GrokImageClient,
)
from kohakuterrarium.llm.grok.media import PROVIDER, GrokMediaError, said_no
from kohakuterrarium.llm.media.made import MediaMade, usage_in
from kohakuterrarium.modules.plugin.usage import record_made
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.session.pearls.generated import MADE_OF, Made, content_digest


@register_builtin("grok_image_gen")
class GrokImageGenTool(BaseTool):
    """Use a selectable xAI image model without treating it as a chat model."""

    execution_mode = ExecutionMode.BACKGROUND
    needs_context = True
    network_hosts = (XAI_HOST,)

    def __init__(self, config=None, *, client: GrokImageClient | None = None):
        super().__init__(config=config)
        self.client = client or GrokImageClient()
        self.model = DEFAULT_GROK_IMAGE_MODEL
        self.refresh_runtime_options(dict(self.config.extra))

    @property
    def tool_name(self) -> str:
        return "grok_image_gen"

    @property
    def description(self) -> str:
        return (
            "Generate or edit an image with xAI's image endpoint. Use it for pictures, "
            "illustrations and photo edits on xAI. Not for other providers - use "
            "image_gen."
        )

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Image instructions"},
                "title": {
                    "type": "string",
                    "description": "A new image's short name, also of its file",
                },
                "pearl": {
                    "type": "string",
                    "description": "The image to change, by the id its result gave",
                },
                "model": {
                    "type": "string",
                    "description": "xAI image model, not a language model",
                },
                "action": {
                    "type": "string",
                    "enum": ["generate", "edit"],
                    "default": "generate",
                },
                "image_url": {
                    "type": "string",
                    "description": "Source image URL for edit, unless pearl names it",
                },
                "n": {"type": "integer", "minimum": 1, "maximum": 10},
                "aspect_ratio": {
                    "type": "string",
                    "enum": [
                        "auto",
                        "1:1",
                        "16:9",
                        "9:16",
                        "4:3",
                        "3:4",
                        "3:2",
                        "2:3",
                        "2:1",
                        "1:2",
                        "19.5:9",
                        "9:19.5",
                        "20:9",
                        "9:20",
                    ],
                },
                "resolution": {"type": "string", "enum": ["1k", "2k"]},
                "quality": {"type": "string", "enum": ["low", "medium"]},
            },
            "required": ["prompt"],
        }

    def runtime_option_schema(self) -> dict[str, dict[str, Any]]:
        return {
            "model": {
                "type": "string",
                "default": DEFAULT_GROK_IMAGE_MODEL,
                "suggestions": list(GROK_IMAGE_MODEL_SUGGESTIONS),
                "doc": "Default xAI image-generation model.",
            }
        }

    def refresh_runtime_options(self, options: dict[str, Any]) -> None:
        self.model = str(options.get("model") or DEFAULT_GROK_IMAGE_MODEL)

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> list[tuple[str, Any]]:
        path = local_file(args.get("image_url"))
        return [("read", path)] if path else []

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None, **kwargs: Any
    ) -> ToolResult:
        effective = dict(args)
        effective.setdefault("model", self.model)
        action = str(effective.pop("action", "generate"))
        title = str(effective.pop("title", None) or "")
        pearl = str(effective.pop("pearl", None) or "").strip()
        source = content_digest(str(effective.get("image_url") or ""))
        if pearl:
            action = "edit"
            try:
                effective["image_url"], source = await pearl_picture(pearl, context)
            except ImageInputError as exc:
                return ToolResult(error=str(exc))
        ask = self.client.edit if action == "edit" else self.client.generate
        answer: dict[str, Any] = {}
        try:
            parts = await ask(effective, answer.update)
        except (GrokMediaError, GrokAuthError, LLMNotConfiguredError) as exc:
            return ToolResult(error=said_no(exc))
        made = MediaMade(
            effective["model"],
            pictures=len(parts),
            size=await asyncio.to_thread(size_of, parts),
            usage=usage_in(answer),
        )
        record_made(getattr(context, "agent", None), self.tool_name, made, PROVIDER)
        return ToolResult(
            output=parts,
            metadata={
                "model": effective["model"],
                "image_count": len(parts),
                "_image_artifact_subdir": "generated_images",
                MADE_OF: Made(
                    str(args.get("prompt") or ""),
                    title=title,
                    sources=(source,) if action == "edit" and source else (),
                    pearl=pearl.partition("@")[0],
                ),
            },
        )
