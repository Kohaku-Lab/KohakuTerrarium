# Plugin Examples

Educational plugin examples demonstrating the KohakuTerrarium plugin API.
Each file is a standalone, runnable plugin that covers specific hook types.

## Quick Start

Copy the file into a folder `plugins/` beside your creature's `config.yaml`, and add it there:

```yaml
plugins:
  - name: hello
    type: custom
    module: ./plugins/hello_plugin.py
    class: HelloPlugin
```

## Examples

| File | Hooks Demonstrated | Difficulty |
|------|--------------------|------------|
| `hello_plugin.py` | `on_load`, `on_agent_start`, `on_agent_stop` | Beginner |
| `tool_timer.py` | `pre_tool_execute`, `post_tool_execute`, state persistence | Beginner |
| `tool_guard.py` | `pre_tool_execute`, `PluginBlockError` | Intermediate |
| `prompt_injector.py` | `get_prompt_content`, `pre_llm_call` (message modification) | Intermediate |
| `response_logger.py` | `post_llm_call`, `on_event`, `on_interrupt`, `on_compact_end` | Intermediate |
| `budget_enforcer.py` | `post_llm_call`, `on_call_end` (stopping), `pre_llm_call` (blocking), state persistence | Advanced |
| `subagent_tracker.py` | `pre_subagent_run`, `post_subagent_run`, `on_task_promoted` | Advanced |
| `webhook_notifier.py` | `on_turn_end`, `on_interrupt`, `on_compact_start/end`, async HTTP | Intermediate |
| `turn_journal.py` | `on_turn_end`, `conversation`, `background_model`, `record_usage`, `creature`, `data_dir` | Advanced |

The folder [`json_tools/`](json_tools/README.md) has two custom tools, which are no plugin.

## What a plugin can do

| Kind | Hooks | What they may do |
| --- | --- | --- |
| Before something | `pre_llm_call`, `pre_tool_dispatch`, `pre_tool_execute`, `pre_subagent_run` | return a changed input, `None` to keep it, or raise `PluginBlockError` to refuse |
| After something | `post_llm_call`, `post_tool_execute`, `post_subagent_run` | return a changed result, or `None` to keep it |
| After a call | `on_call_end` | return `StopTurn(reason)` to end the turn |
| Told about it | `on_agent_start`, `on_agent_stop`, `on_event`, `on_turn_end`, `on_interrupt`, `on_session_attach`, `on_task_promoted`, `on_compact_start`, `on_compact_end` | look on; `on_compact_start` calls the compaction off with `False` |
| Adding something | `get_prompt_content`, `contribute_tools`, `contribute_commands` | give the model text, tools or commands |

Every hook with its arguments, and everything `PluginContext` offers, is in
[Plugin hooks](../../docs/en/reference/plugin-hooks.md).
