"""What the loaded trial of a creature says of its parts, and one call of a tool of it."""

import asyncio
import time
from typing import Any

from kohakuterrarium.core.agent.prompt.sizes import (
    read_each_time,
    visible_schema_tokens,
)
from kohakuterrarium.core.tools.schemas import tool_parameters
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.room import room_of
from kohakuterrarium.studio.catalog.plugin_steps import steps_of
from kohakuterrarium.studio.editors.tool_params import schema_to_rows
from kohakuterrarium.studio.raising.facts.left_out import mistake_of
from kohakuterrarium.studio.raising.part.reading import part_of
from kohakuterrarium.studio.raising.sessions import TRIAL, Raising


async def sizes(raising: Raising, creature: str = "") -> dict[str, Any]:
    """What the trial reads with every request, and the plugins that act in it; of a team
    that of ``creature``.

    ``{loaded, tokens, window, parts, plugins}``. ``parts`` are those of
    :func:`read_each_time`; the ``tokens`` of a plugin are its text in the prompt and
    the tools it brings. ``window`` is the context of the model, 0 when nobody says.
    """
    path = (await raising.record()).trial
    if raising.live(path) is None:
        return {"loaded": False, "tokens": 0, "window": 0, "parts": [], "plugins": []}
    agent = raising.member(path, creature).agent
    parts = read_each_time(agent)
    return {
        "loaded": True,
        "tokens": sum(part["tokens"] for part in parts),
        "window": room_of(agent.llm).tokens,
        "parts": parts,
        "plugins": [
            {
                "name": row["name"],
                "tokens": sum(
                    part["tokens"] for part in parts if _is_of(part, row["name"])
                ),
                **steps_of(agent.plugins.get_plugin(row["name"])),
            }
            for row in agent.plugins.list_plugins()
            if row["enabled"]
        ],
    }


def _is_of(part: dict[str, Any], plugin: str) -> bool:
    if part["kind"] == "plugin":
        return part["name"] == plugin
    return part["origin"] == {"kind": "plugin", "name": plugin}


async def tool(raising: Raising, name: str, creature: str = "") -> dict[str, Any]:
    """What a tool of the trial says of itself, and what it takes.

    ``{description, params, fault}``; ``params`` are the rows of :func:`schema_to_rows`,
    ``fault`` why the trial does not run.
    """
    await raising.open(TRIAL)
    if fault := (await raising.look())["trial"]["fault"]:
        return {"description": "", "params": [], "fault": fault}
    trial = raising.member((await raising.record()).trial, creature)
    registry = trial.agent.registry
    if (found := registry.get_tool(name)) is None:
        return {"description": "", "params": [], "fault": ""}
    schema = tool_parameters(registry, name)
    return {
        "description": found.description,
        "params": schema_to_rows(schema),
        "fault": "",
    }


async def use_tool(
    raising: Raising, name: str, args: dict[str, Any], creature: str = ""
) -> dict[str, Any]:
    """Call a tool as the creature on trial would, without its model.

    It works where the trial does, with its settings and its plugins, and nothing of it
    enters the conversation. The answer is that of the editor of tools.
    """
    await raising.open(TRIAL)
    if fault := (await raising.look())["trial"]["fault"]:
        return _answer(error=fault)
    trial = raising.member((await raising.record()).trial, creature)
    executor, began = trial.agent.executor, time.monotonic()
    try:
        job = await executor.submit(name, args, is_direct=True, by_user=True)
    except ValueError as exc:
        part = await asyncio.to_thread(part_of, raising, "tool", name, creature)
        if (mistake := await asyncio.to_thread(mistake_of, part)) is not None:
            return _answer(error=mistake.text, line=mistake.line)
        names = filter(executor.get_tool, visible_schema_tokens(trial.agent))
        known = ", ".join(sorted(names))
        raise InvalidRequestError(f"{exc} It has: {known or 'none'}") from exc
    result = await executor.wait_for(job)
    if result is None:
        return _answer(error="The call has ended without a result")
    return _answer(
        ok=result.success,
        output=result.get_text_output(),
        error=result.error or "",
        line=result.metadata.get("mistake_line"),
        seconds=round(time.monotonic() - began, 2),
    )


def _answer(
    ok: bool = False,
    output: str = "",
    error: str = "",
    line: int | None = None,
    seconds: float = 0,
) -> dict[str, Any]:
    return {
        "ok": ok,
        "output": output,
        "error": error,
        "line": line,
        "seconds": seconds,
    }


__all__ = ["sizes", "tool", "use_tool"]
