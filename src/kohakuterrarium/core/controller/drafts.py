"""What a tool call is about to do, shown while the model still writes it."""

from typing import Any

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.stream.partial_arguments import partial_arguments
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter


class CallReports:
    """Send the progress of one response's tool calls to the outputs.

    A tool with ``shows_draft`` adds a ``draft``: its fields and the ``text``
    written since the ``part`` before. Part 0 starts the text again. One that writes a
    file adds its ``file`` and how many ``lines`` it has so far.
    """

    def __init__(
        self, output_router: OutputRouter | None, registry: Registry | None = None
    ) -> None:
        self._router = output_router
        self._registry = registry
        # Call index -> (part, text sent so far)
        self._sent: dict[int, tuple[int, str]] = {}

    def _tool(self, name: str) -> Any:
        return self._registry.get_tool(name) if self._registry is not None else None

    def wants_text(self, name: str) -> bool:
        """Whether outputs show what a call of the tool ``name`` writes."""
        tool = self._tool(name)
        shows = getattr(tool, "shows_draft", False) is True or bool(_file_names(tool))
        return self._router is not None and shows

    async def report(self, progress: dict[str, Any]) -> None:
        """Send one report of a :class:`ToolCallProgress`."""
        if self._router is None:
            return
        payload = dict(progress)
        arguments = payload.pop("arguments", None)
        if arguments is not None:
            if isinstance(arguments, str):
                arguments = partial_arguments(arguments)
            tool = self._tool(payload["name"])
            payload.update(_file_of(tool, arguments))
            draft = tool.draft(arguments)
            if draft is not None:
                payload["draft"] = self._next_part(payload["index"], draft)
        await self._router.emit(
            OutputEvent(type="tool_args_progress", surface="status", payload=payload)
        )

    def finish(self) -> None:
        """No call is being written now."""
        if self._router is not None:
            self._router.open_draft = None

    def _next_part(self, index: int, draft: dict[str, Any]) -> dict[str, Any]:
        text = draft["text"]
        part, sent = self._sent.get(index, (-1, ""))
        if not text.startswith(sent):
            part, sent = -1, ""
        self._sent[index] = (part + 1, text)
        return {**draft, "text": text[len(sent) :], "part": part + 1}


def _file_names(tool: Any) -> list[str]:
    """The arguments of ``tool`` that name a file it writes."""
    declared = getattr(tool, "path_arguments", None)
    if not isinstance(declared, dict):
        return []
    return [name for name, way in declared.items() if way == "write"]


def _file_of(tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
    """The file a call writes and the lines written so far, as far as it says them."""
    names = _file_names(tool)
    file = next((arguments[one] for one in names if arguments.get(one)), "")
    if not isinstance(file, str) or not file:
        return {}
    texts = [
        value
        for name, value in arguments.items()
        if name not in names and isinstance(value, str)
    ]
    longest = max(texts, key=len, default="")
    return {"file": file, "lines": longest.count("\n") + 1 if longest else 0}
