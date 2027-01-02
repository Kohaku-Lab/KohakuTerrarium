---
title: Configuration
summary: Every configuration field for creatures, terrariums, LLM profiles, MCP servers, compaction, plugins, and output wiring.
tags:
  - reference
  - config
---

# Configuration

Every configuration field for creatures, terrariums, LLM profiles,
MCP servers, and package manifests. File formats: YAML (preferred),
JSON, TOML; a terrarium recipe is YAML.

`${VAR}` and `${VAR:default}` are replaced by environment variables when a
creature config or a recipe is loaded. A value given in Studio
([What only you have](../guides/raising-creatures.md#what-only-you-have)) comes
first; it is kept in `api_keys.yaml` as `variable:<name>`. A variable that is not
set and has no default becomes empty text. In an MCP server this holds for `command`, `args`,
`env`, `url` and `headers`; in `mcp_servers.yaml` a variable that is not set and
has no default is an error, and that server is not connected. In
`llm_profiles.yaml` it holds for `base_url`, in `api_keys.yaml` for the keys.
The other files of settings take their text as it is.

For the model of how creatures and terrariums relate, see
[concepts/boundaries](../concepts/boundaries.md). For hands-on
examples, see [guides/configuration](../guides/configuration.md) and
[guides/creatures](../guides/creatures.md).

## Path resolution

`base_config` resolves in this order:

1. `@<pkg>/<path-inside-pkg>` → `~/.kohakuterrarium/packages/<pkg>/<path-inside-pkg>`
   (following `<pkg>.link` for editable installs).
2. `creatures/<name>` → the first folder above the agent folder that holds
   it, at most ten levels up.
3. Otherwise relative to the agent folder.

Other paths, such as `system_prompt_file` and `module`, are relative to the
agent folder, and to the folder of the base config when the file is not there.
Those of `prompt_context_files` are looked for in the agent folder only.

---

## Creature config (`config.yaml`)

Loaded by `kohakuterrarium.core.config.load.load_agent_config`. File lookup
order: `config.yaml` → `config.yml` → `config.json` → `config.toml`.

### Top-level fields

| Field | Type | Default | Required | Description |
|---|---|---|---|---|
| `name` | str | the folder's name | no | Creature name. A member of a terrarium needs one. |
| `description` | str | `""` | no | Shown in the lists of creatures. |
| `version` | str | `"1.0"` | no | Informational. |
| `look` | str | at random | no | The [picture](../guides/settings.md#the-pictures-of-creatures) the creature starts with: `aquamarine`, `black-jade`, `celestite`, `coral`, `fluorite`, `iolite`, `jade`, `kohaku`, `kt`, `lapis`, `moss-agate`, `obsidian`, `onyx`, `opal`, `rubellite`, `sapphire`, `shell`, `sunstone`, `taaffeite`, or the id of one of your own (`own-…`). A look chosen in the session goes before. |
| `base_config` | str | `null` | no | Parent config to inherit from (`@package/path`, `creatures/<name>`, or relative). |
| `controller` | dict | `{}` | no | LLM/controller block. See [Controller](#controller-block). |
| `system_prompt` | str | `"You are a helpful assistant."` | no | Inline system prompt. |
| `system_prompt_file` | str | `null` | no | Path to a markdown prompt file; relative to the agent folder. Concatenated through the inheritance chain. |
| `prompt_context_files` | dict[str,str] | `{}` | no | Jinja variable → file path; files are read and injected when the prompt is rendered. |
| `tool_doc_mode` | str | `"standard"` | no | `brief` (name + description only, `info` gated), `standard` (plus full parameter schema), or `full` (usage tier inlined). Per-tool override: `doc_mode` on a `tools:` entry. Holds for its sub-agents too; one without `info` gets `standard` in place of `brief`. |
| `background_jobs` | bool | `true` | no | `false` runs every tool and sub-agent call in the foreground: `run_in_background` is withdrawn from the tool schemas, ignored if passed, and the prompt says nothing about background work. A call the user moves to the background (from the UI, or by sending a message while it runs) is unaffected. |
| `mcp_tool_listing` | str | `"compact"` | no | MCP startup prompt listing: `compact` (bounded server names + first non-empty instructions line + discovery guidance; details via `mcp_list`) or `full` (legacy full server/tool/parameter listing). Independent of `tool_doc_mode`. |
| `include_tools_in_prompt` | bool | `true` | no | Include auto-generated tool list. |
| `include_hints_in_prompt` | bool | `true` | no | Include framework hints (tool-call syntax and `info` / `read_job` / `jobs` / `wait` command examples). |
| `max_messages` | int | `0` | no | Conversation cap. `0` = unlimited. |
| `ephemeral` | bool | `false` | no | Clear conversation after each turn (group-chat mode). |
| `session_key` | str | `null` | no | Creatures built with `Agent.build` that name the same key share their session state (memory notes, channels). `null`: the creature has its own, and so does every creature of `kt run`, the web page and the app. |
| `input` | dict | `{}` | no | Input module config. See [Input](#input). |
| `output` | dict | `{}` | no | Output module config. See [Output](#output). |
| `tools` | list | `[]` | no | Tool entries. See [Tools](#tools). |
| `subagents` | list | `[]` | no | Explicit sub-agent entries; an entry named `fork` overrides the implicit preset. See [Sub-agents](#sub-agents). |
| `fork_enabled` | bool | `true` | no | Register the builtin context `fork` by default. `false` disables it and rejects `/btw`; does not change the `/fork` session-copy command. |
| `project_subagents` | bool | `true` | no | Take in the [sub-agents of the project](../guides/sub-agents.md#sub-agents-of-a-project) the creature works in (`.kt/subagents/*.md`). |
| `triggers` | list | `[]` | no | Trigger entries. See [Triggers](#triggers). |
| `compact` | dict | `null` | no | Compaction config. See [Compact](#compact). |
| `startup_trigger` | dict \| str | `null` | no | One-shot trigger fired on start. `{prompt: "..."}`, or the text alone. |
| `termination` | dict | `null` | no | Termination conditions. See [Termination](#termination). |
| `tool_format` | str \| dict | `"native"` | no | `bracket`, `xml`, `native`, or a custom dict format. `native` requires the configured LLM provider to support structured tool calling. |
| `mcp_servers` | list | `[]` | no | Per-agent MCP servers. See [MCP servers](#mcp-servers-in-agent-config). |
| `plugins` | list | `[]` | no | Plugins. See [Plugins](#plugins). |
| `default_plugins` | list[str] | `[]` | no | Built-in plugins by name, or `auto-compact`, for the creature and all of its sub-agents. |
| `no_inherit` | list[str] | `[]` | no | Keys that replace (not merge) base values. E.g. `[tools, subagents]`. |
| `prompt_mode` | str | `"concat"` | no | `concat` or `replace` for the inherited prompt. See [Inheritance rules](#inheritance-rules). |
| `memory` | bool \| dict | `true` | no | `false` leaves out the [`memory`](builtins.md#interactive-and-memory) tool; `{enabled: false}` says the same. `folder` says who shares the kept notes: `project` (default: all sessions in the same project folder), `creature` (all sessions of this creature), or the path of a folder, relative to the creature's. `path` is the folder of files that the sub-agents [`memory_read` and `memory_write`](builtins.md) work on, relative to the creature's (default: `memory`). |
| `history` | dict | `{}` | no | Search of the session history: the keys of `history.embedding`. See [History search](#history-search). |
| `spawn` | dict | `{}` | no | How many creatures may live below others: `first`, `ratio`, `limit`. See [Spawn limits](#spawn-limits). |
| `attention` | dict | `{}` | no | Channel name to when this creature reads its messages, where not as the others do. See [When a channel message is read](#when-a-channel-message-is-read). |
| `output_wiring` | list | `[]` | no | Per-creature automatic round-output routing. See [Output wiring](#output-wiring). |
| `skills` | list[str] | `[]` | no | Package-skill opt-in list. Package skills default disabled unless named here; `"*"` enables all discovered package skills. |
| `skill_index_budget_bytes` | int | `4096` | no | Byte budget for the auto-invoke procedural-skill index in the system prompt. |
| `framework_hint_overrides` | dict[str,str] | `{}` | no | Text in place of a built-in block of the system prompt; empty text leaves the block out. Keys: `framework.execution_model`, `framework.call_syntax`, `framework.output_model`, `framework.untrusted_content`, `framework.group_model`, `framework.group_growth`. `framework_hints` is another name of it, read when this one is empty. |
| `disable_provider_tools` | list[str] | `[]` | no | Leave out tools a creature gets by itself: the provider-native ones of the active backend and the MCP meta-tools. |
| `max_iterations` | int \| null | `null` | no | Shared iteration budget for the parent controller and inheriting sub-agents. |
| `subagent_models`, `child_models` | dict[str,str] | `{}` | no | Models for sub-agents and for creatures it spawns. See [Per-creature model overrides](#per-creature-model-overrides). |
| `pwd_guard` | str | `"warn"` | no | File access outside the working directory: `warn` (allowed; the result says so the first time a path is used), `block` (always refused), or `off` (no check). The working directory is a default, not a sandbox; use the `sandbox` plugin for real capability limits. |
| `works_at` | str | `""` | no | Another place its tools [work at](../guides/work-elsewhere.md): `user@host:/folder`, a name of your SSH config, `container:NAME:/folder`, or a saved place. The creature itself stays here. In a recipe each member has its own. |
| `package_tools_here` | bool | `false` | no | With `works_at`: also use the tools of packages that do not say where they work; they run on the computer KT runs on. |

### Controller block

All fields may also be set at the top level for backward compatibility.

| Field | Type | Default | Description |
|---|---|---|---|
| `llm` | str | `""` | Profile reference in `~/.kohakuterrarium/llm_profiles.yaml` (e.g. `codex/gpt-6.2-sol`, `anthropic/claude-opus-5.6`). May carry an inline variation selector, e.g. `anthropic/claude-opus-5.6@reasoning=xhigh`. `llm_profile` is another name of it. |
| `model` | str | `""` | Inline model id if `llm` unset. Also accepts a `name@group=option` selector. |
| `provider` | str | `""` | Disambiguator when `model` is set and the same model id is bound to multiple backends (e.g. `openai` vs `openrouter`). |
| `variation_selections` | dict[str,str] | `{}` | Per-group variation overrides, `{group_name: option_name}`. See [Variation selector](#variation-selector). |
| `variation` | str | `""` | Shorthand for a single-option selection; resolved against the preset's groups. |
| `auth_mode` | str | `""` | For an inline `model` that no preset describes: `codex-oauth` signs in with the ChatGPT subscription, `anthropic` uses the native Anthropic client, blank an OpenAI-compatible one. |
| `api_key_env` | str | `""` | Env var holding the key, for an inline `model` that no preset describes. A profile has its own. |
| `key_name` | str | `""` | The name of the key to use first, of [several keys](../guides/models-and-keys.md#several-keys-for-one-provider) of its provider. |
| `base_url` | str | `""` | Endpoint URL, for an inline `model` that no preset describes. A profile has its own. |
| `temperature` | float | the model's | Sampling temperature. A value written here always counts, `0` included. |
| `outage` | bool \| dict | the provider's | What happens [while a service does not answer](#while-a-service-does-not-answer): `enabled`, `tries`, `first_wait`, or `false` alone. |
| `retry_policy` | dict | the model's | How a failed request is [tried again](#openai-compatible-retries): `max_retries`, `base_delay`, `max_delay`, `jitter`, `retry_classes`. |
| `max_tokens` | int \| null | `null` | Maps onto the resolved profile's `max_output` (per-response output cap), not `max_context` (total window). A `codex` backend gets it [only when you set it](#the-output-limit-of-a-codex-backend). |
| `reasoning_effort` | str | the model's | `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`. The same as the model's option of that level (`@reasoning=`), so it counts for every model that offers one. A level the model does not have becomes the nearest lower one, or its lowest. |
| `service_tier` | str | the model's | `priority`, `flex`. Sent to Codex, Anthropic and OpenAI endpoints. |
| `extra_body` | dict | `{}` | Deep-merged onto the resolved preset's `extra_body` (which may already carry variation patches). |
| `tool_doc_mode`, `background_jobs`, `mcp_tool_listing`, `include_tools_in_prompt`, `include_hints_in_prompt`, `max_messages`, `ephemeral`, `tool_format`, `pwd_guard` | | | Mirror top-level fields. |

Canonical model identifiers are `provider/name[@group=option,...]`. The runtime stores and surfaces this full identifier (for `/model`, session-info events, and UI display), so a round-trip like `/model openai/gpt-6.2-sol@reasoning=high` is stable.

Resolution order per turn (see `llm/profiles/resolve.py:resolve_controller_llm`):

1. `--llm` CLI flag wins over the YAML `controller.llm`.
2. Otherwise `controller.llm` (preset name + optional `@group=option` selector).
3. Otherwise `controller.model`: matched against the built-in and user preset registry by model id. `controller.provider` disambiguates cross-backend collisions; a `name@group=option` selector is also parsed out.
4. If neither `llm` nor `model` was set, fall back to `default_model` from `llm_profiles.yaml`.
5. The more special word wins for `temperature`, `reasoning_effort`, `service_tier`, `max_tokens` (remapped to `max_output`) and `extra_body`: an option the user picked for this creature or session (`--llm`, `/model`, the model picker), then what the controller block writes, then what the config's own selector or the saved default model brings along, then the model's own default. What the controller block has only as the default of a variable that nobody set (`reasoning_effort: "${REASONING:medium}"`) counts where you chose nothing: it comes after the options of the selector and of the default model, and after what you set for the model in Settings, and a level that the model does not have never makes it think less than it does by itself. A pick without an option for a value leaves the config's in force; when the model is switched while the creature runs, that holds for `temperature` and `reasoning_effort`, and the other values stay with the model they were written for. `extra_body` is deep-merged, every other value is replaced.

### Variation selector

A preset may expose **variation groups**: two-level dicts of `{group_name:
{option_name: patch}}` that let one preset serve multiple knobs (reasoning
effort, speed, thinking level) without duplicating the entry. Selection
happens either inside the preset reference string or via explicit dict fields
on the controller.

Shorthand forms (usable in `--llm`, `controller.llm`, or `controller.model`):

```text
anthropic/claude-opus-5.6@reasoning=xhigh                 # one group = option
codex/gpt-6.2-sol@reasoning=xhigh,speed=fast      # multiple groups, comma-separated
anthropic/claude-opus-5.6@xhigh                           # bare option; auto-resolves
                                                # to the single matching group
                                                # (fails if ambiguous)
```

Explicit form (preferred when the selector is assembled in config):

```yaml
controller:
  llm: anthropic/claude-opus-5.6
  variation_selections:
    reasoning: xhigh
  # or, single-option shorthand:
  variation: xhigh
```

Rules:

- The bare-shorthand form (`@xhigh`) is rejected when more than one group
  would match the option; disambiguate with `@group=option`.
- Unknown groups or options raise at resolve time.
- Variation patches may write to only these roots: `temperature`,
  `reasoning_effort`, `service_tier`, `max_context`, `max_output`,
  `extra_body`, `retry_policy`. Anything else is rejected.
- Cross-group collisions on the same dotted path raise: two selections
  cannot both claim `extra_body.reasoning.effort`.

`context=<size>` works on every preset without a group. It sets
`max_context`, the history budget KT compacts against; it is never sent to
the provider. The size is a whole number of tokens or `<n>k` / `<n>m`
(case-insensitive, `k` = 1,000, `m` = 1,000,000, decimals allowed when the
result is whole: `1.5m`). It combines with other groups:

```text
codex/gpt-6.2-sol@reasoning=high,context=500k
codex/gpt-6.2-sol@context=500000                # same budget
```

The canonical identifier writes the size in its shortest form
(`context=500k`, `context=1m`), so a stored selector re-resolves to the same
number. A `context` group whose every option sets only `max_context` (the
older `200k` / `1m` spelling, still shipped by some packages) is read as this
numeric selection: it is not listed as a group, `context_window` defaults to
its largest option, and an option whose name is not a size (`long`) still
resolves to its number. A `context` group whose options patch anything else
keeps its named options; any other value is read as a size. Presets carry an
informational `context_window` (the model's known window, when KT knows it).
It caps nothing: UIs use it to warn when `max_context` is larger.

See [Variation groups in builtins.md](builtins.md#variation-groups) for the
per-preset catalogue of groups and options.

### Provider-specific `extra_body` notes

`extra_body` is deep-merged into the JSON request body, except for framework
settings described below. `reasoning_effort` in the controller block sets the
level of any preset below; in `extra_body` each provider reads it from a
different path:

| Provider | Canonical path | Notes |
|---|---|---|
| Codex (ChatGPT-OAuth) | top-level `reasoning_effort`, `service_tier` | Effort: `low\|medium\|high\|xhigh\|max`. Fast mode: use the `speed=fast` variation on `codex/gpt-6.2-sol`, which maps to `service_tier: priority`. Setting `service_tier: fast` literally is rejected by the OpenAI API. |
| OpenAI direct | `extra_body.reasoning.effort` | Full scale `none\|low\|medium\|high\|xhigh\|max`. |
| OpenRouter | `extra_body.reasoning.effort` | Each model has its own scale out of `none\|minimal\|low\|medium\|high\|xhigh\|max`; a preset made in the model picker offers what OpenRouter reports for the model. |
| Anthropic direct | `extra_body.output_config.effort` | Compat endpoint silently drops top-level `reasoning_effort` / `service_tier`. Every Claude preset from Opus 4.7, Sonnet 5 and Haiku 5.5 on: `low\|medium\|high\|xhigh\|max`. Haiku 4.5 uses the older `thinking.budget_tokens`. |
| Gemini direct | `extra_body.extra_body.google.thinking_config.thinking_level` | `MINIMAL` to `XHIGH`; each model has its own scale. |
| DeepSeek, Qwen, MiniMax | `extra_body.reasoning_effort` | Each model has its own scale. |

Anthropic-via-OpenRouter presets ship with
`extra_body.cache_control: {type: ephemeral}` pre-set; your inline
`controller.extra_body` is deep-merged over it and can disable or replace
it.

Anthropic-compatible endpoints also get automatic prompt-caching markers
applied to the system message and the last three non-tool conversation
messages unless you set `extra_body.disable_prompt_caching: true`.

The native Anthropic provider asks for the five-minute cache by default.
Set `extra_body.prompt_cache_ttl: 1h`, or pick `cache=1h` on a direct
Anthropic preset (for example `claude-opus-5.6@cache=1h`), to ask for the
one-hour cache instead. A one-hour write is billed at a higher rate than a
five-minute one, so it pays off for a creature that often resumes after more
than five minutes of inactivity and not for one that calls continuously.

Claude models differ in the settings they accept, and the native provider fits
the request to the model:

- `temperature`, `top_p` and `top_k` are left out for Opus 4.7, Sonnet 5, Haiku
  5.5 and later, and for Fable and Mythos.
- A `thinking.type` the model rejects is sent as `adaptive`. On Opus 5.5, Opus
  5.6, Sonnet 5.6, Fable and Mythos thinking cannot be turned off (`disabled`,
  `between_tools`); the effort becomes `low` unless `output_config.effort` is set.
  A preset sets it, so select `@reasoning=low` as well.

With any provider, a turn ends with `UnusableResponseError` when the model or a
content filter declines the request. With Claude it also does when the output
never matches a schema set through `extra_body`. None of the native tool calls in
such a response run, and the request is not sent again. A declined request is usually
declined again: edit the message or switch to another model. Except with the native
Anthropic provider, text that arrived before the decision stays in the conversation.
With a text `tool_format`, a call that was complete by then has already started.

An answer that broke by itself does not end the turn. The model is told what happened
and asked again, and a sub-agent's model too:

- The whole output limit went into thinking, with any provider. After a second broken
  answer in a row the turn ends with `CutThoughtError`.
- The output limit of a Responses API model cut a tool call. After a second one the
  turn ends with `CutCallError`. The session and the log name the tool, the length of
  its arguments, and how they begin and end.
- The answer makes no call and ends in the marks of one, such as `</tool_call>`,
  because the service did not take it for a call. After a second one the turn ends as
  after any answer. Marks in a code block or in a sentence do not count.

A request counts as declined only on a documented value: `finish_reason:
content_filter` (Gemini adds the filter: `content_filter: SAFETY`), a `refusal` message or part, a Responses status `incomplete` with
reason `content_filter`, or a policy error code of OpenAI, Azure OpenAI or
OpenRouter. An answer with an unknown `finish_reason` is used as it is.

A local image file or session artifact that cannot be read is replaced by a note
when conversation history is sent, including Responses HTTP and WebSocket
requests. That holds for images the model has answered already; a missing image it
has not answered yet is an error. The stored conversation retains its original
references.

Responses transports (`codex` over HTTP or WebSocket, and `openai` with
`websocket_mode: true`) accept the framework setting
`extra_body.responses_reasoning_replay`. Set it to `true` only for a target
that accepts plaintext `reasoning_text` input, including a compatible model
served under an alias. It replays stored assistant `reasoning_content` when
converting full history, including after reconnect or session resume.
`false` disables plaintext replay. Omission or `null` retains the legacy
default: replay only for model names starting with `deepseek-` or `deepseek/`
(case-insensitive). Other value types are rejected by Responses conversion.

One answer may hold several messages, a progress update and then the result. They
are shown as paragraphs of one text. To the ChatGPT subscription, OpenAI and Azure
OpenAI each goes back as its own message with its `phase` (`commentary` or
`final_answer`); other endpoints get the text without it.

The same three hand over the reasoning of an answer encrypted
(`reasoning.encrypted_content`). KT saves it with the answer and sends it back in its
place, so that a request that tells everything again, after a restart, on a new
connection or in a fork, has the same conversation as the one the service held. A
service that cannot read it, because it was made with another account, gets the
conversation without it. What hosted tools of the provider put out, such as a web
search, is not sent again.

This setting does not enable model thinking, reconstruct missing reasoning,
or convert reasoning summaries or encrypted state into plaintext. It is
removed before sending a request and does not change Chat Completions
reasoning handling, including HTTP fallback. Set it on the target preset;
when switching to a target that rejects plaintext reasoning, use `false`.
Programmatic `with_model()` preserves `extra_body`, so update the setting
when the new model has different capabilities.

OpenAI does not cache the top-level `instructions` of a Responses request from GPT-6.2
on. For these models KT sends the system prompt as the first `developer` message of the
input, where it is cached like the rest. With a ChatGPT subscription (`codex` without an
API key) it stays in `instructions`.

A session that goes on after a restart, in another process, from an imported file or in a
fork sends the same bytes from the beginning as before, under the same
`prompt_cache_key`; a creature that joins or leaves a graph keeps its key too. Whether the
provider still has them cached is up to the provider: it forgets them after a time, and
another of its machines may not have them.

### The output limit of a `codex` backend

A `codex` backend with an address and key of its own is sent an output limit
(`max_output_tokens`) only when somebody set one: `max_tokens` in the creature's config, an
option of the model that sets `max_output`, or `max_output` in a model you wrote yourself.
There, 16384, 65536 and the number of the built-in model do not count, because KT fills
these in by itself; to send one of them, write it in the config. `max_output_tokens` in
`extra_body` goes before all of these. A service that refuses the limit is asked without
it, and the log says so. The ChatGPT login takes no limit: when the creature starts, KT says
that yours has no effect.

An option of a model of your own sets it for one run, `kt run --llm my-gateway/gpt@output=short`:

```yaml
# llm_profiles.yaml
presets:
  my-gateway:                  # a provider of the type codex
    gpt:
      model: gpt-6.3-astra
      variation_groups:
        output:
          short: {max_output: 8000}
```

### Responses WebSocket transport

The `openai` and `codex` providers enable Responses WebSocket transport with
`extra_body.websocket_mode: true`. Configure socket resources and liveness
through `extra_body.websocket_connection_options`, a dictionary or `null`:

```yaml
controller:
  extra_body:
    websocket_mode: true
    websocket_connection_options:
      max_size: null
      max_queue: 16
      open_timeout: 120
      ping_timeout: 120
```

These settings are validated when the provider is constructed and copied
for each socket connection. They remain fixed for that provider instance,
including credential reloads and programmatic `with_model()` clones.
Per-call `extra_body` overrides do not change them. Both framework keys are
removed from outgoing HTTP and WebSocket request bodies, including HTTP
fallback. A server of the type `codex` at an address of its own that has no
WebSocket, or takes the connection and never answers on it, is asked over HTTP
for the rest of the conversation. A model that you add from such a server gets
`websocket_mode: true` when the built-in model of that name has it. Invalid values or unknown options fail during construction.

| Option | Default | Accepted values and behavior |
|---|---|---|
| `max_size` | `null` | Positive integer bytes or `null`. Limits each incoming message; `null` removes the SDK's receive-size limit. This is not an outgoing-request or conversation-size limit. |
| `max_queue` | SDK default: `16` | Positive integer frames or `null`. Receive-queue high-water mark; `null` disables queue flow control. |
| `write_limit` | SDK default: `32768` | Positive integer bytes. Write-buffer high-water mark; applies backpressure rather than limiting request size. |
| `open_timeout` | Provider timeout | Positive finite seconds or `null`. Deadline for opening the socket; `null` disables it. |
| `ping_interval` | SDK default: `20` | Positive finite seconds or `null`. Interval between keepalive pings; `null` disables keepalive. |
| `ping_timeout` | Provider timeout | Positive finite seconds or `null`. Time to await a pong; `null` disables this deadline while allowing pings. |
| `close_timeout` | SDK default: `10` | Positive finite seconds or `null`. Deadline for the close handshake; `null` disables it. |
| `compression` | `"deflate"` | `"deflate"` or `null`; `null` disables per-message compression. |

Three more framework keys shape request size and transport choice. They are
validated at construction and removed from outgoing request bodies:

| Key | Default | Behavior |
|---|---|---|
| `request_max_bytes` | `15728640` (15 MiB); Anthropic `28000000` | Inline images are compressed until the request fits this many bytes (images over 512,000 bytes or 2000 px are always re-encoded). `0` or `null` disables proactive compression. Applies to Codex and OpenAI over HTTP and WebSocket, and to Anthropic. |
| `websocket_max_message_bytes` | `null` | Largest `response.create` event sent over the socket; a larger turn goes over HTTP. A server close with code 1009 (message too big) lowers it to the refused size automatically. |
| `websocket_fallback_after` | `3` | Consecutive WebSocket turns abandoned for HTTP after which that conversation stays on HTTP. A completed WebSocket turn resets the count; `0` keeps retrying the socket. |

A request refused for its byte size (any HTTP 413, including a proxy's HTML
page; "payload too large", "request_too_large", "message too big") first lowers
a learned byte ceiling to 3/4 of the refused size and retries with the images
compressed under it, up to three times while that keeps shrinking the request.
The learned ceiling then holds for every later request of that provider, its
sub-agents and its other models, even with `request_max_bytes: 0`.

A request still refused after that, or refused for its content (an invalid,
unsupported or excess image, a field over its length limit), is retried before
any output with the refused content removed: first the images of the newest
message carrying images, then all images, then the newest tool round. A note
with the provider's error takes the removed content's place, and the agent's
stored conversation receives the same edit, so later turns do not resend it.
A size refusal that survives all of this falls back to context compaction.

The provider timeout defaults to **300 seconds** for OpenAI and Codex, or the `timeout` passed to the provider's Python constructor.
Setting `open_timeout` or `ping_timeout` here overrides only the corresponding
socket deadline. These are connection and heartbeat settings, not a deadline
for completing generation. A responsive WebSocket can continue generating
beyond them; upstream generation deadlines still apply.

Boolean values, nonfinite numbers, zero or negative limits, and unrelated
connection arguments such as `proxy` or `additional_headers` are rejected.
The server ends a connection after 60 minutes, so a request that finds one older
than 50 minutes opens a new one and sends the full history.

Recovery is enabled with WebSocket mode. Before the provider delivers nonempty
text to its caller (normally the controller), a transport failure or
`websocket_connection_limit_reached` permits at most one uncertain replay on a
fresh connection with full history. Internal metadata such as `response.created`,
reasoning, and buffered client function calls do not end this window; failed
attempt state is discarded. Tools allow request replay by default, including
image generation and unrecognized server tool types. The original generation may already have started,
so this bounded retry can duplicate remote generation; it is not an exactly-once
guarantee.

Delivered text ends the retry window, even if it has not appeared in the UI:
the controller can already have executed commands or dispatched tools from it.
Cancellation and terminal server errors stop recovery. Submitted requests with
`background: true`, or a server-executed tool explicitly declaring
`request_replay: forbid`, are not automatically replayed after an uncertain
failure. A tool-start event need not have arrived for that protection to apply.
Explicit protocol, policy, message-size, and application-specific WebSocket
close codes are also terminal; retry does not bypass those limits.
An explicit `previous_response_not_found` rejecting a delta before response
events permits immediate full-history recovery. Connection expiry also recovers
immediately; transient transport errors use the retry policy's backoff and jitter.
Expired connections are closed even when replay is disallowed.

Tool integrations must declare `request_replay: forbid` when repeating server
execution could cause unacceptable side effects. This is permission to resubmit
the model request, not an assertion of mathematical idempotence, a local tool
retry, or a retry of the whole user turn. Client function calls remain buffered
until a successful response, so their declarations do not block model replay
before delivery. Direct users of `ResponsesWSSession.stream_turn()` receive raw
events: any yielded event closes their replay window.

An implementation can set the `BaseTool.request_replay` class attribute to
`"allow"` or `"forbid"`. Configuration overrides that default in either direction:

```yaml
tools:
  - name: my_provider_tool
    type: custom
    module: ./tools/my_provider_tool.py
    class: MyProviderTool
    options:
      request_replay: forbid
```

Programmatic construction uses `MyTool(config=ToolConfig(request_replay="forbid"))`,
with `ToolConfig` from `kohakuterrarium.modules.tool.base`. Custom and package tool
configuration accepts the same reserved option without forwarding it to the
tool constructor. There is no Studio control for this field.

Raw `extra_body.tools` entries can also carry `request_replay: allow | forbid`.
Only the final selected tool list governs WebSocket recovery. The framework
removes this field from outgoing HTTP and WebSocket tool specifications;
invalid declarations are rejected. The selected policy is fixed for the
request's WebSocket attempts; edits apply to subsequent requests.

Images from failed WebSocket attempts are discarded, and image results are
published only after the successful attempt.
Merely supporting the Responses background API does not enable background mode.
Only an actual top-level `background: true` request activates that separate guard.

Recovery-stop logs include `stop_reason`, `blocked_tools`, `max_retries`,
`submissions`, `uncertain_replays`, and delivery/event state, distinguishing a
tool-policy block from a spent recovery budget.

`retry_policy.max_retries` bounds extra submissions for the entire logical
request, including cache recovery and HTTP fallback. Zero disables automatic
retries. HTTP fallback disables hidden SDK retries so all submissions share the
same budget. No new total generation deadline is imposed.
Once a send has been attempted, exhausting the reconnect does not fall through
to HTTP or the provider's additional retries, even if the reconnect itself
failed before sending. Failures entirely before submission retain connection
retry and HTTP-fallback eligibility, as does the HTTP path of a busy session.
After fallback, retries stay on HTTP.

Studio shows a transient model-connection recovery or retry-wait label in the
existing generation indicator, retaining the background-job count. It returns
to generation on the next attempt's first normal response event and clears on
completion, failure, or cancellation. It is scoped to the main controller of the
current creature and branch, restored on attach, and never added to chat history.

### Input

Dict fields: `{type, module?, class?, options?, ...type-specific keys}`.

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | str | `"cli"` | `cli`, `cli_nonblocking`, `tui`, `none`, `custom`, `package`. Audio/ASR inputs are custom/package modules. |
| `module` | str | (none) | For `custom` (e.g. `./custom/input.py`) or `package` (e.g. `pkg.mod`). |
| `class` | str | (none) | Class to instantiate. YAML key is `class`; the loader stores it on the `class_name` dataclass attribute. |
| `name` | str | (none) | For `type: package` without `module`: the input of that name in an installed package. The name also works as the `type` itself. |
| `options` | dict | `{}` | Module-specific options. They may also stand beside `type`, and win there. |
| `prompt` | str | the name of the creature and `> ` | CLI prompt (`cli` and `cli_nonblocking`; ignored by the Rich CLI and TUI). |
| `exit_commands` | list[str] | `[]` | Lines that end the input, beside `/exit`; upper and lower case count the same (`cli` and `cli_nonblocking`; ignored by the Rich CLI and TUI). |
| `timeout` | float | `0.1` | Seconds between two looks for a new line (`cli_nonblocking`). |

### Output

Supports a default output plus optional `named_outputs` for side
channels (e.g. a Discord webhook).

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | str | `"stdout"` | `stdout`, `stdout_prefixed`, `console_tts`, `dummy_tts`, `tui`, `none`, `custom`, `package`. `none` prints nothing: what the creature asks waits for you in a server (`kt serve`, the app), and `kt run` goes on without an answer. |
| `module` | str | (none) | For `custom`/`package` output modules. |
| `class` | str | (none) | Class to instantiate. YAML key is `class`; the loader stores it on the `class_name` dataclass attribute. |
| `name` | str | (none) | For `type: package` without `module`: the output of that name in an installed package. The name also works as the `type` itself. |
| `options` | dict | `{}` | Module-specific options. They may also stand beside `type`, and win there. |
| `controller_direct` | bool | — | No effect. An older config with `false` loads with a warning; the text goes to the default output. |
| `named_outputs` | dict[str, OutputConfigItem] | `{}` | Named side outputs. Each item has the same shape as the default. |

Options of the built-in outputs:

- `stdout`: `prefix` (`""`), `suffix` (`"\n"`), `stream_suffix` (`""`),
  `flush_on_stream` (`true`).
- `stdout_prefixed`: those of `stdout`, with `prefix` `"Assistant: "`.
- `console_tts`: `char_delay` (seconds for each character, `0.02`).

### Tools

List of tool entries. Each entry is a dict or a shorthand string
(builtin by that name).

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | (none) | Tool name (required). For `type: trigger`, must match the trigger's `setup_tool_name`. |
| `type` | str | `"builtin"` | `builtin`, `trigger`, `custom`, `package`. |
| `module` | str | (none) | For `custom` (e.g. `./custom/tools/my_tool.py`) or `package`. |
| `class` | str | (none) | Class to instantiate for `custom`/`package`. YAML key is `class`; stored on the `class_name` dataclass attribute. |
| `doc_mode` | str | the creature's `tool_doc_mode` | `brief`, `standard` or `full`, for this tool alone. |
| `guidance` | str | what the tool says of itself | What the prompt says of this tool under `## Tool guidance`; empty leaves it out. |
| `doc` | str | — | No effect. An older config that sets it loads with a warning. Documentation of your own for a tool goes into `prompts/tools/<name>.md` of the creature's folder. |
| `options` | dict | `{}` | Tool-specific options. For builtins, top-level keys such as `timeout`, `background_after`, `max_output`, `working_dir`, `env`, and `notify_controller_on_background_complete` are mapped into `ToolConfig`; `working_dir` is the folder in which the commands of `bash` and `python` run: a relative one lies in the creature's working directory, `~` and variables are expanded, and one that is not a folder stops the creature from loading with a message; `background_after` (default 60 seconds, 0 = off) is when `bash` or `python` without a `timeout` moves to the background; `timeout` is 60 seconds by default; `max_output` is how many bytes of an answer the creature gets, 0 for all of it: 98304 by default (about 25,000 tokens; text with more tokens per byte, such as Chinese or numbers, is cut sooner), and 32768 for `bash` and `python`, of which the beginning and the end are given; a cut answer names the file with all of it; remaining keys stay in `config.extra`. |

Tool types:

- `builtin`: resolved against the built-in tool catalog by `name`.
- `trigger`: exposes a universal trigger class as an LLM-callable setup
  tool. `name` must match the trigger's `setup_tool_name`. Shipped
  setup tools: `add_timer` (TimerTrigger), `watch_channel`
  (ChannelTrigger), `add_schedule` (SchedulerTrigger), `add_happening` (HappeningTrigger).
- `custom` / `package`: load the class at `module` + `class`.

Provider-native tools are auto-injected from the active backend's
`provider_native_tools` declaration. The creature does not need to list
such a tool under `tools:` unless it wants to override per-tool knobs.
The shipped example is `image_gen` for creatures on a ChatGPT or Grok subscription (an
ordinary tool those backends offer).

Shorthand:

```yaml
tools:
  - bash
  - read
  - write
```

### Sub-agents

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | (none) | Sub-agent identifier. |
| `type` | str | `"builtin"` | `builtin`, `custom`, `package`. |
| `module` | str | (none) | For `custom`/`package`. Left out with `package`, the manifest of an installed package says where `name` is. |
| `config` | str | (none) | Named config object inside the module (e.g. `MY_AGENT_CONFIG`). YAML key is `config`; stored on the `config_name` dataclass attribute. |
| `description` | str | (none) | Description used in the parent's prompt. |
| `tools` | list[str] | preset's, else `[]` | Tools this sub-agent is allowed to use. `[]` gives a built-in one no tools. |
| `can_modify` | bool | preset's, else `false` | Marks the sub-agent as one that changes files in the parent's list. It limits nothing: `tools` does. |
| `interactive` | bool | `false` | No effect. An older config with `true` loads with a warning, and the sub-agent runs as a normal one. |
| `output_to`, `output_module` | str | — | No effect. An older config that sets them loads with a warning; the result goes to the parent. |
| `return_as_context` | bool | `false` | No effect. An older config with `true` loads with a warning; the result always goes to the parent. |
| Additional inline fields | varies | varies | The fields of the next table. The loader collects them into `SubAgentConfigItem.options`. |
| `options` | dict | `{}` | Another place for the inline fields. A field on the entry itself wins. |

Inline fields. The defaults are those of an entry that is not built in; a built-in
one has its own:

| Field | Type | Default | Description |
|---|---|---|---|
| `system_prompt`, `prompt_file` | str | `""` | The role text, or a file with it. |
| `extra_prompt`, `extra_prompt_file` | str | `""` | Text added after the role text. |
| `model` | str | the parent's | Model selector. |
| `max_turns` | int | `0` | Turns it may take. `0`: no limit. |
| `timeout` | float | `0` | Seconds it may take. `0`: no limit. |
| `plugins` | list | `[]` | Its [plugins](#plugins). |
| `default_plugins` | list[str] | `[]` | Built-in plugins by name, or `auto-compact`. |
| `compact` | dict | none | Its own compaction, see below. |
| `fork_context` | bool | `false` | Start with the parent's conversation. |
| `memory_path` | str | none | Folder of its memory files. |
| `tool_format` | str | the parent's | `bracket`, `xml` or `native`. |
| `notify_controller_on_background_complete` | bool | `true` | See the note on background completion below. |
| `budget_inherit` | bool | `true` | Share the parent's `max_iterations`. |
| `budget_allocation` | int | none | A budget of its own instead. |

Shorthand: a bare string is treated as a builtin sub-agent name:

```yaml
subagents:
  - explore
  - critic
```

On a built-in name, and on an entry with a `module` and `config`, each field given
replaces that field of the preset or module; the rest stays. `system_prompt` or
`prompt_file` replaces the whole role text, `extra_prompt` or `extra_prompt_file` is
added after it, and a list such as `tools` or `plugins` replaces the whole list. An
empty field changes nothing; `model:` left empty means the parent's model. A relative
prompt file named by the module's own object is looked for in the creature's folder,
then beside the module and in the folders above it, up to the one with the config.

A field that means nothing is named in a warning when the creature loads, in a line
above the chat, by `kt doctor <creature>` and in `ValidationReport.warnings`. This covers unknown names
and `temperature`, `stateless: false`, `modifying_tools` and `context_mode`, which
nothing reads.

YAML-only inline config: use `type: custom` without `module`/`config`; unknown
entry fields are kept in `SubAgentConfig.extra`. An entry with its own
prompt, module or tools but no `type: custom` is a `ConfigError` in strict mode:

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    system_prompt: "Map dependencies and return a compact summary."
    tools: [glob, grep, read, tree]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

The inspection presets `explore`, `critic`, and `fork` use only `read`, `glob`,
`grep`, and `tree`, with `turn_budget: [12, 0]` and `tool_call_budget: [40, 0]` (reminders, no
hard limit), no `max_turns` or `timeout`, and no automatic compaction. `fork` is registered
without an explicit entry unless `fork_enabled: false`; it captures the parent's
effective context and defaults to `model: inherit` with an isolated provider.
`explore` and `critic` start with fresh task contexts. Service presets
(`summarize`, `memory_read`, `memory_write`) use
`default_plugins: ["auto-compact"]`, `turn_budget: [40, 60]`, and
`tool_call_budget: [75, 100]`. See the [sub-agent guide](../guides/sub-agents.md).

Background completion note:

```yaml
tools:
  - name: web_fetch
    type: builtin
    notify_controller_on_background_complete: false

subagents:
  - name: explore
    type: builtin
    notify_controller_on_background_complete: false
```

With this flag set to `false`, the background job still emits normal activity/log/output updates, but its completion does not push a fresh event back into the controller loop.

Sub-agent option fields also include runtime and shared-budget controls:

- `default_plugins: ["auto-compact"]`: expands to `compact.auto`; use it when the sub-agent has a `compact:` block that should auto-trigger.
- `plugins: [{name: budget, options: {...}}]`: unified runtime budget plugin. Its options include `turn_budget: [soft, hard]`, `tool_call_budget: [soft, hard]`, optional `walltime_budget: [soft, hard]` in seconds, and optional `cost_budget: {soft, hard}` in US dollars.
- `budget_inherit: true` (default): child reuses the parent's shared legacy iteration budget if one exists.
- `budget_allocation: N`: child gets a fresh isolated legacy budget of `N` turns.
- `budget_inherit: false` with no allocation: child runs without the parent's shared legacy budget.

The `compact:` block of a sub-agent takes the fields of [Compact](#compact) with other
defaults: `threshold` `0.75`, `target` `0.5`, `keep_recent_turns` `4`,
`cooldown_seconds` `20`, and the context size of its model as `max_tokens`. Without the
block it does not compact.

### Triggers

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | str | (none) | `timer`, `schedule`, `context`, `channel`, `custom`, `package`. |
| `name` | str | (none) | What the trigger is called, and its id. A child config replaces an inherited trigger by it. For `type: package` without `module`, the trigger of that name in an installed package. Two triggers of one list need different names. |
| `module` | str | (none) | For `custom`/`package`. |
| `class` | str | (none) | Class to instantiate. YAML key is `class`; stored on the `class_name` dataclass attribute. |
| `prompt` | str | (none) | Default prompt injection when the trigger fires. |
| `options` | dict | `{}` | Trigger-specific options. |

An entry may be a name alone: `triggers: [timer]`. A trigger of an installed package
works this way too. `schedule`, `channel`, `custom` and `package` need more than their name.

Without a `name`, KT makes the id from the type and the class: `timer_builtin`, then
`timer_builtin_2` for the second one. When two entries of a list have the same `name`,
only the last of them runs; `kt doctor`, a line above the chat and the log say so.

Common per-type options:

- `timer`: `interval` (seconds, default `60`), `immediate` (bool, default `false`).
- `schedule`: one of `daily_at` (`"HH:MM"`, 24 hours), `hourly_at` (minute, `0` to `59`)
  and `every_minutes` (`1` to `1440`, counted from midnight). `days` (optional) with any of
  them: a list of weekdays (`mon` to `sun`), days of the month (`1` to `31`) and `last`; it
  fires on each day that is in the list, without `days` on every day. A day that a month does
  not have is its last day.
- `happening`: something that a device of the user tells KT. `what`: `charging`, `unplugged`,
  `tag`, `arrived` or `left`, or another word that something sends to
  [`POST /api/happenings`](http.md#happenings). Optional: `which` (the name of the tag or the
  place; without it any), `between` (two times of day, `["18:00", "06:00"]`; quoted) and `days` as for
  `schedule`; the hours after midnight belong to the day before.
- `context`: `debounce_ms` (int, default `100`); a debounced context-update trigger.
- `channel`: `channel` (name), `filter_sender` (optional).

A creature that shall set its own times gets the setup tool: a `tools` entry with
`type: trigger, name: add_schedule` (see [Tools](#tools)).

### Compact

| Field | Type | Default | Description |
|---|---|---|---|
| `enabled` | bool | `true` | Enable automatic compaction. When false, manual `/compact` remains available. |
| `max_tokens` | int | the model's `max_context` | The size of the window that the shares below refer to. A number written here also holds after a switch to another model, unless that has a smaller window. |
| `threshold` | float | `0.8` | Fraction of `max_tokens` at which compaction starts. |
| `at_most` | int | none | Compaction starts at this many tokens already, when the share of the window is larger. `target` is then a share of this number. A context length that the user chooses with the model comes before this and `max_tokens`. |
| `target` | float | `0.5` | Target fraction after compaction; recent turns remain verbatim when they fit. |
| `keep_recent_turns` | int | `8` | Turns preserved verbatim. |
| `cooldown_seconds` | float | `30` | Shortest time between two automatic compactions. After one that came to nothing it doubles with each further failure, up to ten minutes. |
| `compact_model` | str | the setting | Model that writes the summary. Without it the **Model for compaction** of Settings (`compact_model:` in `llm_profiles.yaml`), else the creature's own; `inherit` is always the creature's own. |
| `when_idle` | int | the setting | From how many tokens on the conversation is compacted once while the creature is idle, shortly before the provider's cache of it runs out and only if that is cheaper ([Compact while idle](../guides/sessions.md#compact-while-idle)). `0` is never. Without it the setting for all creatures (`compact_when_idle:` in `llm_profiles.yaml`), which is off at first. |

### Output wiring

A list of framework-level routing entries. At each turn-end, the
framework constructs a `creature_output` `TriggerEvent` and pushes it
directly into each target creature's event queue, bypassing channels
entirely. See [output wiring in the terrariums guide](../guides/terrariums.md#output-wiring)
and [pattern 1b in patterns.md](../concepts/patterns.md) for
discussion; this section is the config reference.

Entry fields:

| Field | Type | Default | Description |
|---|---|---|---|
| `to` | str | (none) | Target creature name, or the magic string `"root"`. |
| `with_content` | bool | `true` | If `false`, the event carries an empty `content` (metadata-only ping). |
| `prompt` | str \| null | `null` | Template for the receiver's prompt override. When unset, a default template is used depending on `with_content`. |
| `prompt_format` | `simple` \| `jinja` | `"simple"` | `simple` uses `str.format_map`; `jinja` uses the `prompt.template` renderer for conditionals / filters. |
| `allow_self_trigger` | bool | `false` | Deliver the entry also when its target is the creature itself. |

Available template variables (both formats): `source`, `target`,
`content`, `turn_index`, `source_event_type`, `with_content`.

When the source's turn failed, was stopped by a plugin or interrupted, a note such
as `[Note: the sender did not finish this turn. It was interrupted.]`
follows the rendered text, with any template. A finished turn has no note, unless
it ended without a word: then the note says that. Creatures
wired in a circle do not keep waking each other: one that fails again because of a
failure it reported itself tells nobody.

A turn that ends while its sub-agents or background tools still work delivers
nothing; the turn that has their results does. A command that runs on, such as a
server, holds back nothing.

Shorthand: a bare string is sugar for `{to: <str>, with_content: true}`:

```yaml
output_wiring:
  - runner                                   # shorthand
  - { to: root, with_content: false }        # lifecycle ping
  - to: analyzer
    prompt: "[From coder] {content}"         # simple (default)
  - to: critic
    prompt: "{{ source | upper }}: {{ content }}"
    prompt_format: jinja
```

Notes:

- Only meaningful when the creature runs inside a terrarium. Standalone
  creatures with `output_wiring` configured emit nothing (the resolver
  is attached by the terrarium runtime; a standalone agent gets a
  no-op resolver that logs once).
- Unknown / stopped targets are logged and skipped; they never raise
  into the source creature's turn-finalisation.
- The source's `_finalize_processing` runs to completion immediately;
  the event is queued at each target at once, so a slow receiver doesn't
  block the source.

### Termination

Any non-zero threshold is enforced, counted since the creature started. When one is
reached, the creature ends and says which one; starting it again counts from zero.
Keyword match stops the agent when the output contains the keyword.

| Field | Type | Default | Description |
|---|---|---|---|
| `max_turns` | int | `0` | How many turns it takes. |
| `max_tokens` | int | `0` | Input and output tokens of all model calls since the start, with those of sub-agents and compaction. Checked before each model call, so the last one may go past it. |
| `max_duration` | float | `0` | Seconds, without the time spent waiting for a person's answer. |
| `idle_timeout` | float | `0` | Seconds in which it only waits: no turn, no background job or sub-agent running, no question open, no service it waits for, not paused. |
| `keywords` | list[str] | `[]` | Case-sensitive substring match. |

Built-in termination checks run first. Plugins may then contribute additional
termination voters programmatically; any positive vote stops the run.

### MCP servers in agent config

MCP servers of this creature. Connected when it starts. The global catalog at
`~/.kohakuterrarium/mcp_servers.yaml` (managed by `kt config mcp`) uses
the same schema, and every creature gets its servers too. An entry here with the
same `name` goes before.

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | (none) | Server identifier. |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport. `streamable_http` is preferred for modern HTTP MCP; `http`/`sse` are legacy SSE aliases. |
| `command` | str | (none) | stdio executable. |
| `args` | list[str] | `[]` | stdio args. |
| `env` | dict[str,str] | `{}` | stdio env, added to that of KT without its keys. |
| `cwd` | str | working folder | Folder a stdio server runs in; a relative one starts at the working folder. |
| `url` | str | (none) | URL for `streamable_http`, `http`, or `sse` transports. |
| `headers` | dict[str,str] | `{}` | HTTP headers sent to `url`, such as `Authorization`. |
| `connect_timeout` | float | no limit | Seconds that connecting may take. |
| `enabled` | bool | `true` | `false` leaves the server out. An entry with only `name` and `enabled` is about the server of that name in the settings or in the base config. |

### Plugins

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | (none) | Plugin identifier. |
| `type` | str | `"package"` | `custom` for a file, `package` for a Python module. It does not count for an entry without `module`. |
| `module` | str | (none) | For `custom` (e.g. `./custom/plugins/my.py`) or `package`. |
| `class` or `class_name` | str | (none) | Class to instantiate. Plugins accept both keys (see `bootstrap/plugins.py`); every other module kind uses `class`. |
| `description` | str | (none) | Free-form metadata. |
| `options` | dict | `{}` | Plugin-specific options. |
| `enabled` | bool | `true` | `false` loads the plugin switched off. |

An entry without `module`, or a bare string, names a built-in plugin or else one of an
installed package.

Plugins may also add controller commands and termination voters at runtime;
those are Python-level extension points, not YAML fields on the creature.

### History search

```yaml
history:
  embedding:
    provider: model2vec       # auto, model2vec, sentence-transformer, api or none
    model: "@best"            # preset alias or HuggingFace path
```

| Field | Type | Default | Description |
|---|---|---|---|
| `provider` | str | `"auto"` | `model2vec` (no torch), `sentence-transformer` (torch, higher quality), `api` (an OpenAI-compatible embedding endpoint), or `none` (words only). `auto` takes the first of `model2vec` and `sentence-transformer` that is installed, else `none`. |
| `model` | str | by provider | `@multilingual-best` for `model2vec`, `@base` for `sentence-transformer`, `text-embedding-3-small` for `api`. |
| `dimensions` | int | the model's | Shorter vectors (`sentence-transformer`, `api`). |
| `device` | str | `"cpu"` | Where the model runs (`sentence-transformer`). |
| `base_url` | str | `https://api.openai.com/v1` | Endpoint (`api`). |
| `api_key_env` | str | `"OPENAI_API_KEY"` | Environment variable with the key (`api`). |
| `api_key` | str | (none) | The key itself (`api`). |

A session that has vectors already keeps the settings they were made with.

`embedding` under `memory:` is the former place of this block and is read the
same way; `history:` wins where one config gives both, and a creature's own
config wins over its base in either place.

Preset aliases:

- `model2vec`: `@tiny`, `@base`, `@retrieval`, `@best`, `@multilingual`,
  `@multilingual-best`, `@science`.
- `sentence-transformer`: `@tiny`, `@small`, `@base`, `@nomic`, `@gemma`,
  `@multilingual`.

### Inheritance rules

`base_config` resolves via the path rules above. A key left empty (`null`)
keeps the inherited value. Merging follows one unified rule set for every field:

- **Scalars**: child overrides.
- **Dicts** (`controller`, `input`, `output`, `history`, `compact`, …):
  shallow merge; child keys override at the top level.
- **Identity-keyed lists** (`tools`, `subagents`, `plugins`,
  `mcp_servers`, `triggers`): union by `name`. On name collision
  **child wins** and replaces the base entry in place (preserving base
  order). Items without a `name` value concatenate.
- **Other lists**: child replaces base.
- **Prompt files**: `system_prompt_file` concatenates along the chain;
  inline `system_prompt` is appended last.
- **`reasoning_effort`** of the base is left out when the child names a level
  in its model instead (`llm: <model>@reasoning=max`).

Two directives opt out of defaults:

| Directive | Effect |
|-----------|--------|
| `no_inherit: [field, …]` | Drops the inherited value for each listed field. Applies uniformly to scalars, dicts, identity lists, and the prompt chain. |
| `prompt_mode: concat \| replace` | `concat` (default) keeps inherited prompt file chain + inline. `replace` wipes inherited prompts, sugar for `no_inherit: [system_prompt, system_prompt_file]`. |

**Examples.**

Override an inherited tool without replacing the whole list:

```yaml
base_config: "@kt-biome/creatures/swe"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

Start clean: drop inherited tools entirely.

```yaml
base_config: "@kt-biome/creatures/general"
no_inherit: [tools]
tools:
  - { name: read, type: builtin }
```

Replace the prompt entirely for a specialised persona:

```yaml
base_config: "@kt-biome/creatures/general"
prompt_mode: replace
system_prompt_file: prompts/niche.md
```

### File convention

```
creatures/<name>/
  config.yaml           # required
  prompts/system.md     # if referenced
  tools/                # custom tool modules (by convention)
  memory/               # context files (by convention)
  subagents/            # custom sub-agent configs (by convention)
```

These subfolder names are conventions only. The loader resolves each
`module:` path relative to the agent folder via `ModuleLoader`, or to
the folder of the base config when only that one has the file; there
is no auto-scan of `tools/` or `subagents/`, so every custom module
must be declared in `config.yaml`.

### Spawn limits

```yaml
spawn:
  first: 16            # a number from 0, or unlimited
  ratio: 0.5           # from 0 to 1
  limit: 4             # a number from 0, or unlimited
```

A creature of generation n may have `floor(first * ratio^(n-1))` living
creatures below it, their children included. The ones a privileged creature
spawns are generation 1. At 0 a creature has no `group_add_node`.

- `first`, `ratio`: the rule for the whole line below this creature. They count
  on the topmost creature of a line, the one that no other creature spawned.
  One that is not set takes the value of the whole KT.
- `limit`: the number for this creature alone, in place of the rule. A
  privileged creature has no limit and ignores it.

The values of the whole KT are in Settings (web: Behaviour; `kt ui`: Spawned
creatures) and in [`kt config spawn`](cli.md#kt-config-spawn), stored in
`~/.kohakuterrarium/spawn.json`:

```json
{ "first": 16, "ratio": 0.5 }
```

Creatures on [workers](../guides/laboratory.md#settings-that-hold-on-every-machine) follow the values of the host.

Of a spawned creature's config only `limit` counts, and it can only lower what
the rule gives. See
[privileged node](../concepts/multi-agent/privileged-node.md#how-far-a-team-may-grow).

### When a channel message is read

Every creature that listens to a channel gets every message. This says which of
them read it at once, in a turn of its own. The others read theirs together a
little later.

| The message | Reads it at once |
|---|---|
| names somebody with `@name`, or answers a message | those named, and whose message it answers |
| has `@all` | everyone |
| of the user, to nobody | those in the conversation: they wrote in the channel within their last 3 turns. Without any, everyone |
| of a creature, to nobody | the only other listener. Where several listen, nobody. The `root` of a recipe, which listens to every channel, does not count beside another. While a creature still owes the one that spawned it an answer, that one reads it too |

A creature reads what waits for it when the channel has been quiet for 60 seconds
or 10 messages wait, but not sooner than 3 minutes after it did so last. A turn
that it takes for another reason, or that goes on already, takes them along. They
are kept with the session: a restart loses none. The numbers and the rule itself
can be set:

```yaml
# at a channel of a recipe
channels:
  review:
    description: Changes to look at
    attention:
      mode: addressed      # as above; everyone: each message at once;
                           # named: at once only when named
      quiet_seconds: 60
      messages: 10
      pause_seconds: 180
      active_turns: 3
      members:
        archivist: named   # a mode alone, or the same fields
```

```yaml
# in the config of a creature, for channels by name
attention:
  review: named
  alarm: { quiet_seconds: 10, pause_seconds: 0 }
```

What is left out comes from the next one in this line: the channel's `members`, the
creature's config, the channel, the whole KT. With `named`, a message without the
name waits until something else opens a turn.

The values of the whole KT are in Settings (web: Behaviour; `kt ui`: Channel
messages) and in [`kt config attention`](cli.md#kt-config-attention), stored in
`~/.kohakuterrarium/attention.json`. Creatures on workers follow those of the host.
Those of a channel and its members are at the members of the channel and in the
graph; they stay with the session and go along with a recipe made from it.

`group_send`, output wiring and a paused creature do not depend on this. A Gems is not
woken by the talk of others ([when a Gems wakes](../guides/gems.md#when-a-gems-wakes)).

---

## Node process (`node.json`)

A server (`kt web`, `kt serve`, `kt app`) runs its creatures in a process of their own or
in itself. Choose in Settings (Behaviour → Advanced → Where creatures run), with
[`kt config node`](cli.md#kt-config-node) or in `~/.kohakuterrarium/node.json`:

```json
{ "process": "same", "idle_minutes": 15 }
```

- `separate` (default): the page keeps answering while a creature blocks its process, and
  when that process ends KT starts it again and opens its sessions. One process per account,
  about 60 MB each; a creature takes about 3 MB in both modes.
- `same`: one process does everything, which saves that memory. A creature that blocks or
  ends it takes the page with it.
- `idle_minutes` (default 15; `0` for never): with [accounts](../guides/authentication.md),
  the process of an account ends after so many minutes without anything to do, and starts
  again when the account needs it. Without accounts it stays.

A server reads it when it starts; the environment variable `KT_NODE_PROCESS` goes before
the file. On Android everything stays in one process. `kt run` does not use it. What
happens when the process ends is in
[Serving](../guides/serving.md#creatures-in-a-process-of-their-own).

---

## Places and moved folders (`places.json`)

`~/.kohakuterrarium/places.json` lists the folders this KT was at: its own, the home folder of the user and
the session folder. KT writes it when it starts at a new place, and finds saved paths by it. `moved` holds
the folders told with [`kt config moved`](cli.md#kt-config-moved):

```json
{
  "places": [
    {"home": "C:\\Users\\ann\\.kohakuterrarium", "user": "C:\\Users\\ann", "sessions": "C:\\Users\\ann\\.kohakuterrarium\\sessions"},
    {"home": "/home/bob/.kohakuterrarium", "user": "/home/bob", "sessions": "/home/bob/.kohakuterrarium/sessions"}
  ],
  "moved": {"D:\\work\\shop": "/home/bob/code/shop"}
}
```

## Log files (`logs.json`)

Each process of KT that has something to log makes a file in `~/.kohakuterrarium/logs/`.
Programs that run for a while (servers, workers, sessions in a terminal) delete old ones in
the background, half a minute after their start and then once a day. Change the number in
Settings (web: Files; `kt ui`: Log files), with [`kt config logs`](cli.md#kt-config-logs)
or in `~/.kohakuterrarium/logs.json`:

```json
{ "keep_days": 30 }
```

- `keep_days` (default 30): days after the last line of a file. `0` keeps all of them.
- An empty file goes after one day.
- The file of a process that still runs stays, and so does everything KT did not name itself
  (`2026-12-23_101500_pid4242_1a2b3c4d.log`), what is in subfolders, and links. When the
  `logs` folder itself is a link, nothing is deleted.

---

## Terrarium config (`terrarium.yaml`)

Loaded by `kohakuterrarium.terrarium.config.load_terrarium_config`.

<!-- kt-docs: not run: the fields and their types -->
```yaml
terrarium:
  name: str
  max_creatures: int     # default 0: no size planned
  root:                  # optional: designate the privileged user-facing node
    base_config: str     # or any AgentConfig field inline
  creatures:
    - name: str
      base_config: str   # legacy alias: `config:`
      privileged: bool   # default false
      parent: str        # the member that created it
      channels:
        listen: [str]
        can_send: [str]
      output_log: bool         # default false
      output_log_size: int     # default 100
                               # and any AgentConfig override
  channels:
    <name>:
      description: str
      creator: str       # the member it belongs to
      closed: bool       # default false
      attention: str | dict   # when its messages are read; default as KT has it
    # or shorthand: string = description:
    # <name>: "description"
```

> All graph channels are broadcast: every listener receives every
> send. The previously-supported `type:` field is ignored at the
> engine layer; new configs should omit it.

> **Recipes carry no Drive fields.** A `terrarium.yaml` recipe is
> graph-construction glue only — creatures, channels, wiring. It never
> configures the Drive runtime, selects registrations, or seeds Drive
> records. Drive runtime configuration is an explicit `Terrarium(...)`
> constructor argument (managed products resolve it from
> [`drive-settings.yaml`](#drive-settings-drive-settingsyaml)). Applying
> the same recipe to two engines can therefore produce different Drive
> capabilities. All existing recipes remain byte-for-byte valid with no
> Drive awareness.

Terrarium field summary:

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | `"terrarium"` | Terrarium name. |
| `max_creatures` | int | `0` | How many creatures you plan for the graph. It may have more: whoever adds one is then told both numbers. `0`: no size planned. |
| `root` | object | `null` | Optional inline agent config promoted to the privileged user-facing node, with the standard `report_to_root` wiring. Takes `output_log` and `output_log_size` like a creature. |
| `creatures` | list | `[]` | Creatures that run inside the terrarium. |
| `channels` | dict | `{}` | Shared channel declarations. |

Creature entry fields (also accepts any AgentConfig field inline, e.g.
`system_prompt_file`, `controller`, `output_wiring`, …):

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | (none) | Creature name. |
| `base_config` (or `config`) | str | (none) | Config path (agent config). |
| `privileged` | bool | `false` | Make this member a [privileged node](../concepts/multi-agent/privileged-node.md). Without it the member manages only the creatures it spawns. |
| `parent` | str | (none) | The member this one belongs to, as if that one had spawned it: it manages this member and those below it. `root` names the root. What `spawn` leaves open follows that member's [limits](#spawn-limits). |
| `generation` | int | counted from `parent` | The place in the line of creators, from which the limit of creatures below it is counted: 1 for a member without a parent or below a privileged one. |
| `channels.listen` | list[str] | `[]` | Channels the creature consumes. |
| `channels.can_send` | list[str] | `[]` | Channels the creature can publish to. A privileged creature can publish to every channel. |
| `output_log` | bool | `false` | Keep what the creature says and does lately in memory, for programs that use KT as a library: [`creature.get_log_entries()` and `creature.get_log_text()`](python.md). It is kept where the creature runs, and starts empty after a resume. |
| `output_log_size` | int | `100` | How many entries the log keeps; the oldest drops out. An entry is a text or an activity, such as a tool call. |
| `output_wiring` | list | `[]` | Framework-level auto-delivery of this creature's turn-end output to other creatures. See [Output wiring](#output-wiring) for the entry shape. |

A recipe also runs when it names something its team does not have: a channel in
`listen` or `can_send` that is neither declared nor the name of a member, an
`output_wiring` target that no creature is called, or a `parent` or `creator` that is no
member. A line above the chat, `kt run`,
`kt ui` and `kt doctor <recipe>` say so, as they do for a key that looks misspelled
and for a `name` under `root:`, which is always called `root`.

Channel entry fields:

| Field | Type | Default | Description |
|---|---|---|---|
| `description` | str | `""` | Documented in the channel topology prompt. |
| `creator` | str | (none) | The member the channel belongs to. That member and those above it may change, close and delete it. Without one it belongs to the privileged creatures. |
| `closed` | bool | `false` | Only its creator, those above it and privileged creatures add members. |
| `attention` | str \| dict | as KT has it | [When its messages are read](#when-a-channel-message-is-read); `members` holds single creatures by name. |

All graph channels are broadcast: every listener receives every send.
A legacy `type:` key is still parsed but ignored at the engine layer;
omit it in new configs.

Auto-created channels:

- One channel per creature, named after the creature (direct message
  via `send_channel`).
- `report_to_root` channel when `root:` is set, with every other
  creature wired to send on it and only root listening.

Root (privileged user-facing node):

- Privileged: uses the [group tools](../concepts/glossary.md#group-tools) on
  the whole graph.
- Auto-listens to every creature channel; receives `report_to_root`.
- Sends on every channel, without `can_send`.
- Inheritance / merge rules are the same as for creatures.

---

## Drive settings (`drive-settings.yaml`)

The [Drive runtime](../concepts/multi-agent/drive.md) is configured by
explicit `Terrarium(...)` constructor arguments
(`drive_config` / `drive_registrations` / `drive_store`). The low-level
engine never reads any file. For managed surfaces (web, TUI, `kt`,
desktop), **Studio** owns a settings file and resolves it into those
explicit arguments:

- Canonical path: `config_dir() / "drive-settings.yaml"`, normally
  `~/.kohakuterrarium/drive-settings.yaml` (honours `KT_CONFIG_DIR`). It
  is **not** the launcher's `app-settings.json`.
- Loaded/validated by `kohakuterrarium.studio.identity.drive_settings.settings`.
- Stores serializable selections and options only — never live Python
  objects and never Drive records (those live in the Drive repository /
  session sidecar).
- Without the file the runtime is **on**, with the built-in kinds `generic` and
  `goal`. A
  **malformed** file raises a typed validation error and the last valid
  file is left untouched — a bad setting never silently enables code.

Full schema (all fields optional; omitted fields use the documented
defaults shown):

```yaml
schema_version: 1
runtime:
  enabled: true                   # false: no Drives at all
  max_active_per_creature: 8
  max_pending_per_graph: 100
  max_consecutive_drive_turns: 3
  dispatcher_concurrency: 4
  spec_max_bytes: 16384
  presentation_max_bytes: 8192
  metadata_max_bytes: 4096
  evidence_max_bytes: 16384
  retry:
    max_attempts: 5
    initial_backoff_s: 2.0
    max_backoff_s: 300.0          # must be >= initial_backoff_s
    jitter: 0.1                   # within [0, 1]
registrations:                    # left out: these two; written: only what it names
  generic:                        # a registration is keyed by its stable name
    enabled: true
    unconditional_wake: false     # keep waiting until conditions or explicit resume
    options: {}
  goal:
    enabled: true
    unconditional_wake: false
    options: {}
```

### `runtime` fields

`runtime` reuses the same validation as the `DriveRuntimeConfig`
constructor argument — nonsense values fail at load, not after a Drive
is already active.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `enabled` | bool | `true` | Master switch. `false` = the engine owns no Drive manager, tools, prompt, or dispatcher. |
| `max_active_per_creature` | int ≥ 1 | `8` | Cap on concurrently active Drives per assignee. |
| `max_pending_per_graph` | int ≥ 1 | `100` | Backpressure cap on pending deliveries per graph. |
| `max_consecutive_drive_turns` | int ≥ 1 | `3` | After this many back-to-back Drive turns, dispatch yields one slot to queued user / channel / trigger work. |
| `dispatcher_concurrency` | int ≥ 1 | `4` | Max concurrent delivery claims. |
| `spec_max_bytes` / `presentation_max_bytes` / `metadata_max_bytes` / `evidence_max_bytes` | int ≥ 1 | `16384` / `8192` / `4096` / `16384` | Independent per-payload byte limits. |
| `retry.max_attempts` | int ≥ 1 | `5` | Delivery attempts before dead-letter. |
| `retry.initial_backoff_s` / `retry.max_backoff_s` | number ≥ 0 | `2.0` / `300.0` | Exponential backoff bounds (`max` ≥ `initial`). |
| `retry.jitter` | number 0–1 | `0.1` | Backoff jitter fraction. |

### `registrations`: installed is not enabled

Each key under `registrations` is a registration's stable **name** with
`{ enabled: bool, unconditional_wake: bool, options: {...} }`. A registration must be **installed**
(declared by a package's [`drive_registrations:`](#package-manifest-kohakuyaml)
manifest slot, or passed directly to `Terrarium`) *and* enabled here
before its `kind` can be created, validated, projected, or scheduled.
Installation alone never enables anything. Enabling the runtime with no
enabled registration is rejected. Only enabled registrations are
imported and only they contribute prompt prose.

`unconditional_wake` is a framework policy, separate from extension `options`.
It defaults to `false`: without `not_before` or `dependency_ids`, a Drive stays
`waiting` until explicitly resumed. Set it to `true` for automatic
`waiting` → `active` transitions of that registration's kind. Explicit time and
dependency conditions still gate the transition; `paused` and delivery readiness
are unaffected. Readiness callbacks continue receiving active records, even if
their own delivery condition is not yet satisfied.

Settings → Behaviour → Advanced → Drives has **Begins by itself** for each kind that is on.
The choice is saved at once, and a new running registry snapshot is published without a
restart when only this policy changes. Disabling a registration or changing runtime tuning
follows the general restart rules.

For an explicitly constructed engine, configure the registration before passing it
to `Terrarium(drive_registrations=[registration])`:

```python
from kohakuterrarium.terrarium.drive.config import default_registrations
from kohakuterrarium.terrarium.drive.registration.options import (
    apply_registration_wake_policy,
)

registration = default_registrations()[0]
apply_registration_wake_policy(registration, unconditional_wake=True)
```

The helper does not invoke the extension's `configure()` hook. A running
engine keeps its current policy until `engine.reconfigure_drives([...])` builds
a new snapshot; changing an instance alone does not alter a running snapshot.

### Save is not apply

Persisting settings and applying them to a running engine are **two
distinct operations**, so a UI can never pass off "saved for next start"
as "running now". The web page does both after every change, and says when a change waits
for the next start:

- **Save** validates and atomically writes the file
  (`save_settings`). It is optimistic-concurrency protected by a
  content-hash `revision`; a stale write raises a conflict error and the
  caller must refetch.
- **Apply** (`apply_runtime`) is separate and returns one of:

  | Result | When |
  |---|---|
  | `applied_live` | A registration-set change on an already-enabled runtime with unchanged tuning — loaded, validated, and swapped atomically. |
  | `restart_required` | Turning the runtime on or off, or changing runtime tuning — the v1 conservative boundary. The file becomes the desired next-start config; the running engine is unchanged. |
  | `rejected` | Settings failed to resolve (e.g. an enabled registration that will not import). |

The apply result reports both the **desired** settings revision and the
**running** runtime revision, so surfaces can show desired-versus-running
state honestly. Disabling a persisted registration never deletes its
Drive records; those become non-deliverable and inspectable until a
compatible registration is restored (see
[when a registration is disabled](../concepts/multi-agent/drive.md#when-a-registration-is-disabled-or-unavailable)).

### Node-targeted settings (Laboratory)

Settings scope is **per execution node / config home**, not per recipe
and not per creature. In a Laboratory deployment each worker has its own
`drive-settings.yaml` under its own `KT_CONFIG_DIR`, and a settings
operation carries a target node so it routes to the machine that will run
the Drives; the host is one of them.
Availability is node-specific because package installation is
node-specific. In L4 multi-user mode the operator policy is shared by
default; each per-user engine receives a fresh immutable resolution of
it while its Drive records stay per-user.

---

## LLM profiles (`~/.kohakuterrarium/llm_profiles.yaml`)

The file can be edited by hand. Saving a setting changes only that setting:
comments, order, keys KT does not know and an entry for a built-in provider
(for example another `base_url` for `openrouter`) stay.

```yaml
version: 3
default_model: <preset name>

compact_model: <preset name>   # optional: model for compaction
picture_model: gemini/gemini-nano-banana-3   # optional: the model that draws; absent: the service with a sign-in or a key
last_pictures: 2               # optional: how many of the last pictures go along; absent: the creature decides
picture_models:                # optional: models of your own, by provider; the value is the format
  my-relay:
    some-painter: gemini       # or openai
voice_model: groq/whisper-large-v3-turbo     # optional: the model that writes down what you say; absent: the first that is there
voice_models:                  # optional: models of your own for that, by provider
  my-server: [whisper-1]
compact_when_idle: 100000      # optional: compact idle conversations from this many tokens on; 0 or absent: never

# Optional exact sub-agent name → default model selector mapping.
subagent_models:
  explore: openrouter/mimo-v2.6-pro
  worker: codex/gpt-6.2-sol

# Optional defaults for creatures spawned by group_add_node.
# Keys are normalized @pkg/... refs; default is global.
child_models:
  default: openrouter/mimo-v2.6-pro
  "@kt-biome/creatures/swe": codex/gpt-6.2-sol

backends:
  <provider-name>:
    backend_type: openai | anthropic | codex | grok-subscription  # default openai
    base_url: str
    api_key_env: str
    api_dialect: str                    # generic | gemini | anthropic | opencode-go
    provider_name: str                  # compatibility identity for native tools
    provider_native_tools: [str, ...]   # auto-injected native tools this backend serves
    subscription: true | false          # set when a flat plan pays for the tokens
    parallel: true | false              # may it get a request beside the creature's own

outage:                                 # see While a service does not answer
  <provider-name>: {enabled: bool, tries: int, first_wait: float}

presets:
  <preset-name>:
    provider: <backend-name>   # reference to backends or built-in
    model: str                 # model id
    max_context: int           # default 256000
    max_output: int            # default 65536
    temperature: float         # optional
    reasoning_effort: str      # none | minimal | low | medium | high | xhigh | max
    service_tier: str          # priority | flex
    extra_body: dict
    retry_policy: dict         # optional; see OpenAI-compatible retries
    api_dialect: str           # optional; the backend's without it
    provider_native_tools: [str, ...]  # optional; the backend's without it
    background: true | false   # optional; the small model for work beside a creature
    takes: [image, audio, video]  # optional; what the model gets beside text; without it KT finds out
    price:                     # optional; dollars for a million tokens, when KT's own is not known or not yours
      input: float
      output: float
      cached: float            # optional; without it cached input costs what input costs
      cache_write: float       # optional; the same
    context_window: int        # optional; size of the model's window, only shown
    context_aliases:           # optional; names for @context=<name>
      <name>: int
    variation_groups:          # optional; see Variation selector
      <group>:
        <option>:
          <dotted.path>: value
```

For a built-in model that the user changed, the file holds only the differences.
`changes` has the values that differ, nested like the preset, and `removed` the
paths of what the user took away. Everything else is the built-in model of the
installed KT version. An entry with a `model` of its own replaces the built-in one
as a whole.

```yaml
presets:
  openai:
    gpt-6.2-sol:
      changes:
        max_context: 200000
        extra_body: {reasoning: {effort: low}}
      removed:
        - [temperature]
```

A backend without a key counts as usable when its `base_url` is on this computer or
in its network and it names no `api_key_env`.

Canonical `backend_type` values are:

- `openai`: OpenAI-compatible `/chat/completions` endpoints.
- `anthropic`: Anthropic-compatible Messages API endpoints via the official
  `anthropic` Python package (Claude, MiniMax's `/anthropic/v1/messages`, and
  compatible proxies). The package must be version 1.x. Version 1.x no longer
  takes `temperature`, `top_p` or `top_k` as arguments, so the provider sends
  them in `extra_body`. It sends nothing for Claude models that reject them
  (Opus 4.7 and later, Sonnet 5 and later, Fable, Mythos).
- `codex`: OpenAI Responses-API transport. With no `base_url` it uses the
  ChatGPT-subscription Codex OAuth flow; set a `base_url` (a custom
  OpenAI-Responses-compatible endpoint) and it uses API-key auth instead —
  no OAuth. `base_url` is the single discriminator.
- `grok-subscription`: the Grok subscription, with its own sign-in.

A package can add more types
([custom LLM backends](../guides/packages.md#custom-llm-backends-llm_backends)).

Legacy `codex-oauth` is accepted for back-compat and normalized to `codex`.

For `backend_type: openai`, set `api_dialect` when a gateway's URL does not
identify the request format it expects. A preset overrides its backend; if
neither sets a dialect, existing endpoint detection applies. Use `generic`
explicitly to turn off vendor-specific handling, even on a recognized URL.

```yaml
backends:
  gateway:
    backend_type: openai
    base_url: https://gateway.example/v1
    api_key_env: GATEWAY_API_KEY
    api_dialect: generic
presets:
  gateway:
    Gemini:
      model: google-ai-studio/gemini-4-carbon
      api_dialect: gemini
    Other:
      model: other-model
```

`gemini` omits the session cache key, restores tool-call thought signatures,
and moves tool-result images to a user message; `anthropic` applies
Anthropic cache markers to Chat Completions; `opencode-go` enables Go session
routing. These settings do not change credentials or select a native client.
In Settings, choose **Auto-detect** on a backend or **Inherit from provider** on a preset to
remove the explicit choice.

Two optional marks say how plugins may use a model beside a creature
([plugin hooks](plugin-hooks.md)): `background: true` on a preset makes it the
small model for that work at its provider, and `background: false` rules it out.
`parallel: false` on a backend says that its server should not get a request
beside the creature's own; without it, that holds for servers on this machine
or a private network.

The built-in providers (`codex`, `grok-subscription`, `openai`, `openrouter`,
`anthropic`, `gemini`, `mimo`, `kimi-code`, `glm-coding`, `deepseek`, `qwen`,
`opencode-go`, `minimax`, `groq`) cannot be deleted. An entry of the same name under
`backends:` replaces the built-in one as a whole, so it needs all of its fields,
`backend_type` too. `controller.base_url` and `controller.api_key_env` of a
creature do not change a provider: they count for an inline `model` that no
preset describes.

`subagent_models` supplies user-level defaults without editing packaged creature
configs. Keys match the final `SubAgentConfig.name` exactly. A matching entry
overrides an absent model and the config sentinels `parent`, `inherit`, `default`,
`subagent-default`, and `subagent_default`. A concrete selector written directly
on that sub-agent config still wins, and a missing table entry inherits the parent
LLM. The mapping is read when a sub-agent is created, so edits affect future
jobs only. Conversation and Inspector Trace rows record the model actually bound
to each new job, preferring its canonical profile selector and falling back to
the raw model id.

`child_models` supplies the same kind of user default for creatures spawned by
`group_add_node`. It does not affect `kt run`, Studio,
recipes, or direct Python API calls. An explicit `llm` argument wins. A named
`@pkg/...` entry overrides a concrete config model, while table `default` does not;
it applies only to an absent model or `parent`, `inherit`, or `default`. The result
reports `requested_llm`, `llm`, `llm_source`, `matched_key`, `llm_fallback_from`,
and `fallback_reason`, without those that are empty; `llm` names the model with the
options that the new creature runs with. One that takes over its creator's model takes
over its effort too, unless its own config sets one. The table matches normalized
`@pkg/...` refs from the creature through its `base_config` ancestors, nearest
first. It does not match `config.name`, the spawn `name`, or a local filesystem
path. The table key `default` is the global child fallback. An unavailable table
selector falls back to the caller model, then `default_model`, and the tool
result reports `llm`, `llm_source`, and `llm_fallback_from`. The file is read
when the child is spawned, so edits affect future spawns only.

### Per-creature model overrides

Set either map at the top level of the **caller's** `config.yaml`:

```yaml
subagent_models:
  explore: fast
child_models:
  default: fast
  "@kt-biome/creatures/swe": strong
```

Use non-empty strings for keys and selectors. `base_config` merges these maps
by key. Local entries replace only the same keys in `llm_profiles.yaml`;
spawned creatures do not inherit the caller's maps for their own calls.

- A concrete `subagents[].model` wins. Otherwise, even with `inherit`, lookup
  uses the sub-agent name, then falls back to the parent model. There is no
  `subagent_models.default` catch-all.
- An explicit spawn `llm` wins. Package refs are matched nearest first **after**
  merging: a global exact ref beats a local ancestor ref. A concrete child
  model takes precedence over `child_models.default`.

### OpenAI-compatible retries

`OpenAIProvider` uses the framework's `retry_policy` to retry rate limits,
server errors, and transient failures, including HTTP 408/409 and responses
with `x-should-retry: true`. The OpenAI SDK's automatic
retries are disabled, so a retry budget of `N` allows at most `N + 1` HTTP
attempts for a retryable failure. With the default retry classes, a local-media
configuration error such as
`Cannot load local files without --allowed-local-media-path` fails after one
request. This applies to streaming and non-streaming chat and remains in
effect after credential reloads and model switches.

Retries honor `retry-after-ms` and `Retry-After` (seconds or an HTTP date)
when the requested delay is positive and at most 60 seconds, matching the
SDK's limit. Otherwise they use the policy's exponential backoff and jitter.

When constructing `OpenAIProvider` directly, `max_retries` supplies the budget
if `retry_policy` is omitted; an explicit policy takes precedence. Defaults
allow three retries. `max_retries=0`, or `retry_policy={"max_retries": 0}`,
disables retries. Overflow recovery remains separate: it may compact or drop
a tool round before sending a smaller request.

The native Anthropic client follows the same policy and the same `Retry-After`
rule. The Codex client follows the policy, with its backoff only. LiteLLM retries
in its own way.

`retry_policy` stands in the controller block or on a preset. Fields left out keep
their defaults:

| Field | Type | Default | Description |
|---|---|---|---|
| `max_retries` | int | `3` | Tries after the first one. `0`: none. |
| `base_delay` | float | `1.0` | Seconds before the first retry; each later wait is twice as long. |
| `max_delay` | float | `30.0` | Longest wait in seconds. |
| `jitter` | float | `0.25` | Random share added to or taken from each wait. |
| `retry_classes` | list[str] | `[rate_limit, server, transient]` | Kinds of failure that are tried again. The others are `user_error`, `overflow`, `oversize`, `content` and `unknown`. |

### While a service does not answer

These retries take seconds. When they are used up and the fault is one that
passes, the turn stays open: the creature waits and asks again. What it said and
the tools it ran stay. After half an answer it is told to pick up where that broke
off, otherwise the same request is sent again. This holds for every provider that
KT talks to itself, and for sub-agents, whose own time limit stands still meanwhile.
Agents of other programs, such as Claude Code as a creature, wait in their own way.

| Fault | What happens |
|---|---|
| No connection, time-out, `408`, `429`, `5xx`, overloaded, a broken stream | It waits. |
| `Retry-After`, or a `429` that says when the quota returns | It waits until then, for up to 6 hours; if it takes longer, the turn ends with the error and that time. From the second try on, a time shorter than the usual wait does not count. |
| No credit or quota left, without a time | The turn ends with the error. |
| Key refused, unknown model, request refused, context too long | The turn ends with the error, or its own repair takes over. |

The waits are 30 s, 1, 2, 5 and then every 10 minutes, and after 20 tries the turn
ends with the error. Creatures that wait for the same service ask one after the
other. A message of the user or a stop ends the wait at once, and another model is
asked at once. The wait does not count for `max_duration` and `idle_timeout` of
`termination`. In a [`compose`](../guides/composition.md) flow a creature waits only
when its config has `outage`, because a flow has retries and fallbacks of its own.
Without a person, that is with `kt run --task` or lines from a pipe, a creature waits only
when its config has `outage` or something is set for its provider; the turn ends with the
error otherwise. A `timeout` given to `agent.run()` runs on during a wait.

The setting of a provider is in `~/.kohakuterrarium/llm_profiles.yaml`; Settings →
**Providers** and [`kt config provider outage`](cli.md#kt-config-provider-outage)
write it. A creature on a worker machine takes it over when it starts or its model
changes. A field that is left out keeps its default:

```yaml
outage:
  openrouter:
    enabled: true     # false: the turn ends with the error at once
    tries: 20         # 0 has no end
    first_wait: 30    # seconds; later waits are 2, 4, 10 and 20 times as long
```

A creature's config names the fields that differ for it, or `false` alone:

```yaml
controller:
  llm: openrouter/some-model
  outage: { tries: 0 }
```

### Adding a custom LLM backend provider

For most providers you only need a backend entry plus a preset:

```yaml
backends:
  minimax-anthropic:
    backend_type: anthropic
    base_url: https://api.minimax.io/anthropic
    api_key_env: MINIMAX_API_KEY

presets:
  minimax-anthropic:
    minimax-m4:
      model: MiniMax-M4
      max_context: 200000
      max_output: 2048
```

Use `backend_type: openai` for providers exposing an OpenAI-compatible
`/chat/completions` API, and `backend_type: anthropic` for providers exposing
an Anthropic-compatible `/v1/messages` API. API keys are resolved first from
`~/.kohakuterrarium/api_keys.yaml` (`kt login <provider-name>` /
`kt config key set <provider-name>`) and then from `api_key_env`.
Anthropic backend presets can pass SDK request fields through `extra_body`;
for provider beta headers, set `extra_body.extra_headers` on the preset.

The direct Anthropic provider prepares inline images before both streaming and
non-streaming requests, including images nested in tool results. Supported static
images are resized within 2000×2000 pixels and compressed toward 512,000 bytes
each. If the complete JSON request would exceed 28 MB, the provider lowers the
per-image target while retaining every image block. It caches prepared copies;
source files and stored conversation history are unchanged.

Compression can reduce image detail. Transparency is preserved; a transparent
image keeps its original encoding if converting to PNG would increase its size.
Opaque grayscale images may use JPEG when the image budget requires it.
An animated image within the per-image target is sent unchanged; one over it
is sent as its first frame, prepared like a static image. Malformed,
unsupported (including high-bit-depth modes), or over-40-megapixel images are
left to the limits of the provider. The byte
target is best effort: large text, documents, or images that cannot be
compressed enough can still cause a provider size error.

To add a new transport implementation in code, create a `BaseLLMProvider`
subclass under `src/kohakuterrarium/llm/`, implement `_stream_chat()` and
`_complete_chat()` using KohakuTerrarium's OpenAI-shaped internal message
dicts, add the backend type to `validate_backend_type()`, and extend
`llm/create.py` so resolved `LLMProfile.backend_type` instantiates it.
Keep provider-specific request/response conversion at that boundary; do not
change controller or conversation storage for one provider.

Custom backends may also declare:

- `provider_name`: the compatibility identity used when checking whether a
  provider-native tool supports this backend.
- `provider_native_tools`: the built-in provider-native tools to auto-inject
  into creatures using this backend.

See [LLM presets in builtins.md](builtins.md#llm-presets) for every
shipped preset, [Variation groups in builtins.md](builtins.md#variation-groups)
for the per-preset catalogue, and [Variation selector](#variation-selector)
for how to pick a specific variation in a controller config.

---

## MCP server catalog (`~/.kohakuterrarium/mcp_servers.yaml`)

Global MCP registry. Every creature gets these servers, beside those of its own
[`mcp_servers:`](#mcp-servers-in-agent-config).

```yaml
- name: git
  transport: stdio
  command: uvx
  args: ["mcp-server-git"]
  env: {}
- name: web_api
  transport: streamable_http
  url: https://mcp.example.com/mcp
  headers: { Authorization: "Bearer ${MCP_API_KEY}" }
```

Fields:

| Field | Type | Default | Description |
|---|---|---|---|
| `name` | str | (none) | Unique identifier. |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport. `streamable_http` is preferred for modern HTTP MCP; `http`/`sse` are legacy SSE aliases. |
| `command` | str | (none) | stdio executable. |
| `args` | list[str] | `[]` | stdio args. |
| `env` | dict[str,str] | `{}` | stdio env, added to that of KT without its keys. |
| `cwd` | str | working folder | Folder a stdio server runs in; a relative one starts at the working folder. |
| `url` | str | (none) | URL for `streamable_http`, `http`, or `sse` transports. |
| `headers` | dict[str,str] | `{}` | HTTP headers sent to `url`, such as `Authorization`. |
| `connect_timeout` | float | no limit | Seconds that connecting may take. |
| `enabled` | bool | `true` | `false` leaves the server out. An entry with only `name` and `enabled` is about the server of that name in the settings or in the base config. |

---

## Package manifest (`kohaku.yaml`)

```yaml
name: my-package
version: "1.0.0"
description: "..."
creatures:
  - name: researcher
terrariums:
  - name: research_team
tools:
  - name: my_tool
    module: my_package.tools
    class: MyTool
plugins:
  - name: my_plugin
    module: my_package.plugins
    class: MyPlugin
io:
  - name: discord_input
    module: my_package.io.discord
    class: DiscordInput
triggers:
  - name: webhook
    module: my_package.triggers.webhook
    class: WebhookTrigger
skills:
  - name: repo-surgery
    path: skills/repo-surgery
commands:
  - name: handoff
    module: my_package.commands.handoff
    class: HandoffCommand
user_commands:
  - name: deploy
    module: my_package.user_commands.deploy
    class: DeployCommand
drive_registrations:
  - name: goal
    kind: goal
    module: my_package.drive.goal
    class: GoalDriveRegistration
    description: Durable objective pursuit policy
prompts:
  - name: git-safety
    path: prompts/git-safety.md
framework_hints:
  framework.execution_model: "..."
llm_presets:
  - name: my_preset
    provider: openrouter
    model: vendor/some-model
    max_context: 200000
python_dependencies:
  - requests>=2.28.0
```

| Field | Type | Description |
|---|---|---|
| `name` | str | Package name; installed as `~/.kohakuterrarium/packages/<name>/`. |
| `version` | str | Semver. |
| `description` | str | What the package is for. |
| `description_i18n` | dict[str,str] | `description` in other languages, by the language of the interface: `zh-TW`, `zh-CN`, `ja`, `ko`, `de`. Each entry of a list below may have one beside its own `description`. The page and ktui show it; a missing one shows `description`. |
| `framework` | str | The KT versions the author tried the package with, such as `>=3.0,<4.0`. |
| `author`, `authors`, `license`, `homepage`, `repository`, `tags` | | What is told about the package. |
| `packages` | list | [Other packages it needs](../guides/packages.md#other-packages-it-needs): what `kt install` takes, or `{name, from}`. |
| `creatures` | list | `[{name, path?, description?}]`: creature configs, under `creatures/<name>/` unless `path` says otherwise. |
| `terrariums` | list | `[{name, path?, description?}]`: terrarium configs, under `terrariums/<name>/` unless `path` says otherwise. |
| `tools` | list | `[{name, module, class}]`: contributed tool classes. |
| `plugins` | list | `[{name, module, class}]`: contributed plugins. |
| `subagents` | list | `[{name, module, config?}]`: contributed sub-agents. `config` names the `SubAgentConfig` in the module; without it, it is the one called `name`, or the only one there. |
| `io` | list | `[{name, module, class}]`: contributed input/output modules resolved by package name. |
| `triggers` | list | `[{name, module, class}]`: contributed trigger classes. |
| `chat_apps` | list | `[{name, title?, module, class}]`: [chat apps](../guides/custom-modules.md#chat-apps) through which a Gems is reached. |
| `voice_services` | list | `[{name, title?, module, class}]`: [services](../guides/custom-modules.md#voice-services) that hear what the user says or read aloud |
| `stickers` | list | `[{name, path}]`: [sticker packs](../guides/stickers.md#a-pack-of-your-own), each the folder with its `stickers.json`. |
| `llm_backends` | list | [LLM backends](../guides/packages.md#custom-llm-backends-llm_backends) that add a `backend_type`. |
| `ui` | dict | Parts of the web page. See [UI extensions](../guides/ui-extensions.md). |
| `skills` | list | `[{name, path, description?}]`: contributed procedural skill bundles. |
| `commands` | list | `[{name, module, class, override?}]`: controller `##name##` commands. |
| `user_commands` | list | `[{name, module, class}]`: human-facing slash commands. |
| `drive_registrations` | list | `[{name, kind, module, class, description?}]`: deterministic [Drive](../concepts/multi-agent/drive.md) kind/policy registrations. Discovered here but **inert until enabled** in [`drive-settings.yaml`](#drive-settings-drive-settingsyaml); the catalog scan lists them without importing the module. |
| `prompts` / `templates` | list | `[{name, path}]`: reusable prompt fragments for Jinja `{% include %}`. |
| `framework_hints` | dict[str,str] | Package-level override map for framework-hint prose blocks. `framework_hint_overrides` is another name of it. |
| `llm_presets` | list | `[{name, provider, model, ...}]`: contributed LLM presets, with the fields of a preset in [LLM profiles](#llm-profiles-kohakuterrariumllm_profilesyaml). |
| `python_dependencies` | list[str] | Pip requirement strings. |

`class` names a class, a function with `@kohakuterrarium.tool` above it, or an object that the module has ready.
An entry may write `class_name` for `class`, except under `chat_apps`.

Install modes:

- `kt install <git_url>`: clone.
- `kt install <path>`: copy.
- `kt install <path> -e`: write `<name>.link` pointer to the source.

---

## API-key storage (`~/.kohakuterrarium/api_keys.yaml`)

Managed by `kt login` and `kt config key set`. Format:

```yaml
openai: sk-...
openrouter: sk-or-...
anthropic: sk-ant-...
```

Resolution order: stored file → env var (`api_key_env`) → empty.

Of [several keys](../guides/models-and-keys.md#several-keys-for-one-provider), the first one stands
under the name of the provider, where an older KT finds it, and each other one under
`<provider>/keys/<id>`. Their names and order are in `key-lists.json` beside it, and
`key-states.json` holds which of them rest, have nothing left or are not accepted. Neither of
the two holds a key.

On Linux and macOS the files that hold secrets (`api_keys.yaml`,
`codex-auth.json`, `mcp_servers.yaml`, `config.toml` and `auth.db`) are written
readable by their owner only (mode `0600`), and an existing file with wider
access is narrowed when KT next reads it. On Windows they keep the access rules
of the user's profile folder.

The login of the Codex CLI (`~/.codex/auth.json`, or under `CODEX_HOME`) is used
only after you chose it, and KT makes no copy of it. Its refresh token works
once, so KT writes a renewed login back to that file: nothing else in it
changes, its permissions stay, and a login the CLI renewed first is taken
instead. When the file cannot be written, KT does not renew the login and says
so. The logins of the Grok CLI and OpenCode are only read.

---

## See also

- Concepts: [boundaries](../concepts/boundaries.md),
  [composing an agent](../concepts/foundations/composing-an-agent.md),
  [multi-agent overview](../concepts/multi-agent/README.md).
- Guides: [configuration](../guides/configuration.md),
  [creatures](../guides/creatures.md),
  [terrariums](../guides/terrariums.md).
- Reference: [cli](cli.md), [builtins](builtins.md),
  [python](python.md).
