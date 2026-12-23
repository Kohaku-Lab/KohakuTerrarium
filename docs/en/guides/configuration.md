---
title: Authoring configuration
summary: Creature config shape, inheritance, prompt chains, and the fields that matter most in day-to-day authoring.
tags:
  - guides
  - config
  - creature
---

# Configuration

For readers who want to tweak an existing creature or wire a new one without reading every field in the reference.

Creature configs are YAML (JSON/TOML also supported). Each top-level key maps to an `AgentConfig` field; sub-blocks like `controller`, `input`, `output` are dataclasses with their own fields. This guide is task-oriented; for the full field list see [reference/configuration](../reference/configuration.md).

Concept primer: [creatures](creatures.md), [composing an agent](../concepts/foundations/composing-an-agent.md).

Env-var interpolation works anywhere: `${VAR}` or `${VAR:default}`.

## How do I switch the model?

Pick a preset from `~/.kohakuterrarium/llm_profiles.yaml` (or add one with `kt config llm add`):

```yaml
controller:
  llm: anthropic/claude-opus-4.7
  reasoning_effort: high
```

You can also pin a **variation** of the preset: built-in presets expose groups like `reasoning`, `speed`, `thinking` (see [Variation groups in reference/builtins](../reference/builtins.md#variation-groups)):

```yaml
controller:
  llm: anthropic/claude-opus-4.7@reasoning=xhigh
  # or, the explicit form
  variation_selections:
    reasoning: xhigh
```

Each provider exposes the effort knob on a different path. Set
`reasoning_effort` for Codex, `extra_body.reasoning.effort` for OpenAI
direct and OpenRouter, `extra_body.output_config.effort` for Anthropic
direct, and `extra_body.google.thinking_config.thinking_level` for Gemini
direct. Variations wire these for you; see [Provider-specific `extra_body`
notes in reference/configuration](../reference/configuration.md#provider-specific-extra_body-notes)
if you are setting them by hand.

Or override at the command line for one run:

```bash
kt run path/to/creature --llm codex/gpt-6-sol
```

### Browse a provider’s models and save a preset

In **Settings → Providers**, configure the key or login for the service you use.
OpenAI- and Anthropic-compatible backends read from their configured endpoint.
Gemini, Codex, Grok, OpenRouter, DeepSeek, MiMo, Qwen, and OpenCode Go use
the catalog and credentials for their own service. MiniMax is available as a
built-in OpenAI-compatible provider. Packages can supply their own catalog hook.
For Qwen (Alibaba Cloud Model Studio), select the region that issued your key
and save its endpoint. Virginia is the default. The other regions also need
the workspace ID from Model Studio. OpenCode Go offers a public catalog before
sign-in and a workspace catalog when a Go key is configured. OpenRouter
uses its public catalog before sign-in and its user-filtered catalog with a key.

Open **Settings → Models → Browse provider models**, choose a provider, and
search by name or model ID. Pick a model to review its context and output
limits in the preset editor, then save it. Selecting a model with an existing
preset opens that preset. Opening the picker, choosing a provider, or pressing
**Refresh** reads only the selected provider. Paginated catalogs are fetched
one page at a time. If the endpoint rejects listing, the picker shows the error.
Saved presets stay local and can be selected by their full `provider/name`
even when the catalog is offline.

In the desktop or web chat switcher, a provider with user presets opens on
**Saved presets**. Choose **Provider models** to browse the endpoint, or
**Saved presets** to choose a local configuration. The switcher keeps your
explicit choice when you move to another provider that supports it.
Saved presets remain visible when discovery is offline.

Custom OpenAI-compatible endpoints — relays with their own base URL, not
the official OpenAI catalog — usually list bare model IDs. This applies to
OpenAI and Codex relays with their own base URL; local servers (`localhost`,
loopback or private addresses) are skipped because their limits are their
own. For such an endpoint, KT checks the model's vendor entry on
[models.dev](https://models.dev) — first-party providers only, so a
`kimi-k3` row comes from Moonshot, not a gateway copy — and the models.dev
values take priority over what the endpoint reports for context, max
output, modality, reasoning-level, and speed facts; fields models.dev
lacks keep the endpoint's value. Built-in KT presets still win: registry
reasoning levels and limits only apply when KT has no builtin preset or
family preset for the model (a shipped family always wins), and the
context and output values are the vendor's ceilings — pick any smaller
`context=` budget in the preset editor. Fast and ultrafast speed modes (as
`service_tier`, marked experimental in models.dev) become a speed group when
the draft has none of its own. The lookup is gentle on models.dev: KT
checks at most once per day per machine, sending the stored ETag so
unchanged data costs a 304 with no body, and backs off (10 minutes,
doubling, up to a day) while it is unreachable; a manual catalog refresh can
recheck after an hour. The request carries no provider credentials, and if
the registry is unreachable the discovery waits at most ~30 seconds and
then behaves exactly as before.

A saved preset is identified by `provider/name`. When a catalog suggestion
has the same name as your preset, switching uses your preset's model and
settings. Multiple names can point to the same model ID with different
context limits or variations. Choose the desired name in **Saved presets**.
**Save & switch** creates a preset when you select a new model.
To keep both targets after a name collision, open **Settings → Models → New →
Blank preset**. Choose the same provider, enter a different preset name and
the model ID from the catalog, then save. You can now switch between the two
names in **Saved presets**.

You can delete a provider you added together with its presets or without them.
Presets that stay are marked, and using one says that its provider is gone; they
work again once a provider of the same name is added. A session that uses such a
preset keeps it as its model and does not change to another one by itself.

In `kt-ui`, `/model` lists both: a provider's saved presets, and next to them a
group with every model the provider itself reports (for example `codex · all`).
Selecting a model there saves its preset when it has none, brings a saved one up
to date with the provider's present limits (the row says `updates <name>`), and
switches the creature. In a session that runs in a server, the lists and the
saved presets are the server's.

In `kt-cli` or `kt-tui`, open `/config`, choose **Browse provider models**,
filter the provider’s catalog, and confirm the preset. Open `/model` to select it.

The same workflow is available from the CLI. Replace `MODEL_ID` with an ID
from the first command.

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### GPT-6 through Codex OAuth

After `kt login codex`, select `codex/gpt-6.2-sol`, `codex/gpt-6.2-astra`,
`codex/gpt-6.1-sol`, `codex/gpt-6.1-terra`, `codex/gpt-6-sol`,
`codex/gpt-6-luna`, or `codex/gpt-6-astra`. Newer Codex models arrive
through the Codex model catalog: their default and selectable reasoning
levels follow the catalog (for example GPT-6.3 Astra defaults to `low` and
offers `persistent`), and you first save the model from the catalog's model
list before it can be selected as `codex/<model>`; a preset you saved
earlier keeps working unchanged. Speed options (fast/ultrafast) follow
[models.dev](https://models.dev), which marks these modes experimental;
normal stays the default. A
discovered model's `context_window` is
its catalog `max_context_window` plus the 128K Codex output reservation —
872K + 128K = 1M, the family window. Model
availability still depends on the account and rollout; a local preset does
not grant access. See the [official Codex model documentation](https://learn.chatgpt.com/docs/models).

```yaml
controller:
  llm: codex/gpt-6.1-sol@reasoning=high,speed=fast
```

The GPT-6 family presets use the models' full 1M total window (input plus
output) as `max_context`. The 272K/500K figures the Codex client itself
applies are its own operating limits and are not imposed here; `context=<size>`
(for example `context=872k` or `context=272000`) picks any smaller budget for
KT's compaction threshold. The presets record the 1M window as
`context_window`.
GPT-6 presets expose low through max reasoning.
These are subscription controls, separate from direct OpenAI API settings.

Existing aliases such as `sol` continue to resolve to their previous models;
use the explicit provider/model identifiers to select the new presets.

### Daybreak Blue through Codex OAuth

Accounts provisioned for [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest)
can select the built-in Codex OAuth preset directly:

```yaml
controller:
  llm: gpt-daybreak-blue-latest
```

Run `kt login codex` before selecting the preset. Daybreak access is scoped to
the approved identity, workspace, model, and product surface under
[Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety).
The Daybreak Blue alias currently resolves to `gpt-5.6-sol`, so provider
responses may report that resolved model name.

If you want fully inline settings (no profile file), use `model` + `api_key_env` + `base_url`:

```yaml
controller:
  model: gpt-4o
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

## How do I inherit from an OOTB creature?

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

Scalars override; `controller`/`input`/`output` merge; lists extend and dedup by `name`. To replace a list instead of extending:

```yaml
no_inherit: [tools, subagents]
```

## How do I add a tool?

Shorthand for builtins:

```yaml
tools:
  - bash
  - read
  - web_search
```

With options:

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-5.6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` keeps DuckDuckGo as its no-key default. To explicitly use hosted
Codex subscription search, run `kt login codex`, then set `backend: codex` or
use `/module set web_search backend codex`; this is independent of the
creature's active LLM. To use DeepSeek, run `kt config key set deepseek`, then
select `backend: deepseek_api` for the model-independent Search API.
The legacy `backend: deepseek` uses Responses and defaults to `deepseek-v4-pro`.
Saved Flash selections remain readable but return a migration hint because Flash
ignores Responses search. Set `fallback: duckduckgo` to allow transient provider
failures to fall back; authentication and balance errors do not fall back.

```yaml
tools:
  - name: web_search
    backend: deepseek_api
    need_content: false
    fallback: none
  - name: web_fetch
    backend: deepseek
    fallback: none
```

Use `/module set web_search backend deepseek_api` and
`/module set web_fetch backend deepseek` to switch a running creature.
In the web and desktop GUI:

- **Session Settings → Tools & Plugins** edits the selected creature's current
  configuration. Changes save automatically, apply to subsequent calls, and
  persist across save/resume.
- **Global Settings → Tools & Plugins** sets defaults for new Studio sessions,
  including terrarium members and sessions created on laboratory workers.
  Explicit creature options and plugin enablement take precedence.

Global defaults never change existing, resumed, or forked sessions. Session edits
update only the selected creature and supplied fields. Other settings keep their
existing behavior. Defaults configure available components; they do not add tools
or install plugins. The global catalog lists configurable built-in tools and
discovered plugins; session settings also include loaded configurable custom tools.

Defaults are saved in `~/.kohakuterrarium/module-defaults.json` (under
`KT_CONFIG_DIR` when set). Global saves require the admin token when enabled.
In the Textual TUI, press **F2 → Tools**, select a tool, and choose **Save**.
The Rich CLI also offers `/module edit web_search` and `/module edit web_fetch`.

Search accepts `max_results` (1–50), `need_content`, and
optional `ori_question` (1–128 characters). Its optional `localization` setting
is an IP address, not a region code. Fetch accepts `max_length` (1–100000).
The default Fetch backend remains `auto` (the existing extractor chain).
`fallback: auto` explicitly enables that chain after transient DeepSeek failures;
policy refusals and missing-page errors do not trigger it.

Direct requests have a 30-second total deadline, at most three attempts, and
process-local pacing per endpoint. Other processes share the account's remote
quota. Search and Fetch are billed per successful request with results; see the
[DeepSeek guide](https://api-docs.deepseek.com/zh-cn/guides/search/).

The Codex search model can be selected independently, for example:

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.1-sol
```

The search selector also includes `gpt-6-sol`, `gpt-6-luna`, and
`gpt-6-astra`, alongside the existing 5.x choices. Its default remains
`gpt-5.6-luna`; adding presets does not switch an existing creature's search
backend or model.

Custom (local module):

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

Package (from an installed package's `kohaku.yaml`):

```yaml
tools:
  - name: kql
    type: package
```

See [Custom Modules](custom-modules.md) for the protocol.

Provider-offered tools can also appear automatically. For example, a
Codex-backed creature gets `image_gen` injected unless you opt out:

```yaml
disable_provider_tools:
  - image_gen
```

If you want to keep the tool but override its knobs, wire it
explicitly under `tools:`; the explicit entry wins over auto-injection.

### Asking before changes

On a new install, a session that a person watches asks before a tool runs a
command or changes something: `kt run` with `--mode cli`, `tui` or `ktui`, the
web page, the desktop app and the VS Code extension. Reading, searching, notes
and messages inside the team need no answer. `kt run --task`, a creature that
uses its configured input and output, and the Python API never ask because of this.

It is the [`permgate`](../reference/builtin-plugins.md#permgate) entry of the
defaults for new sessions (see above), decided once. An install that already has saved sessions, or its own
`permgate` default, keeps what it has. Change which tools need no answer under
**Tools & Plugins**.

Setup asks once whether creatures should ask, on every surface; `kt setup
--approvals ask|free` answers it in a script. The answer applies to the whole KT:

- **Ask** holds for sessions started from then on.
- **Never ask again** holds for every creature at once, running ones and those whose
  own config lists `permgate` too, and lets through what is being asked right now. It
  is also a choice on each question and a button in Settings. To be asked again,
  choose it in Settings, or switch `permgate` on in a creature.

With accounts on, "Never ask again" on a question of an ordinary user's creature
applies to that user's creatures only. The answer is stored in `approvals.json` in
the config directory.

## How do I add a sub-agent?

```yaml
subagents:
  - explore
  - critic
  - name: my_critic
    type: custom
    module: ./subagents/critic.py
    config: CRITIC_CONFIG
    can_modify: true
    options:
      budget_inherit: true
```

Builtins: `explore`, `critic`, `fork`, `memory_read`, `memory_write`,
`summarize`. Older builtin entries `worker`, `coordinator`, `plan`, `research`,
and `response` warn and are skipped; use custom sub-agents or graph creatures
for that work.

`fork` is added automatically, even without a `subagents:` list. It uses a
snapshot of parent context for bounded side tasks, while `explore` and `critic`
still start fresh. An explicit entry named `fork` overrides the implicit preset.
To disable context forks and reject `/btw` side questions:

```yaml
fork_enabled: false
```

The three inspection helpers use `read`, `glob`, `grep`, and `tree`, with
a reminder to finish every 12 model calls and every 40 tool calls, no cap, and no
automatic compaction. `fork` inherits
the parent's model through an isolated provider; providers unable to create a
distinct instance are rejected. Service presets retain
`default_plugins: ["auto-compact"]`, `turn_budget: [40, 60]`, and
`tool_call_budget: [75, 100]`. See [Sub-agents](sub-agents.md) for limits and the
`/btw` open/continue/stop commands. The existing `/fork` session-copy command is
unchanged.

For YAML-only specialists, use `type: custom` without `module`/`config` and put
`SubAgentConfig` fields directly in the entry:

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    description: Map dependency edges without editing files
    system_prompt: "Map dependencies and return a compact summary."
    tools: [glob, grep, read, tree]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

See [Sub-agents](sub-agents.md) for runtime plugin packs, budgets, and
compaction.

If you also set `max_iterations` on the parent creature, sub-agents can share
that legacy turn budget or take an isolated slice:

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # default: child consumes from the same pool
  - name: critic
    type: builtin
    options:
      budget_allocation: 5      # child gets its own 5-turn pool
```

## How do I add a trigger?

```yaml
triggers:
  - type: timer
    options: { interval: 300 }
    prompt: "Check for pending tasks."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed; re-plan if needed."
```

Built-ins: `timer`, `context`, `channel`, `custom`, `package`. `prompt`
is injected as the `TriggerEvent.prompt_override` when the trigger fires.
For a clock-aligned scheduler, expose `SchedulerTrigger` as a setup tool
instead; see [How do I add a tool?](#how-do-i-add-a-tool) and the
`add_schedule` entry in [reference/builtins](../reference/builtins.md#setup-able-triggers-exposed-as-tools-via-type-trigger).

## How do I set up compaction?

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: gpt-4o-mini
```

See [Sessions](sessions.md) for what compaction does.

## How do I add a custom input?

```yaml
input:
  type: custom
  module: ./inputs/discord.py
  class: DiscordInput
  options:
    token: "${DISCORD_TOKEN}"
    channel_id: 123456
```

Built-in types: `cli`, `cli_nonblocking`, `tui`, `none`. Audio/ASR inputs
should be configured as custom or package modules; see the conversational
example and [Custom Modules](custom-modules.md) for the protocol.

## How do I add a named output sink?

Useful when tools or sub-agents want to route to a specific channel (TTS, Discord, file):

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # prints character-by-character for quick demos
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

Built-in output types: `stdout`, `stdout_prefixed`, `console_tts`,
`dummy_tts`, `tui`. There is no plain `tts` type: `console_tts` and
`dummy_tts` are the shipped TTS-shaped outputs; richer TTS backends are
custom/package outputs.

## How do I gate a tool with a plugin?

Lifecycle plugin that blocks dangerous commands:

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

See [Plugins](plugins.md) for writing the plugin class and [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py) for a reference implementation.

## How do I register MCP servers?

Per creature:

```yaml
mcp_servers:
  - name: sqlite
    transport: stdio
    command: mcp-server-sqlite
    args: ["/var/db/my.db"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    env: { API_KEY: "${DOCS_API_KEY}" }
```

Global (`~/.kohakuterrarium/mcp_servers.yaml`) uses the same schema. See [MCP](mcp.md).

## How do I change the tool call format?

```yaml
tool_format: bracket        # default: [/name]@@arg=value\n[name/]
# or
tool_format: xml            # <name arg="value"></name>
# or
tool_format: native         # provider-native function calling
```

See the Tool format section of the [creatures guide](creatures.md) for the concrete shape of each, and [`tool_format` in reference/configuration.md](../reference/configuration.md) for fully custom delimiter configs.

## How do I choose which skill directories a creature scans?

Create `~/.kohakuterrarium/skill-settings.yaml` (or `$KT_CONFIG_DIR/skill-settings.yaml`)
on the host building the agent. For example, keep most creatures KT-only but
let work creatures use skills installed for other tools:

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

Each scope takes the first explicit list from the creature's package reference,
its nearest packaged `base_config` ancestors, then `default`. If `reviewer`
derives from `work`, it scans all three user roots and no project roots. Studio's
workspace catalog and toggles use `default` without creature-specific entries.

| Source | User (home) | Project (working directory) |
| --- | --- | --- |
| `kt` | `.kohakuterrarium/skills` | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

Without a matching list, all three sources are scanned. Lists select directories,
not priority: later rows win name collisions, and project skills override user
skills. Use exact package references as in `child_models`, including local
project references such as `"@/creatures/work"`. When an agent is rebuilt on
resume, its registry uses the current settings. A restored system message can
still list previously discovered skills. Start a new session for a fresh index.
This does not restrict filesystem access or change
`prompts/skills` or the `skills:` declarations for package skills.

Only matching entries are checked for invalid scopes or sources. If the file
cannot be parsed or a required entry is invalid, the agent logs a discovery
warning and continues with an empty skill registry. The Studio catalog reports
discovery errors instead of listing skills from unselected directories.

## How do I choose dynamic vs static skill mode?

```yaml
tool_doc_mode: standard   # default; `info` loads the full docs on demand
# or
tool_doc_mode: full       # every tool's usage tier inlined into the prompt
```

Procedural skills are a separate layer. Package skills default disabled and are
opted in by name (or `"*"` for all package skills):

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

Users can then manage discovered skills at runtime with `/skill ...`, while the
model discovers them with the `skill` tool: `skill()` browses, `skill(query=...)`
searches names and descriptions, and `skill(name=..., arguments=...)` invokes.

## How do I keep a creature alive without user input?

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

A `none` input plus any trigger is the standard monitor-agent pattern.

## How do I bound a run?

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

Any met condition stops the agent.

If what you want is "the whole agent tree only gets N LLM calls", use the
shared iteration budget instead:

```yaml
max_iterations: 30
```

That budget is consumed by the parent controller and, by default, by any
sub-agent with `budget_inherit: true`.

## How do I wire a deterministic pipeline edge?

When the creature runs inside a terrarium, `output_wiring` turns each
turn-end into a `creature_output` event that lands directly in another
creature's queue, bypassing channels entirely:

```yaml
output_wiring:
  - runner                                   # shorthand: ship output to `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # template; {content} etc. filled in
  - { to: root, with_content: false }        # metadata-only ping
```

Outside a terrarium, `output_wiring` is a no-op. See the full entry
shape at [Output wiring in reference/configuration](../reference/configuration.md#output-wiring)
and [output wiring in the terrariums guide](terrariums.md#output-wiring)
for the terrarium-side view.

## How do I share state across creatures (without a terrarium)?

Give them the same `session_key`:

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

Both creatures now share one memory and one set of channels. Useful when multiple creatures run in the same process without a terrarium.

## How do I configure the history search and its embeddings?

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

See [History search](history-search.md).

## How do I pin a creature to a specific working directory?

```bash
cd /path/to/project
kt run /path/to/creature
```

The folder `kt run` starts in is the working directory: it is passed to every tool's
`ToolContext` as `pwd`. `kt resume --pwd <path>` changes it for a saved session.

## Troubleshooting

- **Env var not expanding.** Use `${VAR}` (with braces). `$VAR` is left literal.
- **Child config "lost" a tool from the parent.** You declared `no_inherit: [tools]`. Remove it to extend instead.
- **Config loads but tool isn't present.** Shorthand names are resolved against the built-in tool catalog, so typos fall through silently. Check `kt info path/to/creature`.
- **Provider-native tool didn't appear.** Confirm the backend advertises it through `provider_native_tools`, and that you didn't opt out with `disable_provider_tools`.
- **Model switching feels ambiguous.** Use the canonical `provider/name` form (`/model codex/gpt-6-sol`, `/model openai/gpt-5.4`).
- **Two conflicting settings.** CLI overrides (`--llm`) win over config; config wins over `default_model` from `llm_profiles.yaml`.

## See also

- [Reference / configuration](../reference/configuration.md): every field, type, and default.
- [Creatures](creatures.md): folder layout and anatomy.
- [Plugins](plugins.md), [Custom Modules](custom-modules.md), [MCP](mcp.md), [History search](history-search.md): wiring specific surfaces.
