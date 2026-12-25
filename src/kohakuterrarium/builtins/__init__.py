"""Expose built-in component registries and classes, imported when they are used."""

from kohakuterrarium.utils.deferred import lazy_exports

_EXPORTS = {
    "register_builtin": "kohakuterrarium.builtins.tool_catalog",
    "get_builtin_tool": "kohakuterrarium.builtins.tool_catalog",
    "list_builtin_tools": "kohakuterrarium.builtins.tool_catalog",
    "is_builtin_tool": "kohakuterrarium.builtins.tool_catalog",
    "BashTool": "kohakuterrarium.builtins.tools",
    "PythonTool": "kohakuterrarium.builtins.tools",
    "ReadTool": "kohakuterrarium.builtins.tools",
    "WriteTool": "kohakuterrarium.builtins.tools",
    "EditTool": "kohakuterrarium.builtins.tools",
    "GlobTool": "kohakuterrarium.builtins.tools",
    "GrepTool": "kohakuterrarium.builtins.tools",
    "BUILTIN_SUBAGENTS": "kohakuterrarium.builtins.subagent_catalog",
    "get_builtin_subagent_config": "kohakuterrarium.builtins.subagent_catalog",
    "list_builtin_subagents": "kohakuterrarium.builtins.subagent_catalog",
    "get_builtin_input": "kohakuterrarium.builtins.inputs",
    "is_builtin_input": "kohakuterrarium.builtins.inputs",
    "list_builtin_inputs": "kohakuterrarium.builtins.inputs",
    "create_builtin_input": "kohakuterrarium.builtins.inputs",
    "CLIInput": "kohakuterrarium.builtins.inputs",
    "NonBlockingCLIInput": "kohakuterrarium.builtins.inputs",
    "TUIInput": "kohakuterrarium.terminal.textual.input",
    "get_builtin_output": "kohakuterrarium.builtins.outputs",
    "is_builtin_output": "kohakuterrarium.builtins.outputs",
    "list_builtin_outputs": "kohakuterrarium.builtins.outputs",
    "create_builtin_output": "kohakuterrarium.builtins.outputs",
    "StdoutOutput": "kohakuterrarium.builtins.outputs",
    "PrefixedStdoutOutput": "kohakuterrarium.builtins.outputs",
    "TTSModule": "kohakuterrarium.builtins.outputs",
    "TTSConfig": "kohakuterrarium.builtins.outputs",
    "ConsoleTTS": "kohakuterrarium.builtins.outputs",
    "DummyTTS": "kohakuterrarium.builtins.outputs",
    "TUIOutput": "kohakuterrarium.terminal.textual.output",
}

__all__ = list(_EXPORTS)

__getattr__, __dir__ = lazy_exports(__name__, _EXPORTS)
