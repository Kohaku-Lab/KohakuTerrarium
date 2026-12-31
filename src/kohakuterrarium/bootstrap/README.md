# bootstrap

Builds the parts of an agent from its `AgentConfig`: model, tools, sub-agents, input,
output, triggers, plugins. A part may be a built-in one, a file of the creature or a part of
an installed package.

| Module | What it holds |
| --- | --- |
| `agent_init.py` | `AgentInitMixin`, mixed into `Agent` (`core/agent/assembly.py`): the `_init_*` steps |
| `ahead.py` | `looked_ahead`: the modules and files of a creature, looked up in a thread before it is built |
| `llm.py` | `create_llm_provider`: the provider of the chosen model |
| `tools.py` | `create_tool`, `init_tools` |
| `subagents.py` | `create_subagent_config`, `init_subagents`, `unused_settings` |
| `triggers.py` | `create_trigger`, `init_triggers` |
| `io.py` | `create_input`, `create_output` |
| `plugins.py` | `init_plugins`: plugins of the config and of packages |
| `packaged.py` | an entry that names a module of an installed package |
| `problems.py`, `unknown.py` | an entry that cannot be used; what to say of a tool or plugin nobody has |

The order of the steps is that of `Agent.__init__` and matters: everything the
system prompt is made of (tools, plugins, sub-agents, named outputs, skills) before the
controller, triggers last.

The steps run on the event loop, so whoever builds a creature there does it within
`looked_ahead` (`Agent.build`, `Terrarium.add_creature`, recipes and resume do). A step that
reads another file or imports another module is known to `ahead.py` too, and reads it
through `utils/file/look.py`.

An entry that cannot be used raises `ConfigError` for a strict build
(`Agent.build(..., strict=True)`). Otherwise the agent starts without it and the creature
carries a note that says so.

## See also

- `../core/agent/README.md`: the class these steps belong to
- `../modules/README.md`: what an extension implements
- `docs/en/dev/internals.md`, "Agent runtime"
