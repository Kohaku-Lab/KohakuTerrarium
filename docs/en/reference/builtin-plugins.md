---
title: Built-in plugins
summary: Reference for the runtime plugins shipped with the framework. Sandbox, todo, budget, repeat_guard, permgate, compact.auto, ui.apps, ui.view, browser.
tags:
  - reference
  - plugins
  - builtin
---

# Built-in plugins

These runtime plugins ship with KohakuTerrarium. None of them are
privileged in the framework; they use the same hooks user plugins
do. They are auto-discovered at agent start; configs activate them
under `plugins:` like any other plugin.

For the framework / plugin boundary lesson and a worked walkthrough
of the sandbox plugin, see
[the worked example in guides/plugins](../guides/plugins.md#worked-example-why-sandbox-is-a-plugin-not-a-framework-feature).

| Name | Priority | Hooks | Implements |
|---|---|---|---|
| [`sandbox`](#sandbox) | 1 | `pre_tool_execute`, `runtime_services`, `on_load` | Filesystem / network / subprocess capability gating. |
| [`todo`](#todo) | 2 | `contribute_tools`, `pre_llm_call`, `pre_tool_execute`, `on_load`, `on_disable` | Per-creature to-do list with automatic reminders. Off by default. |
| [`budget`](#budget) | 5 | `pre_llm_call`, `post_llm_call`, `pre_tool_execute`, `pre_subagent_run`, `get_prompt_content` | Turn / tool-call / walltime budget accounting. |
| [`repeat_guard`](#repeat_guard) | 10 | `pre_tool_execute`, `post_tool_execute`, `on_event` | Blocks a tool call that keeps failing the same way. |
| [`compact.auto`](#compactauto) | 30 | `post_llm_call`, `on_load` | Trigger eager context compaction after high-token LLM calls. |
| [`permgate`](#permgate) | 100 | `pre_tool_execute`, `on_load` | Interactive user approval for tool calls. |
| [`ui.apps`](#uiapps) | 50 | `contribute_tools`, `presentation_contribution` | Adds `show_app`: model-written HTML apps in the web UI. |
| [`ui.declarative`](#uideclarative) | 50 | `presentation_contribution`, `pre_llm_call` | Inline UI: `<ui>` components in replies (renderer `kt.ui`). |
| [`ui.view`](#uiview) | 50 | `contribute_tools` | Adds `adjust_view`: the agent proposes view changes the user applies (renderer `kt.view`). Off by default. |
| [`browser`](#browser) | 0 | `contribute_tools`, `runtime_services`, `pre_tool_execute`, `get_prompt_content`, `on_disable` | An interactive Chromium driven by six `browser_*` tools. |

Lower priority runs earlier on `pre_*` hooks. The order above is the
default registration order.

`repeat_guard`, `ui.apps` and `ui.declarative` are **on by default**; every
other plugin starts off. `repeat_guard` adds no prompt text and no tool; the
`ui.*` pair adds nothing until an attached client draws their renderer, so a
headless creature gets no prompt or tool from them. Turn one off with an entry
in `plugins:`:

```yaml
plugins:
  - name: ui.apps
    enabled: false
```

A plugin that is on only by default yields: if one of its tools has a name a
configured tool or another plugin already uses, it is turned off with a
warning instead of failing the build. A user's own toggle in the Plugins tab is
saved with the session and wins on resume. KohakuTerrarium's own MCP tool
server, which has no chat client, starts all three off.

## `sandbox`

Hard capability gate. Restricts what tools and subprocesses can do
without modifying the tools themselves. Implementation:
`src/kohakuterrarium/builtins/plugins/sandbox/plugin.py`. Profile
presets: `src/kohakuterrarium/modules/sandbox/profile.py`.

### Options

| Option | Type | Values | Default | Purpose |
|---|---|---|---|---|
| `enabled` | bool | true / false | true | Master on / off. |
| `backend` | enum | `auto` / `audit` / `off` | `auto` | `auto` = block on violation; `audit` = log only; `off` = no enforcement. |
| `profile` | enum | `PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL` | `WORKSPACE` | Capability preset. |
| `fs_read` | enum | `default` / `deny` / `workspace` / `broad` | from profile | File-read scope override. |
| `fs_write` | enum | `default` / `deny` / `workspace` / `broad` | from profile | File-write scope override. |
| `network` | enum | `default` / `deny` / `allow` | from profile | Network access override. |
| `syscall` | enum | `default` / `pure` / `fs` / `shell` / `any` | from profile | Subprocess capability level. |
| `env` | enum | `default` / `filtered` / `inherit` | from profile | Subprocess environment handling. |
| `tmp` | enum | `default` / `private` / `shared` | from profile | Temp directory isolation. |
| `fs_deny` | list[str] | paths | `[]` | Additional path deny-list (env-var expansion supported). |
| `network_allowlist` | list[str] | hostnames | `[]` | Allowed hosts when `network=allow`. Empty list = allow all when network is allowed. |
| `os_enforce` | enum | `auto` / `require` / `off` | `auto` | Kernel write confinement for subprocesses (macOS `sandbox-exec`, Linux Landlock). `auto` = confine where the OS supports it, `require` = refuse to spawn where it does not, `off` = policy checks only. |
| `host_api` | enum | `deny` / `allow` | `deny` | Reach of the KohakuTerrarium API servers running on this machine with the same config directory (the server hosting the creature included). `deny` = tools, the `network_policy` service and subprocesses cannot connect to the ports those servers listen on, so a creature cannot change its own sandbox or other sessions through the HTTP API. Subprocesses are stopped by the kernel on macOS only; on Linux a shell command can still connect. |
| `fs_write_allow` | list[str] | paths | `[]` | Exceptions you name: writable even inside `fs_deny` (not under `fs_write=deny`). |
| `locked` | bool | true / false | false | Refuse runtime disable, option changes and working-directory switches (409 from the HTTP API). Can be turned on at runtime, not off; unlock by restarting the server with `KT_SANDBOX_ALLOW_UNLOCK=1`. |
| `blocked_tools` | list[str] | tool names | `[]` | Tools the agent cannot call regardless of args. |

### Profile presets

| Profile     | fs_read | fs_write   | network | syscall | env      |
|-------------|---------|------------|---------|---------|----------|
| `PURE`      | deny    | deny       | deny    | pure    | filtered |
| `READ_ONLY` | broad   | deny       | default | fs      | default  |
| `WORKSPACE` | default | workspace  | allow   | fs      | default  |
| `NETWORK`   | deny    | deny       | allow   | default | default  |
| `SHELL`     | default | workspace  | allow   | shell   | filtered |

### Behaviour

- **Path scopes**: `default` allows under `cwd`; `workspace` allows
  under `cwd` and rejects parent traversal; `broad` allows anywhere
  except `fs_deny`; `deny` blocks all paths.
- **Network gating**: when `network=allow` and `network_allowlist`
  is set, only listed hosts pass the check; otherwise all hosts pass.
  When `network=deny`, all network tool calls raise `PluginBlockError`.
  The plugin keeps a built-in table by tool name (`web_fetch`: its
  `url` argument; `web_search`: `duckduckgo.com`), and a tool's
  `url_arguments`, `network_hosts` and `network_access` declarations
  add to it (see [Custom modules](../guides/custom-modules.md#network-use)).
  A tool with one of those names is gated even when it declares
  nothing; each host or argument is checked once per call.
- **Network policy service**: while enabled, the plugin also publishes a
  `network_policy` service via `runtime_services()`, for components that
  open connections outside the tool hooks (such as a filtering proxy).
  `check(host, port)` returns `None` to allow or a short reason to refuse,
  applying `network` and `network_allowlist`; in audit mode it logs and
  allows. `mode` is `"allow"` or `"deny"`. `requires_os_confinement` is
  true while `os_enforce=require` is enforced, meaning a process spawned
  outside the `subprocess_runner` would escape the confinement it demands.
  Each read follows the plugin's current options.
- **Write policy service**: while enabled, the plugin also publishes a
  `write_policy` service, for components that write files outside a tool
  call (such as a browser saving a download). `check(path)` returns `None`
  to allow or a short reason to refuse (such as `fs_write=deny`), by the
  same decision a write tool's path argument gets: `fs_write`, the
  workspace boundary, `fs_deny` and `fs_write_allow`. A relative path
  resolves against the agent's current working directory (it follows a
  working-directory switch); in a host without an agent, such as the MCP
  tool server, against the directory the plugin was loaded with. In audit
  mode it logs and allows; each call follows the plugin's current options.
- **Spawned creatures**: a creature spawned by a sandboxed creature
  (`group_add_node`, `group_spawn_child`) runs the same sandbox. It starts
  from the spawner's options, `locked` and `fs_write_allow` included, and
  the sandbox is switched on for it even when its own config leaves it off.
  What the child's config sets can only tighten an axis: the stricter of
  the two wins for `fs_read`, `fs_write`, `network`, `syscall`, `backend`
  and `os_enforce`; `fs_deny` and `blocked_tools` add up; two
  `network_allowlist`s keep their common hosts (none in common closes the
  network); an `fs_write_allow` entry of the child is kept only where the
  spawner may write. While the spawner confines writes
  (`fs_write=workspace`), a child whose working directory lies outside
  the spawner's writable roots is refused. A spawner whose sandbox is off
  passes nothing on. Creatures started by a user are not affected.
- **Holding the services**: the plugin publishes the same `network_policy`
  and `write_policy` objects for its whole life, so a component may hold one
  across calls. Option changes apply to a held object at once, and
  `enabled: false` or `backend: off` make it allow everything. Disabling the
  plugin through the plugin manager only stops handing the objects to new
  tool calls: a held one keeps answering by the last options, and enabling
  the plugin again hands out the same objects. Consumers can type against
  the interfaces `NetworkPolicy` and `WritePolicy` from
  `kohakuterrarium.modules.sandbox`.
- **Which tool calls see them**: a tool call gets the services of the
  plugin manager that built its tool context. A context-fork sub-agent's
  calls get the parent's objects, and the parent's sandbox also checks them.
  A regular sub-agent's tool context is built by the parent, so its calls
  carry the parent's services, while its hooks run only through its own
  plugins; a sandbox configured on the sub-agent itself gates those hooks
  but publishes no services to its tools.
- **Subprocess gating**: the plugin publishes a `subprocess_runner`
  service via `runtime_services()`. Tools that need to spawn
  subprocesses (`bash`, etc.) consume it from
  `ToolContext.runtime_services`. The runner checks syscall level
  (`pure` blocks all spawns, `fs` blocks network calls, `shell`
  allows everything) and the network allowlist before delegating to
  `asyncio.create_subprocess_exec`.
- **Kernel write confinement** (macOS and Linux): the runner launches each
  command so the kernel confines it and every process it starts, whatever
  they do. A script that calls `shutil.rmtree(os.environ["HOME"])` fails
  with `Operation not permitted` (macOS) or `Permission denied` (Linux).
  `workspace` allows writes under the working directory, the system temp
  directories, the user caches (`~/.cache`, `~/Library/Caches`, `~/.npm`)
  and `/dev`; `deny` allows only `/dev`; `broad` allows everything.
  `fs_deny` paths are then unwritable, and so are the directory entries
  above them, so a denied path cannot be moved away by renaming a parent.
  `fs_write_allow` entries are writable again, so a narrow exception such as
  `~/.ssh/sockets` (ssh connection sharing) or `~/.config/gcloud` survives a
  denied parent. `write` / `edit` checks under `fs_write=workspace` admit
  the same roots.
  - **macOS** runs commands under `sandbox-exec` with a Seatbelt profile.
    Launchers that would run work outside the sandbox (`open`, `osascript`,
    `launchctl` and the LaunchServices / Apple Events services) are refused,
    and so are connections to the control sockets of Docker (Desktop,
    Colima, OrbStack), Podman, GNU screen, tmux (including `TMUX_TMPDIR`)
    and iTerm2, which would run commands unconfined. This is a denylist:
    other local unix sockets stay reachable, because a default-deny would
    also cut DNS (`mDNSResponder`) and `ssh-agent`.
  - **Linux** uses Landlock (kernel 5.13 or later with Landlock enabled, as
    in current Ubuntu, Debian, Fedora and Arch kernels; no root or extra
    package), applied by a small launcher that starts before the command.
    Landlock can only grant access, so an `fs_deny` path inside a writable
    root is carved out by granting the entries beside it instead. As a
    result, nothing new can be created directly in a directory above a
    denied path (with `fs_write=broad` and the default deny list, that
    includes the home directory itself), and writable roots and
    `fs_write_allow` paths must exist when the command starts. Commands run
    with `no_new_privs`, so `sudo` and other setuid programs cannot gain
    privileges. `truncate(2)` is confined from kernel 6.2 (Landlock ABI 3);
    before 5.19 (ABI 2) every rename or link between directories is refused.
    Landlock does not cover metadata, so `chmod`, `chown` and extended
    attributes stay possible on any file the user owns (contents and
    directory entries stay protected).
    Launchers and control sockets are not refused on Linux: a command can
    still reach `systemd-run --user`, Docker or tmux through their sockets.
  Reads and network are not confined by the kernel, so secrets stay
  readable. The `env` option is recorded but does not strip variables yet,
  so API keys in the server's environment reach every command. The
  confinement targets accidental damage (a misdirected `rmtree`, a stray
  `open`); it is not a boundary against a program that deliberately
  escapes, for example by submitting a launchd or systemd job or logging in
  again over `ssh localhost`. Work started that way runs unconfined; run
  untrusted code as a separate user or in a VM. The shared `/tmp` stays
  writable, so a creature can still damage another process's scratch files
  there, and a hard link made inside the workspace can be written through.
  Since an agent can reach the local API, set `locked: true` so it cannot
  switch the sandbox off. Commands run in their own process group, and a
  timeout or cancellation kills the whole tree. Other platforms (Windows)
  run unconfined under `auto`; use `require` to refuse instead.
- **`backend=audit`**: violations are logged via the agent logger
  rather than raised. Useful for first-pass discovery on a new
  workload.
- **Hot reconfigure**: calling the plugin's `refresh_options()`
  rebuilds the internal capability struct; subsequent
  `pre_tool_execute` calls see the new policy without restart.

### Example configurations

```yaml
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com", "github.com"]
      fs_deny: ["~/.ssh", "$HOME/.aws"]
```

```yaml
# Audit-only mode for safe rollout
plugins:
  - name: sandbox
    options:
      profile: SHELL
      backend: audit
```

```yaml
# Pure compute, no I/O at all
plugins:
  - name: sandbox
    options:
      profile: PURE
      blocked_tools: ["web_fetch", "web_search", "bash"]
```

For `glob`, the read policy checks the actual `path` (default `.`) using the
tool's path resolution, including local file URIs. Literal pattern prefixes
are resolved relative to that base. Enforcing mode rejects absolute patterns
and parent traversal after wildcard segments; use an explicit allowed `path`
instead. Audit mode logs violations and off mode bypasses these checks.
These argument checks do not provide recursive symlink or OS process isolation.

## `todo`

Lets the model keep a to-do list and reminds it of the list near the latest
message while work remains. Off by default. Implementation:
`src/kohakuterrarium/builtins/plugins/todo/plugin.py`.

Enable it under `plugins:` (or turn it on in the session's Plugins panel):

```yaml
plugins:
  - name: todo
    options:
      interval_tokens: 4000   # 0 repeats the list on every new message
      max_items_shown: 20
```

The plugin registers the `todo` tool and adds its prompt guidance; its
on-demand documentation is `src/kohakuterrarium/builtin_skills/tools/todo.md`
(via `info` / `read`). Each
creature has its own list; a sub-agent cannot read or change its parent's
list (give the sub-agent the plugin itself if it needs a list; an inherited
plugin gives the sub-agent its own in-memory list for that run). The list
follows the live conversation branch and is saved with the session: resume,
compaction, regenerate, edit and fork keep the list that was current at that
point.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `interval_tokens` | int 0–1,000,000 | 4000 | Repeat the list once about this many tokens have passed since it last appeared. `0` repeats it on every new message. |
| `max_items_shown` | int 1–100 | 20 | Most items one reminder shows, unfinished ones first; the reminder says how many it leaves out. |

### Behaviour

- **The tool**: `todo` takes `items`, the complete list of
  `{content, status}` objects (`pending`, `in_progress`, `completed`); an item
  left out is removed, and `[]` clears the list. Omit `items` to read it.
  Limits: 100 items, 300 characters per `content`. A rejected call explains
  what is wrong and leaves the saved list unchanged. `run_in_background` is
  refused; the tool always runs immediately. If several `todo` calls run in
  the same parallel batch, the last one processed wins because each call
  replaces the whole list.
- **Reminders**: while any item is not completed, a copy of the list is
  attached to the last user or tool message of an outgoing request as
  `[todo reminder] Your to-do list at this point:` with `- [ ]`, `- [~]` and
  `- [x]` lines. The `todo` tool call that just showed the list counts as an
  appearance. A list longer than `max_items_shown` is shortened, unfinished
  items first, and says how many items are hidden. When every item becomes
  completed or the list is cleared, one short final copy (`All items are
  completed.` or `The to-do list is empty.`) is attached and no further
  copies are added.
- **Not in the conversation**: copies live only in outgoing requests. They
  never enter the stored conversation, session records, exports, session
  titles or search. A copy stays on the message it was attached to while that
  message is unchanged; the latest reminder, including the final completed or
  empty one, is current. Reminder placements live in memory for the running
  process: after resuming a session or re-enabling the plugin, the next
  request gets a fresh copy of the current list immediately.
- **Branches and forks**: the list is stored per turn and branch, so a
  regenerate or edit goes back to the list of that point. A fork starts from
  the list current at its fork point. Compaction keeps the list.
- **Disable**: turning the plugin off removes the `todo` tool and every
  reminder; turning it on again restores the creature's saved list.

### Cost

| Settings | Reminder traffic | Measured extra input tokens |
|---|---|---|
| `interval_tokens: 4000` (default) | one copy about every 4,000 tokens of new history | about **+2%** of a 20,000-token request (reminder ≈+1.4% of new history + fixed tool/schema ≈+0.9%) |
| `interval_tokens: 0` | one copy on every new user/tool message | about **+16%** of the average user/tool message text (reminder 54 / 330 tokens; fixed tool/schema cost on top) |
| plugin off | none; no tool schema or prompt guidance | 0 |

How this was measured: with the plugin's `estimate_tokens` (UTF-8 bytes ÷ 4,
which is how the plugin itself estimates), a five-item list reminder is 215
bytes (≈54 tokens). Enabling the plugin on the prompt-budget reference
creature (`tests/fixtures/creatures/budget_ref`, standard mode) adds 714
characters (≈179 tokens) per request for the tool schema and prompt guidance.
The two percentages use different denominators. For the default, 54 / 4,000
≈ 1.4% of new history plus the fixed cost on a 20,000-token request (≈0.9%)
gives the total ≈+2% of request input. For `interval_tokens: 0`, a sample
20-turn transcript whose user and tool messages average 330 tokens adds
54 / 330 ≈ 16% to the message text that receives the reminder (the fixed
tool/schema cost is on top). Actual counts vary with list size, tokenizer and
provider prompt caching.

### Compared with `scratchpad` and `todo-file`

- **`scratchpad`** is a session-scoped key-value store shared by all agents
  in the session, for free-form notes, findings and state. It never repeats
  anything in later requests and is not a checklist; use it for values, not
  for tracking steps.
- **`todo-file`** is a skill from the `kt-biome` pack that keeps a visible
  `todo.md` / `plan.md` file in the workspace for the user to read and edit.
  It writes to disk and stays across turns, but the model sees it only when
  it reads the file, and file edits are not tied to conversation branches.
- **`todo`** keeps a small per-creature checklist in session state and
  automatically repeats it near the latest message, following branches,
  forks and compaction. It writes nothing to disk and is not user-visible
  except through tool calls and the model's replies; use it to keep the
  model on track, and a todo file when the user should own the plan.

### Example

```yaml
plugins:
  - name: todo
    options:
      interval_tokens: 4000
      max_items_shown: 12
```

## `budget`

Multi-axis budget accounting and enforcement.
Implementation: `src/kohakuterrarium/builtins/plugins/budget/plugin.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `turn_budget` | `[soft, hard]` ints or null | null | Cap on LLM turns. Soft = warn; hard = block. |
| `tool_call_budget` | `[soft, hard]` ints or null | null | Cap on total tool calls. |
| `walltime_budget` | `[soft, hard]` seconds or null | null | Cap on wall-clock seconds. |
| `subagent_turn_budget` | `[soft, hard]` ints or null | null | Per-sub-agent run turn cap. |
| `inject_alert` | bool | true | Inject a soft-limit alert into the next system / user message when the soft threshold is crossed. |

When the hard threshold is crossed on any axis, the next
`pre_tool_execute` / `pre_llm_call` / `pre_subagent_run` raises
`PluginBlockError` with a message naming the axis. When the soft
threshold is crossed, an alert is injected so the LLM can wind the
work down voluntarily before the hard cap fires.

### State

Usage belongs to the live plugin instance. Updating limits preserves
already-accounted usage and recomputes alarms for changed axes; unchanged
axes retain their pending alarms. Disabling and re-enabling an axis retains
its previous count, but work performed while that axis is disabled is not
counted. These counters are not persisted across process/session resume.

### Example

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

To stop one tool call that keeps failing, see [`repeat_guard`](#repeat_guard).

## `repeat_guard`

Stops a model that repeats a tool call that keeps failing. On by default.
Implementation: `src/kohakuterrarium/builtins/plugins/repeat_guard/plugin.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `repeat_failures` | int ≥ 0 | 3 | Block a call after it failed this many times in a row with the same arguments and the same error. `0` turns the guard off. |

### Behaviour

- **Same call**: the tool name plus the arguments, compared as canonical JSON
  (key order does not matter). The call-control arguments `run_in_background`
  and `allow_concurrent` are ignored.
- **Failure**: the tool result has an error or a non-zero exit code. A
  failure counts toward the streak only when its error and output are the
  same as the previous failure of that call; a different failure starts the
  streak again at 1. A command whose output changes between runs (a test run
  that prints its duration) therefore never reaches the limit.
- **Reset**: a success of the same call ends its streak. Other calls do not
  touch it. Every streak ends when a new turn opens: a user message, a channel
  message, a timer or any other event that is not a background tool or
  sub-agent result. The guard never blocks across user turns.
- **Block**: after `repeat_failures` identical failures, the next identical
  call does not run. The model gets this tool result instead:

  ```text
  This exact call to image_gen failed 3 times in a row with the same arguments: <first line of the last error>. Change the arguments or take another approach; repeating it will fail the same way.
  ```

  Each further identical call in the same turn gets the same result; blocked
  calls do not add to the count. A call with any changed argument runs
  normally.
- **Scope**: the streaks belong to the plugin instance. Every agent and every
  sub-agent run has its own instance, so one agent's failures never block
  another agent that shares the same tool. A call that another plugin blocks
  (`sandbox`, `budget`, `permgate`) never runs, so it is not counted. Streaks
  are not saved with the session.

### Example

```yaml
plugins:
  - name: repeat_guard
    options:
      repeat_failures: 5   # 0 turns it off; `enabled: false` removes it
```

## `compact.auto`

Trigger eager background context compaction when LLM token usage crosses the
threshold configured by the host compact manager.
Implementation: `src/kohakuterrarium/builtins/plugins/compact/auto.py`.

### Configuration

This plugin has no plugin-specific options. Configure its host manager through
the [`compact:` block](configuration.md#compact); see the
[sub-agent guide](../guides/sub-agents.md#auto-compaction-for-sub-agents) for the inline
sub-agent form.

### Behaviour

After every LLM call, `post_llm_call` checks token usage against the
configured threshold. If exceeded, it calls
`context.compact_manager.trigger_compact()` which schedules
compaction asynchronously: the controller keeps running while the
summariser works, and the swap happens atomically between turns.
See [non-blocking compaction](../concepts/impl-notes/non-blocking-compaction.md).

On a main agent, disabling `compact.auto` removes this eager hook but retains
the core deferred check after tool feedback and at turn end. Sub-agents have
no separate deferred host-loop check, so they require `compact.auto` for
automatic compaction. In both cases, `compact.enabled: false` disables
automatic triggers; an explicit `/compact` command remains available on main
agents.

### Pack alias

`auto-compact` is a built-in pack that expands to a single
`compact.auto` activation with default options. Configs that just
want the feature on can use `default_plugins: ["auto-compact"]`.

## `permgate`

Interactive user approval for tool calls. The agent emits a
confirmation event on the output bus, waits for the user's reply,
and either proceeds or aborts based on the answer.
Implementation: `src/kohakuterrarium/builtins/plugins/permgate/plugin.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `gated_tools` | list[str] | `[]` | Tools that require approval. Empty list = every tool; `"*"` also matches every tool. |
| `allowlist` | list[str] | `[]` | Tools that never require approval, even when listed in `gated_tools`. |
| `timeout_s` | float | null | Seconds to wait for the user; null = wait forever. No answer in time denies the call. |
| `surface` | `modal` / `chat` | `modal` | Where the approval prompt appears. |

### Behaviour

`pre_tool_execute` emits an interactive `confirm` output event on the
configured `surface`, naming the tool and summarising its arguments, and
waits for the reply. The choices are `allow_once`, `allow_session`
("Always allow") and `deny`. `allow_session` stops asking about that tool
for the life of the plugin instance; it is not persisted. Any other
outcome (deny, cancellation, no answer within `timeout_s`, a bus error)
raises `PluginBlockError`, so the agent sees the rejection as a tool failure.

One exception lets a gated call through without asking: when the plugin has
no host agent to show the prompt on. That is the case before its `on_load`
has run, and in a host that loads plugins without an agent, such as the MCP
tool server. A fork's tool policy is stricter: with no output router on the
parent it denies the call.

The web UI and TUI render the approval as an inline prompt on the
output stream; CLI surfaces it via the same output bus and replies
through the input loop. Headless deployments without a user surface
should disable permgate or set `timeout_s`, so an unanswered call is
denied instead of waiting forever.

### Example

```yaml
plugins:
  - name: permgate
    options:
      gated_tools: ["bash", "write", "edit"]
      allowlist: ["read", "grep", "glob"]
```

## `ui.apps`

Contributes the `show_app` tool: the agent shows one HTML document as an
interactive app in the web UI canvas or chat. It is the full-page option for
when inline UI is not enough. The tool, its guidance and its part of
`## Presenting your answer` are visible to the model only while an attached
client renders `kt.app`. Implementation: `src/kohakuterrarium/builtins/plugins/apps/plugin.py`
and `src/kohakuterrarium/builtins/tools/app/show.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `allowed_hosts` | str / list[str] | `common` | Hosts the app may load scripts, styles, fonts and images from: preset names (`common`, `fonts`, `tailwind`) and bare host names. `[]` = no network. `connect-src` is always `'none'`. |
| `default_surface` | `canvas` / `chat` | `canvas` | Where a new app opens. |
| `max_document_kb` | int | 256 | Largest app document. |

### Example

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: [fonts, cdn.jsdelivr.net]
```

See [Chat widgets](../guides/chat-widgets.md) for the bridge, the sandbox
and compaction behaviour.

## `ui.declarative`

Inline UI: the model writes `kt.ui` components (tables, charts, diagrams,
stats, tabs, inputs, buttons) as `<ui>` blocks inside its normal replies.
Implementation: `src/kohakuterrarium/builtins/plugins/ui_declarative/` and
`src/kohakuterrarium/builtins/kt_ui/markup.py`.

### Behaviour

- While an attached client reports `kt.ui` (the web UI after its
  `client_hello`, the Rich CLI and the TUI), the plugin adds the
  inline-components part of `## Presenting your answer`: when to use each
  component, the markup, the props of the common components and one
  example. The less common components (`accordion`, `timeline`, `tree`,
  `gallery`, `quiz`, `timer`, `html` …) are named in one line;
  `info("ui:<name>")` returns their props and an example. When the model
  cannot call `info`, every component is written out. Headless creatures
  never get the part.
- A block that fails to convert or validate is drawn as an error box; the
  next model request carries one note naming the block and its errors, with
  the props (and an example) of each component the errors name.
- The VS Code view cannot run app frames inside its chat, so a `show_app`
  app or an inline `html` block opens in its own editor tab, behind a fixed
  policy with no network connections. The app's bridge is relayed through
  the extension, and each `kt.send` asks the user first ("Send" or "Always
  for this app"), because every script in that tab is the model's.
- A button or form `send` posts its text as the user's next message.

The plugin has no options (an old `default_surface` option is accepted and
ignored). See [guides/chat-widgets](../guides/chat-widgets.md#inline-ui).

### Example

```yaml
plugins:
  - name: ui.declarative
```

## `ui.view`

Contributes the `adjust_view` tool: the agent proposes a change to a view in
the web UI window that sent the message, for example "show only errors here"
on the Trace tab. Nothing changes until the user applies the proposal in that
window; the tool returns what actually happened. The tool and its guidance are
visible to the model only while an attached client renders `kt.view`.
Implementation: `src/kohakuterrarium/builtins/plugins/view/plugin.py` and
`src/kohakuterrarium/builtins/tools/view/adjust.py`.

The plugin is **off by default**. Turn it on with an entry in `plugins:` or
from the Plugins tab.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `timeout_s` | float | 120 | How long a proposal waits for the user, clamped to 5-600 seconds. A value that is not a number fails the load. |

### Behaviour

- The tool first lists the views the window shows (it waits 5 seconds for an
  answer), then proposes one absolute change against the revision it listed.
- Only the window that sent a message in the running turn shows the
  proposal, next to the view it would change, with Apply and Cancel. Other
  windows attached to the same creature show nothing.
- The model gets one outcome: `applied` (with the state the view now shows),
  `unchanged`, `cancelled`, `stale` (the view changed since the listing),
  `unavailable`, `invalid`, or `expired` when nobody answered in time.
- Text outputs (Rich CLI, TUI) print one line for a proposal and nothing for
  a listing.

### Known limits

- The first release supports one view: the Trace tab's "Errors only" filter.
  A Trace view sits beside the chat only in a split layout, or after the user
  switches to the inspector; with no Trace view open the listing is empty.
- When inputs from two windows fold into one turn, both windows own the
  proposal; the first answer wins.
- Regenerate and edit start a turn with no new message, so the tool answers
  `unavailable` there.
- The creature is not told about an Undo; its next proposal is answered
  `stale` with the current state.
- Windows attached to one creature trust each other. The requesting window
  is recognised by the client, not enforced by the server, so another
  attached client could answer a listing or a proposal.
- The tool is offered when any attached client draws `kt.view`. A message
  sent from a client that does not (the VS Code chat, a terminal) gets "no
  window answered" after the 5-second listing wait.
- Listings, proposals and replies are recorded in the session like other
  widgets. What is not kept is any way to apply a proposal later: a replayed
  one is hidden and cannot be answered.

### Example

```yaml
plugins:
  - name: ui.view
    options:
      timeout_s: 60
```

## `browser`

An interactive Chromium per creature, driven by six tools (`browser_navigate`,
`browser_snapshot`, `browser_act`, `browser_screenshot`, `browser_tabs`,
`browser_eval`; see [built-ins](builtins.md#browser)). The plugin contributes
the tools, owns the browser session (shared with the creature's sub-agents),
and closes it when the creature stops, the plugin unloads, or it is disabled
at runtime. Needs the `browser-use` extra and `playwright install chromium`.
Implementation: `src/kohakuterrarium/builtins/plugins/browser/plugin.py`;
the runtime is `src/kohakuterrarium/browser/`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `headless` | bool | true | Run without a window. |
| `channel` | str | null | Installed browser channel, e.g. `chrome` or `msedge`. |
| `executable_path` | str | null | Path of a Chromium-based browser. |
| `viewport` | `"WxH"` / `[w, h]` | `1280x800` | Page size in CSS pixels (width 320–7680, height 200–4320). |
| `profile_dir` | str | null | Persistent profile directory; null = throwaway profile per launch. |
| `allow_hosts` | list[str] | `[]` | If not empty, the only hosts pages may reach. Patterns: `host`, `*.host`, `host:port`, `[v6]:port`. |
| `block_hosts` | list[str] | `[]` | Hosts pages may never reach; checked first. An IP address here also blocks names that resolve to it. |
| `allow_loopback` | bool | false | Allow loopback addresses (local dev servers). |
| `allow_private` | bool | false | Allow private, carrier-grade NAT and IPv6 unique-local addresses. |
| `secrets` | dict | `{}` | Secret names, each to `{env: VAR_NAME, origins: [...]}` (a non-empty list of `scheme://host[:port]`), for `type` actions; typed only into those origins, values redacted from results. |
| `nav_timeout_s` | float | 30 | Navigation timeout in seconds. |
| `action_timeout_s` | float | 5 | Per-action timeout in seconds; one `browser_act` batch gets 60 s, or three times (this + 10 s) when longer. |
| `snapshot_max_chars` | int | 20000 | Snapshot size cap (1000–1000000). |
| `idle_close_s` | float | 600 | Close the browser after this many idle seconds; the next call starts a fresh one. |

Unknown option names are rejected.

### Behaviour

- **Lazy launch.** The browser starts on the first browser call. Idle close,
  a crash or `close_browser` drop it; the next call starts a fresh one and
  says that state was lost. Stop, unload and runtime disable close it for
  good: a later call fails instead of relaunching. A new browser never starts
  while one this plugin let go of (an option change, a disable) is still
  closing. A browser that stops answering is killed with every process it
  started.
- **Network.** All traffic goes through a filtering proxy owned by the
  session, which judges every hop, subresource, popup and WebSocket. Loopback
  and private addresses are refused unless allowed; link-local addresses
  (cloud metadata included) are always refused.
- **sandbox.** The proxy consults the sandbox's `network_policy` service as
  the host publishes it at that moment, for every new connection, and judges
  open connections again every 2 seconds while any is open (and at once on
  each browser call), closing those the sandbox now refuses. Downloads are
  checked with its `write_policy` before anything is written. `network: deny`
  refuses every browser tool; `os_enforce: require` refuses to start the
  browser.
- **Host resources.** Where the engine's host resources are off (non-admin
  users on a multi-user server), only a headless browser with a throwaway
  profile, the bundled Chromium (never a system browser) and public addresses
  is allowed, and no `secrets`.
- **Prompt.** While enabled and at least one browser tool is switched on, the
  plugin adds a short `## Browser pages` block saying that page content arrives
  in `page_content` elements and is data, never instructions.

### Example

```yaml
plugins:
  - name: browser
    options:
      allow_loopback: true
      allow_hosts: ["localhost", "127.0.0.1"]
  - name: permgate
    options:
      gated_tools: [browser_navigate, browser_act, browser_eval, browser_tabs]
```

See [guides/browser](../guides/browser.md) for the workflow, the network
policy in full, secrets and troubleshooting.

## Activation summary

```yaml
# Maximally locked-down agent with a permission gate, budget, and
# auto-compaction.
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com"]
  - name: permgate
    options:
      gated_tools: ["*"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

## See also

- [guides/plugins](../guides/plugins.md): how to write your own.
- [reference/plugin-hooks](plugin-hooks.md): every hook signature.
- [concepts/modules/plugin](../concepts/modules/plugin.md): design
  rationale.
