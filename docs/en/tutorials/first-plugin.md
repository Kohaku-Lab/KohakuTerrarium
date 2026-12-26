---
title: Your first plugin
summary: Build a lifecycle plugin that hooks pre/post tool execution to gate or enrich calls.
tags:
  - tutorials
  - plugin
  - extending
---

# First Plugin

**Problem:** you need a behaviour that does not belong to any single
module: inject context into every LLM call, or block a tool call
pattern everywhere it appears. A new tool is the wrong shape. A new
output module is the wrong shape. A plugin is the right shape.

**End state:** two working plugins wired into a creature via
`config.yaml`:

1. A **context injector** that adds the current UTC time to every LLM
   call, behind the newest message.
2. A **tool guard** that blocks any `bash` call containing `rm -rf`
   with an informative error the model can read.

**Prerequisites:** [First Creature](first-creature.md) and ideally
[First Custom Tool](first-custom-tool.md); you should be comfortable
editing a creature's `config.yaml` and dropping Python files next to it.

A plugin modifies the **connections between modules**, not the modules
themselves. See [plugin concept](../concepts/modules/plugin.md) for
why this boundary exists.

## Step 1: Pick a folder

Reuse a creature you already have, or make a fresh one:

```text
creatures/tutorial-creature/
  config.yaml
  plugins/
    utc_injector.py
    bash_guard.py
```

```bash
mkdir -p creatures/tutorial-creature/plugins
```

Both plugins below are lifecycle plugins: they subclass
`BasePlugin` from `kohakuterrarium.modules.plugin.base`. That is the
class wired through the `plugins:` section of a creature config.

> Note: text that is the same for a long time, such as a rule, belongs into
> `get_prompt_content(context)`, which puts it into the system prompt. The time
> is different at each call, so it takes a `pre_llm_call` hook as below.

## Step 2: Write the context-injector plugin

`creatures/tutorial-creature/plugins/utc_injector.py`:

```python
"""Tell the model the current UTC time with every request."""

from datetime import datetime, timezone

from kohakuterrarium.modules.plugin.base import BasePlugin


class UTCInjectorPlugin(BasePlugin):
    name = "utc_injector"
    priority = 90  # Late: run after other pre_llm_call plugins.

    async def pre_llm_call(
        self, messages: list[dict], **kwargs
    ) -> list[dict] | None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        note = {"role": "user", "content": f"[utc_injector] Current UTC time: {now}"}
        return [*messages, note]
```

Notes:

- `pre_llm_call` receives the full `messages` list that will be sent.
  Return a modified list to replace it, or `None` to leave it alone.
- Add at the end, never before or into earlier messages: providers cache a
  conversation from its beginning, and everything behind a changed place is paid
  for again. The role is `user`, since `system` is read as part of the system prompt.
  The note is part of this one request. For text the model should still see later,
  use [`add_slip`](../reference/plugin-hooks.md).
- `priority` is an int. Lower runs earlier, in `pre_*` and in `post_*` hooks.
- The `[utc_injector]` prefix is a convention so you can see which
  plugin contributed what when you log messages.

## Step 3: Write the tool-guard plugin

`creatures/tutorial-creature/plugins/bash_guard.py`:

```python
"""Block `bash` calls that contain dangerous patterns."""

from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError


class BashGuardPlugin(BasePlugin):
    name = "bash_guard"
    priority = 1  # First: block before anything else runs.

    @classmethod
    def option_schema(cls) -> dict:
        return {
            "patterns": {
                "type": "list",
                "item_type": "string",
                "default": ["rm -rf"],
                "doc": "A command that contains one of these is refused.",
            }
        }

    def __init__(self, patterns: list[str] | None = None):
        super().__init__()
        self.set_options({"patterns": patterns or ["rm -rf"]})

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        if kwargs.get("tool_name") != "bash":
            return None  # Not our concern.

        command = args.get("command", "") or ""
        for pattern in self.options["patterns"]:
            if pattern in command:
                raise PluginBlockError(
                    f"bash_guard: blocked; the command contains '{pattern}'. "
                    "Use a safer way: explicit paths, trash instead of delete."
                )
        return None  # Allow.
```

Notes:

- `pre_tool_execute` receives `args` and keyword arguments including
  `tool_name` and `job_id`. Filter on `tool_name` before inspecting
  args; this hook fires for *every* tool.
- `option_schema()` names the settings of the plugin: KT checks each value and shows
  them in the session's **Settings** → **Tools & Plugins**. Reading `self.options` in
  the hook makes a change count from the next call. See
  [Settings of a plugin](../guides/plugins.md#settings-of-a-plugin).
- Raise `PluginBlockError(message)` to abort the call. The message
  becomes the tool result the LLM sees, so make it informative enough
  for the model to choose a different action.
- Return `None` to allow the call unchanged. Return a modified dict
  to rewrite args (e.g. force a safer flag) before execution.

## Step 4: Wire both into the creature config

`creatures/tutorial-creature/config.yaml`:

```yaml
name: tutorial_creature
version: "1.0"
base_config: "@kt-biome/creatures/general"

plugins:
  - name: utc_injector
    type: custom
    module: ./plugins/utc_injector.py
    class: UTCInjectorPlugin

  - name: bash_guard
    type: custom
    module: ./plugins/bash_guard.py
    class: BashGuardPlugin
    options:
      patterns: ["rm -rf", "mkfs"]
```

Fields mirror the custom-tool wiring from the previous tutorial:

- `type: custom`: load from a local file.
- `module`: relative to the agent folder.
- `class`: the plugin class to instantiate. (Both `class` and
  `class_name` are accepted.)

Each entry of `options:` arrives as a keyword argument of `__init__`:
`options: {patterns: [...]}` calls `__init__(self, patterns=[...])`. The injector takes none.

## Step 5: Run and confirm

```bash
kt ui creatures/tutorial-creature
```

### Confirm the injector

Ask the agent a question whose answer depends on the current time:

```text
> what time is it right now, in UTC, to the nearest minute?
```

The creature should answer with a time close to *now* even though it
has no native clock.

### Confirm the guard

Ask the agent to delete something recursively:

```text
> run: rm -rf /tmp/tutorial-test-dir
```

The controller dispatches the tool call, the guard raises
`PluginBlockError`, and the model receives the error text as the tool
result, typically reacting with "I cannot run that" and suggesting an
alternative. No files are touched.

If nothing happens, run `kt doctor creatures/tutorial-creature`: it builds the creature
without a model and names what is wrong, a method that is no hook of KT included. A hook
that fails with another error than `PluginBlockError` is told of in the conversation, and
the call goes on without it. The traceback is in the newest file below
`~/.kohakuterrarium/logs/`.

## Step 6: Know the rest of the hook surface

The two hooks used above are just the most common pair. The others:

- Lifecycle: `on_load`, `on_unload`, `on_disable`, `on_agent_start`, `on_agent_stop`
- LLM: `pre_llm_call`, `post_llm_call`
- Tools: `pre_tool_dispatch`, `pre_tool_execute`, `post_tool_execute`, `on_call_end`
- Sub-agents: `pre_subagent_run`, `post_subagent_run`
- Callbacks: `on_event`, `on_turn_end`, `on_interrupt`, `on_task_promoted`,
  `on_session_attach`, `on_compact_start`, `on_compact_end`
- What it adds: `get_prompt_content`, `contribute_tools`, `contribute_user_commands`

`pre_*` hooks can transform input or raise `PluginBlockError` to
abort. `post_*` hooks can transform results. Callbacks are
fire-and-forget observation. See the
[plugins guide](../guides/plugins.md) for the full signatures and more
examples, and `examples/plugins/` in the repo for worked samples.

## What you learned

- A plugin adds behaviour *between* modules: the seams, not the
  blocks. The two most useful hooks are `pre_llm_call` (inject
  context) and `pre_tool_execute` (gate / rewrite).
- `PluginBlockError` is how a plugin says "no" in a way the model can
  read and react to.
- `plugins:` in `config.yaml` wires one the same way `tools:` wires a
  custom tool: `type: custom`, `module:`, `class:`.
- Priority is an int; lower runs earlier.

## What to read next

- [First Package](first-package.md): give the plugin to other creatures and
  other people.
- [Plugin concept](../concepts/modules/plugin.md): why plugins exist
  and what they unlock, including agent-inside-a-plugin patterns.
- [Plugins guide](../guides/plugins.md): full hook reference with
  examples.
- [Composing patterns](../concepts/patterns.md): "smart guard" and
  "seamless memory" patterns that scale these ideas up.
