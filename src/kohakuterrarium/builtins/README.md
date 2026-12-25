# builtins/ (Built-in Components)

Ready-to-use tools, sub-agents, inputs, outputs, terminal UIs, and user
commands that ship with the framework. Agents reference these by name in
their `config.yaml`.

| Folder | What is in it |
| --- | --- |
| `tools/` | the tools: files, shell, Python, notebooks, web, browser, computer, pictures, canvas, questions; see `tools/README.md` |
| `subagents/` | `explore`, `critic`, `fork`, `summarize`, `memory_read`, `memory_write`; see `subagents/README.md` |
| `plugins/` | `browser`, `budget`, `compact.auto`, `computer`, `gems`, `goal`, `permgate`, `persistent`, `repeat_guard`, `sandbox`, `ui.apps`, `ui.declarative`, `ui.view` |
| `inputs/` | `cli`, `tui`, `none` (triggers only) |
| `outputs/` | `stdout`, `tui`, `tts`, `none`, and the line of a session's note (`file_note.py`) |
| `user_commands/` | the slash commands; see `user_commands/README.md` |
| `command_words/` | what those commands say, in six languages |
| `module_words/` | what tools, plugins and their options are called, for the page and the terminals |
| `tool_words/` | what KT itself says when a tool call fails, for the page and the terminals |
| `plain_words/` | what the plain terminal and the notes of a session say, in six languages |
| `kt_ui/` | the `kt.ui` format: inline markup, its check, expressions, the text a terminal shows |
| `terminal/rich/` | the inline interface, the default of `kt run`; see `terminal/rich/README.md` |
| `terminal/ktui/` | KohakuTUI, the full-screen interface; see `terminal/ktui/README.md` |
| `terminal/textual/` | the older full-screen interface; see `terminal/textual/README.md` |

Not here: the graph tools (`send_channel`, `group_*`) are in `terrarium/tools/`, the MCP
meta-tools in `mcp/tools.py`, the triggers a creature may set up in `modules/trigger/`.

## Finding a built-in part

| Module | What it holds |
| --- | --- |
| `tool_catalog.py` | `register_builtin`, `get_builtin_tool`, `list_builtin_tools`, `is_builtin_tool` |
| `tool_manifest.py` | where the code of each tool is, so that only the tools used are imported |
| `subagent_catalog.py` | `get_builtin_subagent_config`, `list_builtin_subagents` |
| `plugin_catalog.py` | the plugins, and the ones a creature has by default |

```python
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool
from kohakuterrarium.builtins.subagent_catalog import get_builtin_subagent_config

tool = get_builtin_tool("bash")
config = get_builtin_subagent_config("explore")
```

## Adding a built-in tool

1. The class in `tools/`, with `@register_builtin("name")` on a `BaseTool`.
2. Its place in `tool_manifest.py`.
3. Its text in `../builtin_skills/tools/<name>.md`.

A tool of your own needs none of this: `@kohakuterrarium.tool` on a function, or a class
named in the config.

## See also

- `../modules/README.md`: the base classes
