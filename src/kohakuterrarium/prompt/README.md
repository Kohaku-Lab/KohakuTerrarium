# prompt/

Loads prompt files, fills in their variables and puts the system prompt together from
sections. A section is there only when its subject is: a creature alone in its graph reads
nothing about a group, and with native tool calls the list of tools goes as schemas and not
as text. Once a prompt was sent it stays as it is; `core/agent/prompt/` tells the model what
changed since.

## Files

| File              | Description                                                                                                                                                                                    |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`     | Re-exports loader, template, and aggregator functions                                                                                                                                          |
| `loader.py`       | `load_prompt`, `load_prompt_with_fallback`, `load_prompts_folder`: read markdown prompt files                                                                                                  |
| `template.py`     | `PromptTemplate`, `render_template`, `render_template_safe`: Jinja2-based variable substitution                                                                                                |
| `aggregator.py`   | `aggregate_system_prompt`, `build_context_message`: compose the gated framework sections                                                                                                        |
| `sections.py` | `Section`: one keyed part of a prompt, `compose()` |
| `presentation.py` | `## Presenting your answer`, from what plugins contribute |
| `framework_hints.py` | Six canonical, overrideable prose blocks (execution model, call syntax, output model, untrusted content, group model, group growth)                                                          |
| `tool_contributions.py` | `build_tool_guidance_section`: deterministic `## Tool guidance` from `BaseTool.prompt_contribution()`                                                                                     |
| `skill_loader.py` | The names of `skill_docs.py` (Markdown documents with YAML frontmatter), for packages that import them here |

## Dependencies

- `kohakuterrarium.builtin_skills` (tool and sub-agent doc retrieval)
- `kohakuterrarium.core.registry` (Registry, for tool list generation)
- `kohakuterrarium.parsing.format` (ToolCallFormat, format examples)
- `kohakuterrarium.utils.logging`
- Third-party: `jinja2`, `yaml`
