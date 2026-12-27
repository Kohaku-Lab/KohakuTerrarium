"""``@tool`` — turn a plain Python function into an agent tool (E7).

Function signatures supply names, descriptions, schemas, and optional tool context.
``Annotated[str, "fern or moss"]`` describes an argument.
"""

import asyncio
import inspect
from collections.abc import Iterable
from typing import Any, Callable, Mapping, get_type_hints

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
    as_output,
)
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

pydantic = deferred_module("pydantic")

logger = get_logger(__name__)

_PLAIN = {one.__name__: one for one in (str, int, float, bool, list, dict)}


def _annotations(fn: Callable[..., Any]) -> dict[str, Any]:
    """The types that ``fn`` names for its arguments, also those written as text."""
    try:
        return get_type_hints(fn, include_extras=True)
    except (NameError, TypeError, AttributeError):
        written = getattr(fn, "__annotations__", {})
        return {
            name: _PLAIN.get(one) if isinstance(one, str) else one
            for name, one in written.items()
        }


def _schema_of(annotation: Any) -> dict[str, Any]:
    """The JSON schema of an argument; a text where the type is not known."""
    if annotation is None:
        return {"type": "string"}
    try:
        schema = pydantic.TypeAdapter(annotation).json_schema()
    except (
        pydantic.PydanticUserError,
        pydantic.PydanticSchemaGenerationError,
        TypeError,
    ):
        return {"type": "string"}
    if "$defs" in schema or "$ref" in schema:
        return {"type": "object"}
    if schema.get("additionalProperties") is True:
        del schema["additionalProperties"]
    said = [one for one in getattr(annotation, "__metadata__", ()) if type(one) is str]
    return {**schema, "description": said[0]} if said else schema


def _names(value: Iterable[str]) -> tuple[str, ...]:
    """One name or an iterable of names, as a tuple."""
    if isinstance(value, str):
        return (value,)
    return tuple(str(item) for item in value)


class FunctionTool(BaseTool):
    """Wrap a function with signature-derived schema and optional tool context."""

    runs_code = True

    def __init__(
        self,
        fn: Callable[..., Any],
        *,
        name: str | None = None,
        description: str | None = None,
        execution_mode: ExecutionMode = ExecutionMode.DIRECT,
        url_arguments: Iterable[str] = (),
        network_hosts: Iterable[str] = (),
        network_access: bool = False,
        path_arguments: Mapping[str, str] | None = None,
        touches: Callable[[dict[str, Any]], Iterable[tuple[str, Any]]] | None = None,
        changes_nothing: bool | Callable[[dict[str, Any]], bool] = False,
        works: str = "",
    ) -> None:
        super().__init__()
        self.works = works
        self._reads = changes_nothing if callable(changes_nothing) else None
        self.changes_nothing = changes_nothing is True
        self.path_arguments = dict(path_arguments or {})
        self._touches = touches
        self.url_arguments = _names(url_arguments)
        self.network_hosts = _names(network_hosts)
        self.network_access = bool(network_access)
        self._fn = fn
        self._name = name or fn.__name__
        doc = inspect.getdoc(fn) or ""
        self._description = description or (
            doc.splitlines()[0] if doc else f"call {self._name}"
        )
        self._execution_mode = execution_mode
        self._signature = inspect.signature(fn)
        self.needs_context = "context" in self._signature.parameters

    @property
    def tool_name(self) -> str:
        return self._name

    @property
    def function(self) -> Callable[..., Any]:
        """The function the tool was made from."""
        return self._fn

    @property
    def says_more(self) -> bool:
        """Whether ``touches`` was given for the function."""
        return self._touches is not None

    def touches(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> Iterable[tuple[str, Any]]:
        return self._touches(args) if self._touches is not None else ()

    def only_reads(self, args: dict[str, Any], context: Any = None) -> bool:
        return self._reads is not None and self._reads(args) is True

    @property
    def description(self) -> str:
        return self._description

    @property
    def execution_mode(self) -> ExecutionMode:
        return self._execution_mode

    def get_parameters_schema(self) -> dict:
        types = _annotations(self._fn)
        properties: dict[str, Any] = {}
        required: list[str] = []
        for pname, param in self._signature.parameters.items():
            if pname == "context":
                continue
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            properties[pname] = _schema_of(types.get(pname))
            if param.default is param.empty:
                required.append(pname)
        return {
            "type": "object",
            "properties": properties,
            "required": required,
        }

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        kwargs: dict[str, Any] = {}
        for pname, param in self._signature.parameters.items():
            if pname == "context":
                kwargs["context"] = context
                continue
            if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
                continue
            if pname in args:
                kwargs[pname] = args[pname]
            elif param.default is param.empty:
                return ToolResult(error=f"missing required argument: {pname}")
        try:
            if inspect.iscoroutinefunction(self._fn):
                out = await self._fn(**kwargs)
            else:
                out = await asyncio.to_thread(self._fn, **kwargs)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(error=f"{type(exc).__name__}: {exc}")
        if isinstance(out, ToolResult):
            return out
        return ToolResult(output=as_output(out))


def tool(
    fn: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
    execution_mode: ExecutionMode = ExecutionMode.DIRECT,
    url_arguments: Iterable[str] = (),
    network_hosts: Iterable[str] = (),
    network_access: bool = False,
    path_arguments: Mapping[str, str] | None = None,
    touches: Callable[[dict[str, Any]], Iterable[tuple[str, Any]]] | None = None,
    changes_nothing: bool | Callable[[dict[str, Any]], bool] = False,
    works: str = "",
) -> "FunctionTool | Callable[[Callable[..., Any]], FunctionTool]":
    """Return a function-backed tool through decorator or direct-call syntax.

    ``path_arguments``, ``url_arguments``, ``network_hosts`` and ``network_access``
    declare what the tool reaches, as the same-named :class:`BaseTool` attributes do;
    ``touches`` is given the arguments and answers as :meth:`BaseTool.touches`.
    ``changes_nothing`` lets the tool run without asking where creatures ask before
    changes; a function of the arguments says it of each call. ``works`` says where it
    runs for a creature that works on another computer, see :attr:`BaseTool.works`.
    """

    def _wrap(f: Callable[..., Any]) -> FunctionTool:
        return FunctionTool(
            f,
            name=name,
            description=description,
            execution_mode=execution_mode,
            url_arguments=url_arguments,
            network_hosts=network_hosts,
            network_access=network_access,
            path_arguments=path_arguments,
            touches=touches,
            changes_nothing=changes_nothing,
            works=works,
        )

    if fn is not None:
        return _wrap(fn)
    return _wrap
