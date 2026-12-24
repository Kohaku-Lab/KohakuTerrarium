# modules/

What an extension implements: for each kind of part a protocol, a base class with the common
work, and what belongs to that kind alone. The built-in parts are in `../builtins/`.

| Folder | What is in it |
| --- | --- |
| `tool/` | `BaseTool` (`execute()`, `tool_name`, `description`), `ToolContext`, `ToolResult`, `ToolConfig`, `ExecutionMode`; `@tool` for a plain function; see `tool/README.md` |
| `trigger/` | `BaseTrigger` (`wait_for_trigger()` gives the next event), timers, schedules, channels; see `trigger/README.md` |
| `input/` | `InputModule`, `BaseInputModule`: `start()`, `stop()`, `get_input()`; see `input/README.md` |
| `output/` | `OutputModule`, `BaseOutputModule`, `OutputRouter`; see `output/README.md` |
| `subagent/` | `SubAgentConfig`, `SubAgent`, `SubAgentManager`; see `subagent/README.md` |
| `plugin/` | `BasePlugin` and the manager that calls its hooks |
| `user_command/` | slash commands; see `user_command/README.md` |
| `chat_app/` | what an app such as Discord, Telegram or QQ gives KT so that people can talk through it |
| `sandbox/` | what a creature may do: profiles, their intersection, violations |
| `ui_owner.py` | how a module talks to the page it brought along |

## How a tool runs

`execution_mode` says it. `DIRECT`, the default, waits for the result within the turn.
`BACKGROUND` lets the turn go on, and the result comes as an event. `STATEFUL` is for a tool
that stays open over several turns. Calls of one answer run at the same time; a tool with
`is_concurrency_safe = False` runs in the order the model wrote the calls. What else a tool
author has to know is in `../core/tools/README.md`.
