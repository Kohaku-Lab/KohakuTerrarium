---
title: Authoring creatures
summary: A creature is a folder with a config and a prompt. What goes into it, from the model and the tools to what wakes it and where it works, and how to build on one that is there.
tags:
  - guides
  - creature
  - authoring
---

# Creatures

A **creature** is an agent of your own: a folder with a `config.yaml` that says which model it uses, what it can do,
what wakes it and where its answers go, and a prompt that says who it is. The same folder runs in the page, in a
terminal, in a script or as a member of a team, and another creature can build on it and change one line.

You can write it by hand, as this page shows, or [say what it is to do](raising-creatures.md) and have it built.

Concept primer: [what is an agent](../concepts/foundations/what-is-an-agent.md), [composing an agent](../concepts/foundations/composing-an-agent.md), [module index](../concepts/modules/README.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Make a new creature | **Studio** → say what it is to do → **Raise it** | | `kt setup --start own`, or a folder with a `config.yaml` |
| Change its prompt, tools and plugins | **Studio** → the creature | | A text editor; `kt edit @<package>/creatures/<name>` for one of a package |
| Start it | **New session** → **One creature** | `/spawn <folder>` in a session | `kt ui <folder>` |
| Change a running one only | The session's **Settings** | In full screen (`ctrl+t`): Settings (`alt+5`), the part **This session** | |

## Anatomy

A creature lives in a folder:

```
creatures/my-agent/
  config.yaml            # required
  prompts/
    system.md            # referenced by system_prompt_file
    context.md           # referenced by prompt_context_files
  tools/                 # optional custom tool modules (by convention)
  subagents/             # optional custom sub-agent configs (by convention)
  memory/                # optional text/markdown memory files (by convention)
```

Lookup order: `config.yaml` → `config.yml` → `config.json` → `config.toml`. Env-var interpolation (`${VAR}` or `${VAR:default}`) works anywhere in the YAML. Subfolder names are a convention: the loader resolves `module:` paths relative to the agent folder but does not auto-scan `tools/` or `subagents/`.

### Minimal config

```yaml
name: my-agent
controller:
  llm: anthropic/claude-opus-5.6
system_prompt_file: prompts/system.md
tools:
  - read
  - write
  - bash
```

### What a config can say

| It decides | Fields |
|---|---|
| Who it builds on | [`base_config`, `no_inherit`, `prompt_mode`](#inheritance) |
| What thinks | `controller` (model, effort), `subagent_models`, `child_models`, [`outage`](../reference/configuration.md#while-a-service-does-not-answer) for a service that is silent |
| What it can do | [`tools`, `subagents`](#tools-and-sub-agents), [`mcp_servers`](#mcp-servers-per-creature), [`plugins`](#plugins), `skills` |
| What wakes it | [`triggers`](#triggers), [`startup_trigger`](#startup-trigger), [`input`](#input-and-output) |
| Where its text goes | [`output`, `named_outputs`](#input-and-output), `output_wiring` in a team |
| Where it works | the folder it is started in; `works_at` for [a server or a container](work-elsewhere.md); `pwd_guard` for files outside of the folder |
| What it remembers | `memory`, `history`, [`compact`](#compaction) |
| How far it goes | [`termination`](#termination-conditions), `max_iterations`, the plugin [`budget`](../reference/builtin-plugins.md#budget) |
| How it behaves in a team | `attention` (which channel messages it reads at once), `spawn` (how many helpers) |
| How it looks | `look` |

Every field, with its type and default: [Configuration reference](../reference/configuration.md). By task:
[Configuration](configuration.md). A mistake is told with file and line when the creature starts, and by
`kt doctor <folder>` before.

## Inheritance

Reuse an existing creature as the base:

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: high
tools:
  - name: my_tool          # new tool, appended
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

Rules (one unified model across all fields):

- **Scalars**: child wins.
- **Dicts** (`controller`, `input`, `output`, `history`, `compact`, …): shallow merge.
- **Identity-keyed lists** (`tools`, `subagents`, `plugins`, `mcp_servers`, `triggers`): union by `name`. On name collision the **child wins** and replaces the base entry in place. Items without a `name` concatenate.
- **Prompt files**: `system_prompt_file` concatenates along the chain; inline `system_prompt` is appended last.
- `base_config` resolves `@pkg/...`, `creatures/<name>` (walks up the project root), or a relative path.

Two directives opt out of defaults:

```yaml
# 1. Drop an inherited field entirely, then redefine from scratch
no_inherit: [tools, plugins]
tools:
  - { name: read, type: builtin }

# 2. Replace the inherited prompt chain (sugar for
#    no_inherit: [system_prompt, system_prompt_file])
prompt_mode: replace
system_prompt_file: prompts/brand_new.md
```

### When to use `prompt_mode: replace`

Especially useful for **terrarium creatures** that inherit from a base persona but need a fundamentally different voice:

```yaml
# terrarium creature that re-purposes an OOTB creature as a team specialist
creatures:
  - name: reviewer
    base_config: "@kt-biome/creatures/swe"
    prompt_mode: replace
    system_prompt: |
      You are the team's lead reviewer. Speak only to approve or reject, with one-line reasoning.
```

Default (`prompt_mode: concat`) is the right move when the base prompt is a general contract you want to extend, not replace.

### Overriding vs extending a list entry

Collision by `name` means the child's entry wins:

```yaml
base_config: "@kt-biome/creatures/general"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

The child's `bash` replaces the base's `bash` in place; other inherited tools are preserved.

## Prompt files

Keep the system prompt in Markdown. Only put *personality and guidelines* there; the tool list, call syntax, and full tool docs are auto-aggregated.

```markdown
<!-- prompts/system.md -->
You are a focused SWE agent. Use tools immediately rather than narrating.
Prefer minimal diffs. Validate before declaring done.
```

Template variables come from `prompt_context_files`:

```yaml
prompt_context_files:
  style_guide: prompts/style.md
  today:       memory/today.md
```

Inside `system.md`:

```
## Style guide
{{ style_guide }}

## Today
{{ today }}
```

KT adds what the creature has to know about its tools, about the way it runs and about its working folder. Do not repeat that yourself. It does not read `AGENTS.md` or `CLAUDE.md`: for those, turn on the `context_files` plugin of kt-biome.

## How much tool documentation goes into the prompt

- `tool_doc_mode: standard` (default): tools reach the model as a name, a one-line description, and a parameter schema. The controller loads full docs on demand with the `info` tool.
- `tool_doc_mode: full`: every tool's usage tier is inlined upfront (larger prompt, fewer round-trips). Set `doc_mode: full` on a single `tools:` entry to pay it for one tool only.

Use `standard` unless you want every tool documented in the prompt itself.

Procedural skills are separate from tool docs. Discovered package skills default
disabled until the creature opts them in with `skills:`; the prompt only gets a
byte-budgeted skill index, not every full `SKILL.md` body.

A skill is a folder with a `SKILL.md`: `name` and `description` between two lines `---`, then
the text. The model picks a skill by its `description`, so say there when to use it. It lies in the
`prompts/skills/` of a creature, in one of the [skill folders](configuration.md#how-do-i-choose-which-skill-directories-a-creature-scans) of the
project or the user, or in a package ([an example](../tutorials/first-package.md#step-5-a-skill)).

Loading a procedural skill with `skill`, `info`, or `/<skill-name>` includes
its absolute directory when it was loaded from a file. Resolve bundled
references, scripts, and assets against that directory and use absolute paths
in tool calls. Explicit project-relative paths still refer to the project;
loading a skill does not change the working directory. `/skill show <name>`
displays the same guidance. Supporting files are read only when needed.

The `skill` tool also discovers skills without loading a body. Call `skill()`
to browse enabled model-discoverable skills, or `skill(query="...")` to match
every whitespace-separated word against full names and descriptions
(case-insensitive; exact name matches rank first). Hidden and disabled skills
are omitted, entries keep full names on one line beside a capped description,
include the total count and a next-page call, and `offset` (default 0) /
`limit` (default 10, maximum 50) page the results.
Pass `name` with optional `arguments` to invoke a skill. When the prompt skill
index omits entries, its overflow notice points to browse and search.

`$ARGUMENTS` in a skill stands for all arguments, `$0` for the first one, and `$name` for
the one that `arguments: [name, ...]` in the front matter names. Without such a place the
arguments follow the instructions. `disable-model-invocation: true` leaves a skill to the
user alone, `user-invocable: false` takes it out of the `/` menu.

Skills with matching `paths` filters also add a short hint about the working folder
beside the user's message. The model gets it once: nothing is added while its context
still has the same hint.

### Localized skill descriptions

A `SKILL.md` front matter may carry optional per-locale descriptions in
`description_i18n`, keyed by interface locale (for example `zh-CN`, `zh-TW`):

```yaml
---
name: review
description: Review the change
description_i18n:
  zh-CN: 审查改动
  zh-TW: 審查改動
---
```

The `/` menu picks the entry for the current interface language and falls back to
`description` when that locale — or the whole field — is missing. Any string
locale key is preserved; malformed values (a `description_i18n` that is not a
mapping, non-string values, empty keys or values) are ignored. The field is only
returned by the command inventory: `description` still drives the skill index
and everything the model sees.

## Tool format

Controls the syntax the LLM emits to call tools (and to invoke framework commands). Applies to the parser and to the framework-hints block of the system prompt.

Concrete examples for a `bash` call with `command=ls`:

- `bracket`: opens with `[/name]`, closes with `[name/]`, args as `@@key=value` lines:
  ```
  [/bash]
  @@command=ls
  [bash/]
  ```
- `xml`: standard tag-with-attributes form:
  ```
  <bash command="ls"></bash>
  ```
- `native` (default): provider-native function calling (OpenAI / Anthropic tool use). The LLM emits no text block; the API carries the call structurally.
- dict: custom delimiters (see [`tool_format` in the configuration reference](../reference/configuration.md)).

All three formats are interchangeable; pick whichever your model handles best. `native` tends to be most reliable on major providers; `bracket` works everywhere including local models.

## Tools and sub-agents

```yaml
tools:
  - read                              # shorthand = builtin
  - bash
  - name: my_tool                     # custom / package tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
  - name: web_search
    options:
      backend: duckduckgo
  # Expose a universal trigger as a setup tool: the LLM can install it
  # at runtime by calling this tool name. The framework wraps the trigger
  # class with `CallableTriggerTool`. Each time it fires the creature gets a
  # message `[Trigger <id> fired]`, until it calls `delete_trigger` with that id.
  - { name: add_timer, type: trigger }
  - { name: watch_channel, type: trigger }
  - { name: add_schedule, type: trigger }

subagents:
  - explore
  - critic
  - name: my_specialist
    type: custom
    module: ./subagents/specialist.py
    config: SPECIALIST_CONFIG
    can_modify: true
    options:
      budget_inherit: true
```

Setup-able triggers opt in per-creature: a creature without any
`type: trigger` entries cannot install triggers at runtime. Each
universal `BaseTrigger` subclass declares its own `setup_tool_name`
(e.g. `add_timer`), `setup_description`, and `setup_param_schema`. To
write your own, see the Triggers section of [Custom Modules](custom-modules.md).

See [reference/builtins](../reference/builtins.md) for the complete tool and sub-agent catalog; [Custom Modules](custom-modules.md) for writing your own.

On providers that advertise native tools, some tools can appear without being
listed here at all. Creatures on a ChatGPT or Grok subscription, for example, get `image_gen`
auto-injected unless the creature opts out with `disable_provider_tools`.

## Triggers

```yaml
triggers:
  - type: timer
    options: { interval: 600 }
    prompt: "Health check: anything pending?"
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context shifted; reconsider plan."
  - type: custom
    module: ./triggers/webhook.py
    class: WebhookTrigger
```

Built-in types: `timer`, `schedule` (by the clock, for example
`daily_at: "09:00"`, and `days: [mon, thu]` or `days: [5, last]` for certain days only), `happening`
([on your phone](#what-happens-on-your-phone)), `context`, `channel`, `custom`, `package`. A creature that is to
set its own times gets the `add_schedule` tool (see [Tools and sub-agents](#tools-and-sub-agents)). A creature that
runs already gets its times from you ([below](#timed-checks)), a [Gems](gems.md) or an [agent that manages KT](symbionts.md#the-whole-kt):
"every morning at nine, tell me what is new" (`kt_change`, action `times`). Module docs:
[concepts/modules/trigger](../concepts/modules/trigger.md).

A `timer` of a minute or more goes on where it was when KT starts again: of four hours, with one left, it fires
in an hour. When its time came while KT was off, it fires once, a few seconds after the start.

### Timed checks

You can tell a running creature something at set times or [when something happens on your phone](#what-happens-on-your-phone),
in your own words, for example every 30 minutes "Read your rules again and check what you do against them":

- **Page and phone:** the session's Settings, **Triggers**, "Tell it something then". The row shows when it
  comes next; there you change or remove it.
- **ktui:** Settings `alt+5`, **Triggers**.
- **Every chat:** `/triggers every 30m <text>`, `/triggers hourly 15 <text>` or `/triggers daily 09:00 <text>`; with
  `on mon,thu` after the time only on these days. `/triggers` lists them, `/triggers remove 1` takes one away.

The times are those of the clock: every 30 minutes is on the hour and half past. A time that comes while the creature
works is left out, so that checks never pile up; one of a day (`daily`) reaches it between two steps instead. They are
kept in the session and work for a creature on another machine too, by the clock there. While the session does not run,
no time counts. A creature run by another program (Claude Code, Codex) has none.

### What happens on your phone

The [KT app on an Android phone](use-from-outside.md#the-android-app) tells your KT when the phone begins to charge
(`charging`), is unplugged (`unplugged`), touches an NFC tag (`tag`), arrives at a place you named (`arrived`) or leaves it
(`left`). A creature that waits for it hears the text you gave it, at once or, while it works, between two steps:

- **Page and phone:** at the same place as the times; choose what happens instead of a time. Tags and places have names,
  such as `desk` or `home`; without one any of them counts.
- **ktui and every chat:** `/triggers when charging: <text>`, `/triggers when tag desk: <text>`, `/triggers when arrived
  home: <text>`, with the colon before the text. In front of it goes `between 18:00-06:00`, for a phone that is charged more than once a day, and `on mon,thu`.
  The hours after midnight belong to the evening before.
- **In its config:** `- {type: happening, what: tag, which: desk, prompt: Tidy the desk list}`; see
  [reference/configuration](../reference/configuration.md#triggers).

The same thing within a minute counts once. One that KT hears of more than twelve hours later wakes nobody, and neither
does one that comes while the session does not run.

## Startup trigger

Fires once when the creature starts:

```yaml
startup_trigger:
  prompt: "Review the project status and plan today's work."
```

## Termination conditions

```yaml
termination:
  max_turns: 20
  max_duration: 300          # seconds
  idle_timeout: 60           # seconds in which it only waits
  keywords: ["DONE", "SHUTDOWN"]
```

Any met condition stops the agent. `keywords` is substring matching on controller output.

If you want a shared parent+sub-agent turn cap instead of a stop condition,
use `max_iterations` on the creature and sub-agent `budget_*` options.

## Session key

Creatures that you build with `Agent.build` in one program share the same `Session` (memory notes + channels) when they name the same `session_key`:

```yaml
session_key: shared_workspace
```

Without it a creature has a `Session` of its own, and so does every creature of `kt run`, the web page and the app, whatever its key. Inside a terrarium, each creature gets a private `Session` and a shared `Environment`; see [concepts/modules/session-and-environment](../concepts/modules/session-and-environment.md).

## Framework commands

The controller can emit inline directives that talk to the framework (no tool round-trip). They are documented in the framework-hints prompt block:

They exist with a text `tool_format` (bracket, XML) and share its syntax; a `native` creature uses the tools `info` and `skill` instead. Bracket examples, with placeholders as bare identifiers:

- `[/info]tool_or_subagent[info/]`: load full documentation on demand.
- `[/read_job]job_id[read_job/]`: read output from a background job (accepts `--lines N` and `--offset M` in the body).
- `[/jobs][jobs/]`: list running jobs with their IDs.
- `[/wait]job_id[wait/]`: block the current turn until a background job finishes.
- `[/skill]skill_name [args][skill/]`: explicitly invoke a procedural skill body.

Command names share a namespace with tool names; the read-job-output command is called `read_job` precisely to avoid colliding with the `read` file-reader tool.

These are how the agent reads streaming tool output, looks up docs it didn't memorize, and synchronizes with its own background work.

## User commands

Slash commands the *user* types at the CLI/TUI prompt. The most used ones ([all of them](../reference/builtins.md#user-commands)):

| Command | Alias | Effect |
|---|---|---|
| `/help` | `/h`, `/?` | List commands |
| `/status` | `/info` | Model, messages, tools, jobs, compact state |
| `/clear` | | Clear conversation |
| `/model [name]` | `/llm` | List or switch LLM profile |
| `/model pictures [name]` | | List or switch [the model that draws](models-and-keys.md#the-model-that-draws) |
| `/model key [name]` | | List [the keys](models-and-keys.md#several-keys-for-one-provider) of its provider, or choose the one to use first |
| `/compact` | | Manual compaction |
| `/regen` | `/regenerate`, `/retry` | Rerun last assistant turn |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | Manage lifecycle plugins |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | Manage procedural skills |
| `/<skill-name> [args]` | (none) | Direct user-invoke path for an enabled skill |
| `/exit` | `/quit`, `/q` | Graceful exit |

Commands of your own come from a [package](packages.md) (`user_commands:` in its `kohaku.yaml`) or from a [plugin](plugins.md) (`contribute_user_commands`).

`/model` takes a provider-qualified name such as `codex/gpt-6.2-sol` or
`openai/gpt-6.2-sol`; with several providers set up this is the unambiguous form.

## Input and output

```yaml
input:
  type: cli                  # or: cli_nonblocking, tui, none, custom, package
  prompt: "> "               # plain terminal; default: the name of the creature
  exit_commands: ["exit", "quit"]

output:
  type: stdout               # or: stdout_prefixed, console_tts, dummy_tts, tui, custom, package
  named_outputs:
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

`named_outputs` lets tools or sub-agents route to specific sinks (e.g. Discord webhook, TTS, file). See [concepts/modules/output](../concepts/modules/output.md).

## MCP servers per creature

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
```

The creature also gets the servers of your settings (`kt config mcp`); an entry here with the same `name` goes before. The controller uses MCP tools through meta-tools (`mcp_list`, `mcp_call`). Full walkthrough: [MCP](mcp.md).

## Compaction

```yaml
compact:
  enabled: true
  threshold: 0.8             # fraction of max_tokens to trigger
  target: 0.5                # compression target
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna  # who summarizes; `inherit`: its own model
```

Compaction runs in the background and does not block the controller. See [Sessions](sessions.md) and [concepts/modules/history-and-compaction](../concepts/modules/history-and-compaction.md).

## Plugins

Attach plugins to this creature only:

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_timer
    type: custom
    module: ./plugins/tool_timer.py
    class: ToolTimer
  - name: project_rules
    type: package             # pulled from an installed package's manifest
```

See [Plugins](plugins.md).

## Packaging a creature for reuse

Wrap your creature folder in a package:

```
my-creatures/
  kohaku.yaml
  creatures/
    my-agent/
      config.yaml
      prompts/...
```

`kohaku.yaml`:

```yaml
name: my-creatures
version: "0.1.0"
description: "My shared creatures"
creatures:
  - name: my-agent
```

Install locally (editable) or publish via git:

```bash
kt install ./my-creatures -e
# then:
kt run @my-creatures/creatures/my-agent
```

Push the repo to git and anyone can `kt install <url>`. Full workflow: [Packages](packages.md).

## Troubleshooting

- **Agent ignores tool call syntax.** Check `tool_format`. If you set `native`, the underlying provider must support it.
- **System prompt has two copies of the tool list.** You inlined one in `system.md`. Remove it; the aggregator adds it automatically.
- **Inherited creature overrides everything.** Expected for scalars. To preserve a base list, don't redeclare it at the child level.
- **`base_config: "@pkg/..."` fails to resolve.** `kt list` to confirm the package is installed; package refs live under `~/.kohakuterrarium/packages/`.

## See also

- [Configuration](configuration.md): task-oriented recipes.
- [Custom Modules](custom-modules.md): writing your own tools/inputs/outputs/triggers/sub-agents.
- [Plugins](plugins.md): hook behaviour without forking modules.
- [Packages](packages.md): shipping creatures for reuse.
- [Reference / configuration](../reference/configuration.md): every field.
