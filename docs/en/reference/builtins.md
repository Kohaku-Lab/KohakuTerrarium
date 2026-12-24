---
title: Built-ins
summary: The bundled tools, sub-agents, triggers, inputs, and outputs, with argument shapes, behaviours, and defaults.
tags:
  - reference
  - builtins
---

# Built-ins

Every built-in tool, sub-agent, input, output, user command, framework
command, LLM provider, and LLM preset shipped with KohakuTerrarium.

For the shape of tools vs sub-agents, read
[concepts/modules/tool](../concepts/modules/tool.md) and
[concepts/modules/sub-agent](../concepts/modules/sub-agent.md).
For task-oriented help, see [guides/creatures](../guides/creatures.md)
and [guides/custom-modules](../guides/custom-modules.md).

## Tools

Built-in tool classes live in
`src/kohakuterrarium/builtins/tools/`. Register them in a creature
config under `tools:` by bare name.

### Shell and scripting

**`bash`**: Run a shell command. Uses `bash` by default on every platform
(Git Bash on Windows). Pass `type="..."` to select another supported shell:
`bash`, `zsh`, `sh`, `fish`, `pwsh`, or `powershell`. Captures stdout and
stderr; of more than 32 KB (about 8,000 tokens) come the beginning, the end and the
file that holds everything (`max_output` sets another size). Direct execution.

- Args: `command` (required), `type` (shell, default `bash`),
  `timeout` (seconds).
- Without `timeout`, a command still running after 60 seconds goes on in the
  background and its result arrives in a later turn; `timeout` ends it instead.
  Nothing moves to the background in a sub-agent, with `background_jobs: false`,
  under an outside agent or in `kt mcp-serve`: there such a command ends after
  60 seconds.
- `run_in_background=true` starts a server or a long command: after about three
  seconds the turn goes on with what it printed so far, its output file and its
  job id. `python` does the same.
- The `bash`, `write`, `edit`, `multi_edit` and `notebook_edit` calls of one answer
  run in the order they are written; the wait takes nothing from a `timeout`, and
  the page and the terminal UI show "waiting for" with the job meanwhile. What runs
  in the background holds back no other call.

**`python`**: Run a Python subprocess in the creature's working directory.
Direct.

- Args: `code` (required), `timeout` (seconds). Without `timeout`, long code
  moves to the background like a shell command, but it takes no turn.

### File operations

**`read`**: Read text, image, or PDF content. Records read-state per
file. Images are returned as `base64` data URLs. PDF support requires
`pymupdf`. Direct.

- Args: `path` (str), `offset` (int, optional), `limit` (int, optional).

**`write`**: Create or overwrite a file. Creates parent directories.
Blocks overwrites unless the file was read first. Direct.

- Args: `path` (required), `content` (required).

**`edit`**: Auto-detects unified-diff (`@@`) or search/replace form.
Refuses binary files. Direct.

- Args: `path` (required), `old`, `new`, `replace_all` (default false), or
  `diff` (a unified diff) instead.

**`multi_edit`**: Apply an ordered list of edits to one file. Atomic
per file. `strict` (default) writes nothing unless every edit applies;
`strict=false` writes the edits before the first failure; `best_effort`
skips failures. Direct.

- Args: `path` (required),
  `edits` (required, a list of `{old, new, replace_all}`),
  `strict` (default true), `best_effort` (needs `strict=false`).

**`glob`**: mtime-sorted glob. Respects `.gitignore`. Early-terminates.
Direct.

- Args: `pattern` (required), `path`, `limit` (default 100),
  `gitignore` (default true).
- Output: paths from the working directory, absolute outside it. `grep` prints
  them the same way. A long list from one deep folder names the folder once
  (`.../ = src/deep/`) and starts each path with `.../`.

**`grep`**: Regex search across files. Supports `ignore_case`. Skips
binaries. Direct.

- Args: `pattern` (required), `path`, `glob` (which files),
  `limit` (default 50), `ignore_case`, `gitignore` (default true).

**`tree`**: Directory listing with YAML-frontmatter summaries for
markdown files. Direct.

- Args: `path`, `depth` (default 3), `limit` (default 100), `hidden`,
  `gitignore` (default true).

**`notebook_read`**: Read Jupyter notebooks (`.ipynb`) as compact markdown
summaries, selected cells, or raw JSON. Direct.

- Args: `path` (required), `cell_id`, `offset`, `limit`,
  `include_outputs` (`none`, `summary` or `all`), `include_metadata`,
  `max_source_chars`, `max_output_chars`.

**`notebook_edit`**: Edit Jupyter notebooks by replacing, inserting, deleting,
or appending cells while preserving notebook metadata. Direct.

- Args: `path` (required), `cell_id`, `new_source`, `cell_type`,
  `edit_mode` (`replace`, `insert` or `delete`), `insert_location`,
  `clear_outputs`, `edits` (several edits at once), `strict`, `best_effort`.

### Web

**`web_fetch`**: Fetch a URL as Markdown. Default `backend: auto` tries
the page itself → an empty browser, when the page shows too little text without one and
a browser is there → Jina → everything in the page, menus included. Select `backend: deepseek`
for the direct DeepSeek Fetch API. `fallback: auto` opts into the extractor chain
only after transient failures. Content is capped at 100000 characters.

- Args: `url`, `max_length` (1–100000).

**`web_search`**: DuckDuckGo by default; optional `codex`, `deepseek_api` (direct
Search), and `deepseek` (legacy Responses, Pro only). Configure a DeepSeek key
with `kt config key set deepseek`. `fallback: duckduckgo` permits fallback only
after transient failures. Search results retain their source URLs; they are not
model-verified citations. Search is independent of the creature's active model.

- Args: `query` (required), `max_results` (legacy alias `limit`),
  `need_content` and `ori_question` (both for `deepseek_api`).
- Direct Search accepts 1–128 query characters and 1–50 results. The optional
  `localization` runtime setting is an IP address.

### Browser

Contributed by the [`browser` plugin](builtin-plugins.md#browser), not listed
under `tools:`: enabling the plugin adds all six, disabling it removes them.
They share one Chromium per creature (and its sub-agents), and page-derived
text comes back inside a `page_content` element marked untrusted. Every tool
except `browser_tabs` takes an optional `tab` (default the active tab). Every
optional argument also accepts an empty value (`""`, `0`, `false`, `[]`)
meaning not given, for models that must fill in every argument. See
[guides/browser](../guides/browser.md).

**`browser_navigate`**: Open a URL, or go back, forward or reload. Returns a
header line (tab id and URL) and the page text with refs; a page longer than
8000 characters shows its open dialogs, the beginning of its main part and its
controls. A PDF shows its text by pages.
A URL the network policy refuses is an error naming the reason.

- Args: `url` (http or https), `action` (`goto` default, `back`, `forward`,
  `reload`; the last three ignore `url`).

**`browser_snapshot`**: The current page as an accessibility tree with element
refs (`e12`; `f1e12` / `f2e12` after the tab loads a new page or inside
frames) on interactive elements, frames, dialogs, tables, rows, articles and
named containers, a frame's origin on its line when it differs from the
page's, hidden text dropped, password and secret
values redacted, capped at the plugin's `snapshot_max_chars`. Starts the
browser when none is running.

- Args: `ref` (one subtree), `depth` (0 = no limit), `query` (matching lines with their
  ancestors, a heading with the part under it), `interactive` (controls only),
  `start` (the line to begin at), `boxes` (element positions in
  viewport pixels).

**`browser_act`**: Run an ordered batch of actions on one tab, stopping at the
first failure. Returns one status line per action and the page delta (lines
added or changed, what is gone, elements marked `(moved)`, navigation, tabs opened with
their text, dialogs, downloads, blocked requests), or the whole page when it
loaded a new one or the delta would hide more than it shows. An action that
led to a blocked page is reported as failed and ends the batch, and so does one
that hangs (60 s by default). A batch has any number of actions and runs for at
most 10 minutes. `click`, `hover`, `drag`, `scroll` and `upload` also take viewport coordinates
(`x` / `y`, `to_x` / `to_y`); a non-empty `ref` wins over them.

- Args: `actions` (list of action objects: `open`, `click`, `type`, `select`, `check`,
  `press`, `hover`, `scroll`, `drag`, `upload`, `wait`, `repeat`, `dialog`), `files`
  (paths the `upload` actions index into).

**`browser_screenshot`**: The viewport, one element or the whole page as an
image in CSS pixels (PNG, or JPEG above about 500 KB, downscaled when still
too big; full pages and elements stop at 8000 px). The image reaches the model with native tool calling; text tool formats
pass on the text line only. Starts the browser when none is running.

- Args: `ref` (wins over `full_page`), `full_page`, `path` (also write the
  image to that file; the sandbox checks it as a file write).

**`browser_tabs`**: List, open, select or close tabs, or close the browser (the
next call starts a fresh one). `list` never starts the browser; `new` with a
`url` opens that page, as `browser_navigate` does. At most 20 tabs; `new`
beyond that is refused.

- Args: `action` (`list` default, `new`, `select`, `close`, `close_browser`),
  `tab` (for `select` / `close`), `url` (for `new`).

**`browser_eval`**: Run a JavaScript expression or function in the page,
optionally receiving one element, and return its JSON result (cut at 10000
characters; `path` writes all of it to a file). The script runs with the page's privileges: it sees what the
page holds, typed secrets included, can change the page and can send requests
through the browser's proxy. To run the plugin without it, turn the tool off
(`/module disable browser_eval`).

- Args: `expression`, `ref`, `path`.


### Provider-native media

**`image_gen`**: Generate or edit an image with the Codex subscription's
Images endpoints (`gpt-image-2.6-sunburst` by default, configurable via the `model` tool option; needs `kt login codex`). Auto-injected for
Codex-backed creatures unless opted out with `disable_provider_tools:
[image_gen]`, and usable on any model when listed under `tools:`. It is an
ordinary tool: the result carries the image and the session store persists
the generated file into the session artifacts dir.

- Args: `prompt`; `transparent_background`; for edits either
  `referenced_image_paths` (up to 5 local files) or
  `num_last_images_to_include` (1-5 recent conversation images); `gif`
  (`frame_count`, `frame_duration_ms`) when the tool option `gif: true` is set.
- Size, quality and the still-image format are chosen by the backend.
- A Codex backend with its own `base_url` / `api_key` (a private or enterprise
  deployment) receives the requests at `{base_url}/images/generations` and
  `/images/edits` with that key; it must serve those Codex Images endpoints.

### Canvas

**`canvas`**: Make, change and read pearls: pages (HTML that runs), Markdown
documents, code and images on the canvas beside the chat, with versions kept in
the session. `show_app` and `canvas_image` are its former names and still work
in configs and calls. The `ui.apps` plugin offers it while the web UI is
attached; under `tools:` it is there in every client. When a newer version exists,
edits elsewhere in the text are applied to it; a conflict changes nothing and
returns that version. See [Chat widgets](../guides/chat-widgets.md#the-canvas-canvas).

- Args: `action` (make, edit, read); `kind`, `title`, `content` or `path`;
  `pearl`, `version`, `edits`; for a page `data`, `surface`, `wait_for`,
  `timeout_s`.

### Interactive and memory

**`ask`**: Ask the user: a question, a choice, or finished work for their yes. The
user presses a button or answers in their own words. With `wait` the answer is the
result; otherwise the call returns an id and the answer comes as a message.
`ask_user` is its former name and still works in configs and calls; `show_card` in a
config is left out. See [Proposals](../guides/proposals.md).

- Args: `title`, `text`, `show`, `options`, `wait`, `yes`, `then`, `ran`, `undo`,
  `until`, `id`, `close`.

**`memory`**: The creature's memory: named notes that return word for word
after older messages are summarized. Every creature has it unless its config
says `memory: false`. `scratchpad` is its former name; a config that lists it
gets the former tool (`action` `get` | `set` | `delete` | `list`, `key`,
`value`) on the same notes.

- Args: `action` (`write` | `edit` | `read` | `delete`), `name`, `content`,
  `old` (for `edit`: the text to replace), `where` (`session` | `team` | `kept`).
- A kept note is there in later sessions too; `memory.folder` in the config
  says in which. A team note is shared by all creatures of the graph; the place
  is offered while there is more than one. Without `where` a note is looked for in
  the session, then the team, then the kept ones, and a new one belongs to the
  session.
- Keys in a known format are masked when a note is saved.

**`search_history`**: Search what the session said and did before. Each hit
comes with the events around it; tool events are one line each.
`search_memory` is its former name and still works in configs and calls.

- Args: `query` or `anchor`; filters `types`, `tool`, `rounds`, `agent`;
  `before` / `after` (default 1, with an anchor 3), `full`, `offset`,
  `scope` (`selected` or `raw`), `mode` (`auto`, `fts`, `semantic` or
  `hybrid`), `k` (default 5).

### Communication

**`send_message`**: Emit a message to a channel. Resolves creature-
local channels first, then the environment's shared channels. Direct.

- Args: `channel` (required), `message` (required), `reply_to`.

### Introspection

**`info`**: Load on-demand documentation for any tool or sub-agent.
Delegates to skill manifests under
`src/kohakuterrarium/builtin_skills/` and per-agent overrides. Direct.

- Args: `name` (required, a tool or sub-agent name).

**`skill`**: Browse, search, or load a procedural skill. Omit `name` to browse
or pass `query` to search model-discoverable names and descriptions without
loading bodies; pass `name` with optional `arguments` to invoke. Direct.

- Args: `name`, `arguments`, `query`, `offset` (default 0), `limit` (default 10,
  maximum 50).

**`stop_task`**: Cancel a running background job by id. It answers once the job has
ended, and nothing more comes from that job. `delete_trigger` removes a trigger.
Direct.

- Args: `job_id` (required, from the call that started it).

### Setup-able triggers (exposed as tools via `type: trigger`)

Each universal trigger class is wrapped as its own tool via
`modules/trigger/callable.py:CallableTriggerTool`. A creature opts in by
listing the trigger's `setup_tool_name` under `tools:` with
`type: trigger`. The tool's description is prefixed with
`**Trigger**: ` so the LLM knows calling it installs a long-lived
side-effect. All three return immediately with the installed trigger
id; the trigger itself runs in the background.

**`add_timer`** (wraps `TimerTrigger`): Install a periodic timer.

- Args: `interval` (seconds, required), `prompt` (required), `immediate` (bool, default false).

**`watch_channel`** (wraps `ChannelTrigger`): Listen on a named channel.

- Args: `channel_name` (required), `prompt` (optional, supports `{content}`), `filter_sender` (optional).
- The agent's own name is auto-set as `ignore_sender` to prevent self-triggering.

**`add_schedule`** (wraps `SchedulerTrigger`): Clock-aligned schedule.

- Args: `prompt` (required); exactly one of `every_minutes`, `daily_at` (HH:MM), `hourly_at` (0-59). A time that the computer slept through comes once when it wakes.

### Group tools

These inspect or change the [graph](../concepts/glossary.md#graph) the caller
belongs to. Every creature of a terrarium has them, and uses the changing ones
on its own team: itself, the creatures it spawned, and the ones they spawned. A
[privileged node](../concepts/glossary.md#privileged-node) uses them on the
whole graph, except on other privileged nodes. The full rules are in
[privileged node](../concepts/multi-agent/privileged-node.md#who-may-do-what).
They reach members on other machines too. While a machine is away its members can
be removed, stopped, paused and killed and its channels removed, which it does when it
is back; until then starting or resuming a member takes that back. Nothing else is
changed there.

- **`send_channel`**: Broadcast a message to a channel the caller is
  wired to send on. A privileged creature sends on every channel of its group,
  also one that only creatures on another machine use.
  Args: `channel` (required), `message` (required), `reply_to`, `metadata`.
- **`group_send`**: Message one creature directly, bypassing channels: the
  caller's creator, its own team or a privileged node, also on another
  machine. While that machine is away the message waits (`held_for`).
  Args: `to` (required), `message` (required).
- **`group_status`**: The members (status, who spawned them, how many
  may live below), channels (listeners, senders, who made them, closed), output wires,
  room left to spawn, and the creatures that can be spawned. Lists the members
  on every machine, and since when a machine is away.
  Args: `include_history`, `history_limit`, `include_spawnable`.
- **`group_add_node`**: Spawn a creature as the caller's child, with an
  optional first task. Absent when the caller may have nobody below it.
  `group_spawn_child` in a config names the same tool.
  Args: `config_path` (required; path or `@pkg/creatures/<name>`), `name`,
  `task`, `channels`, `spawn_limit`, `llm`, `pwd`, and `machine` where a host
  connects several: the child runs there, with its folder sent along.
- **`group_remove_node`**: Remove a creature. Its children and channels go to
  its creator unless `subtree` is true. A change that cuts the graph in two is
  left to privileged nodes; it then
  [splits](../concepts/glossary.md#auto-split--auto-merge).
  Args: `creature_id` (required), `subtree`.
- **`group_control_node`**: Change whether a creature works, without removing
  it. `pause` lets its turn finish and holds the next ones, `resume` releases
  it; `stop` cancels its work, `start` brings it back; `kill` stops one that
  hangs and shows it as killed.
  Args: `creature_id` (required), `action` (required: `pause`, `resume`,
  `stop`, `start` or `kill`).
- **`group_channel`**: Create, change or delete channels, join or leave them, read their earlier messages.
  Args: `action` (required: `create`, `update`, `delete`, `wire` or `unwire`),
  `channel` (required), `description`, `closed`, `creature_id`,
  `creature_ids`, `direction` (`send`, `listen` or `both`).
- **`group_wire`**: Add or remove an output wire.
  Args: `action` (required: `add` or `remove`), `from` (default: the caller),
  `to`, `edge_id` (for `remove`), `with_content`, `prompt`, `prompt_format`,
  `allow_self_trigger`.

---

## Sub-agents

Shipped sub-agent configs under
`src/kohakuterrarium/builtins/subagents/`. Reference them in a creature
config under `subagents:` by name.

The task helpers `explore` and `critic` use inspection-only tools and the `budget`
plugin for a reminder to finish every 12 model calls and every 40 tool calls; nothing
stops them. Neither opts into automatic compaction.
The default-on `fork` uses the same reminders and tools but starts from a detached
parent context snapshot and inherits the model through an isolated provider.
Providers unable to return a distinct instance from `fork()` are rejected, not
shared. `fork_enabled: false` disables context forks and `/btw`; an explicit
`subagents:` entry named `fork` overrides the default when enabled.
For `explore` and `critic`, the parent still supplies context and diffs; graph
creatures own substantial work.
Service presets retain their existing `auto-compact` opt-in and `40/60` turn,
`75/100` tool-call budgets.

Removed builtins `worker`, `plan`, `research`, `coordinator`, and `response` are
warned about and skipped in older configs, even under strict startup. Update
kt-biome or the config; custom sub-agents remain supported.

| Name | Tools | Purpose |
|---|---|---|
| `explore` | `glob`, `grep`, `read`, `tree` | Bounded workspace questions with evidence. |
| `critic` | `read`, `glob`, `grep`, `tree` | Bounded independent review, no fixes or test suites. |
| `fork` | `read`, `glob`, `grep`, `tree` | Bounded side task with a snapshot of parent context; default-on. No writes, shell, graph coordination, or recursive delegation. |
| `memory_read` | `tree`, `read`, `grep` over the memory folder | Recall facts from the files in the memory folder (`memory.path`). |
| `memory_write` | `tree`, `read`, `write` | Write facts into those files. |
| `summarize` | (no tools) | Condense conversation for handoff or reset. |

---

## Inputs

Shipped input modules under `src/kohakuterrarium/builtins/inputs/`.

**`cli`**: Stdin prompt. Options: `prompt`, `exit_commands`.

**`cli_nonblocking`**: Same surface as `cli` but returns control to
the event loop between keystrokes (useful when triggers fire during
input). Slash commands are not read. Options: `prompt`, `exit_commands`,
`timeout` (seconds between two looks at the keyboard, default `0.1`).

**`none`**: No input. For trigger-only agents.

Audio/ASR implementations are not built-ins. The conversational example ships
opt-in `ASRModule`/Whisper custom input files under
`examples/agent-apps/conversational/custom/`; load them with `type: custom`.

Two further input types are resolved dynamically:

- `tui`: mounted by the Textual app when running under TUI mode.
- `custom` / `package`: loaded via `module` + `class` fields.

---

## Outputs

Shipped output modules under `src/kohakuterrarium/builtins/outputs/`.

**`stdout`**: Print to stdout. Options:
`prefix`, `suffix`, `stream_suffix`, `flush_on_stream`.

**`stdout_prefixed`**: `stdout` with a per-line prefix, useful for
tagging side outputs.

**`console_tts`**: Console-only TTS shim that prints the synthesized
text character-by-character with a configurable `char_delay`. Intended
for demos and testing; there is no audio backend.

**`dummy_tts`**: Silent TTS that fires the usual TTS lifecycle
events without any output. Useful in tests.

Additional routed types:

- `tui`: renders into the Textual TUI widget tree.
- `custom` / `package`: loaded via `module` + `class`.

There is no plain `tts` registry key. Real TTS backends (Fish, Edge,
OpenAI, etc.) are shipped as custom/package outputs that subclass
`TTSModule`.

---

## User commands

Slash commands, in `src/kohakuterrarium/builtins/user_commands/`. They act on the
creature you are talking to. Plugins and packages add more, such as
[`/goal`](../guides/goal.md); [ktui](../guides/ktui.md#commands) has some of its own.

They answer in the language of the web page, or in a terminal in that of the computer:
English, Traditional and Simplified Chinese, Japanese, German or Korean. What `LC_ALL`,
`LC_MESSAGES` or `LANG` says comes first, then the display language of Windows or macOS,
and if that is none of the six, the language of the region; else it is English.
`LC_ALL=en_US.UTF-8` gives English answers.

| Command | Aliases | Purpose |
|---|---|---|
| `/help` | `/h`, `/?` | List commands. |
| `/status` | `/info` | Model, message count, tools, jobs, compact state. |
| `/model [name]` | `/llm` | Show the current model or switch. Accepts `provider/name[@variations]`. |
| `/settings` | `/config` | Open the settings: keys, providers, models, MCP servers. |
| `/clear` | | Clear the conversation. The session log keeps the history. |
| `/compact` | | Compact the context now. |
| `/regen` | `/regenerate`, `/retry` | Answer the last turn again, as a new branch. |
| `/unsent [send\|drop] [number]` | | List the messages that were not sent, send them or drop them. Without a number it is all of them. |
| `/edit <message_index> <new content>` | | Edit a past user message and run again from there, as a new branch. |
| `/branch [<turn> <branch_id>\|latest]` | `/br` | List the branches of a turn or choose one. New messages and a resumed session go on from the chosen branch. |
| `/fork [event_id] [--name name]` | | Copy the session into a new `.kohakutr` file. The current one does not change. |
| `/btw <question>` | | Ask a side question with the context of the conversation. Neither question nor answer enters it. |
| `/btw --continue\|--open\|--stop <job_id>` | | Go on with a side question (`--continue <job_id> <question>`), show it again, or stop it. |
| `/memory [name]` | `/scratchpad`, `/pad` | Show or change the memory: `set <name> <text>`, `share <name>`, `keep <name>`, `delete <name>`, `clear`. |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | List plugins or switch them. |
| `/module [list\|enable\|disable\|set\|edit\|reset] [name]` | `/modules`, `/mod` | Plugins and tools with their options: list, switch, change. |
| `/tool_options [tool] [option=value]` | `/tool-options`, `/tooloptions` | Show or change the options of tools the provider runs, for this session. `--reset` clears them. |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | List procedural skills or switch them. |
| `/<skill-name> [args]` | | Run an enabled procedural skill, when no command has the same name. |
| `/system_prompt` | `/sysprompt`, `/system-prompt` | Show the system prompt as the model gets it. |
| `/triggers` | `/trigger` | List the active triggers. |
| `/workspace [path]` | `/pwd`, `/cwd` | Show the working directory or switch it. |
| `/env [filter]` | `/environment` | List environment variables. Values that look like credentials are hidden. |
| `/repair-images` | | List images of the history that are missing, and replace them after you confirm. |
| `/jobs` | | List the running jobs of the creature. |
| `/channels` | | List the channels the creature is on. |
| `/drives [list\|show\|create\|pause\|resume\|wake\|cancel\|progress]` | | List [Drives](../guides/programmatic-drive.md) and change them. |
| `/spawn <recipe>` | | Start another creature from a config. For privileged creatures. |
| `/start [name]` | | Start a stopped creature. |
| `/stop [name]` | | Stop the creature, or the named one. |
| `/exit` | `/quit`, `/q` | Leave. |

---

## Framework commands

Inline directives the LLM can emit instead of a tool call. They talk
to the framework directly (no tool round-trip). Defined under
`src/kohakuterrarium/commands/`.

Framework commands use the **same syntax family** as tool calls: they exist with a text `tool_format` (bracket / XML); a `native` creature uses the tools `info` and `skill`. In the bracket form, with bare-identifier placeholders:

- `[/info]tool_or_subagent[info/]`: Load a tool's, sub-agent's, or procedural skill's documentation on demand.
- `[/read_job]job_id[read_job/]`: Read output from a background job. Supports `--lines N` and `--offset M` in the body.
- `[/jobs][jobs/]`: List running jobs with IDs.
- `[/wait]job_id[wait/]`: Block the current turn until a background job finishes.
- `[/skill]skill_name [args][skill/]`: Return a procedural skill body to the model for explicit invocation.

Command names share a namespace with tool names; the command for reading job output is called `read_job` to avoid colliding with the `read` file-reader tool. Defined under `src/kohakuterrarium/commands/`.

---

## LLM providers

Built-in provider types (backends):

| Provider | Backend type | Transport | Notes |
|---|---|---|---|
| `codex` | `codex` | OpenAI Responses API | Routed via `CodexOAuthProvider`. No `base_url` → ChatGPT-subscription OAuth (`kt login codex`); with a `base_url` → API-key auth against a custom OpenAI-Responses endpoint (no OAuth). Ships provider-native tools such as `image_gen`. |
| `openai` | `openai` | OpenAI `/chat/completions` | API-key auth (`OPENAI_API_KEY`). |
| `openrouter` | `openai` | OpenAI-compat against OpenRouter | API-key auth (`OPENROUTER_API_KEY`); unified `reasoning` param. |
| `anthropic` | `anthropic` | Anthropic-compatible Messages API | API-key auth (`ANTHROPIC_API_KEY`). Uses the official `anthropic` SDK. Claude-specific knobs go through `extra_body` (`thinking.*`, `output_config.*`). Prompt-caching markers are auto-applied unless disabled. |
| `gemini` | `openai` | Google's OpenAI-compat endpoint | API-key auth (`GEMINI_API_KEY`). |
| `mimo` | `openai` | Xiaomi MiMo | `kt login mimo`. |
| `kimi-code` | `anthropic` | Kimi Code Anthropic-compatible endpoint | API-key auth (`KIMI_CODE_API_KEY`). |
| `glm-coding` | `anthropic` | GLM Coding Plan Anthropic-compatible endpoint | API-key auth (`GLM_CODING_API_KEY`) with Bearer-token wiring. |

Canonical backend types are `openai`, `anthropic`, and `codex`. Legacy
`codex-oauth` backend type values are silently migrated on read (see
[configuration reference](configuration.md#llm-profiles-kohakuterrariumllm_profilesyaml)).

## LLM presets

Shipped in `src/kohakuterrarium/llm/presets/catalog.py`. Use them as `llm:` or
`--llm` values.

Naming convention (post-2026-04 refactor):

- Direct / native-API variants are the primary name
  (`claude-opus-4.7`, `gemini-4-argon`, `mimo-v2-pro`).
- OpenRouter-routed variants use the `-or` suffix
  (`claude-opus-4.7-or`).
- OpenAI model names without a route suffix can select **Codex OAuth**
  (for example, `gpt-6-sol`). Use `-api` for the direct OpenAI API and
  `-or` for OpenRouter, or specify the provider explicitly.
- Legacy names (`claude-opus-4.6-direct`, `or-gpt-5.4`,
  `mimo-v2-pro-direct`, …) survive as aliases so existing configs keep
  working.

### OpenAI via Codex OAuth

- `gpt-6-astra` (`gpt6`), `gpt-6-sol`, and other `gpt-6` variants
- `gpt-5.6-sol` (`gpt56`) and other `gpt-5.6` variants

### OpenAI Direct API (`-api` suffix)

- `gpt-5.4-api` (legacy alias: `gpt-5.4-direct`)
- `gpt-5.4-mini-api` (`gpt-5.4-mini-direct`)
- `gpt-5.4-nano-api` (`gpt-5.4-nano-direct`)
- `gpt-5.5-api`

### OpenAI via OpenRouter (`-or` suffix)

- `gpt-5.5-or` (aliases include `gpt-5.4-or` and `or-gpt-5.4`)
- `gpt-6-luna-or` (aliases include `gpt-5.4-mini-or`, `gpt-5.4-nano-or`, and their `or-` forms)

### Anthropic Claude Direct (no suffix: primary)

Routed through the native Anthropic-compatible Messages API. Effort via
`extra_body.output_config.effort`.

- `claude-fable-5.2` (aliases: `claude-fable`, `fable`)
- `claude-fable-5.1`
- `claude-fable-5`
- `claude-opus-5.6` (aliases: `claude-opus`, `opus`)
- `claude-opus-5.5`
- `claude-opus-5`
- `claude-opus-4.8` (legacy: `claude-opus-4.6`, `claude-opus-4.6-direct`)
- `claude-opus-4.7`
- `claude-sonnet-5.6` (aliases: `claude`, `claude-sonnet`, `sonnet`; the
  implicit default for Anthropic)
- `claude-sonnet-5.5`
- `claude-sonnet-5` (legacy: `claude-sonnet-4.6`, `claude-sonnet-4.6-direct`)
- `claude-haiku-5.5` (aliases: `claude-haiku`, `haiku`)
- `claude-haiku-4.5` (legacy: `claude-haiku-4.5-direct`)

The short names follow the newest release of their family. A creature config,
`--llm` value or `default_model` that says `opus` runs the model the installed
version of KT maps it to. A session whose model was picked while it ran keeps
that exact model. To stay on one model, name it: `anthropic/claude-opus-5.5`.

`claude-opus-5.6` needs 30-day data retention on the Anthropic organization or
workspace. Organizations with standard retention already have it. With zero data
retention the API answers "your organization or workspace must have data retention
enabled", unless Anthropic made the organization eligible. Use
`anthropic/claude-opus-5.5` there; it and `claude-sonnet-5.6` have no such
requirement.

### Anthropic Claude via OpenRouter (`-or` suffix)

- `claude-fable-5.2-or`
- `claude-fable-5.1-or`
- `claude-fable-5-or`
- `claude-opus-5.6-or`
- `claude-opus-5.5-or`
- `claude-opus-5-or`
- `claude-opus-4.8-or` (legacy: `claude-opus-4.6-or`)
- `claude-opus-4.7-or`
- `claude-sonnet-5.6-or`
- `claude-sonnet-5.5-or`
- `claude-sonnet-5-or` (legacy: `claude-sonnet-4.6-or`)
- `claude-haiku-5.5-or`
- `claude-haiku-4.5-or`

### Google Gemini Direct (OpenAI-compat)

- `gemini-4-carbon` (`gemini-pro`; implicit Gemini default)
- `gemini-4-argon` (`gemini`)
- `gemini-3.8-flash` (`gemini-flash`)
- `gemini-3.5-flash-lite` (`gemini-lite`)

### Google Gemini via OpenRouter (`-or` suffix)

- `gemini-4-argon-or`
- `gemini-3.8-flash-or`
- `gemini-3.5-flash-lite-or`
- `nano-banana` (Nano Banana 2.1 image-generation model, OpenRouter)

### Deprecated presets

Deprecated presets can still resolve to their successor on the same provider, with a
logged warning: `gemini-3.1-pro` → `gemini-4-argon`, `gemini-3.5-flash` →
`gemini-3.8-flash`, `gemini-3.1-flash-lite` → `gemini-3.5-flash-lite` (on
`gemini` and `openrouter`, including the `-direct` / `-or` names).
Deleted presets are unknown on their former routes. A user preset with the
same name takes precedence.

### Google Gemma (OpenRouter)

- `gemma-4-31b` (aliases: `gemma`, `gemma-4`)
- `gemma-4-26b`

### Qwen (OpenRouter)

- `qwen3.5-plus` (`qwen`)
- `qwen3.5-flash`
- `qwen3.5-397b`
- `qwen3.5-27b`
- `qwen3-coder` (`qwen-coder`)
- `qwen3-coder-plus`

### Moonshot Kimi (OpenRouter)

- `kimi-k2.5` (`kimi`)
- `kimi-k2-thinking`

### Moonshot Kimi Code Direct (Anthropic-compatible)

- `kimi-for-coding` (`kimi-code`)

### MiniMax (OpenRouter)

- `minimax-m2.7` (`minimax`)
- `minimax-m2.5`

### Xiaomi MiMo Direct (no suffix: primary)

- `mimo/mimo-v2.6-pro` (`mimo`)
- `mimo/mimo-v2.6-flash`
- `mimo-v2-pro` (legacy alias: `mimo-v2-pro-direct`)
- `mimo-v2-flash` (legacy alias: `mimo-v2-flash-direct`)

### Xiaomi MiMo via OpenRouter (`-or` suffix)

- `mimo-v2.6-pro-or` (implicit OpenRouter default)
- `mimo-v2-pro-or`
- `mimo-v2-flash-or`

### GLM (Z.ai, OpenRouter)

- `glm-5`
- `glm-5-turbo` (alias: `glm`)

### GLM Coding Plan Direct (Anthropic-compatible)

- `glm-5.3` (`glm-code`, `glm-coding`)
- `glm-5.1`
- `glm-5-turbo`
- `glm-4.7`
- `glm-4.5-air`

### xAI Grok (subscription)

Reuse a local Grok CLI subscription login with the `grok-subscription` backend:

- `grok-subscription/grok-4.7-subscription` → `grok-4.7`
- `grok-subscription/grok-4.7-build-fast-subscription` → `grok-4.7-build-fast`
- `grok-subscription/grok-4.6-subscription` → `grok-4.6`
- `grok-subscription/grok-4.5-subscription` → `grok-4.5`

These presets use a 500,000-token context limit and a 65,536-token output
limit. Model access depends on the subscription account. Fast uses the
subscription's Fast model ID; it does not select an OpenRouter or API-key
provider. Adding these presets does not change an existing default model.

### xAI Grok (OpenRouter)

- `grok-4` (`grok`)
- `grok-4.20`
- `grok-4.20-multi`
- `grok-4-fast` (`grok-fast`)
- `grok-4.1-fast`
- `grok-code-fast` (`grok-code`)
- `grok-3`
- `grok-3-mini`

### Mistral (OpenRouter)

- `mistral-large-3` (aliases: `mistral`, `mistral-large`)
- `mistral-medium-3.1` (`mistral-medium`)
- `mistral-medium-3`
- `mistral-small-4` (`mistral-small`)
- `mistral-small-3.2`
- `magistral-medium` (`magistral`)
- `magistral-small`
- `codestral`
- `devstral-medium`
- `devstral-small`
- `pixtral-large`
- `ministral-3-14b` (`ministral`)
- `ministral-3-8b`

Preset token windows (`max_context` / `max_output`) are set per preset;
see `src/kohakuterrarium/llm/presets/catalog.py` for the exact values, or
`kt config llm show <name>`. `controller.max_tokens` overrides
`max_output`; to adjust the compaction window, set `compact.max_tokens`.

Built-in preset merging also picks up `llm_presets` contributed by
installed packages; see
[Package manifest in configuration.md](configuration.md#package-manifest-kohakuyaml).

## Variation groups

A variation group lets one preset expose multiple knobs without
duplicating the entry. Select with the `preset@group=option` shorthand
in `llm:` / `--llm`, or via `controller.variation_selections`; see
[Variation selector in the configuration reference](configuration.md#variation-selector).

Presets not listed here have no variation group; their defaults are
fixed.

### OpenAI: Codex OAuth

| Preset | Group | Options |
|---|---|---|
| `gpt-6-sol` | `reasoning` | `low`, `medium`, `high`, `xhigh`, `max` |
| `gpt-6-sol` | `speed` | `normal`, `fast` (maps to `service_tier: priority`) |

### OpenAI: Direct API (`-api` suffix)

Patches `extra_body.reasoning.effort`.

| Preset | Group | Options |
|---|---|---|
| `gpt-5.4-api`, `gpt-5.4-mini-api`, `gpt-5.4-nano-api`, `gpt-5.5-api` | `reasoning` | `none`, `low`, `medium`, `high`, `xhigh` |

### OpenAI: OpenRouter (`-or` suffix)

Patches `extra_body.reasoning.effort` via OpenRouter's unified param.

| Preset | Group | Options |
|---|---|---|
| `gpt-5.5-or` | `reasoning` | `minimal`, `low`, `medium`, `high`, `xhigh` |

### Anthropic: Direct

Patches `extra_body.output_config.effort` via the compat layer.

| Preset | Group | Options |
|---|---|---|
| All direct Claude presets except `claude-haiku-4.5` | `reasoning` | `low`, `medium`, `high`, `xhigh`, `max` |
| All direct Claude presets | `cache` | `5m`, `1h` |

`claude-opus-5.6` and `claude-sonnet-5.6` run at effort `medium` unless a level is
selected; `claude-sonnet-5.5` runs at `high`.

Haiku 4.5 uses the older extended-thinking (`budget_tokens`) and has
no `reasoning` group.

### Anthropic: OpenRouter (`-or` suffix)

Patches `extra_body.reasoning.effort`.

| Preset | Group | Options |
|---|---|---|
| `claude-fable-5.2-or`, `claude-fable-5.1-or`, `claude-opus-5.6-or`, `claude-opus-5.5-or`, `claude-opus-5-or`, `claude-sonnet-5.6-or`, `claude-sonnet-5.5-or` | `reasoning` | `low`, `medium`, `high`, `xhigh`, `max` |
| `claude-fable-5-or`, `claude-opus-4.8-or`, `claude-opus-4.7-or`, `claude-sonnet-5-or` | `reasoning` | `minimal`, `low`, `medium`, `high`, `xhigh` |
| `claude-haiku-5.5-or` | `reasoning` | `off`, `low`, `medium`, `high`, `xhigh`, `max` |
| `claude-haiku-4.5-or` | `reasoning` | `off`, `low`, `medium`, `high` |

### Google Gemini: Direct

Patches `extra_body.extra_body.google.thinking_config.thinking_level`: the
Gemini OpenAI-compat endpoint reads `google` only inside a body-level
`extra_body` object.

| Preset | Group | Options |
|---|---|---|
| `gemini-4-argon` (default `high`), `gemini-3.8-flash` (default `high`) | `thinking` | `low`, `medium`, `high` |
| `gemini-3.5-flash-lite` (default `medium`) | `thinking` | `minimal`, `low`, `medium`, `high` |

### Google Gemini: OpenRouter

| Preset | Group | Options |
|---|---|---|
| `gemini-4-argon-or`, `gemini-3.8-flash-or` | `reasoning` | `low`, `medium`, `high` |
| `gemini-3.5-flash-lite-or` | `reasoning` | `minimal`, `low`, `medium`, `high` |

### Gemma / Qwen / Kimi / MiMo / GLM: OpenRouter

Share the same OpenRouter unified reasoning group (unless noted).

| Preset | Group | Options |
|---|---|---|
| `gemma-4-31b`, `gemma-4-26b` | `reasoning` | `minimal`, `low`, `medium`, `high` |
| `qwen3.5-plus`, `qwen3.5-flash`, `qwen3.5-397b`, `qwen3.5-27b`, `qwen3-coder`, `qwen3-coder-plus` | `reasoning` | `minimal`, `low`, `medium`, `high` |
| `kimi-k2.5` | `reasoning` | `minimal`, `low`, `medium`, `high` |
| `mimo-v2-pro`, `mimo-v2-flash`, `mimo-v2-pro-or`, `mimo-v2-flash-or` | `reasoning` | `minimal`, `low`, `medium`, `high` |
| `glm-5`, `glm-5-turbo` | `reasoning` | `minimal`, `low`, `medium`, `high` |

`kimi-k2-thinking` has always-on thinking and no variation group.

### Mistral: OpenRouter

| Preset | Group | Options |
|---|---|---|
| `mistral-small-4` | `reasoning` | `none`, `high` |

Other Mistral presets (`mistral-large-3`, `mistral-medium-*`,
`mistral-small-3.2`, `codestral`, `devstral-*`, `pixtral-large`,
`ministral-*`) are not reasoning models. `magistral-medium` and
`magistral-small` have always-on reasoning and no variation group.

### Grok / MiniMax: OpenRouter

Grok 4.x (`grok-4`, `grok-4.20`, `grok-4.20-multi`, `grok-4-fast`,
`grok-4.1-fast`, `grok-code-fast`) has mandatory non-configurable
reasoning. `grok-3` / `grok-3-mini` are legacy non-reasoning models.
`minimax-m2.7` / `minimax-m2.5` have mandatory reasoning. None expose
a variation group.

---

## Prompt sections

`prompt/aggregator.py` composes the system prompt from gated framework
sections: the creature's base prompt, `## Available Functions` and
`## Function Documentation` (text tool formats or `full` doc mode),
`## Tool guidance`, plugin contributions, `## Skills`, the group blocks
(only for creatures in a graph), and the execution model. A section whose
subject does not exist is not emitted.

Plugins add prose by overriding `get_prompt_content(context)` on a
`BasePlugin` subclass registered through the `plugins` field of a creature
config. See [plugin-hooks.md](plugin-hooks.md) for the hooks. Tools
contribute one-line or short paragraph guidance into the aggregated
`## Tool guidance` section through `prompt_contribution()`.

---

## Compose algebra

Operator precedence: `* > | > & > >>`.

| Operator | Meaning |
|---|---|
| `a >> b` | Sequence (auto-flatten). `>> {key: fn}` forms a Router. |
| `a & b` | Product (`asyncio.gather`; broadcast input). |
| `a \| b` | Fallback (catch exception, try next). |
| `a * N` | Retry (N additional attempts). |

Factories: `Pure`, `Sequence`, `Product`, `Fallback`, `Retry`,
`Router`, `Iterator`. Wrapping helpers: `agent(config_path)` for
persistent agents, `factory(config)` for ephemeral per-call agents.

Runnable methods: `.map(f)` (post-transform output),
`.contramap(f)` (pre-transform input),
`.fails_when(pred)` (raise on a predicate).

---

## MCP surface

Built-in MCP meta-tools. A creature with MCP servers gets `mcp_list` and `mcp_call` by itself, and the resource tools when a server has resources; list the last two under `tools:`:

- `mcp_list`: bounded server overview, per-server tool summaries, keyword search, or one tool's parameters and server instructions.
- `mcp_call`: invoke a tool on a specific server.
- `mcp_list_resources`: list the resources and resource templates of one server.
- `mcp_read_resource`: read one resource by URI on the server's open session.
- `mcp_connect`: connect to a server declared in config.
- `mcp_disconnect`: tear down a connection.

Server summaries are surfaced in the system prompt under
`## Available MCP Tools` (bounded by default via `mcp_tool_listing: compact`;
`full` restores the legacy complete listing). Transports: `stdio`
(subprocess), `streamable_http` (modern HTTP MCP), and legacy `http`/`sse`
SSE endpoints.

Python surface: `MCPServerConfig`, `MCPClientManager` in
`kohakuterrarium.mcp`.

---

## Extensions

A package's `kohaku.yaml` may contribute `creatures`, `terrariums`,
`tools`, `plugins`, `io`, `triggers`, `skills`, `commands`,
`user_commands`, `prompts`, `framework_hints`, `llm_presets`, and
`python_dependencies`. `kt extension list` inventories them. Python modules
resolve by `module:class` refs; configs resolve via `@pkg/path`. See
[Package manifest in configuration.md](configuration.md#package-manifest-kohakuyaml).

---

## See also

- Concepts: [tool](../concepts/modules/tool.md),
  [sub-agent](../concepts/modules/sub-agent.md),
  [channel](../concepts/modules/channel.md),
  [patterns](../concepts/patterns.md).
- Guides: [creatures](../guides/creatures.md),
  [custom modules](../guides/custom-modules.md),
  [plugins](../guides/plugins.md).
- Reference: [configuration](configuration.md),
  [plugin-hooks](plugin-hooks.md), [python](python.md), [cli](cli.md).
