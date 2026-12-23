# Builtin sub-agents

The public task helpers are `explore` (bounded workspace investigation) and
`critic` (bounded independent review). They use only `glob`, `grep`, `read`, and
`tree`; callers supply diffs and relevant conversation constraints explicitly.
Sub-agents inspect; graph creatures own substantial delegated work. Planning
and final decisions remain with the parent.

Both inspection presets, and `fork`, use the budget plugin only to be reminded:
every 12 model calls and every 40 tool calls. Nothing blocks or stops them.
Neither preset opts into automatic compaction. `critic` explicitly inherits the
parent model; `explore` uses the sub-agent model mapping with a parent fallback.

The service presets are `summarize`, `memory_read`, and `memory_write`. They retain their own prompt template and budget defaults.

`worker`, `plan`, `research`, `coordinator`, and `response` are no longer builtins. Config
entries referring to unavailable builtins are warned about and skipped even
under strict startup. Update kt-biome/configs; use graph creatures for substantial
work or define an application-specific custom sub-agent. Direct Python imports
of removed preset modules are not supported.

## Files

| File | Purpose |
| --- | --- |
| `explore.py` | Workspace-question contract and defaults |
| `critic.py` | Independent-review contract and defaults |
| `_inspection_prompt.md` | Shared bounded-inspection instructions |
| `_base_prompt.md` | Existing service-agent prompt template |
| `_prompt_loader.py` | Prompt rendering |
| `summarize.py` | Continuation service |
| `memory_read.py`, `memory_write.py` | Memory services |
| `__init__.py` | Lazy public exports |

The catalog lives in `builtins/subagent_catalog.py` and returns defensive copies.
