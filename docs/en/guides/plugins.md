---
title: Plugins
summary: Plugins change what a creature does without changing the creature. Ask before changes, limits, a sandbox, memory; the ones KT brings, and how to write your own.
tags:
  - guides
  - plugin
  - extending
---

# Plugins

A plugin changes what a creature does without touching the creature: it asks you before a command runs, holds it to a
budget in dollars, keeps it inside a folder, remembers for it, or gives it a browser. You switch it on and off, and
change its options, while the creature runs.

You use the ones that come with KT and with packages, or write your own: one Python class that stands between the
model, the tools and the sub-agents and may look at, change or refuse what passes, and may bring tools, commands
and prompt text of its own.

Concept primer: [plugin](../concepts/modules/plugin.md), [patterns](../concepts/patterns.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line, files |
|---|---|---|---|
| Switch a plugin on or off for a running creature, change its options | The session's **Settings** → **Tools & Plugins** | `/plugin` | |
| Default for every new session and every creature you add to one | Settings → **Tools & Plugins** | | |
| Switch one tool off for a running creature | The session's **Settings** → **Tools & Plugins** | `/module` | |
| Part of a creature | **Studio** → the creature → **Plugins** | | `plugins:` in its config |
| Install one of a package | **Library** → **Browse** | | `kt install @<name>` |

## Built-in runtime plugins

They use the same hooks your own plugins do. Every option is in the
[reference](../reference/builtin-plugins.md).

| Name | Kind | Hooks | Use |
|---|---|---|---|
| `sandbox` | plugin | `pre_tool_execute`, `runtime_services` | Hard capability gate: filesystem read / write scope, network allowlist, subprocess syscall level. Capability profile (`PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL`) plus per-axis overrides. Hot-reconfigurable. |
| `budget` | plugin | `pre_llm_call`, `post_llm_call`, `pre_tool_execute`, `post_tool_execute`, `pre_subagent_run`, `get_prompt_content` | Limits in model calls, tool calls and time for the creature, and `cost_budget` in US dollars for it, its sub-agents and every creature it spawned. |
| `repeat_guard` | plugin | `pre_tool_execute`, `post_tool_execute`, `on_call_end`, `on_event` | On by default. Ends the turn after the same call was refused 10 times (option `repeat_refusals`). Blocks a tool call after it failed 3 times in a row (option `repeat_failures`) with the same arguments and the same error, until the arguments change or a new turn opens. |
| `persistent` | plugin | `contribute_tools`, `contribute_user_commands`, `get_prompt_content`, `on_turn_end` | On by default. `/persistent on` keeps the agent on its task until it is done: the model schedules its own wakes with `wake_later`, and the plugin wakes it when background work runs with nothing scheduled. See the [reference](../reference/builtin-plugins.md#persistent). |
| `permgate` | plugin | `pre_tool_execute`, `on_load` | Interactive user approval for tool calls; emits a confirmation prompt to the output bus and waits on the reply. |
| `compact.auto` | plugin | `post_llm_call`, `on_load` | Trigger context compaction after high-token LLM calls. |
| `ui.apps` | plugin | `contribute_tools`, `presentation_contribution` | On by default. Adds `canvas`: pages, documents, code and images beside the chat. See [Chat widgets](chat-widgets.md). |
| `ui.declarative` | plugin | `presentation_contribution`, `pre_llm_call` | On by default. Inline UI: the agent writes tables, charts, diagrams and controls in its replies. See [Chat widgets](chat-widgets.md#inline-ui). |
| `ui.view` | plugin | `contribute_tools` | On by default. The creature shows you a tab, the graph beside the chat or only errors when you ask, with Undo. See the [reference](../reference/builtin-plugins.md#uiview). |
| `computer` | plugin | `contribute_tools`, `contribute_user_commands`, `get_tool_visibility`, `runtime_services`, `get_prompt_content`, `pre_llm_call` | On by default; shows nothing until a place is turned on in the settings. A desktop to work on. See [Computer use](computer-use.md). |
| `browser` | plugin | `contribute_tools`, `runtime_services`, `pre_tool_execute`, `get_prompt_content` | A browser for the creature. See [Browser](browser.md). |
| `goal` | plugin | `contribute_user_commands` | `/goal`: a task that goes on for many turns. KT adds it by itself. See [Goals](goal.md). |
| `gems` | plugin | `contribute_tools`, `get_tool_visibility`, `get_prompt_content` | What makes a creature a [Gems](gems.md). KT adds it by itself. |
| `auto-compact` | pack | (none) | Expands to `compact.auto`. The only built-in runtime pack. |

Use them in a creature:

```yaml
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      backend: auto                # or "audit" to log without blocking
      network_allowlist: ["api.example.com"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      # walltime_budget: [300, 600]
```

or per sub-agent:

```yaml
subagents:
  - name: reviewer
    type: custom
    system_prompt: "Review the change."
    tools: [read, grep]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

The package `kt-biome` brings more: `context_files` (reads `AGENTS.md`, `CLAUDE.md` and `.cursorrules`),
`agentic_memory` (a second agent remembers what happened and speaks up when it matters again), `project_commands` and
`project_agents` (those of `.claude` and `.codex`), `todo` (a working plan with reminders), `family_guidance` (rules for one
family of models), `injection_scanner`, `multimodal_guard`,
`event_logger` and `otel_metrics`. Others are in the **Library**.

The built-in sub-agents already have a `budget`. `explore`, `critic` and `fork`
get reminders to finish; the others have the options above and `auto-compact`. See [Sub-agents](sub-agents.md) for the
full guide.

## When to write a plugin vs a tool vs a module

- A *tool* is a thing the LLM can call by name.
- A *module* (input/output/trigger/sub-agent) is a whole runtime surface.
- A *plugin* is a rule that runs *between* them: guard, accounting, prompt injection, memory retrieval.

If your answer is "before/after every X, do Y," the answer is almost always a plugin.

## Prompt contributions

Contract:

- Subclass `BasePlugin`.
- Set `name` and `priority` (lower = earlier among plugin contributions).
- Implement `get_prompt_content(context) -> str | None`.

```python
# plugins/project_header.py
from kohakuterrarium.modules.plugin.base import BasePlugin


class ProjectHeaderPlugin(BasePlugin):
    name = "project_header"
    priority = 35

    def __init__(self, text: str = ""):
        super().__init__()
        self.text = text

    def get_prompt_content(self, context) -> str | None:
        if not self.text:
            return None
        return f"## Project Header\n\n{self.text}"
```

The text may change while the creature runs. KT asks for it before each request, and
the model reads a new version beside the newest message; the plugin has nothing to
report. Text that is different with every request, such as the time, goes to
`context.inject_message_before_llm("user", text)` instead.

The prompt aggregator collects these contributions in priority order into
the `## Plugin contributions` position of the system prompt, for both parent
agents and sub-agents. The framework's own sections (tool inventory, tool
guidance, skills, group blocks, execution model) are framework blocks, not
plugins; see [prompt aggregation](../concepts/impl-notes/prompt-aggregation.md).

A plugin that teaches the model a form its answers can take (inline
components, full-page apps) implements
`presentation_contribution(context) -> str | None` instead. The parts are
collected in priority order into `## Presenting your answer`, placed right
after the creature's base prompt; the section is absent when no plugin
returns a part. When a part depends on what the attached clients can draw,
list those renderer ids in the class attribute `prompt_renderers`
(`frozenset({"kt.ui"})`): KT asks for the part again when one of them comes or
goes, as it does for tools gated by `requires_renderers`, and tells the model the
difference beside the newest message.

Separate from plugins, tools themselves contribute short prompt-guidance
paragraphs via `prompt_contribution()`. Those land in the aggregated
`## Tool guidance` section.

Lower priority runs earlier. Pick your plugin's priority to slot it correctly.

## Lifecycle hooks

Subclass `BasePlugin` and implement any of these hooks. The `pre_*`, `post_*` and `on_*` hooks are async unless noted, the others are not.

| Hook | Signature | Effect |
|---|---|---|
| `on_load(context)` | setup at agent start | (none) |
| `on_unload()` | teardown at stop | (none) |
| `on_disable()` | sync; after a runtime disable took effect | Notification, not a teardown barrier: release what the plugin owns; the manager does not wait for cleanup, so order it against a later re-enable's `on_load` and await it in `on_unload` |
| `keeps_awake()` | sync; return `bool` | Whether something of the plugin would be missed or lost if an [idle process](serving.md#creatures-in-a-process-of-their-own) ended now. Its tasks and triggers count by themselves; say so for threads, programs and connections |
| `should_apply(context)` | return `bool` | Dynamic per-agent/model gating |
| `pre_llm_call(messages, **kwargs)` | return `list[dict] \| None` | Replace messages sent to LLM. Add at the end, [never at the beginning](../reference/plugin-hooks.md#llm-hooks) |
| `post_llm_call(messages, response, usage, **kwargs)` | return `str \| None` | Rewrite final assistant text |
| `pre_tool_dispatch(call, context)` | return rewritten call or raise `PluginBlockError` | Rewrite or veto a parsed tool call before executor submission |
| `pre_tool_execute(args, **kwargs)` | return `dict \| None`; or raise `PluginBlockError` | Replace args or block the call |
| `post_tool_execute(result, **kwargs)` | return `ToolResult \| None` | Replace tool result |
| `pre_subagent_run(task, **kwargs)` | return `str \| None` | Replace sub-agent task text |
| `post_subagent_run(result, **kwargs)` | return result or `None` | Replace sub-agent result |
| `contribute_commands()` | return `dict[name, BaseCommand]` | Add controller `##command##` handlers |
| `contribute_termination_check()` | return callable or `None` | Vote on whether the run should stop |
| `get_tool_visibility(context)` | return `ToolVisibility \| None` | Restrict the tool catalog the model sees, in native schemas and in the prompt (`allowed_tools` / `allowed_subagents`, `None` = unrestricted; `hidden_tools` hides only the named ones) |
| `contribute_tools()` | return `list[BaseTool]` | Add tools that exist while the plugin is enabled |
| `contribute_subagents(folders)` | return `list[SubAgentConfig]` | Add sub-agents, also some that depend on the project the agent works in |
| `contribute_user_commands()` | return `dict[name, UserCommand]` | Add slash commands for the user |
| `runtime_services(context)` | return `dict[str, Any]` | Give tools something to use, through their `ToolContext` |
| `get_prompt_content(context)`, `presentation_contribution(context)` | return `str \| None` | [Prompt contributions](#prompt-contributions) |
| `doc_topics(context)`, `doc_topic(topic, context)` | return `list[str]`; `str \| None` | [Documentation topics](#documentation-topics-infoprefixtopic) |
| `on_call_end(call)` | return `StopTurn \| None` | After each tool or sub-agent call; `StopTurn(reason)` ends the turn |
| `on_request()` | return `StopTurn \| None` | Before each request to the model, those of sub-agents too; `StopTurn(reason)` ends the turn instead |
| `on_compact_start(context_length)` | return `bool \| None` | Before a compaction; `False` prevents this one |

`pre_tool_execute` / `post_tool_execute` receive keyword arguments that
include `tool_name`, `tool` (the tool instance) and, in the main agent,
`job_id` and `context`. Always accept `**kwargs`; new keywords may be added.

Fire-and-forget callbacks (no return value, no ability to modify):

- `on_agent_start`, `on_agent_stop`
- `on_event`, `on_turn_end`, `on_interrupt`, `on_task_promoted`
- `on_session_attach`
- `on_compact_end`

You can also declare a cheap static gate with `applies_to = {agent_names: [...], model_patterns: [...]}`.

### Settings of a plugin

`options:` of a config entry arrive as arguments of `__init__`. To have them checked and
shown in the session's **Settings** → **Tools & Plugins** and in the creature's **Plugins** in
Studio, name them in `option_schema()`:

```python
class ToolGuard(BasePlugin):
    name = "tool_guard"

    @classmethod
    def option_schema(cls) -> dict:
        return {
            "most": {"type": "int", "default": 5, "min": 1, "doc": "Calls per turn."},
            "mode": {"type": "enum", "values": ["block", "log"], "default": "block"},
        }

    def __init__(self, most: int = 5, mode: str = "block"):
        super().__init__()
        self.set_options({"most": most, "mode": mode})
```

- `type` is `string`, `int`, `float`, `bool`, `enum` (with `values`), `list` (with
  `item_type`) or `dict`; `min` and `max` bound a number. `label` is the name the user sees and `doc`
  the text beside it, both also [in other languages](packages.md#options-in-other-languages).
- An option that is emptied is at its `default` again. A text, also one in a list, has at
  most 256 characters unless `max_length` says otherwise.
- Read `self.options["most"]` in the hook. A value changed while the creature runs then
  counts from the next call. Whatever you compute from the options goes into
  `refresh_options()`, which runs after each change.
- A wrong value in a config is an error when the creature is built: `'most' must be an
  integer`.

### How lists show a plugin

`listed` says how a plugin appears wherever plugins are listed or switched: Settings, the
chat's right column, Studio, the phone, ktui and `/plugin`.

| `listed` | Shown as |
|---|---|
| `True`, the default | an entry of its own |
| a name, such as `"Weather"` | one entry of that name for all plugins that say it, with a switch for each inside |
| `False` | not at all: for a plugin with nothing that a user decides |

```python
class Forecast(BasePlugin):
    name = "forecast"
    listed = "Weather"
    group_order = 1
    settings_at = "ext:my-weather/stations"
```

- `group_order` sorts the switches of such an entry, the lowest first.
- `settings_at` names the section of the settings page that has what the plugin needs, KT's
  or one a package adds, also as `section/card`; the entry gets a button that opens it.
- Unlisted means only not shown. Configs, `/plugin enable <name>`, `/module show <name>` and
  the API know the plugin as before, and Studio shows every plugin that a creature's own
  config names.
- In a package the entry in `kohaku.yaml` may say the same three keys, and has the last word.
  A plugin with `gone` or `replaced_by` there is not listed. The Library and `kt extension`
  leave out what the manifest does not list.
- `standing()` returns one word for what the plugin does for its creature now. KT shows a text
  for it where it has one. The same text stands above the tools that the plugin keeps from the
  model with `get_tool_visibility()`; those of an unlisted plugin are not shown.

Of KT's own plugins, `computer` and `browser` are one entry, and `sandbox` and `budget` have
one each. `permgate`, `compact.auto`, `repeat_guard`, `goal`, `persistent`, `gems`, `ui.apps`,
`ui.declarative` and `ui.view` are not listed.

### Persistent plugin state

`context.get_session_state(key)` / `set_session_state(key, value)` keep state that all creatures
of the session share. In a team on several machines each machine keeps its own; what the user
always allows (`permgate`) is brought together by KT.

Use `context.get_state(key)` and `context.set_state(key, value)` for state that
should survive session resume. New writes are private to the creature and
the plugin, even when several creatures share one session store or one of the same
name was there before. Without an
attached store, reads return `None` and writes are no-ops.

A value is plain data: texts, numbers, lists, dicts, and also sets, dates, paths and arrays
of numpy. An object of a class of your own cannot be read back; save its fields.

The state goes along when the session is opened on another machine. A path or a
process number in it may mean nothing there, or something else: check that it is
yours before you use it.

A fork of the session gets a copy of this state. A key that starts with
`not-in-forks:` stays with the original, for state that names something which
exists once.

Older sessions used one record per plugin and key for the whole store. If no
creature-scoped record exists, reads still return that legacy value. New writes
leave the legacy record unchanged; an explicitly saved `None` also overrides
the fallback. Legacy records do not identify their original owner, so values
already overwritten by another creature cannot be recovered automatically.

### Contributing tools

`contribute_tools()` returns tool instances that belong to the plugin. It is
called once per plugin instance. The tools join the registry, the executor
and the system prompt when the plugin is loaded or enabled, and leave when it
is disabled or removed; enabling it again restores the same instances.

```python
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class ShowAppTool(BaseTool):
    tool_name = "show_app"
    description = "Show a web app to the user."
    parameters = {
        "type": "object",
        "properties": {"host": {"type": "string", "description": "Where the app is."}},
        "required": ["host"],
    }

    def __init__(self, allowed_hosts: list[str]):
        super().__init__()
        self.allowed_hosts = allowed_hosts

    async def _execute(self, args: dict, **kwargs) -> ToolResult:
        if args["host"] not in self.allowed_hosts:
            return ToolResult(error=f"{args['host']} is not one of the allowed hosts")
        return ToolResult(output=f"https://{args['host']}/")


class AppsPlugin(BasePlugin):
    name = "apps"

    def __init__(self, allowed_hosts: list[str] | None = None):
        super().__init__()
        self.allowed_hosts = allowed_hosts or []

    def contribute_tools(self) -> list[BaseTool]:
        return [ShowAppTool(allowed_hosts=self.allowed_hosts)]
```

A contributed name that is already taken (by a configured tool or by another
plugin) raises `PluginToolConflictError` and the load or enable fails without
changing the registry. A contributed tool can declare `requires_renderers` to
stay hidden until a client that can draw its UI is attached (see
[custom modules](custom-modules.md#tools-that-need-a-ui-renderer)).

### Documentation topics (`info("prefix:topic")`)

A plugin can serve its own documentation through `info`. Set `doc_prefix`
and implement `doc_topics` and `doc_topic`; `info("<prefix>:<topic>")`
returns the topic, from the native `info` tool and the text-format `info`
command alike. `info("<prefix>:")` lists the topics, and an unknown topic
returns an error that lists them.

```python
class GlossaryPlugin(BasePlugin):
    name = "glossary"
    doc_prefix = "gloss"
    TERMS = {"creature": "A configured agent.", "terrarium": "The runtime engine."}

    def doc_topics(self, context):
        return list(self.TERMS)

    def doc_topic(self, topic, context):
        return self.TERMS.get(topic)  # None means "no such topic"

    def get_prompt_content(self, context):
        return "Project terms: call `info` with `gloss:<term>` for a definition."
```

- A prefix is lowercase: a letter, then letters, digits, `_`, `.` or `-`
  (at most 32 characters). Invalid prefixes are ignored with a warning.
- Only enabled, applicable plugins own a prefix. When two plugins claim the
  same prefix, the one that runs first by priority owns it.
- Tell the model about your prefix in your own prompt content: `info` lists
  no plugin topics by itself. Use it to keep rarely needed reference out of
  the always-loaded prompt; `ui.declarative` names its less common
  components and serves their props as `ui:<name>`.

### Pinned context

`context.pin_message(key, role, content)` places a message right after the
system prompt in every model request. `role` is `"user"` or `"system"`;
`content` is a string or a list of content parts, so a pin can carry images.
Pinning an existing key replaces that pin in place; `context.unpin_message(key)`
removes it.

Pins are kept outside the conversation history:

- compaction never summarizes or drops them; after a compaction the request
  is system prompt, pins, summary, recent turns;
- edit, regenerate, rewind, branch switching and `/clear` keep them, and
  message indices used by those operations do not count them;
- they are saved in session state and restored on resume and in forked
  sessions, once;
- forked sub-agents and side conversations inherit them as part of the
  parent's context.

Pins are sent on every request, so keep them small. In a conversation that is under
way the pins of the sent requests stay as they are: the model reads a new, changed or
removed text pin beside its newest message, and the pins themselves change with the
next compaction. A changed pin with a picture builds the system prompt anew.

```python
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.plugin.base import PluginContext


class Persona(BasePlugin):
    name = "persona"

    def __init__(self, picture: str):
        super().__init__()
        self.picture = picture          # an address or a data: URL

    async def on_load(self, context: PluginContext) -> None:
        self.ctx = context

    async def on_agent_start(self) -> None:
        self.ctx.pin_message(
            "persona",
            "user",
            [TextPart(text="This is your appearance."), ImagePart(url=self.picture)],
        )
```

## Example: tool guard

Blocks dangerous shell commands.

```python
# plugins/tool_guard.py
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError


class ToolGuard(BasePlugin):
    name = "tool_guard"

    def __init__(self, deny_patterns: list[str]):
        super().__init__()
        self.deny_patterns = deny_patterns

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        if kwargs.get("tool_name") != "bash":
            return None
        command = args.get("command", "")
        for pat in self.deny_patterns:
            if pat in command:
                raise PluginBlockError(f"Blocked by tool_guard: {pat!r}")
        return None
```

Config:

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf /", "dd if=/dev/zero"]
```

Raising `PluginBlockError` aborts the operation; the message becomes the tool result.
The model reads it and the turn goes on, even when every call of the round was
blocked. `repeat_guard`, on by default, ends the turn after the same call was
refused 10 times with no successful call in between (option `repeat_refusals`).
A model that changes the arguments every time is not stopped by it; set
`max_iterations` or `termination.max_turns` for that.

A plugin can end the turn itself: return `StopTurn(reason)` from `on_call_end`.
The user reads the reason and the agent waits for the next input. See the
[hook reference](../reference/plugin-hooks.md#tool-hooks).

To hold back the next request itself, return it from `on_request`. `context.cost()` tells what the
session has cost so far, sub-agents included, and `context.team_cost()` what the creatures it spawned have
cost; `context.counted_apart` names the original and the buds, whose money is in neither. Options named in
`kept_by_creature` stay with the creature:
the copy of the plugin in a sub-agent does not get them.

## Example: token accounting

```python
class TokenAccountant(BasePlugin):
    name = "token_accountant"

    def __init__(self):
        super().__init__()
        self.tokens = {"in": 0, "out": 0, "cached": 0}

    async def post_llm_call(self, messages, response, usage, **kwargs):
        self.tokens["in"] += usage.get("prompt_tokens", 0)
        self.tokens["out"] += usage.get("completion_tokens", 0)
        self.tokens["cached"] += usage.get("cached_tokens", 0)
        return None   # don't rewrite the response
```

## Example: a model and a file of the plugin's own

`examples/plugins/turn_journal.py` writes one line about every turn into a file
per project. It reads `context.conversation()`, asks `context.background_model()`,
reports the tokens with `context.record_usage("journal", usage, llm)` and writes below
`context.data_dir()`. See
[What a plugin can ask of its creature](../reference/plugin-hooks.md#what-a-plugin-can-ask-of-its-creature).

## Example: seamless memory (agent inside plugin)

A `pre_llm_call` plugin that retrieves relevant past events and adds them behind the newest message, with `self.ctx.add_slip(text)` for what the model should keep or by appending a `user` message for this request only. At the beginning of the messages they would make the provider's cache of the whole conversation useless. You can call a small nested agent to decide what's relevant: make it with [`self.ctx.build_agent()`](../reference/plugin-hooks.md#an-agent-beside-the-creature), and the session keeps what it did. See [concepts/python-native/agent-as-python-object](../concepts/python-native/agent-as-python-object.md).

## Worked example: why `sandbox` is a plugin, not a framework feature

Security gating is the kind of concern many frameworks bake in as a
core feature. KohakuTerrarium ships it as an ordinary plugin. The
sandbox plugin is the clearest single illustration of where the
framework / plugin boundary lives, and why keeping the framework
lean works.

### What sandbox actually does

Sandbox declares a **capability profile** for an agent:

| Profile     | fs read | fs write | network | syscall |
|-------------|---------|----------|---------|---------|
| `PURE`      | deny    | deny     | deny    | pure    |
| `READ_ONLY` | broad   | deny     | deny    | fs      |
| `WORKSPACE` | broad   | workspace | allow  | fs      |
| `NETWORK`   | deny    | deny     | allow   | pure    |
| `SHELL`     | broad   | workspace | allow  | shell  |

Each axis is also overridable individually (`fs_read: deny`,
`fs_write: workspace`, `network: allow`, …) and the plugin accepts
a deny list, a network allowlist, and a list of hard-blocked tool
names. Set `backend: audit` and violations are logged without being
blocked, which is useful for first-pass discovery.

### How sandbox plugs in

Sandbox uses two hooks:

- **`pre_tool_execute`**: runs before every tool call. It inspects
  the args (paths for file tools, URLs for `web_fetch` / `web_search`)
  and raises `PluginBlockError` when a path is denied or a URL is
  off-allowlist.
- **`runtime_services`**: publishes a per-call subprocess runner
  service. Tools that need to spawn subprocesses (`bash`, etc.) read
  this from `ToolContext.runtime_services` and use it instead of
  spawning directly. The runner enforces syscall-level policy
  before delegating to `asyncio.create_subprocess_exec`.

That is all. The framework's tool executor knows nothing about
sandbox semantics. It calls `pre_tool_execute` on every plugin in
priority order; if any plugin raises `PluginBlockError`, the message
becomes the tool result.

### Why this matters

If sandbox were a framework feature instead of a plugin:

- The `Agent` class would carry sandbox-specific fields and special-
  case sandbox checks in the tool executor.
- Composition would be hard. Sandbox + budget + permgate would each
  need their own special-case path.
- Third parties couldn't drop in their own variant (a
  compliance-audit plugin, an approval-by-Slack plugin, an
  organisation-specific permission system) without forking.
- Hot-reconfiguring the policy at runtime would require new framework
  surface area; with the plugin, `refresh_options()` just rebuilds
  the internal capability struct and the next `pre_tool_execute`
  call sees the new policy.

By keeping sandbox at the seam between framework and plugins, all
four built-ins (`sandbox`, `budget`, `permgate`, `compact.auto`)
coexist without any of them being privileged in the framework. They
run in priority order, each returning `None` to pass-through or
raising `PluginBlockError` to veto.

The same logic applies to anything that sounds like a framework
feature but really is a *cross-cutting policy*: rate limiting,
output filtering, content moderation, audit trails, cost tracking.
None of those need to be framework features. All of them want to be
plugins for the same reason sandbox does.

## Managing plugins at runtime

Slash command:

```
/plugin list
/plugin enable tool_guard
/plugin disable tool_guard
/plugin toggle tool_guard
```

Plugins are loaded once at agent start; enable/disable is a runtime flag, not a reload. Re-enabling runs `on_load()` again through the manager's pending-load path. Options can be changed while the creature runs, in the session's **Settings** → **Tools & Plugins**; a changed config file counts from the next start.

## Tool origins and turning tools off

Every registered tool and sub-agent carries an origin label that says who put it there:

| Label | Source |
|-------|--------|
| `builtin` | A framework tool: a built-in tool declared in the config, a trigger tool, a provider-native tool, or a tool the framework registers itself (`skill`, `send_channel`, `group_*`). |
| `package:<pkg>` | A `package` or `custom` tool shipped by the installed package `<pkg>` (a `@<pkg>/...` module, or a module file inside the package's folder). A `package` module that no installed package claims is labelled with its top-level Python module name. |
| `custom:<creature>` | A `custom` tool from a module file outside every installed package (for example, the creature's own `custom/` folder). |
| `project:<file>` | A sub-agent that the project keeps in this file; see [sub-agents of a project](sub-agents.md#sub-agents-of-a-project). |
| `plugin:<name>` | A tool contributed by the plugin `<name>` through `contribute_tools()`. |
| `mcp:<server>` | A tool registered with `ToolOrigin("mcp", "<server>")`, for a tool that forwards to an MCP server. |
| `runtime` | A tool added from Python: `Agent.build(tools=...)` or `agent.add_tool(tool)` without an origin. |

`/module` lists every tool with its origin and state (`●` on, `○` off).
Provider-native tools are listed under *Native tools*; ordinary tools under
*Tools*, sub-agents under *Sub-agents*. Any of them can be turned off for one agent, including a tool that a
plugin did not replace:

```
/module disable bash
/module enable bash
/module toggle tool/bash
```

A turned-off tool:

- leaves the catalog the model sees: the native tool schemas and every prompt
  section that names tools. In a running conversation the model hears of it with its
  next request, and the sent system prompt changes with the next compaction.
- is refused when the model calls it anyway. The call returns this tool
  error, and the tool does not run: `The user turned 'bash' off. Use another tool, or ask the
  user to turn it on with /module enable bash.`
- stays off by name. A tool that is removed and registered again (a plugin
  disabled and enabled, `add_tool` with the same name) is still off.
- is saved with the session and turned off again on resume, before the agent
  runs anything.

The switch applies to this agent and its sub-agents: the `tools` of a sub-agent
only narrow down what is on for the agent. Framework tools (`info`,
`skill`, `send_channel`, `group_send`) can be turned off too; `/module`
prints a warning that says what stops working. While `info` is off, tools
that would require reading their documentation first are not blocked.

From Python, use `agent.set_tool_enabled(name, enabled)`,
`agent.is_tool_enabled(name)` and `agent.disabled_tools`.
`agent.registry.get_origin(name)` returns the tool's `ToolOrigin`. Pass
`origin=ToolOrigin("mcp", "<server>")` (from `kohakuterrarium.modules.tool`)
to `agent.add_tool` to label a tool you register for an MCP server.

## Distributing plugins

Bundle into a package:

<!-- kt-docs: not run: a package of your own -->
```yaml
# my-pack/kohaku.yaml
name: my-pack
plugins:
  - name: tool_guard
    module: my_pack.plugins.tool_guard
    class: ToolGuard
```

Consumers enable it in their creature:

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_guard
    type: package
    options: { deny_patterns: ["rm -rf /"] }
```

See [Packages](packages.md).

## Hook ordering

When multiple plugins implement the same hook:

- They run by `priority`, lowest first; plugins of the same priority in the order of the config.
- Each `pre_*` hook gets the value the plugin before it returned, and each `post_*` hook the
  previous plugin's result. Returning `None` keeps the value.
- Fire-and-forget hooks all run.
- An error in a hook leaves the plugin out for that call, and the call goes on; only
  `PluginBlockError` from a `pre_*` hook stops it. The first failure of each hook is a line
  in the conversation, one while the plugin loads a warning of `kt run` and the page. Every
  failure is in the log with its traceback (`~/.kohakuterrarium/logs/`; `KT_LOG_STDERR=1`
  shows it in the terminal). A `pre_*` hook that returns another type than the table above
  names counts as failed.

Raising `PluginBlockError` from any `pre_*` hook short-circuits the operation for all subsequent plugins.

## Testing plugins

```python
from kohakuterrarium import Agent
from kohakuterrarium.testing.llm import ScriptedLLM

async def test_guard(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "name: guarded\nsystem_prompt: test\ntool_format: bracket\n"
        "input: {type: none}\ntools: [{name: bash}]\n"
    )
    llm = ScriptedLLM(["[/bash]\n@@command=rm -rf /\n[bash/]", "Stopped."])
    agent = await Agent.build(tmp_path, llm=llm, plugins=[ToolGuard(["rm -rf /"])])
    async with agent:
        await agent.run("clean up")
    assert "Blocked by tool_guard" in str(llm.call_log[-1])
```

`ScriptedLLM` answers from a script; `call_log` holds the messages of every request, so the
last one shows what the model read after the block.

## Troubleshooting

- **Plugin class not found.** Check `class` (not `class_name`; plugins use `class`). The config loader accepts both, but the package manifest uses `class`.
- **Hook never fires.** Run `kt doctor <creature>`: it names a method that looks like a hook and is none.
- **The plugin does nothing, and the conversation says that it failed.** The line names the hook and the error; the traceback is in the log.
- **`PluginBlockError` raised but call still executes.** The error was raised from a `post_*` hook. Use `pre_tool_execute` to block.
- **Order-sensitive stacking misbehaves.** Hooks run by `priority`; change it, or for equal priorities the order of the `plugins:` list.
- **It was written for 2.2 and fails with "A message never changes" or "has no attribute 'push_event_sync'".** A message in a conversation is replaced, `context.controller.conversation.change(message, content="…")`, and an event goes through `context.inject_event(event)`. Hooks need no change. [From 2.2 to 3.0](from-2-to-3.md#a-plugin-or-a-tool) has both with examples.

## See also

- [examples/plugins/](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/plugins): one example per hook category.
- [Custom Modules](custom-modules.md): writing the modules plugins hook around.
- [Reference / plugin hooks](../reference/plugin-hooks.md): every hook signature.
- [Concepts / plugin](../concepts/modules/plugin.md): design rationale.
