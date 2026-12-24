"""``browser_act``: run an ordered batch of page actions and report what changed."""

import json
from typing import Any

from kohakuterrarium.browser.actions.kinds import CONDITIONS, KINDS
from kohakuterrarium.browser.actions.parse import all_kinds, parse_actions
from kohakuterrarium.browser.errors import ActionSpecError
from kohakuterrarium.builtins.tools.browser.common import (
    BODY_ARG,
    TAB_ARG,
    ArgumentError,
    BrowserTool,
    files_list,
    guarded_path,
    tab_arg,
    tab_schema,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.utils.steps.words import BROWSER, own_list

FILES_ARG = "files"
NAVIGATE_TOOL = "browser_navigate"

# The fields of an action by type, those of one purpose side by side.
_TYPES = {
    "url": "string",
    "ref": "string",
    "role": "string",
    "name": "string",
    "row": "string",
    "nth": "integer",
    "text": "string",
    "secret": "string",
    "submit": "boolean",
    "slowly": "boolean",
    "values": ["string"],
    "checked": "boolean",
    "key": "string",
    "x": "number",
    "y": "number",
    "button": "string",
    "double": "boolean",
    "modifiers": ["string"],
    "dx": "number",
    "dy": "number",
    "to": "string",
    "to_x": "number",
    "to_y": "number",
    "files": ["integer"],
    "seconds": "number",
    "until": "object",
    "steps": ["object"],
    "times": "integer",
    "accept": "boolean",
}
_NOTES = {
    "values": "shown labels, not HTML values",
    "until": 'e.g. {"text_gone": "Wait"}; or '
    + ", ".join(kind for kind in CONDITIONS if kind != "text_gone"),
}


def _listed(args: dict[str, Any]) -> Any:
    """The actions as they were sent, from the argument or the body of the call."""
    actions = args.get("actions")
    return args.get(BODY_ARG) if actions is None or actions == "" else actions


def _read(value: Any) -> Any:
    """A list of actions that came as JSON text, as a list; anything else as it is."""
    if not isinstance(value, str) or not value.lstrip().startswith("["):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def _fields() -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for name, kind in _TYPES.items():
        if isinstance(kind, list):
            fields[name] = {"type": "array", "items": {"type": kind[0]}}
        else:
            fields[name] = {"type": kind}
        if name in _NOTES:
            fields[name]["description"] = _NOTES[name]
    return fields


@register_builtin("browser_act")
class BrowserActTool(BrowserTool):
    """Run click / type / select / … actions in order, stopping at the first failure.

    ``actions`` arrives as a list (native calls), a JSON string, or the call
    body (text formats); ``files`` lists the paths ``upload`` actions index.
    """

    path_arguments = {FILES_ARG: "read"}
    arguments = ("actions", FILES_ARG, TAB_ARG)
    neutral = {FILES_ARG: [], TAB_ARG: ""}
    failure = "an action did not succeed; the statuses below say which and why"

    @property
    def tool_name(self) -> str:
        return "browser_act"

    @property
    def description(self) -> str:
        return (
            "Do a list of actions in the browser. Use it to work on pages: put the "
            "steps of one intent in one call; returns what became of each and what changed."
        )

    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "actions": {
                    "type": "array",
                    "description": (
                        "Ends at a failure. role+name also find controls not seen "
                        "yet; row (text beside it) or nth picks one. Unused: "
                        '"", 0, [], {}, false'
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "kind": {"type": "string", "enum": list(KINDS)},
                            **_fields(),
                        },
                        "required": ["kind"],
                    },
                },
                FILES_ARG: {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Paths for upload",
                },
                TAB_ARG: tab_schema(),
            },
            "required": ["actions"],
        }

    def explained(self, args: dict[str, Any], context: Any) -> dict[str, Any]:
        lists = {"actions", "steps", BODY_ARG}
        read = {key: _read(v) if key in lists else v for key, v in args.items()}
        return super().explained(read, context)

    def stands_for(self, args: dict[str, Any]) -> tuple[str, ...]:
        given = own_list(args, BROWSER)
        try:
            files = files_list(given.get(FILES_ARG))
            actions = parse_actions(_listed(given), files=files)
        except (ActionSpecError, ArgumentError):
            # such a call does nothing
            return ()
        return (NAVIGATE_TOOL,) if "open" in all_kinds(actions) else ()

    def call_for(self, args: dict[str, Any], context: ToolContext | None) -> dict:
        return super().call_for(own_list(args, BROWSER), context)

    def parse(self, args: dict[str, Any], context: ToolContext | None) -> dict:
        actions = _listed(args)
        if actions is None or actions == "":
            raise ArgumentError(
                'actions is required: a list of action objects, e.g. [{"kind": '
                '"click", "ref": "e5"}]'
            )
        files = []
        for index, raw in enumerate(files_list(args.get(FILES_ARG))):
            path = guarded_path(raw, context, f"files[{index}]")
            if not path.is_file():
                raise ArgumentError(f"files[{index}]: {path} is not a file")
            files.append(str(path))
        return {"actions": actions, "files": files, "tab_id": tab_arg(args)}

    async def run(self, session: Any, call: dict, context: ToolContext | None) -> Any:
        return await session.act(
            call["actions"], files=call["files"], tab_id=call["tab_id"]
        )
