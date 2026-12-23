# builtin_skills/

Default documentation files for builtin tools and sub-agents, shipped with
the framework. Each markdown file provides full usage documentation that is
loaded on demand via the `info` tool. Users can
override any file by placing a same-named file in their agent's
`prompts/tools/` or `prompts/subagents/` folder.

## Files

| File             | Description                                                                                       |
| ---------------- | ------------------------------------------------------------------------------------------------- |
| `__init__.py`    | Lookup functions: `get_builtin_tool_doc`, `get_builtin_subagent_doc`, listing and batch retrieval |
| `tools/*.md`     | One markdown doc per builtin tool (bash, read, edit, write, glob, grep, etc.)                     |
| `subagents/*.md` | One markdown doc per builtin sub-agent (explore, critic, and service presets)                      |

## Tool Docs (27)

ask_user, bash, edit, glob, grep, image_gen, info,
mcp_call, mcp_connect, mcp_disconnect, mcp_list, mcp_list_resources,
mcp_read_resource, multi_edit, python, read,
scratchpad, search_history, send_message, skill, stop_task, tree, web_fetch,
web_search, write

## Sub-agent Docs (6)

critic, explore, memory_read, memory_write, response, summarize

## Dependencies

None (standalone, uses only `pathlib`).
