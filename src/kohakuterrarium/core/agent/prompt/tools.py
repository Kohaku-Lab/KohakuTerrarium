"""The tools a conversation was opened with: kept in every request until the next build."""

import json
from dataclasses import asdict
from typing import Any

from kohakuterrarium.core.agent.prompt.change import PromptChange
from kohakuterrarium.core.conversation.sent_prompt import SentPrompt, Told
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.prompt.sections import digest


def schema_digest(schema: ToolSchema) -> str:
    """The fingerprint of what a provider reads of a tool."""
    return digest(
        json.dumps([schema.name, schema.description, schema.parameters], default=str)
    )


def tool_marks(schemas: list[ToolSchema]) -> list[list[str]]:
    """``schemas`` as a :class:`SentPrompt` keeps them."""
    return [[one.name, schema_digest(one)] for one in schemas]


def sent_schemas(
    record: SentPrompt, told: Told, registered: list[ToolSchema]
) -> list[ToolSchema] | None:
    """The sent list again, from the ``registered`` tools; None when one is not known."""
    known = {one.name: one for one in registered}
    known |= {name: ToolSchema(**schema) for name, schema in told.former.items()}
    schemas = [known.get(name) for name, _ in record.tools]
    if None in schemas or tool_marks(schemas) != record.tools:
        return None
    return schemas


def add_tool_change(
    change: PromptChange, live: list[ToolSchema], sent: list[ToolSchema], told: Told
) -> None:
    """Note in ``change`` what is new, off, on again or described anew of the ``live`` tools."""
    carried = {one.name: one for one in sent}
    carried |= {name: ToolSchema(**tool) for name, tool in told.tools.items()}
    present = {one.name for one in live}
    change.off = {name for name in carried if name not in present}
    for one in live:
        first = carried.get(one.name)
        if first is None:
            change.tools.append(asdict(one))
            continue
        mark = schema_digest(one)
        if mark != told.schemas.get(one.name, schema_digest(first)):
            change.schemas[one.name] = mark
            change.former[one.name] = asdict(first)
            change.anew[one.name] = _difference(first, one)


def _difference(first: ToolSchema, now: ToolSchema) -> dict[str, Any]:
    """What of ``now`` a reader of the schema ``first`` does not know."""
    found: dict[str, Any] = {}
    if now.description != first.description:
        found["description"] = now.description
    before = (first.parameters or {}).get("properties") or {}
    after = (now.parameters or {}).get("properties") or {}
    if other := {key: one for key, one in after.items() if before.get(key) != one}:
        found["arguments"] = other
    if ended := [key for key in before if key not in after]:
        found["no longer"] = ended
    required = (now.parameters or {}).get("required") or []
    if required != ((first.parameters or {}).get("required") or []):
        found["required"] = required
    return found
