"""The sealed reasoning of a Responses answer, and its place among the answer's items.

With ``store: false`` the service hands its reasoning over encrypted. Over a socket it
goes on from what it holds; a request that tells everything again has to bring the
sealed items along, or the conversation differs from the first of them on.
"""

from typing import Any

from kohakuterrarium.llm.recovery.errors import complaint_of
from kohakuterrarium.llm.responses.wire import event_field

# On an assistant message: its output items in order, the reasoning with its content.
SEALED_REASONING = "_kt_sealed_reasoning"
INCLUDE_SEALED = "reasoning.encrypted_content"
_REASONING, _MESSAGE, _CALL = "reasoning", "message", "function_call"


class OutputLayout:
    """Notes the finished output items of one answer."""

    def __init__(self) -> None:
        self._items: list[dict[str, Any]] = []

    def consume(self, event: Any) -> None:
        """Note the item that ``event`` finishes, if it does."""
        if event_field(event, "type") != "response.output_item.done":
            return
        item = event_field(event, "item")
        kind = str(event_field(item, "type") or "")
        if kind == _MESSAGE and not _said(item):
            return
        if kind != _REASONING:
            self._items.append({"type": kind})
        elif isinstance(sealed := event_field(item, "encrypted_content"), str):
            summary = [
                {"type": "summary_text", "text": event_field(part, "text") or ""}
                for part in event_field(item, "summary") or []
            ]
            self._items.append(
                {"type": kind, "summary": summary, "encrypted_content": sealed}
            )

    def items(self) -> list[dict[str, Any]]:
        """What :func:`with_sealed` needs; empty without any sealed reasoning."""
        sealed = any(item["type"] == _REASONING for item in self._items)
        return self._items if sealed else []


def _said(item: Any) -> bool:
    return any(event_field(part, "text") for part in event_field(item, "content") or [])


def with_sealed(
    messages: list[dict[str, Any]], calls: list[dict[str, Any]], layout: Any
) -> list[dict[str, Any]]:
    """The input items of one answer in the order of ``layout``, with its reasoning.

    Reasoning is left out when the answer no longer has the items of the layout, and
    where the item it led to is not sent again: the service refuses it alone.
    """
    marks = [mark for mark in layout or [] if isinstance(mark, dict)]
    kinds = [mark.get("type") for mark in marks]
    if (kinds.count(_MESSAGE), kinds.count(_CALL)) != (len(messages), len(calls)):
        return [*messages, *calls]
    waiting = {_MESSAGE: iter(messages), _CALL: iter(calls)}
    items: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    for mark in marks:
        kind = mark.get("type")
        if kind == _REASONING:
            held.append(mark)
            continue
        if kind in waiting:
            items += [*held, next(waiting[kind])]
        held = []
    return items


def refuses_sealed(error: BaseException) -> bool:
    """Whether the service could not read the sealed reasoning of a request."""
    return "encrypted content" in complaint_of(error).lower().replace("_", " ")


__all__ = [
    "INCLUDE_SEALED",
    "SEALED_REASONING",
    "OutputLayout",
    "refuses_sealed",
    "with_sealed",
]
