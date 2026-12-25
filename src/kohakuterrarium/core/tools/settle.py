"""The arguments of a call as the tool takes them, whatever way the model wrote them.

Every caller passes a call through ``settled_call`` before plugins, rules and the
tool see it. What is plain is put right here: a number, a list or a yes written as
text, ``null`` for "not given", quotes around a path, another name of an argument.
Where it is not plain what was meant, the call is answered with one sentence.
"""

import ast
import html
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.argument_names import (
    FOLDERS,
    MEANS_MORE,
    MEANS_NOTHING,
    OTHER_NAMES,
    OTHER_NAMES_OF,
)
from kohakuterrarium.core.tools.schemas import GENERIC_PARAMS, tool_parameters
from kohakuterrarium.modules.tool.identity import brings_own_schema, takes_builtin_doc
from kohakuterrarium.parsing import (
    DEFAULT_CONTENT_ARG_MAP,
    SubAgentCallEvent,
    ToolCallEvent,
)
from kohakuterrarium.utils.file.path import coerce_fs_path

_Call = TypeVar("_Call", ToolCallEvent, SubAgentCallEvent)

_TYPES = {
    "string": (str,),
    "array": (list,),
    "object": (dict,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
}
_CALLED = {
    "string": "text",
    "array": "a list",
    "object": "an object",
    "integer": "a whole number",
    "number": "a number",
    "boolean": "true or false",
}
_YES = frozenset({"true", "yes", "on", "1"})
_NO = frozenset({"false", "no", "off", "0"})
_NOTHING = frozenset({"", "null", "none", "undefined"})
_NUMBER = re.compile(r"[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d*)?|[+-]?\.\d+")
_FENCED = re.compile(r"```[\w-]*[ \t]*\n(.*?)\n?[ \t]*```", re.S)
_NAMES = re.compile(r"[^\s,\[\]{}\"']+(\s*,\s*[^\s,\[\]{}\"']+)+\s*,?")
_QUOTES = ('""', "''", "``", "“”", "‘’")
_PATHS = frozenset({"path", "pwd", "config_path"})
_ADDRESSES = frozenset({"url", "uri"})
_BODY = "content"
_WRAPPERS = frozenset({"arguments", "args", "input", "parameters", "params"})
_BACKGROUND = "run_in_background"
_WITH_BACKGROUND = {_BACKGROUND: {"type": "boolean"}}
_SUBAGENT = {"properties": {"task": {"type": "string"}}, "required": ["task"]}
# Arguments that a tool reads itself, in whatever form they come.
_READ_BY_THE_TOOL = {("mcp_connect", "args"), ("skill", "arguments")}
_ABSENT = object()


@dataclass(frozen=True)
class _Taker:
    """What is known about the tool that takes the arguments."""

    name: str = ""
    paths: frozenset[str] = frozenset()
    names: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Whether KT's own sentences about this tool hold.
    builtin: bool = False
    # Whether a file gets what is given: 1.10 or true, not written as text, has lost
    # how it was meant to stand there.
    writes: bool = False
    # Whether a number above its highest value may be lowered to it.
    only_looks: bool = False
    # Where the tool works.
    folder: Path | None = None


_HAS_PATH = _Taker(paths=_PATHS)
_FOLDERS = frozenset(name.replace("_", "") for name in FOLDERS)


def body_arguments(registry: Registry) -> dict[str, str]:
    """The argument that takes the body of a text call, by tool name.

    Left out are tools that share a built-in name but not that argument.
    """
    return {
        name: argument
        for name, argument in DEFAULT_CONTENT_ARG_MAP.items()
        if not brings_own_schema(registry.get_tool(name))
        or argument in (tool_parameters(registry, name).get("properties") or {})
    }


def settled_call(
    event: _Call, registry: Registry | None, folder: Path | None = None
) -> _Call:
    """``event`` under the tool's current name, with its arguments settled.

    It carries a ``fault`` when it is not plain what was meant. ``folder`` is where
    the tools of the caller work.
    """
    if registry is None:
        return event
    if isinstance(event, SubAgentCallEvent):
        name, args = event.name, event.args
        taker, schema = _Taker(name), _SUBAGENT
    else:
        name, args = registry.current_call(event.name, event.args)
        tool = registry.get_tool(name)
        schema = GENERIC_PARAMS if tool is None else tool_parameters(registry, name)
        taker = replace(_taker(name, tool), folder=folder)
    if not event.fault and schema is not GENERIC_PARAMS:
        args, fault = settle_arguments(args, schema, taker)
        return replace(event, name=name, args=args, fault=fault)
    return replace(event, name=name, args=args)


def _taker(name: str, tool: Any) -> _Taker:
    if tool is None or not takes_builtin_doc(tool):
        return _Taker(name, _declared_paths(tool))
    return _Taker(
        name,
        _PATHS | _declared_paths(tool),
        OTHER_NAMES_OF.get(name, {}),
        builtin=True,
        writes="write" in (getattr(tool, "path_arguments", None) or {}).values(),
        only_looks=getattr(tool, "changes_nothing", False) is True,
    )


def _declared_paths(tool: Any) -> frozenset[str]:
    declared = getattr(tool, "path_arguments", None)
    return frozenset(declared if isinstance(declared, dict) else ())


def settle_arguments(
    args: dict[str, Any], schema: dict[str, Any], taker: _Taker = _Taker()
) -> tuple[dict[str, Any], str]:
    """``args`` as ``schema`` asks for them, and what is not plain about them."""
    if not isinstance(schema.get("properties"), dict):
        return args, ""
    schema = {**schema, "properties": {**_WITH_BACKGROUND, **schema["properties"]}}
    args = _unwrapped(args, schema)
    args = _joined_body(args, schema)
    args, fault = _without_what_goes_without_saying(args, schema, taker)
    if fault:
        return args, fault
    settled = _settled_object(args, schema, taker)
    return settled, _not_plain(settled, schema, taker)


# -- names -------------------------------------------------------------------


def _unknown(args: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    known = schema["properties"]
    return [name for name in args if name not in known and not name.startswith("_")]


def _plain_name(name: str) -> str:
    return re.sub(r"[-_\s]", "", name).lower()


def _unwrapped(args: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """The arguments themselves, when the model put them all under one name."""
    given = [name for name in args if not name.startswith("_") and name != _BACKGROUND]
    if len(given) != 1 or given != _unknown(args, schema):
        return args
    inside = args[given[0]]
    if given[0].lower() not in _WRAPPERS or not isinstance(inside, dict):
        return args
    if not all(name in schema["properties"] for name in inside):
        return args
    return {**{k: v for k, v in args.items() if k != given[0]}, **inside}


def _under_their_names(
    args: dict[str, Any], schema: dict[str, Any], taker: _Taker
) -> dict[str, Any]:
    """``args`` where a name that plainly stands for a missing argument is replaced."""
    unknown = [name for name in _unknown(args, schema) if args[name] is not None]
    if not unknown or schema.get("additionalProperties"):
        return args
    properties = schema["properties"]
    missing = [name for name in properties if _is_missing(args, name)]
    meant: dict[str, list[str]] = {}
    for name in missing:
        fitting = [o for o in unknown if _may_be(args[o], _kinds(properties[name]))]
        for other in _standing_for(name, fitting, args, taker):
            meant.setdefault(other, []).append(name)
    if not meant and (body := _takes_the_body(missing, unknown, schema, taker)):
        meant[_BODY] = [body]
    new_names = {
        other: names[0] for other, names in meant.items() if len(set(names)) == 1
    }
    if not new_names:
        return args
    out = {k: v for k, v in args.items() if k not in new_names.values()}
    out = {new_names.get(name, name): value for name, value in out.items()}
    # What is settled may leave only one meaning for another name.
    return _under_their_names(out, schema, taker)


def _is_missing(args: dict[str, Any], name: str) -> bool:
    given = args.get(name)
    return given is None or (isinstance(given, str) and not given.strip())


def _may_be(given: Any, kinds: set[str]) -> bool:
    """Whether ``given`` can be the value of an argument of these types."""
    return kinds != {"string"} or type(given) in (str, int, float)


def _standing_for(
    name: str, unknown: list[str], args: dict[str, Any], taker: _Taker
) -> list[str]:
    """The names in ``unknown`` that mean ``name``; none when they differ in value."""
    others = taker.names.get(name, OTHER_NAMES.get(name, ()))
    wanted = {_plain_name(other) for other in others}
    same = [other for other in unknown if _plain_name(other) == _plain_name(name)]
    found = same or [other for other in unknown if _plain_name(other) in wanted]
    return found if all(args[other] == args[found[0]] for other in found) else []


def _takes_the_body(
    missing: list[str], unknown: list[str], schema: dict[str, Any], taker: _Taker
) -> str:
    """The one required argument that is missing, for a call that gives it as its body."""
    needed = [name for name in _required(schema) if name in missing]
    # Inside a list of edits a stray ``content`` could be any part of one.
    if not taker.name or unknown != [_BODY] or len(needed) != 1:
        return ""
    if needed[0] in taker.paths:
        return ""
    kinds = _kinds(schema["properties"][needed[0]])
    return needed[0] if kinds == {"string"} or "array" in kinds else ""


def _gathered(args: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """The fields of one entry given beside a required list, as that list."""
    properties = schema["properties"]
    for name in _required(schema):
        items = _items(properties.get(name))
        needed = _required(items)
        if args.get(name) or not needed or not items.get("properties"):
            continue
        beside = _unknown(args, schema)
        entry = _under_their_names({k: args[k] for k in beside}, items, _Taker())
        if all(isinstance(entry.get(key), str) for key in needed):
            kept = {k: v for k, v in args.items() if k not in beside}
            return {**kept, name: [entry]}
    return args


# -- values ------------------------------------------------------------------


def _settled_object(
    given: dict[str, Any], schema: dict[str, Any], taker: _Taker
) -> dict[str, Any]:
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        return given
    given = _under_their_names(_gathered(given, schema), schema, taker)
    required = _required(schema)
    settled = {}
    for name, value in given.items():
        spec = properties.get(name)
        if isinstance(spec, dict) and (taker.name, name) not in _READ_BY_THE_TOOL:
            value = _settled(value, spec, name, taker)
            if value is _ABSENT:
                if name not in required:
                    continue
                value = given[name]
        settled[name] = value
    return settled


def _settled(given: Any, spec: dict[str, Any], name: str, taker: _Taker) -> Any:
    """``given`` as ``spec`` asks for it, as it is, or ``_ABSENT``."""
    kinds = _kinds(spec)
    choices = spec.get("enum")
    if _is_absent(given, kinds, choices):
        return _ABSENT
    if isinstance(choices, list):
        return _choice(given, choices)
    lost = taker.writes and "string" in kinds and type(given) in (float, bool)
    if given is None or lost or _is_a(given, kinds):
        value = given
    else:
        value = next(
            (made for kind in _READ if kind in kinds and (made := _READ[kind](given))),
            None,
        )
        value = value[0] if value else _listed(given, spec, name, taker)
    if isinstance(value, dict):
        return _settled_object(
            value, spec, _Taker(paths=taker.paths, writes=taker.writes)
        )
    if isinstance(value, list):
        return _settled_items(value, _items(spec), name, taker)
    if isinstance(value, str) and kinds == {"string"}:
        return _bare(value, name, taker)
    return _at_most(value, spec) if taker.only_looks else value


def _settled_items(
    values: list[Any], items: dict[str, Any], name: str, taker: _Taker
) -> list[Any]:
    if not items:
        return values
    settled = [_settled(value, items, name, taker) for value in values]
    return [old if new is _ABSENT else new for old, new in zip(values, settled)]


def _is_absent(given: Any, kinds: set[str], choices: Any) -> bool:
    """Whether ``given`` is a way of saying that the argument is not given."""
    if given is None:
        return bool(kinds or choices) and "null" not in kinds
    if given is False:
        return bool(kinds & {"integer", "number"}) and "boolean" not in kinds
    if not isinstance(given, str) or given.strip().lower() not in _NOTHING:
        return False
    if isinstance(choices, list):
        return given not in choices
    return bool(kinds) and "string" not in kinds


def _choice(given: Any, choices: list[Any]) -> Any:
    if given in choices or not isinstance(given, str):
        return given
    meant = _plain_name(given.strip().strip("\"'"))
    found = [one for one in choices if _plain_name(str(one)) == meant]
    return found[0] if len(found) == 1 else given


def _as_boolean(given: Any) -> tuple[Any] | None:
    word = str(given).strip().lower()
    if not isinstance(given, str | int) or word not in _YES | _NO:
        return None
    return (word in _YES,)


def _as_whole_number(given: Any) -> tuple[Any] | None:
    found = _as_number(given)
    if found is None or found[0] != int(found[0]):
        return None
    return (int(found[0]),)


def _as_number(given: Any) -> tuple[Any] | None:
    if isinstance(given, float):
        return (given,) if abs(given) < float("inf") else None
    if not isinstance(given, str) or not _NUMBER.fullmatch(given.strip()):
        return None
    text = given.strip().replace(",", "")
    return (float(text) if "." in text else int(text),)


def _as_text(given: Any) -> tuple[Any] | None:
    if isinstance(given, bool | int | float):
        return (json.dumps(given),)
    return None


def _as_object(given: Any) -> tuple[Any] | None:
    return _from_json(given, dict)


def _as_list(given: Any) -> tuple[Any] | None:
    return _from_json(given, list)


# How a value of another type is read, by the type the tool takes; the first that fits.
_READ: dict[str, Callable[[Any], tuple[Any] | None]] = {
    "boolean": _as_boolean,
    "integer": _as_whole_number,
    "number": _as_number,
    "string": _as_text,
    "object": _as_object,
    "array": _as_list,
}


def _from_json(given: Any, kind: type) -> tuple[Any] | None:
    """``given`` read as JSON or as Python writes it, when that is a ``kind``."""
    if not isinstance(given, str):
        return None
    bare = given.strip()
    if fenced := _FENCED.fullmatch(bare):
        bare = fenced[1].strip()
    if bare[:1] not in ("[", "{"):
        return None
    # An XML attribute can hold the quotes of JSON only as entities.
    for text in (bare, html.unescape(bare)):
        for read in (json.loads, ast.literal_eval):
            try:
                value = read(text)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                continue
            return (value,) if isinstance(value, kind) else None
    return None


def _listed(given: Any, spec: dict[str, Any], name: str, taker: _Taker) -> Any:
    """``given`` as a list, where one entry or a line of names was given for one."""
    items = _items(spec)
    kinds = _kinds(items)
    if "array" not in _kinds(spec) or not kinds or isinstance(given, list):
        return given
    if kinds == {"object"}:
        one = given if isinstance(given, dict) else (_as_object(given) or (None,))[0]
        return given if one is None else [one]
    if "string" not in kinds or not isinstance(given, str):
        return [given]
    if given.lstrip().startswith("["):
        return given
    if name in taker.paths and "\n" in given.strip():
        return [line.strip() for line in given.splitlines() if line.strip()]
    if _NAMES.fullmatch(given.strip()):
        return [part.strip() for part in given.split(",") if part.strip()]
    return [given]


def _joined_body(args: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    """JSON over several lines: in a text call the lines after the first are the body."""
    properties = schema["properties"]
    if _BODY in properties or not isinstance(args.get(_BODY), str):
        return args
    for name, spec in properties.items():
        text, wanted = args.get(name), _kinds(spec) & {"array", "object"}
        if not isinstance(text, str) or not wanted or "string" in _kinds(spec):
            continue
        whole = f"{text}\n{args[_BODY]}"
        if not any(map(_from_json, (text, text), (list, dict))) and any(
            _READ[kind](whole) for kind in wanted
        ):
            return {k: v for k, v in args.items() if k != _BODY} | {name: whole}
    return args


def _bare(text: str, name: str, taker: _Taker) -> str:
    """A path or an address without what stands around it."""
    address = name in _ADDRESSES and taker.builtin
    if name not in taker.paths and not address:
        return text
    bare = text.strip()
    for first, last in (*_QUOTES, *(("<>",) if address else ())):
        if len(bare) > 2 and bare[0] == first and bare[-1] == last:
            return bare[1:-1].strip()
    return bare


def _is_a(value: Any, kinds: set[str]) -> bool:
    return type(value) in {kind for name in kinds for kind in _TYPES.get(name, ())}


def _at_most(value: Any, spec: dict[str, Any]) -> Any:
    most = spec.get("maximum")
    number = type(value) in (int, float) and type(most) in (int, float)
    return min(value, most) if number else value


def _items(spec: Any) -> dict[str, Any]:
    items = spec.get("items") if isinstance(spec, dict) else None
    return items if isinstance(items, dict) else {}


def _kinds(spec: Any) -> set[str]:
    """The names of the types a parameter takes, those of its variants included."""
    if not isinstance(spec, dict):
        return set()
    own = spec.get("type")
    names = {one for one in _list_of(own) or [own] if isinstance(one, str)}
    for branch in _list_of(spec.get("anyOf")) + _list_of(spec.get("oneOf")):
        names |= _kinds(branch)
    return names


def _required(schema: dict[str, Any]) -> list[str]:
    return [n for n in _list_of(schema.get("required")) if isinstance(n, str)]


def _list_of(given: Any) -> list[Any]:
    """``given`` when it is a list: the schema of a user's tool may hold anything."""
    return given if isinstance(given, list) else []


# -- what to say -------------------------------------------------------------


def _without_what_goes_without_saying(
    args: dict[str, Any], schema: dict[str, Any], taker: _Taker
) -> tuple[dict[str, Any], str]:
    """``args`` without those that ask for what the tool does anyway.

    With them, why a call is not run whose tool would pass over one that asks for more.
    """
    if not taker.builtin:
        return args, ""
    told = {_plain_name(k): v for k, v in MEANS_MORE.get(taker.name, {}).items()}
    for name in _unknown(args, schema):
        value = str(args[name] or "").strip().lower()
        if _plain_name(name) not in told or value in MEANS_NOTHING:
            continue
        if _plain_name(name) in _FOLDERS and _is_folder(args[name], taker.folder):
            args = {k: v for k, v in args.items() if k != name}
            continue
        fault = f"Not run: {taker.name} has no `{name}`. {told[_plain_name(name)]}."
        return args, fault
    return args, ""


def _is_folder(given: Any, folder: Path | None) -> bool:
    if folder is None or not isinstance(given, str):
        return False
    try:
        named = folder / coerce_fs_path(_bare(given, "path", _HAS_PATH))
        return named.resolve() == folder.resolve()
    except (OSError, ValueError, RuntimeError):
        return False


def _not_plain(args: dict[str, Any], schema: dict[str, Any], taker: _Taker) -> str:
    """What a call has to say otherwise, in one sentence, else ""."""
    if not taker.builtin:
        return ""
    properties = schema["properties"]
    unknown = [f"`{name}`" for name in _unknown(args, schema)]
    for name in _required(schema):
        spec = properties.get(name)
        # The tool itself finds the word of an action that is not there.
        if spec is None or "enum" in spec:
            continue
        if name in args and args[name] is None:
            return f"Not run: {taker.name} needs `{name}`, which is null."
        if name not in args and unknown:
            takes = ", ".join(f"`{one}`" for one in properties if one != _BACKGROUND)
            return (
                f"Not run: {taker.name} needs `{name}` and has no "
                f"{' or '.join(unknown)}. It takes {takes}."
            )
    for name, value in args.items():
        if name == _BACKGROUND or (taker.name, name) in _READ_BY_THE_TOOL:
            continue
        if wrong := _wrong(value, properties.get(name), args):
            return f"Not run: `{name}` of {taker.name} {wrong}"
    return ""


def _wrong(value: Any, spec: Any, args: dict[str, Any]) -> str:
    """How ``value`` has to be written, when its type is not what the tool takes."""
    kinds = _kinds(spec)
    # An object is the tool's own to judge; so is a list that goes on in the body.
    if not kinds or "object" in kinds or value is None:
        return ""
    if _is_a(value, kinds) or ("array" in kinds and _BODY in args):
        return ""
    needs = " or ".join(called for name, called in _CALLED.items() if name in kinds)
    if "array" in kinds and (fields := _items(spec).get("properties")):
        entry = {name: "..." for name in _required(_items(spec)) or [*fields][:1]}
        needs += f", such as {json.dumps([entry])}"
    if isinstance(value, list | dict):
        return f"must be {needs}; it is {_CALLED['array' if isinstance(value, list) else 'object']}."
    if "array" in kinds and str(value).lstrip().startswith("["):
        return f"must be {needs}; it is text that is no JSON ({_json_fault(value)})."
    shown = json.dumps(value, ensure_ascii=False)
    return (
        f"must be {needs}; it is {shown if len(shown) <= 60 else shown[:60] + '...'}."
    )


def _json_fault(text: str) -> str:
    try:
        json.loads(text)
    except ValueError as exc:
        return str(exc)
    return "it is no list"


__all__ = ["body_arguments", "settle_arguments", "settled_call"]
