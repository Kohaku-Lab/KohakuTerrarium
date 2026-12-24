"""Whether a tool is the built-in one of its name or only shares the name.

The packaged schemas and documents are kept by tool name. A tool of a package,
a plugin or ``@kohakuterrarium.tool`` may be called ``read`` or ``write`` as
well and then describes itself.
"""

from typing import Any

_OWN_PACKAGE = "kohakuterrarium."


def _builtin_class(tool: Any) -> type | None:
    """The built-in class of the tool's name that ``tool`` is an instance of."""
    for cls in type(tool).__mro__:
        name = cls.__dict__.get("builtin_name")
        if name and name == tool.tool_name and cls.__module__.startswith(_OWN_PACKAGE):
            return cls
    return None


def own_schema(tool: Any) -> dict[str, Any]:
    """The arguments a tool names itself: by its method, else in ``parameters``."""
    method = getattr(tool, "get_parameters_schema", None)
    return (method() if callable(method) else getattr(tool, "parameters", None)) or {}


def brings_own_schema(tool: Any) -> bool:
    """Whether the tool's own schema holds, not the packaged one of its name."""
    if not callable(getattr(tool, "get_parameters_schema", None)):
        return bool(getattr(tool, "parameters", None))
    builtin = _builtin_class(tool)
    if builtin is None:
        return True
    packaged = getattr(builtin, "get_parameters_schema", None)
    return type(tool).get_parameters_schema is not packaged


def takes_builtin_doc(tool: Any) -> bool:
    """Whether the packaged document of the tool's name describes this tool."""
    return not brings_own_schema(tool) or _builtin_class(tool) is not None
