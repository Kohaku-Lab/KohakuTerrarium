"""Draw and change pictures with the picture model that is chosen."""

import asyncio
from typing import Any, ClassVar

from kohakuterrarium.builtins.tools.media.image_inputs import (
    ImageInputError,
    file_picture,
    inline_url,
    is_pearl,
    last_images,
    local_file,
    pearl_picture,
    recent_image_references,
    size_of,
)
from kohakuterrarium.builtins.tools.network import policy_of, refusal
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.codex.image.client import (
    GIF_FRAME_MS,
    GIF_FRAMES,
    CodexImageError,
)
from kohakuterrarium.llm.cost import identity
from kohakuterrarium.llm.grok.auth import GrokAuthError
from kohakuterrarium.llm.grok.media import GrokMediaError, said_no
from kohakuterrarium.llm.media.made import MediaMade, usage_in
from kohakuterrarium.llm.message import TextPart
from kohakuterrarium.llm.pictures.choice import (
    CREATURE_DECIDES,
    MOST_LAST,
    PictureChoice,
    choice_for,
    get_last_pictures,
    list_pictures,
)
from kohakuterrarium.llm.pictures.draw import draw
from kohakuterrarium.llm.pictures.order import Drawn, PictureError, PictureOrder
from kohakuterrarium.llm.pictures.models import CODEX, SIZES
from kohakuterrarium.llm.profiles.companies import PROVIDERS, info
from kohakuterrarium.llm.recovery.service import service_refusal, told_of
from kohakuterrarium.modules.plugin.usage import record_made
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
    resolve_tool_path,
)
from kohakuterrarium.session.pearls.generated import MADE_OF, Made, content_digest
from kohakuterrarium.utils.limits import is_open
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_GUIDANCE = (
    "For a new image call image_gen with prompt and a short title. To change an image "
    "you made, pass its id as pearl and say only what changes: that is its next "
    "version. Other images, such as a logo or a style to keep to, go into "
    "referenced_image_paths{recent}. If you have not seen a local image yet, read it "
    "first. Each image takes a minute or more: generate directly, without "
    "asking to confirm. Always edit images with image_gen, never with python or bash."
)
_RECENT = (
    "; use num_last_images_to_include only for conversation images without id or file"
)
_NO_IMAGE_HINT = (
    "To create a new image, call image_gen again without "
    "num_last_images_to_include; to edit a file, pass referenced_image_paths."
)
_LAST = "num_last_images_to_include"
_MOST_AT_ONCE = 10


@register_builtin("image_gen")
class ImageGenTool(BaseTool):
    """Text-to-image and image editing with the picture model the user chose."""

    works = "here_with_files"
    execution_mode = ExecutionMode.BACKGROUND
    needs_context = True
    network_access = True
    path_arguments: ClassVar[dict[str, str]] = {"referenced_image_paths": "read"}

    def __init__(self, config=None):
        super().__init__(config=config)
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
        return _GUIDANCE.format(recent=_RECENT if self._creature_decides else "")

    def runtime_option_schema(self) -> dict[str, dict[str, Any]]:
        return {
            "model": {
                "type": "string",
                "max_length": 256,
                "suggestions": [one.selector for one in list_pictures()],
                "default_in": "models",
                "doc": "The picture model, as provider/model. Unset: the one of "
                "Settings > Models.",
            },
            "last_pictures": {
                "type": "int",
                "min": CREATURE_DECIDES,
                "max": MOST_LAST,
                "default_in": "models",
                "doc": "How many of the last pictures of the conversation go along with "
                "every request. -1: the creature decides. Unset: as in Settings > Models.",
            },
            "gif": {
                "type": "bool",
                "default": False,
                "doc": "Offer animated GIF output (needs a model that makes them).",
            },
        }

    def refresh_runtime_options(self, options: dict[str, Any]) -> None:
        self.model = str(options.get("model") or "").strip()
        last = options.get("last_pictures")
        self._last = None if last in (None, "") else int(last)
        self.gif = bool(options.get("gif", False))

    def join(self, other: "ImageGenTool") -> None:
        """Listed twice, once by the name that meant Grok: the other one counts."""
        if self.model.startswith("grok"):
            self.config = other.config
            self.refresh_runtime_options(dict(self.config.extra))

    @property
    def last_pictures(self) -> int:
        """How many of the last pictures go along, or that the creature decides it."""
        return get_last_pictures() if self._last is None else self._last

    @property
    def _creature_decides(self) -> bool:
        return self.last_pictures == CREATURE_DECIDES

    def get_parameters_schema(self) -> dict[str, Any]:
        properties: dict[str, Any] = {
            "prompt": {
                "type": "string",
                "description": "Image instructions: a scene to create, or the changes to make",
            },
            "title": {
                "type": "string",
                "description": "A new image's short name, also of its file: 'Cart icon'",
            },
            "pearl": {
                "type": "string",
                "description": (
                    "The image to change, by the id its result gave (i_...; "
                    "i_...@1 from version 1)"
                ),
            },
            "transparent_background": {
                "type": "boolean",
                "description": "Transparent background, for cutouts and stickers (default false)",
            },
            "referenced_image_paths": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": MOST_LAST,
                "description": "Images to work from: files or ids (i_..., i_...@1)",
            },
            _LAST: {
                "type": "integer",
                "minimum": 1,
                "maximum": MOST_LAST,
                "description": (
                    "How many recent conversation images to work from, newest "
                    "first. Omit for a new image"
                ),
            },
            "aspect_ratio": {
                "type": "string",
                "description": "Width to height, such as 16:9; omit to let the model choose",
            },
            "resolution": {"type": "string", "enum": list(SIZES)},
            "quality": {"type": "string", "enum": ["low", "medium", "high"]},
            "n": {
                "type": "integer",
                "minimum": 1,
                "maximum": _MOST_AT_ONCE,
                "description": "How many variants to draw (default 1); each one costs",
            },
        }
        if not self._creature_decides:
            del properties[_LAST]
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

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> list[tuple[str, Any]]:
        path = local_file(args.get("image_url"))
        return [("read", path)] if path else []

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None, **kwargs: Any
    ) -> ToolResult:
        gif = args.get("gif")
        if gif is not None and not self.gif:
            return ToolResult(error="GIF output is not enabled for image_gen")
        prompt = str(args.get("prompt") or "")
        llm = getattr(getattr(context, "agent", None), "llm", None)

        # The option may be set anew while the picture is made.
        asked, choice, own = self.model, None, None
        provider = identity(llm)[0]
        with policy_of(context):
            try:
                choice = await choice_for(asked, provider)
                own = _own_endpoint(llm, choice, asked)
                provider = (own and provider) or choice.provider
                images, sources = await self._input_images(args, context, choice)
                order = PictureOrder(
                    prompt,
                    images=tuple(images),
                    transparent=bool(args.get("transparent_background", False)),
                    ratio=_ratio(args.get("aspect_ratio")),
                    size=str(args.get("resolution") or "").upper(),
                    quality=_unless_auto(args.get("quality")),
                    count=_count(args.get("n")),
                    gif=gif,
                )
                drawn, notes = await draw(
                    choice,
                    order,
                    refuses=refusal,
                    endpoint=own,
                )
            except (
                CodexImageError,
                GrokMediaError,
                GrokAuthError,
                PictureError,
                LLMNotConfiguredError,
            ) as exc:
                signed_in = own is None and not (choice and choice.backend.base_url)
                return ToolResult(error=_said_no(exc, provider or CODEX, signed_in))
            except (ImageInputError, ValueError) as exc:
                return ToolResult(error=str(exc))
        agent = getattr(context, "agent", None)
        for one in drawn:
            await self._count_in(agent, one, choice.model, provider)
        parts = [part for one in drawn for part in one.parts]
        told = [TextPart(text=" ".join(notes))] if notes else []
        return ToolResult(
            output=[*parts, *told],
            metadata={
                "model": choice.selector,
                "image_count": len(parts),
                "edited_images": len(images),
                "_image_artifact_subdir": "generated_images",
                MADE_OF: Made(
                    prompt,
                    title=str(args.get("title") or ""),
                    sources=tuple(sources),
                    pearl=str(args.get("pearl") or "").strip().partition("@")[0],
                ),
            },
        )

    async def _count_in(
        self, agent: Any, one: Drawn, model: str, provider: str
    ) -> None:
        made = MediaMade(
            model,
            pictures=len(one.parts),
            size=await asyncio.to_thread(size_of, one.parts),
            usage=usage_in(one.answer),
        )
        record_made(agent, self.tool_name, made, provider)

    async def _input_images(
        self, args: dict[str, Any], context: ToolContext | None, choice: PictureChoice
    ) -> tuple[list[str], list[str]]:
        """The images to edit as inline URLs, and the content hash of each."""
        most = choice.can.references
        too_many = f"{choice.name} takes at most {most} images to work from"
        pearl = str(args.get("pearl") or "").strip()
        paths = [*(args.get("referenced_image_paths") or [])]
        if url := args.get("image_url"):
            paths.append(url)
        paths = list(dict.fromkeys(str(path) for path in paths))
        if len(paths) > most:
            raise ImageInputError(too_many)
        found: list[tuple[str, str]] = []
        if pearl:
            found.append(await pearl_picture(pearl, context))
        for path in paths:
            found.append(await _referenced(path, context))
        last = args.get(_LAST)
        # Some models send every argument, the unused ones as nothing.
        if self._creature_decides and last not in (None, 0):
            found += _recent(last, most, context)
        # The same picture may be named in two ways.
        images = {digest or url: (url, digest) for url, digest in found}
        if len(images) > most:
            raise ImageInputError(too_many)
        for url, digest in _going_along(self.last_pictures, context):
            if len(images) < most:
                images.setdefault(digest or url, (url, digest))
        return [u for u, _ in images.values()], [d for _, d in images.values() if d]


async def _referenced(path: str, context: ToolContext | None) -> tuple[str, str]:
    if is_pearl(path):
        return await pearl_picture(path, context)
    if not (local := local_file(path)):
        return inline_url(path), content_digest(path)
    file = resolve_tool_path(local, context)
    if not is_open(file):
        raise ImageInputError(f"{file} is outside the folders you may use")
    return await asyncio.to_thread(file_picture, file)


def _messages(context: ToolContext | None) -> list[Any] | None:
    controller = getattr(getattr(context, "agent", None), "controller", None)
    conversation = getattr(controller, "conversation", None)
    return None if conversation is None else conversation.get_messages()


def _going_along(count: int, context: ToolContext | None) -> list[tuple[str, str]]:
    """The last pictures the user wants to go along and the content hash of each, as many
    as there are; one whose file is gone stays out."""
    messages = _messages(context) if count > 0 else None
    found = []
    for url in last_images(messages or (), count):
        try:
            found.append((inline_url(url), content_digest(url)))
        except ImageInputError:
            logger.info("a picture that should go along is gone", url=url[:200])
    return found


def _recent(last: Any, most: int, context: ToolContext | None) -> list[tuple[str, str]]:
    """The ``last`` images of the conversation and the content hash of each."""
    if isinstance(last, bool) or not isinstance(last, int):
        raise ImageInputError(f"{_LAST} must be a whole number")
    if not 1 <= last <= most:
        raise ImageInputError(f"{_LAST} must be from 1 to {most}")
    messages = _messages(context)
    if messages is None:
        raise ImageInputError("the conversation is not available to this tool")
    urls = recent_image_references(messages, last, none_hint=_NO_IMAGE_HINT)
    return [(inline_url(url), content_digest(url)) for url in urls]


def _unless_auto(value: Any) -> str:
    text = str(value or "").strip().lower()
    return "" if text == "auto" else text


def _ratio(value: Any) -> str:
    return _unless_auto(value).replace(" ", "").replace("x", ":")


def _count(value: Any) -> int:
    if value in (None, ""):
        return 1
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= _MOST_AT_ONCE
    ):
        raise ValueError(f"n must be a whole number from 1 to {_MOST_AT_ONCE}")
    return value


def _own_endpoint(
    llm: Any, choice: PictureChoice, asked: str
) -> tuple[str, str] | None:
    """The address and key of the creature's own Codex service, when that one draws: it
    is chosen, or the tool was ``asked`` for a model without a provider."""
    endpoint = getattr(llm, "image_endpoint", None)
    if choice.form != CODEX or not isinstance(endpoint, tuple) or not endpoint[1]:
        return None
    bare = bool(asked) and "/" not in asked
    return endpoint if bare or identity(llm)[0] in ("", choice.provider) else None


def _said_no(exc: Exception, provider: str, signed_in: bool) -> str:
    """What a refusal of ``provider`` means."""
    if isinstance(exc, (GrokMediaError, GrokAuthError)):
        return said_no(exc)
    refused = service_refusal(
        exc,
        info(provider).name,
        provider,
        signed_in=signed_in,
        own=provider not in PROVIDERS,
    )
    return told_of(refused, exc)
