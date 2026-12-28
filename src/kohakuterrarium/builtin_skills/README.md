# builtin_skills

The texts about built-in tools and sub-agents: one Markdown file for each, in `tools/` and
`subagents/`, named like the tool or sub-agent. `__init__.py` finds them by name.

What stands above `## Reference` is the usage part, which `tool_doc_mode: full` puts into
the prompt. What stands below is read only through the `info` tool. The `description` in the
frontmatter is the one sentence the model sees for the tool; it equals the description in
the code (`tests/unit/test_tool_doc_shape.py`). A section `### On Windows` is shown on
Windows only.

A creature replaces a text with a file of the same name in its `prompts/tools/` or
`prompts/subagents/`.

Skills a user, project or package brings are something else: `../skills/`.
