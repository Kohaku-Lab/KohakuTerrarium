"""What both computer tools share: finding the session, and the shape of an answer."""

import asyncio
import base64
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

from kohakuterrarium.builtins.tools.arguments import ArgumentError
from kohakuterrarium.computer.access import ComputerAccess, computer_access
from kohakuterrarium.computer.errors import ComputerError
from kohakuterrarium.computer.pictures import enlarged, fitted
from kohakuterrarium.computer.places.protocol import Region
from kohakuterrarium.llm.message import ContentPart, ImagePart, TextPart
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolConfig,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.modules.tool.media_policy import METADATA_KEY, MediaPolicy
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.computer.session import ComputerSession, Look

logger = get_logger(__name__)

PLACE_ARG = "place"
# The size a request's image preparation leaves alone, so points stay points.
PICTURE_BYTES = 500_000
ENLARGED_SIDE = 1280
SHOWN_WORDS = 120
MEDIA_POLICY = MediaPolicy(persist=True, pinned=False, inline_fallback=True)
USER_HOLDS = "you have the control of the screen"
NO_PLUGIN = (
    "the computer tools need a place to work, which the user chooses in the settings"
)
BLIND = (
    "Your model takes no pictures, so you get only the words that can be read on the "
    "screen; pictures, icons and drawings are missing."
)
PLACE_SCHEMA = {
    "type": "string",
    "description": 'Which of your computers; "" = the first',
}


class ComputerTool(BaseTool):
    """One computer tool; ``places`` tells how many places its schema offers."""

    needs_context = True
    media_policy = MEDIA_POLICY
    arguments: tuple[str, ...] = ()

    def __init__(
        self,
        places: Callable[[], tuple[str, ...]] | None = None,
        *,
        config: ToolConfig | None = None,
    ) -> None:
        super().__init__(config)
        self._places = places
        self._told_blind = False

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    def properties(self) -> dict[str, Any]:
        """The arguments of the tool besides ``place``."""
        raise NotImplementedError

    async def work(
        self,
        session: "ComputerSession",
        args: dict[str, Any],
        sees: bool,
        on_wait: Callable[[bool], None],
    ) -> ToolResult:
        """Do the call at ``session``."""
        raise NotImplementedError

    def get_parameters_schema(self) -> dict[str, Any]:
        properties = self.properties()
        places = self._places() if self._places is not None else None
        if places is None:
            properties[PLACE_ARG] = PLACE_SCHEMA
        elif len(places) > 1:
            properties[PLACE_ARG] = {**PLACE_SCHEMA, "enum": ["", *places]}
        return {"type": "object", "properties": properties}

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None, **kwargs: Any
    ) -> ToolResult:
        access: ComputerAccess | None = computer_access(context)
        if access is None:
            return ToolResult(error=NO_PLUGIN)
        try:
            self._check_names(args)
            session = access.session(str(args.get(PLACE_ARG) or ""))
            on_wait = partial(self._tell_waiting, context)
            return await self.work(session, args, access.sees, on_wait)
        except (ArgumentError, ComputerError) as exc:
            return ToolResult(error=f"{self.tool_name}: {exc}")

    def _tell_waiting(self, context: ToolContext | None, waits: bool) -> None:
        """Say in the chat that this call waits for the user, or that it goes on."""
        router = getattr(getattr(context, "agent", None), "output_router", None)
        if router is None:
            return
        router.notify_activity(
            "tool_waiting",
            f"[{self.tool_name}] {USER_HOLDS if waits else 'goes on'}",
            metadata={
                "job_id": context.job_id,
                "waiting_for": "user" if waits else "",
                "waiting_for_tool": "you" if waits else "",
                "waiting_for_about": USER_HOLDS if waits else "",
            },
        )

    def _check_names(self, args: dict[str, Any]) -> None:
        allowed = {*self.arguments, PLACE_ARG, "content"}
        for name in args:
            if name not in allowed and not name.startswith("_"):
                raise ArgumentError(
                    f"unknown argument {name!r}; this tool takes "
                    + ", ".join(self.arguments)
                )

    async def answer(
        self,
        lines: list[str],
        look: "Look",
        sees: bool,
        *,
        extra: list[tuple[str, bytes, Region | None]] | None = None,
    ) -> ToolResult:
        """``lines``, what the look tells in words, and the pictures of a seeing model."""
        parts: list[ContentPart] = []
        if sees:
            for where, png, _ in extra or []:
                parts.append(TextPart(text=f"Picture of step {where}:"))
                parts.append(await _image(png, where))
            parts.append(await _image(look.picture, "now", look.region is not None))
        elif not self._told_blind:
            self._told_blind = True
            lines = [*lines, BLIND]
        text = "\n".join([*lines, *_in_words(look)])
        return ToolResult(
            output=[TextPart(text=text), *parts],
            exit_code=0,
            metadata={METADATA_KEY: MEDIA_POLICY.to_dict()},
        )


def _in_words(look: "Look") -> list[str]:
    width, height = look.size
    lines = [f"Screen {width}x{height}."]
    if look.region is not None:
        x, y, part_w, part_h = look.region
        lines = [f"Region [{x}, {y}, {part_w}, {part_h}] of a {width}x{height} screen."]
    if look.note:
        lines.append(look.note)
    if look.windows:
        lines.append("Windows, the front one last:")
        lines += [
            f"- {window.title or '(no title)'} [{window.x}, {window.y}, "
            f"{window.width}, {window.height}]" + (" active" if window.active else "")
            for window in look.windows
        ]
    else:
        lines.append("No window is open.")
    if look.words is not None:
        lines.append("Words read, with their middle point:")
        lines += [
            f"({line.center[0]}, {line.center[1]}) {line.text}"
            for line in look.words[:SHOWN_WORDS]
        ] or ["none"]
        if (more := len(look.words) - SHOWN_WORDS) > 0:
            lines.append(f"and {more} more lines; give a region to see them")
    return lines


async def _image(png: bytes, name: str, part: bool = False) -> ImagePart:
    if part:
        png = await asyncio.to_thread(enlarged, png, ENLARGED_SIDE)
    data, mime = await asyncio.to_thread(fitted, png, PICTURE_BYTES)
    return ImagePart(
        url=f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}",
        detail="high",
        source_type="computer",
        source_name=f"screen {name}",
    )
