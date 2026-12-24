"""Generate and edit images through the Codex subscription's Images endpoints."""

import asyncio
from typing import Any, ClassVar

from kohakuterrarium.builtins.tools.media.image_inputs import (
    ImageInputError,
    file_data_url,
    file_digest,
    inline_url,
    recent_image_references,
    size_of,
)
from kohakuterrarium.builtins.tools.network import policy_of, refusal
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.codex.image.client import (
    GIF_FRAME_MS,
    GIF_FRAMES,
    IMAGE_MODEL,
    MAX_EDIT_IMAGES,
    CodexImageClient,
    CodexImageError,
)
from kohakuterrarium.llm.cost import identity
from kohakuterrarium.llm.media.made import Made, usage_in
from kohakuterrarium.llm.profiles.companies import PROVIDERS, info
from kohakuterrarium.llm.profiles.types import model_identity_for
from kohakuterrarium.llm.recovery.service import service_refusal, told_of
from kohakuterrarium.modules.plugin.usage import record_made
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.session.pearls.generated import MADE_OF, content_digest
from kohakuterrarium.utils.limits import is_open
from kohakuterrarium.utils.refusal import Refusal

_GUIDANCE = (
    "For a new image call image_gen with only prompt. To edit, list the target "
    "files in referenced_image_paths; use num_last_images_to_include only for "
    "conversation images that have no file. If you have not seen a local image yet, "
    "read it first. Each image takes a minute or more: generate directly, without "
    "asking to confirm. Always edit images with image_gen, never with python or bash."
)
_NO_IMAGE_HINT = (
    "To create a new image, call image_gen again with only prompt (omit "
    "num_last_images_to_include); to edit a file, pass referenced_image_paths."
)


@register_builtin("image_gen")
class ImageGenTool(BaseTool):
    """Text-to-image and image editing with the model Codex uses."""

    execution_mode = ExecutionMode.BACKGROUND
    needs_context = True
    network_access = True
    path_arguments: ClassVar[dict[str, str]] = {"referenced_image_paths": "read"}

    def __init__(self, config=None, *, client: CodexImageClient | None = None):
        super().__init__(config=config)
        self._client = client
        self.gif = False
        self.refresh_runtime_options(dict(self.config.extra))

    @property
    def tool_name(self) -> str:
        return "image_gen"

    @property
    def description(self) -> str:
        return (
            "Generate or edit a raster image. Use it whenever a picture, mockup or "
            "photo edit helps. Not for diagrams from code - use bash to render the "
            "source."
        )

    def prompt_contribution(self) -> str | None:
        return _GUIDANCE

    def runtime_option_schema(self) -> dict[str, dict[str, Any]]:
        return {
            "model": {
                "type": "string",
                "default": IMAGE_MODEL,
                "doc": "Default Codex image-generation model.",
            },
            "gif": {
                "type": "bool",
                "default": False,
                "doc": "Offer animated GIF output (needs a backend with GIF enabled).",
            },
        }

    def refresh_runtime_options(self, options: dict[str, Any]) -> None:
        self.model = str(options.get("model") or IMAGE_MODEL).strip() or IMAGE_MODEL
        self.gif = bool(options.get("gif", False))

    def get_parameters_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "description": "Image instructions: a scene to create, or the changes to make",
            },
            "transparent_background": {
                "type": "boolean",
                "description": "Transparent background, for cutouts and stickers (default false)",
            },
            "referenced_image_paths": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": MAX_EDIT_IMAGES,
                "description": "Edit only: local images to edit. Omit for a new image",
            },
            "num_last_images_to_include": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_EDIT_IMAGES,
                "description": (
                    "Edit only: how many recent conversation images to edit, "
                    "newest first. Omit for a new image"
                ),
            },
        }
        if self.gif:
            properties["gif"] = {
                "type": "object",
                "description": "Make a looping GIF; {} keeps the defaults",
                "properties": {
                    "frame_count": {
                        "type": "integer",
                        "minimum": GIF_FRAMES[0],
                        "maximum": GIF_FRAMES[1],
                    },
                    "frame_duration_ms": {
                        "type": "integer",
                        "minimum": GIF_FRAME_MS[0],
                        "maximum": GIF_FRAME_MS[1],
                    },
                },
            }
        return {"type": "object", "properties": properties, "required": ["prompt"]}

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None, **kwargs: Any
    ) -> ToolResult:
        gif = args.get("gif")
        if gif is not None and not self.gif:
            return ToolResult(error="GIF output is not enabled for image_gen")
        options = {
            "model": self.model,
            "transparent_background": bool(args.get("transparent_background", False)),
            "gif": gif,
        }
        prompt = str(args.get("prompt") or "")
        answer: dict[str, Any] = {}
        options["told"] = answer.update
        # Both may be set anew while the picture is made.
        model, provider = self.model, _provider_of(context)
        try:
            images, sources = await self._input_images(args, context)
            client = self._client or _client_for(context)
            with policy_of(context):
                if reason := refusal(client.base_url):
                    return ToolResult(
                        error=f"SandboxViolation[network]: image_gen: {reason}"
                    )
            if images:
                parts = await client.edit(prompt, images, **options)
            else:
                parts = await client.generate(prompt, **options)
        except (CodexImageError, LLMNotConfiguredError) as exc:
            return ToolResult(error=told_of(_refusal_of(exc, context), exc))
        except (ImageInputError, ValueError) as exc:
            return ToolResult(error=str(exc))
        made = Made(
            model,
            pictures=len(parts),
            size=await asyncio.to_thread(size_of, parts),
            usage=usage_in(answer),
        )
        record_made(getattr(context, "agent", None), self.tool_name, made, provider)
        return ToolResult(
            output=parts,
            metadata={
                "image_count": len(parts),
                "edited_images": len(images),
                "_image_artifact_subdir": "generated_images",
                MADE_OF: {"title": prompt, "sources": sources},
            },
        )

    async def _input_images(
        self, args: dict[str, Any], context: ToolContext | None
    ) -> tuple[list[str], list[str]]:
        """The images to edit as inline URLs, and the content hash of each."""
        paths = args.get("referenced_image_paths") or []
        last = args.get("num_last_images_to_include")
        if paths and last is not None:
            raise ImageInputError(
                "provide only one of referenced_image_paths or num_last_images_to_include"
            )
        if paths:
            if len(paths) > MAX_EDIT_IMAGES:
                raise ImageInputError(
                    f"referenced_image_paths takes at most {MAX_EDIT_IMAGES} paths"
                )
            resolved = [resolve_tool_path(str(path), context) for path in paths]
            for path in resolved:
                if not is_open(path):
                    raise ImageInputError(f"{path} is outside the folders you may use")
            images = [await asyncio.to_thread(file_data_url, p) for p in resolved]
            return images, [await asyncio.to_thread(file_digest, p) for p in resolved]
        if last is not None:
            if isinstance(last, bool) or not isinstance(last, int):
                raise ImageInputError(
                    "num_last_images_to_include must be a whole number"
                )
            if not 1 <= last <= MAX_EDIT_IMAGES:
                raise ImageInputError(
                    f"num_last_images_to_include must be from 1 to {MAX_EDIT_IMAGES}"
                )
            conversation = getattr(
                getattr(getattr(context, "agent", None), "controller", None),
                "conversation",
                None,
            )
            if conversation is None:
                raise ImageInputError("the conversation is not available to this tool")
            urls = recent_image_references(
                conversation.get_messages(), last, none_hint=_NO_IMAGE_HINT
            )
            return [inline_url(u) for u in urls], [content_digest(u) for u in urls]
        return [], []


def _provider_of(context: ToolContext | None) -> str:
    """Who makes the images: the agent's own Codex backend, else ChatGPT."""
    llm = getattr(getattr(context, "agent", None), "llm", None)
    _, api_key = getattr(llm, "image_endpoint", None) or (None, None)
    return identity(llm)[0] if api_key else "codex"


def _refusal_of(exc: Exception, context: ToolContext | None) -> Refusal | None:
    """Who refused the image: the agent's own Codex backend, else ChatGPT."""
    llm = getattr(getattr(context, "agent", None), "llm", None)
    _, api_key = getattr(llm, "image_endpoint", None) or (None, None)
    if not api_key:
        return service_refusal(exc, info("codex").name, "codex", signed_in=True)
    provider = model_identity_for(llm).provider or "codex"
    return service_refusal(
        exc, info(provider).name, provider, own=provider not in PROVIDERS
    )


def _client_for(context: ToolContext | None) -> CodexImageClient:
    """A client for the agent's own Codex backend (custom URL, API key), else the login."""
    llm = getattr(getattr(context, "agent", None), "llm", None)
    endpoint = getattr(llm, "image_endpoint", None)
    if isinstance(endpoint, tuple):
        base_url, api_key = endpoint
        return CodexImageClient(base_url=base_url, api_key=api_key)
    return CodexImageClient()
