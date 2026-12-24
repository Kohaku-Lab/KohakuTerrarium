# json_tools — a worked custom tool

Two tools that read and modify JSON files through dot-path expressions: the reference
for **writing a context-aware custom tool**. The built-in `read` and `multi_edit` do the
same work, so these are for learning, not for every creature.

## What to copy from this example

- `needs_context = True`, so `_execute` receives a `ToolContext` and can resolve
  paths against the agent's working directory rather than the process cwd.
- `parameters`: the JSON schema of the arguments, which the model gets with the tool.
- `resolve_tool_path(path, context)` instead of `Path(path)`.
- `context.path_guard.check(...)` before touching the filesystem, so the sandbox
  plugin can confine the tool.
- **`check_edit_guards` / `update_edit_read_state` in the write path.** Without them
  the tool would be a way around the read-before-write rule that every other
  file-writing tool enforces.

## Using them

Copy the folder `json_tools/` beside your creature's `config.yaml`:

```yaml
tools:
  - name: json_read
    type: custom
    module: ./json_tools/json_read.py
    class: JsonReadTool
  - name: json_write
    type: custom
    module: ./json_tools/json_write.py
    class: JsonWriteTool
```

## Limitations

Dot-path queries only — no wildcards, filters, or JSONPath. `json_write` cannot
append to an array, and it rewrites the document with two-space indentation, so
it does not preserve the original formatting. For anything beyond a single
scalar update, `read` + `multi_edit` is the better tool.
