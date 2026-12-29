---
title: Configuration by task
summary: "How do I …" for the config of a creature: change the model, add a tool, a sub-agent or a trigger, set limits, let it work on a server, wire creatures together.
tags:
  - guides
  - config
  - creature
---

# Configuration

Find what you want to change and copy the lines. Each goes into the `config.yaml` of a creature (JSON and TOML
work too); how such a folder is made up is in [Creatures](creatures.md), and every field with its type and
default in the [reference](../reference/configuration.md).

| | |
|---|---|
| **What it thinks with** | [Model](#how-do-i-switch-the-model), [compaction](#how-do-i-set-up-compaction), [tool format](#how-do-i-change-the-tool-call-format) |
| **What it can do** | [Tools](#how-do-i-add-a-tool), [sub-agents](#how-do-i-add-a-sub-agent), [MCP servers](#how-do-i-register-mcp-servers), [skills](#how-do-i-choose-which-skill-directories-a-creature-scans), [plugins](#how-do-i-gate-a-tool-with-a-plugin) |
| **When it runs** | [Triggers](#how-do-i-add-a-trigger), [without a user](#how-do-i-keep-a-creature-alive-without-user-input), [input](#how-do-i-add-a-custom-input), [output](#how-do-i-add-a-named-output-sink) |
| **How far it goes** | [Turns and time](#how-do-i-bound-a-run), [money](#how-do-i-set-a-limit-in-dollars), [asking first](#asking-before-changes) |
| **Where it works** | [A server or a container](#how-do-i-let-it-work-on-a-server), [a folder](#how-do-i-pin-a-creature-to-a-specific-working-directory) |
| **With others** | [Build on another creature](#how-do-i-build-on-a-ready-creature), [hand its answer on](#how-do-i-wire-a-deterministic-pipeline-edge) |

`${VAR}` or `${VAR:default}` takes a value from the environment, in any place. A key or password of a creature is
best given that way: what you once enter for it in KT stays in the key store and never stands in a session file.

## How do I switch the model?

Connecting a provider, keys and the default model are on [Models and keys](models-and-keys.md). In a creature's config:

Write a model that `kt model list` shows (add one with `kt config llm add`):

```yaml
controller:
  llm: codex/gpt-6.2-sol
  reasoning_effort: high
```

You can also pin a **variation** of the model: built-in models have groups like `reasoning`, `speed`, `thinking` (see [Variation groups in reference/builtins](../reference/builtins.md#variation-groups)):

```yaml
controller:
  llm: anthropic/claude-opus-5.6@reasoning=xhigh
  # or, the explicit form
  variation_selections:
    reasoning: xhigh
```

`reasoning_effort: xhigh` says the same for whatever model the creature gets,
the default one or one picked later. A model without that level takes the
nearest lower one. An option picked for the session, as in
`/model anthropic/claude-opus-5.6@reasoning=low`, wins over both.

In the request each provider has the effort in another place; see
[Provider-specific `extra_body` notes in reference/configuration](../reference/configuration.md#provider-specific-extra_body-notes)
if you are setting it by hand.

Or override at the command line for one run:

```bash
kt run path/to/creature --llm codex/gpt-6.2-sol
```

If you want fully inline settings (no profile file), use `model` + `api_key_env` + `base_url`:

```yaml
controller:
  model: gpt-6.2-sol
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

### Browse a provider’s models and add one

In **Settings → Providers**, configure the key or login for the service you use.
KT reads the list of models from that service, with your key. For Qwen (Alibaba Cloud Model Studio), select the
region that issued your key and save its endpoint. Virginia is the default; the other regions also need the
workspace ID from Model Studio. OpenRouter and OpenCode Go show a public list before you have a key.

**Settings → Models** starts with the default model and the model for compaction,
then lists the models of every provider that can be used. Providers without a key
or sign-in stand below, one line each. **Add a model** (or **+** beside a
provider) lists what a provider offers: one press adds a model and opens it, and
one that KT has already is only opened. Opening the list, choosing a provider, or
pressing **Refresh** reads only the selected provider. Paginated catalogs are
fetched one page at a time. If the endpoint rejects listing, the error is shown,
and **Describe one by hand** still adds a model. Your models stay local and can
be selected by their full `provider/name` even when the catalog is offline.

Open a model to choose what it usually does: reasoning, speed, cache, context
length and output. Each choice is kept at once and holds wherever the model is
used. A built-in model you changed keeps its name and is marked **changed**. KT keeps
only what you changed: everything else goes on following later KT versions, and
**Back to the original** in its **…** menu removes your changes.
**All settings** has the other fields, the options to choose from and `extra_body`.

The default model carries its own reasoning, speed and context length. Choose them with it in
**Settings → Models → Default model**, tick **Also for new creatures** in the model menu of a
session, or write them in the terminal: `kt model default openai/gpt-6.2-sol@reasoning=high,context=200k`.
They come before what the model usually does.

A provider whose address is on this computer or in its network, for example Ollama,
needs no key. For a server elsewhere that asks for none, choose **Set Key → Needs no
key** in **Settings → Providers**.

In the desktop or web chat switcher, a provider opens on **In KT**: your own models and
the ones KT recommends, the others behind **Show more models**. Choose
**Provider models** to browse the endpoint; a search that finds nothing in KT goes on
there by itself. The switcher keeps your
explicit choice when you move to another provider that supports it.
Your models remain visible when discovery is offline.

Custom OpenAI-compatible endpoints — relays with their own base URL, not
the official OpenAI catalog — usually list bare model IDs. This applies to
OpenAI and Codex relays with their own base URL; local servers (`localhost`,
loopback or private addresses) are skipped because their limits are their
own. For such an endpoint, KT checks the model's vendor entry on
[models.dev](https://models.dev) — first-party providers only, so a
`kimi-k3` row comes from Moonshot, not a gateway copy — and the models.dev
values take priority over what the endpoint reports for context, max
output, modality, reasoning-level, and speed facts; fields models.dev
lacks keep the endpoint's value. KT's built-in models still win: registry
reasoning levels and limits only apply when KT has no built-in model or
family for it (a shipped family always wins), and the
context and output values are the vendor's ceilings — pick any smaller
`context=` budget on the page of the model. Fast and ultrafast speed modes (as
`service_tier`, marked experimental in models.dev) become a speed group when
the draft has none of its own. The lookup is gentle on models.dev: KT
checks at most once per day per machine, sending the stored ETag so
unchanged data costs a 304 with no body, and backs off (10 minutes,
doubling, up to a day) while it is unreachable; a manual catalog refresh can
recheck after an hour. The request carries no provider credentials, and if
the registry is unreachable the discovery waits at most ~30 seconds and
then uses the values of the endpoint.

A saved model is identified by `provider/name`. When a catalog suggestion
has the same name as one of yours, switching uses the model ID and settings of
yours. Multiple names can point to the same model ID with different
context limits or variations. Choose the desired name under **In KT**.
**Save & switch** adds a new model to yours when you select it.
To keep both targets after a name collision, open **Settings → Models → Add a
model → Describe one by hand**. Choose the same provider, enter a different name
and the model ID from the catalog, then save. You can now switch between the two
names under **In KT**.

You can delete a provider you added together with its models or without them.
Models that stay are marked, and using one says that its provider is gone; they
work again once a provider of the same name is added. A session that uses such a
model keeps it and does not change to another one by itself.

In ktui, `/model` lists both: the models KT has of a provider, and next to them a
group with every model the provider itself reports (for example `codex · all`).
Selecting a model there adds it when KT does not have it, brings a saved one up
to date with the provider's present limits (the row says `updates <name>`), and
switches the creature. In a session that runs in a server, the lists and the
saved models are the server's.

To add models without switching, open `/config`, choose **Browse provider models**,
filter the provider’s catalog, and confirm the model.

The same workflow is available from the CLI. Replace `MODEL_ID` with an ID
from the first command.

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### GPT models through a ChatGPT sign-in

After `kt login codex`, KT starts with `codex/gpt-6.2-sol`, on a free account with
`codex/gpt-6-luna`. `codex/gpt-6.3-astra` is the strongest, `codex/gpt-6.1-terra` and
`codex/gpt-6-luna` cost less of the plan. Which models an account has depends on its plan. See the
[official Codex model documentation](https://learn.chatgpt.com/docs/models).

```yaml
controller:
  llm: codex/gpt-6.2-sol@reasoning=high,speed=fast
```

The presets use the full 1M window of the models (input plus output) as `max_context`. The smaller
figures the Codex client applies are its own operating limits; `context=<size>` (for example
`context=272000`) picks any smaller budget for KT's compaction threshold.

Every other model of the account is in the Codex model catalog: save it from the model list, then
select it as `codex/<model>`. Its thinking levels and its default level follow the catalog, its speed
options [models.dev](https://models.dev).

### Daybreak Blue through a ChatGPT sign-in

Accounts provisioned for [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest)
write its preset, which the lists show behind "more":

```yaml
controller:
  llm: codex/gpt-daybreak-blue-latest
```

Daybreak access is scoped to the approved identity, workspace, model, and product surface under
[Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety). Provider responses may
report the name of the model behind it.

<a id="how-do-i-inherit-from-an-ootb-creature"></a>

## How do I build on a ready creature?

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh     # the nearest lower level where a model has none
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
    codex_model: gpt-6-luna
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

- **Settings → Tools & Plugins** of a session edits the selected creature's current
  configuration. Changes save automatically, apply to subsequent calls, and
  persist across save/resume.
- **Settings → Tools & Plugins** in the sidebar sets defaults for new Studio sessions,
  including terrarium members and sessions created on laboratory workers.
  Explicit creature options and plugin enablement take precedence.

Global defaults never change existing, resumed, or forked sessions. Session edits
update only the selected creature and supplied fields. Defaults configure available components; they do not add tools
or install plugins. The global catalog lists configurable built-in tools and
discovered plugins; session settings also include loaded configurable custom tools.

Defaults are saved in `~/.kohakuterrarium/module-defaults.json` (under
`KT_CONFIG_DIR` when set). Global saves require the admin token when enabled.
In ktui, `/settings` → **Tools** lists the tools of the creature; `enter` on one opens its
options. `/module edit web_search` opens them in your editor.

Search accepts `max_results` (1–50), `need_content`, and
optional `ori_question` (1–128 characters). Its optional `localization` setting
is an IP address, not a region code. Fetch accepts `max_length` (1–100000).
The default Fetch backend is `auto`: KT reads the page itself, opens it in an empty browser when too little text comes, and
asks the reading service Jina after that.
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
    codex_model: gpt-6.2-sol
```

The others to choose from are `gpt-6.3-astra`, `gpt-6.1-terra` and `gpt-6-luna`, the default. A
setting that names an earlier model uses its successor.

Custom (local module):

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

Package (from an installed package's `kohaku.yaml`):

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: kql
    type: package
```

See [Custom Modules](custom-modules.md) for the protocol.

Provider-offered tools can also appear automatically. For example, a
creature on a ChatGPT or Grok subscription gets `image_gen` injected unless you opt out:

```yaml
disable_provider_tools:
  - image_gen
```

If you want to keep the tool but override its knobs, wire it
explicitly under `tools:`; the explicit entry wins over auto-injection.

A creature on any other provider draws too once it lists the tool:

```yaml
tools:
  - image_gen
```

Which model draws is [chosen like the one that talks](models-and-keys.md#the-model-that-draws).
A creature that always wants a certain one names it:

```yaml
tools:
  - name: image_gen
    options:
      model: gemini/gemini-nano-banana-3
      last_pictures: 2   # optional; without it the creature decides per picture
```

### Asking before changes

On a new install, a session that a person watches asks before it changes something. That is the
[`permgate`](../reference/builtin-plugins.md#permgate) entry of the defaults for new sessions (see above).
How to switch it, answer it and choose which tools need no answer: [Asking before changes](asking-before-changes.md).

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
`/btw` open/continue/stop commands. `/fork` is something else: it copies the session.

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
  - type: schedule
    options: { daily_at: "09:00" }
    prompt: "Say what is planned for today."
  - type: schedule
    options: { daily_at: "17:00", days: [mon, thu] }   # or days: [5, last]
    prompt: "Write down what is still open."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed; re-plan if needed."
```

Built-ins: `timer`, `schedule`, `happening`, `context`, `channel`, `custom`, `package`. `prompt`
is injected as the `TriggerEvent.prompt_override` when the trigger fires.
`schedule` goes by the clock: `daily_at`, `hourly_at` or `every_minutes`. With `days` it
fires only on some days: weekdays (`mon` to `sun`), days of the month (`1` to `31`) and
`last`, the last day of the month. A month that does not have the day you name has it on its
last day, so `31` is 30 April and the end of February. `happening` waits for something on
your phone: `what: charging`, `unplugged`, `tag`, `arrived` or `left`; see
[creatures](creatures.md#what-happens-on-your-phone). A creature that is to
set its own times gets the `add_schedule` tool; see [How do I add a tool?](#how-do-i-add-a-tool) and
[reference/builtins](../reference/builtins.md#setup-able-triggers-exposed-as-tools-via-type-trigger).

## How do I set up compaction?

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna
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
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    headers: { Authorization: "Bearer ${DOCS_API_KEY}" }
```

Global (`~/.kohakuterrarium/mcp_servers.yaml`) uses the same schema. See [MCP](mcp.md).

## How do I change the tool call format?

```yaml
tool_format: bracket        # [/name]@@arg=value\n[name/]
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
| `kt` | `skills` in the KT folder: `~/.kohakuterrarium`, and the one `KT_CONFIG_DIR` names | `.kt/skills` |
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

## How much tool documentation goes into the prompt?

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

## How do I set a limit in dollars?

```yaml
plugins:
  - name: budget
    options:
      cost_budget: [4, 5]      # a reminder at $4, the end at $5
```

It counts the creature, its sub-agents, `/btw` and every creature it spawned, on other machines too. At the end you let
it go on with one press, or `/more`. The same plugin limits model calls (`turn_budget`), tool calls and time; see the
[reference](../reference/builtin-plugins.md#budget) and [Cost](cost.md).

## How do I let it work on a server?

```yaml
works_at: dev@vps.example:/srv/bot      # or container:my-box:/work
```

The creature, its conversation and your keys stay here; its commands and files are there. See
[Working on a server or in a container](work-elsewhere.md).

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
- **Config loads but tool isn't present.** A tool KT does not know is left out, with a warning in the log. `kt doctor path/to/creature` names it.
- **Provider-native tool didn't appear.** Confirm the backend advertises it through `provider_native_tools`, and that you didn't opt out with `disable_provider_tools`.
- **Model switching feels ambiguous.** Use the canonical `provider/name` form (`/model codex/gpt-6.2-sol`, `/model openai/gpt-6.2-sol`).
- **Two conflicting settings.** CLI overrides (`--llm`) win over config; config wins over `default_model` from `llm_profiles.yaml`.

## See also

- [Reference / configuration](../reference/configuration.md): every field, type, and default.
- [Creatures](creatures.md): folder layout and anatomy.
- [Plugins](plugins.md), [Custom Modules](custom-modules.md), [MCP](mcp.md), [History search](history-search.md): wiring specific surfaces.
