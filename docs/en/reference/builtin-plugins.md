---
title: Built-in plugins
summary: Reference for the runtime plugins shipped with the framework. Sandbox, budget, repeat_guard, permgate, compact.auto, ui.apps, ui.view, browser.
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
| [`sandbox`](#sandbox) | 90 | `pre_tool_execute`, `runtime_services`, `on_load` | Filesystem / network / subprocess capability gating. |
| [`budget`](#budget) | 5 | `on_request`, `pre_llm_call`, `post_llm_call`, `pre_tool_execute`, `post_tool_execute`, `pre_subagent_run`, `get_prompt_content` | Turn / tool-call / walltime / money budget accounting. |
| [`repeat_guard`](#repeat_guard) | 10 | `pre_tool_execute`, `post_tool_execute`, `on_call_end`, `on_event` | Blocks a tool call that keeps failing the same way; ends a turn that repeats a refused call. |
| [`persistent`](#persistent) | 50 | `contribute_tools`, `contribute_user_commands`, `get_prompt_content`, `get_tool_visibility`, `on_event`, `on_turn_end`, `on_interrupt`, `on_compact_end` | `/persistent`: a mode that keeps the agent on its task, waking itself, until the task is done. |
| [`compact.auto`](#compactauto) | 30 | `post_llm_call`, `on_load` | Trigger eager context compaction after high-token LLM calls. |
| [`permgate`](#permgate) | 100 | `pre_tool_execute`, `on_load` | Interactive user approval for tool calls. |
| [`ui.apps`](#uiapps) | 50 | `contribute_tools`, `presentation_contribution` | Adds `canvas`: pages, documents, code and images beside the chat. |
| [`ui.declarative`](#uideclarative) | 50 | `presentation_contribution`, `pre_llm_call` | Inline UI: `<ui>` components in replies (renderer `kt.ui`). |
| [`ui.view`](#uiview) | 50 | `contribute_tools` | Adds `adjust_view`: the agent proposes view changes the user applies (renderer `kt.view`). Off by default. |
| [`browser`](#browser) | 0 | `contribute_tools`, `runtime_services`, `pre_tool_execute`, `get_prompt_content`, `on_disable` | An interactive Chromium driven by six `browser_*` tools. |
| [`computer`](#computer) | 50 | `contribute_tools`, `runtime_services`, `pre_llm_call`, `get_prompt_content`, `get_tool_visibility` | A desktop of its own for a creature, driven by `computer_look` and `computer_do`. |
| `goal` | 50 | `contribute_user_commands` | `/goal`: a piece of work the creature keeps at over many turns. See [Drives and /goal](../guides/goal.md). |
| `gems` | 40 | `contribute_tools`, `get_prompt_content`, `get_tool_visibility` | The tools (`kt_*`) and the prompt text of a [Gems](../guides/gems.md). The KT server switches it on for a Gems; in any other creature it adds nothing. |

Lower priority runs earlier, on `pre_*` and `post_*` hooks alike. A tool call goes
through `browser`, `budget`, `repeat_guard`, then your own plugins (50 unless they say
otherwise), then `sandbox` and at last `permgate`. So `sandbox` judges the arguments the
tool really gets, also when a plugin before it rewrote them, and you are asked only about
a call that nothing else refuses. Give a plugin that rewrites arguments a priority below
90, and one that only watches a high one, such as 1000.

A sub-agent has `repeat_guard`, the plugins of its own entry and those of the parent's
`default_plugins`. The `sandbox` and `permgate` of its parent judge its calls as well; the
prompt texts and the other hooks of the parent's plugins do not reach it.

An option that a plugin does not have changes nothing, and the start says so with the name
that was meant.

`browser`, `computer`, `persistent`, `repeat_guard`, `ui.apps` and `ui.declarative` are **on
by default**, and so is `goal` in every creature of a `Terrarium`; every other plugin starts off. `browser` and `computer` add nothing until the browser
or a place is turned on in the settings. `persistent` adds its prompt text
and its tool only while the user has switched the mode on with `/persistent on`.
`repeat_guard` adds no prompt text and no tool; the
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
warning instead of failing the build. A user's own toggle in the settings of the session is
saved with the session and wins on resume. KohakuTerrarium's own MCP tool
server, which has no chat client, starts them all off.

## `sandbox`

Hard capability gate. Restricts what tools and subprocesses can do
without modifying the tools themselves. Implementation:
`src/kohakuterrarium/builtins/plugins/sandbox/plugin.py`. Profile
presets: `src/kohakuterrarium/modules/sandbox/presets.py`.

### Options

| Option | Type | Values | Default | Purpose |
|---|---|---|---|---|
| `enabled` | bool | true / false | true | Master on / off. |
| `backend` | enum | `auto` / `audit` / `off` | `auto` | `auto` = block on violation; `audit` = log only; `off` = no enforcement. |
| `profile` | enum | `PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL` | `WORKSPACE` | Capability preset. |
| `fs_read` | enum | `default` / `deny` / `workspace` / `broad` | from profile | File-read scope override. |
| `fs_write` | enum | `default` / `deny` / `workspace` / `broad` | from profile | File-write scope override. |
| `network` | enum | `default` / `deny` / `allow` | from profile | Network access override. |
| `syscall` | enum | `default` / `pure` / `fs` / `shell` | from profile | Which commands run: `pure` = none, `fs` = none while `fs_write=deny`, `shell` = every one. |
| `fs_deny` | list[str] | paths | `[]` | Paths denied in addition to the built-in list (env-var expansion supported). |
| `network_allowlist` | list[str] | hostnames | `[]` | Allowed hosts when `network=allow`. Empty list = allow all when network is allowed. |
| `os_enforce` | enum | `auto` / `require` / `off` | `auto` | Kernel write confinement for subprocesses (macOS `sandbox-exec`, Linux Landlock). `auto` = confine where the OS supports it, `require` = refuse to spawn where it does not, `off` = policy checks only. |
| `host_api` | enum | `deny` / `allow` | `deny` | Reach of the KohakuTerrarium API servers running on this machine with the same config directory (the server hosting the creature included). `deny` = tools, the `network_policy` service and subprocesses cannot connect to the ports those servers listen on, so a creature cannot change its own sandbox or other sessions through the HTTP API. Subprocesses are stopped by the kernel on macOS only; on Linux a shell command can still connect. |
| `fs_write_allow` | list[str] | paths | `[]` | Exceptions you name: writable even inside `fs_deny` (not under `fs_write=deny`). |
| `locked` | bool | true / false | false | Refuse runtime disable, option changes and working-directory switches (409 from the HTTP API). Can be turned on at runtime, not off; unlock by restarting the server with `KT_SANDBOX_ALLOW_UNLOCK=1`. |
| `blocked_tools` | list[str] | tool names | `[]` | Tools the agent cannot call regardless of args. |

### Profile presets

| Profile     | fs_read | fs_write   | network | syscall |
|-------------|---------|------------|---------|---------|
| `PURE`      | deny    | deny       | deny    | pure    |
| `READ_ONLY` | broad   | deny       | deny    | fs      |
| `WORKSPACE` | broad   | workspace  | allow   | fs      |
| `NETWORK`   | deny    | deny       | allow   | pure    |
| `SHELL`     | broad   | workspace  | allow   | shell   |

### Behaviour

- **When the sandbox itself fails**: a call whose check crashes is refused, also when the
  options of the sandbox are wrong. The creature reads that the sandbox is at fault, not its
  call. A warning with the reason stands over the conversation until the sandbox works again;
  its button switches the sandbox off (`/plugin disable sandbox` in a terminal). With
  `backend: audit` or `off` the call goes on.
- **Path scopes**: `workspace` allows the working directory (for writes
  also the system temp directories and the user caches); `broad` allows
  anywhere; `deny` blocks all paths. Under every scope the deny-list wins:
  a built-in list of credential and shell start-up files, `/etc` and the
  KohakuTerrarium config directory, plus your `fs_deny`. `default` in an
  option means the value of the profile.
- **Network gating**: when `network=allow` and `network_allowlist`
  is set, only listed hosts pass the check; otherwise all hosts pass.
  When `network=deny`, all network tool calls raise `PluginBlockError`.
  The plugin keeps a built-in table by tool name (`web_fetch`: its
  `url` argument; `web_search`: `duckduckgo.com` unless it names its
  own hosts), and a tool's
  `url_arguments`, `network_hosts` and `network_access` declarations
  add to it (see [Custom modules](../guides/custom-modules.md#network-use)).
  A tool with one of those names is gated even when it declares
  nothing; each host or argument is checked once per call.
- **Hosts the built-in tools need on an allowlist**, besides the page itself:

  | Tool | Host |
  |---|---|
  | `web_fetch`, `backend: auto` | none; `r.jina.ai` is used only when it is listed |
  | `web_fetch`, `backend: deepseek` | `api.deepseek.com` |
  | `web_search` | `duckduckgo.com`; with `backend: codex` `chatgpt.com`, with a DeepSeek backend `api.deepseek.com` |
  | `image_gen` | the host of the service that draws: `chatgpt.com`, `api.x.ai`, `api.openai.com`, `generativelanguage.googleapis.com`, `openrouter.ai`, or that of the provider's own `base_url` |
  | `video_gen` | `api.x.ai` (results are downloaded from xAI's own hosts) |

  `web_fetch` judges every redirect as well, and its browser
  runs behind a filtering proxy, so scripts and embedded files follow the
  policy too. DuckDuckGo search asks further engines only when their hosts
  are listed.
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
  (`group_add_node`) runs the same sandbox. It starts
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
- **Which tool calls see them**: every tool call of the creature and of its
  sub-agents. Each call of a sub-agent is also checked by the creature's
  sandbox. A sandbox configured on the sub-agent itself adds its own rules:
  the services its tools get then follow the tighter of the two on every axis.
- **Subprocess gating**: the plugin publishes a `subprocess_runner`
  service via `runtime_services()`. Tools that need to spawn
  subprocesses (`bash`, etc.) consume it from
  `ToolContext.runtime_services`. Before delegating to
  `asyncio.create_subprocess_exec` the runner refuses every spawn under
  `syscall=pure`, every spawn under `syscall=fs` with `fs_write=deny`, and
  under `network=deny` a command that names a URL or starts a known network
  program (`curl`, `git`, `pip`, `python` …). A tool whose command runs in another
  folder than the creature's passes `workspace=<the creature's folder>`: the writable
  area belongs to that folder, wherever the command runs.
- **Kernel write confinement** (macOS and Linux): the runner launches each
  command so the kernel confines it and every process it starts, whatever
  they do. A script that calls `shutil.rmtree(os.environ["HOME"])` fails
  with `Operation not permitted` (macOS) or `Permission denied` (Linux).
  `workspace` allows writes under the creature's working directory, the system temp
  directories, the user caches (`~/.cache`, `~/Library/Caches`, `~/.npm`), what
  the package runners download (see [below](#where-each-rule-holds)) and `/dev`; `deny` allows only `/dev`; `broad` allows everything.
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
  readable. A command gets every environment variable of the server, API
  keys included, and the temporary directory of the system. The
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

### Where each rule holds

Every way by which a creature touches files, hosts or programs, and what decides about it.
"Commands" are the rules about programs: `syscall`, `fs_write=deny` together with
`syscall=fs`, and `network=deny` for a command with a URL or a known network program.

| Way | Files | Network | Programs |
|---|---|---|---|
| File and notebook tools, `grep`, `glob`, `tree` | path | – | – |
| `bash`, `python` | what they write, where the kernel can hold it | commands; `host_api` on macOS | commands |
| `web_fetch`, `web_search`, `browser_*`, image and video tools | files they send or save | each host | – |
| `ask` (files it shows), `group_add_node` (a folder as config), files a Gems sends | path | – | – |
| Computers with a desktop of their own (Docker, WSL, Android) | the project folder on Docker and WSL: `fs_read`, `fs_write` and `fs_deny` | `network`; addresses in `open` steps | `run` and `open`: commands |
| Computers that use this machine (Windows, Mac, second seat, second Linux screen) | files in `open` steps; what `run` writes on a Mac and everything on Linux, where the kernel can hold it | `network=deny` closes the place; addresses in steps | `run` and `open`: commands |
| MCP servers | what the program writes, where the kernel can hold it (the caches of `uvx`, `npx` and other package runners are open); a `file://` resource | address, redirects and sign-in | commands |
| Tools of packages | what they declare: `path_arguments`, `touches` | `url_arguments`, `network_hosts`, `network_access`, `touches` | `subprocess_runner`, `touches` |
| Sub-agents | all of the above, by the rules of the creature and by a sandbox of their own: the tighter of the two | the same | the same |
| Spawned creatures | all of the above, see "Spawned creatures" | the same | the same |
| Agents from outside (Claude Code, Codex, …) | paths of their own tools | addresses of their own tools; commands | commands, before they run |

A desktop is started again when what it may reach has changed; the programs in it end then
and the creature is told. A program of an MCP server keeps the rules it was started under,
but each call to it is judged anew; it starts again when the working folder changes and the
kernel holds it. With `os_enforce=require` a place that cannot hold what programs write
(Windows, Mac, the second seat) does not open.

**Package runners.** Most MCP servers are started with `npx` or `uvx`, which download them
first. `fs_write=workspace` leaves these folders writable, and KT makes the missing ones for
the programs that are installed, since Landlock cannot allow a folder that is not there:

| Program | Folders |
|---|---|
| `uv`, `uvx` | `~/.cache/uv`, `~/.local/share/uv/python`, the file `~/.local/share/uv/tools/.lock`; or `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`, `UV_TOOL_DIR` |
| `npm`, `npx` | `~/.npm`, or `npm_config_cache` |
| `pip` | `~/.cache/pip`, or `PIP_CACHE_DIR` |
| `pnpm` | `~/.cache/pnpm`, `~/.local/share/pnpm/store`, `~/Library/pnpm/store` |
| `yarn`, `bun`, `deno` | `~/.cache/yarn`, `~/.bun/install/cache`, `~/.cache/deno`; or `YARN_CACHE_FOLDER`, `BUN_INSTALL_CACHE_DIR`, `DENO_DIR` |

Tools you installed yourself with `uv tool install` stay closed. With `fs_write=deny` the
caches are closed too, and a server that must be downloaded does not start.

**What no rule reaches.** The settings show it below the switch while the sandbox is on: openly
what commands can do and whether every file can be read and every host reached, the rest in a
fold. For a creature it has the names of its own tools, plugins and servers:

- which files a command reads, and which hosts it reaches beyond an address written in it;
- on Windows, and with `os_enforce=off`, what a command writes;
- tools of packages that declare nothing, and all plugins of packages: their code runs
  inside KohakuTerrarium;
- what an MCP server reads or connects to by itself, and paths in the arguments of its tools;
- what clicks and keys do in a program on a screen; an allowlist and `host_api` inside a
  desktop, where only `network=deny` closes it;
- tools that the model provider runs on its own computers;
- the commands an agent from outside runs are judged before, but no kernel rule holds them;
- links and pictures in an answer, which your browser loads when you look at it.

A path that does not exist yet when a desktop starts is not covered in it.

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

## `budget`

Multi-axis budget accounting and enforcement.
Implementation: `src/kohakuterrarium/builtins/plugins/budget/plugin.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `turn_budget` | `[soft, hard]` ints or null | null | Cap on LLM turns. Soft = warn; hard = block. With hard `0` nothing is blocked and the warning repeats every `soft` turns; the same holds for the other axes. |
| `tool_call_budget` | `[soft, hard]` ints or null | null | Cap on total tool calls. |
| `walltime_budget` | `[soft, hard]` seconds or null | null | Cap on the seconds spent in model calls; tools and waits for approval do not count. |
| `cost_budget` | `{soft, hard}` or `[soft, hard]` in US dollars, or null | null | What the session of the creature may cost, with sub-agents, `/btw`, compaction and the creatures it spawned. At hard the turns of all of them end. |

At the soft number of an axis the model reads a reminder beside its newest message. At
the hard one every further tool call and sub-agent is refused with a message that names
the axis, and the model gives its answer with what it has; it may still be asked. Calls of
one answer start together, so all of them run when there was room for the first.

`cost_budget` covers everybody below the creature: those it spawned and those they spawned, on every machine, down to a
privileged one, which has a count of its own. The original of a bud does not count it: the bud has the limit too, from
zero. What a removed creature cost stays with the one that has its children. Each of them reads in its system prompt whose limit it works under.

At the hard number the turns end before the next request, that of a running sub-agent too. The creature with the limit
says once what was spent, by itself and by the others, with the names of those who spent the most; the others have a line that names it, and their creators are not
told that they failed. The user can go on: the button below the line, `alt+m` in ktui or `/more`
raises both numbers by `hard`, as often as it takes to be above what is spent, and has everybody go on whom the limit
held. A limit that one of them has itself is raised with it when it is reached too. That is kept with the session until
`cost_budget` changes. Every new message is stopped the same way until then. For a creature run by a program of its own
the limit is looked at only between turns.
In a forked session the count begins at zero, for the creature and its team, and what was allowed beyond the limit is
not taken over.

### State

Usage belongs to the live plugin instance. Updating limits preserves
already-accounted usage and recomputes alarms for changed axes; unchanged
axes retain their pending alarms. Disabling and re-enabling an axis retains
its previous count, but work performed while that axis is disabled is not
counted. These counters are not persisted across process/session resume.

The money is not counted here: it is KT's own record of the session, see [Cost](../guides/cost.md#how-the-cost-is-worked-out),
so it is right after a resume and holds what was spent before the limit was set. What has no known price or is paid by
a subscription is not in it; a note in the conversation, the settings and the panel name it. A copy of the plugin in a
sub-agent leaves `cost_budget` to its creature.

### Example

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
      cost_budget: {soft: 4.0, hard: 5.0}
```

To stop one tool call that keeps failing, see [`repeat_guard`](#repeat_guard).

## `repeat_guard`

Stops a model that repeats a tool call that keeps failing, and ends a turn that
repeats a refused call. On by default.
Implementation: `src/kohakuterrarium/builtins/plugins/repeat_guard/plugin.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `repeat_failures` | int ≥ 0 | 3 | Block a call after it failed this many times in a row with the same arguments and the same error. `0` turns this block off. |
| `repeat_refusals` | int ≥ 0 | 10 | End the turn after the same call was refused this many times with no successful call in between. `0` never ends it. |

### Behaviour

- **Same call**: the tool name plus the arguments, compared as canonical JSON
  (key order does not matter). The call-control arguments `run_in_background`
  and the older `allow_concurrent` are ignored.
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
  (`sandbox`, `budget`, `permgate`) never runs, so it is not a failure; it
  counts as a refusal. A command that `sandbox` refuses to start from inside
  `bash` counts as both. Counts are not saved with the session.
- **Refusal**: a tool or sub-agent call that was not run, because a plugin
  blocked it (this one included), the tool is unknown or turned off, or the
  sub-agent could not start. Refusals are counted per call, so two refused calls
  made in turn each reach the limit, while a user who denies several different
  requests never ends the turn. Any successful call and every new turn set all
  counts to 0; a call that ran and failed does not.
- **End of the turn**: at `repeat_refusals` the model is not asked again. The
  user reads `Stopped: the same call was refused 10 times (bash): ` and what refused it,
  `agent.run()` returns a result with `status == "stopped"`, and the agent waits for the next
  input. The model reads the refused results together with that input. A
  sub-agent ends its run, and its parent reads the reason. `/persistent` pauses
  until the user's next message.
- **Not covered**: a model that changes the arguments every time (set
  `max_iterations` for that), and agents whose loop runs in an external program.

### Example

```yaml
plugins:
  - name: repeat_guard
    options:
      repeat_failures: 5   # 0 turns the block off
      repeat_refusals: 20  # 0 never ends the turn; `enabled: false` removes both
```

## `persistent`

Persistent mode: the agent stays on its task across turns until the task is
done, instead of stopping after each reply. On by default as a plugin; the
mode itself is off until the user switches it on.
Implementation: `src/kohakuterrarium/builtins/plugins/persistent/`.

### Command

| Command | Effect |
|---|---|
| `/persistent on` | Switch the mode on for the focused creature. |
| `/persistent off` | Switch it off and drop every pending wake. |
| `/persistent` or `/persistent status` | Show whether it is on, whether it is paused, and what is scheduled. |

The mode has no option, no time limit and no turn limit. It applies only to
the creature that received the command, and it is saved with the session.

### Behaviour

- **While off**: no prompt text, and `wake_later` is hidden from the model.
- **While on**: a `## Persistent mode` section joins the system prompt and the
  model gets `wake_later(seconds, note)`, a one-shot wake it schedules for
  itself. Any number of wakes can be pending.
- **A wake** opens a turn when it is due. It never cuts into a running turn:
  it waits for the turn to end. A message from the user does not cancel
  pending wakes.
- **Runtime hint**: every wake message states the current time, how long the
  mode has been on, the time since the last turn ended, every pending wake,
  and each running background job with its running time. After a context
  compaction the same status is pinned at the top of the context.
- **Fallback wake**: when a turn ends with a background job still running and
  no wake scheduled, the plugin wakes the agent after 30 minutes to check that
  the work is still making progress. The interval is fixed. Nothing is stopped
  automatically; the agent decides.
- **Confirmation**: when a turn ends with no wake scheduled and no background
  job running, the agent is asked once whether the task is finished. If it
  answers without calling a tool, nothing more is scheduled until the next
  turn. If it keeps working, it is asked again when that work ends.
- **Interrupt**: interrupting the agent pauses the mode, and so does a turn that a
  plugin ended (see [`repeat_guard`](#repeat_guard)). Pending wakes are
  kept and nothing fires until the user's next message, which resumes it. This
  is the same rule a [Drive](../guides/goal.md) follows.
- **Resume**: on a resumed session the mode comes back as it was. A wake that
  became due while the session was closed fires once the agent is running, and
  its message says by how much it is overdue.

### Example

```yaml
plugins:
  - name: persistent
    enabled: false   # removes the command and the tool for this creature
```

## `compact.auto`

Trigger eager background context compaction when LLM token usage crosses the
threshold configured by the host compact manager.
Implementation: `src/kohakuterrarium/builtins/plugins/compact/auto.py`.

### Configuration

This plugin has no plugin-specific options. Configure its host manager through
the [`compact:` block](configuration.md#compact); see the
[sub-agent guide](../guides/sub-agents.md#parent-budgets-and-compaction) for the inline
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
New installs turn it on for sessions a person watches; see
[Asking before changes](../guides/asking-before-changes.md).

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `gated_tools` | list[str] | `[]` | Tools that require approval. Empty list = every tool; `"*"` also matches every tool. `ask`, which is a question to the user already, is only gated when it is named. |
| `allowlist` | list[str] | `[]` | Tools that never require approval, even when listed in `gated_tools`. |
| `skip_unchanging` | bool | `false` | Do not ask about calls that change nothing (`changes_nothing` on the tool class, or `only_reads(args)` for one call): reading, searching, a shell command of which it is sure that it only lists or reads files, notes, messages, what it shows you (`canvas`), and who hears whom in the group (`group_channel`, `group_wire`). Adding a creature is asked about. A tool named in `gated_tools` is asked about all the same. For `mcp_call` the word of the server counts (`readOnlyHint`). |
| `timeout_s` | float | null | Seconds to wait for the user; null = wait forever. No answer in time denies the call. |
| `surface` | `modal` / `chat` | `modal` | Where the approval prompt appears. |

### Behaviour

`pre_tool_execute` emits an interactive `confirm` output event on the
configured `surface` and waits for the reply. Its payload names the `tool`,
the sub-agent that asks (`subagent`, empty for the creature itself),
the folder it runs in (`cwd`) and every argument: as text in `detail`, and
as `args`, a list of `{name, value}`; a list of objects, such as the `edits` of
`multi_edit`, has `items` too, the same list for each of them. Invisible and control characters are
written as escapes. A value over 64 KB is cut: its entry then has
`truncated: true` and `size`, the bytes of the whole value, `detail` says so
at the end of that value, and the payload's own `truncated` is true. The choices are `allow_once`, `allow_session`
("Always allow"), `deny` and `never_ask` ("Allow everything, never ask again"). `allow_session`
stops asking about that tool in this session: for every creature and
sub-agent of it, after a resume too, and lets through what they ask about it already.
The payload's `always` says what it covers: the tool, the pattern in the tool's
`allowed_as`, as `browser_*` for each browser tool, or `change_files` for `write`, `edit`, `multi_edit` and `notebook_edit`. `never_ask` ends all questions, in
[the whole KT](../guides/asking-before-changes.md). Any other
outcome (deny, cancellation, no answer within `timeout_s`, a bus error)
raises `PluginBlockError`, so the agent sees the rejection as a tool failure.

One exception lets a gated call through without asking: when the plugin has
no host agent to show the prompt on. That is the case before its `on_load`
has run, and in a host that loads plugins without an agent, such as the MCP
tool server.

Sub-agents follow the parent's gate: the question goes out on the parent's
output and names the sub-agent. With no output router on the parent the call is
denied. See [the parent's policies](../guides/sub-agents.md#the-parents-policies).

A creature spawned by a creature with permgate (`group_add_node`) runs permgate too, and so do the ones it spawns. It starts
from the spawner's options at that moment, even when its own config leaves
permgate off. What its own config sets can only make it stricter: a tool passes
unasked only where both let it pass, and the shorter `timeout_s` counts. "Always
allow" holds for it as well, since it belongs to the session. The question appears on the spawned creature's own
output, and lists of creatures show that creature as waiting. Where nobody can
answer, the call waits until `timeout_s` passes. A spawner without permgate passes
nothing on. Creatures started by a user are not affected.

Switched on or off by the user in one creature, it keeps that as the user's choice for this
creature and those it spawns: on, it asks also where the whole KT never asks, until that is said
anew; off, it lets through what it asks about now. See
[One creature](../guides/asking-before-changes.md#one-creature).

The web UI and TUI render the approval as an inline prompt on the
output stream; CLI surfaces it via the same output bus and replies
through the input loop. Headless deployments without a user surface
should disable permgate or set `timeout_s`, so an unanswered call is
denied instead of waiting forever. The model is then told that nobody was here to
answer. A turn that ends at its own `timeout` while it waits for an answer names
the open question in `TurnResult.error` and `TurnTimeoutError`.

### Example

```yaml
plugins:
  - name: permgate
    options:
      gated_tools: ["bash", "write", "edit"]
      allowlist: ["read", "grep", "glob"]
```

## `ui.apps`

Contributes the `canvas` tool: the agent makes pages (interactive HTML),
documents, code and images on the web UI canvas, each change a version. A page
is the full-page option for when inline UI is not enough. The tool, its guidance and its part of
`## Presenting your answer` are visible to the model only while an attached
client renders `kt.app`; a `canvas` entry under `tools:` keeps the tool in every
client and takes over the options it does not set. Implementation: `src/kohakuterrarium/builtins/plugins/apps/plugin.py`
and `src/kohakuterrarium/builtins/tools/canvas/tool.py`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `allowed_hosts` | str / list[str] | `common` | Hosts a page may load scripts, styles, fonts and images from: preset names (`common`, `fonts`, `tailwind`) and bare host names. `[]` = none. Data is requested only from hosts that the user allows above a page. |
| `default_surface` | `canvas` / `chat` | `canvas` | Where a new page opens. |
| `max_document_kb` | int | 256 | Largest page, document or code. |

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
`src/kohakuterrarium/builtins/kt_ui/markup/`.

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
- Blocks are read forgivingly, and a mistake costs only the part it is in (see
  [What a block may look like](../guides/chat-widgets.md#what-a-block-may-look-like)).
  When a part did not reach the user, or a block has no `</ui>`, the next model
  request carries one note that names it, with the props (and an example) of the
  components concerned.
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
with `/plugin enable ui.view` in the chat.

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
  sent from a client that does not (a terminal) gets "no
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

## `computer`

A desktop for each creature, with `computer_look` and `computer_do`. The plugin is on
for every creature and shows nothing until a place is turned on in **Settings >
Computer and browser**. Lists of plugins show it and [`browser`](#browser) as one entry,
**Computer and browser**, with a switch for each.

| Option | Default | Description |
| --- | --- | --- |
| `places` | `[]` | Places for this creature alone: `linux.docker`, `linux.wsl`, `linux.direct`, `android`, `windows.background`, `windows.seat`, `macos.background`. Empty means those of the settings. |

The slash command `/computer` lists the desktops that are kept, `/computer reset`
starts this creature's desktop over, and `/computer delete <id>` removes one. See the
[guide](../guides/computer-use.md).

## `browser`

An interactive Chromium per creature, driven by six tools (`browser_navigate`,
`browser_snapshot`, `browser_act`, `browser_screenshot`, `browser_tabs`,
`browser_eval`; see [built-ins](builtins.md#browser)). The plugin contributes
the tools, owns the browser session (shared with the creature's sub-agents),
and closes it when the creature stops, the plugin unloads, or it is disabled
at runtime. On for every creature, and visible once the browser is opened under
**Settings > Computer and browser**; see [Browser](../guides/browser.md#open-it).
Implementation: `src/kohakuterrarium/builtins/plugins/browser/plugin.py`;
the runtime is `src/kohakuterrarium/browser/`.

### Options

| Option | Type | Default | Purpose |
|---|---|---|---|
| `use` | enum | `settings` | `settings`, `on` or `off`: whether this creature has the browser. |
| `fresh` | bool | false | A browser of its own, empty at every start, without the kept logins. |
| `headless` | bool | true | Run without a window. |
| `channel` | str | null | Installed browser channel, e.g. `chrome` or `msedge`. |
| `executable_path` | str | null | Path of a Chromium-based browser. |
| `viewport` | `"WxH"` / `[w, h]` | `1280x800` | Page size in CSS pixels (width 320–7680, height 200–4320). |
| `profile_dir` | str | null | Profile directory for this creature alone; null = the shared, kept one. |
| `allow_hosts` | list[str] | `[]` | If not empty, the only hosts pages may reach. Patterns: `host`, `*.host`, `host:port`, `[v6]:port`. |
| `block_hosts` | list[str] | `[]` | Hosts pages may never reach; checked first. An IP address here also blocks names that resolve to it. |
| `allow_loopback` | bool | true | Allow loopback addresses (local dev servers). |
| `allow_private` | bool | true | Allow private, carrier-grade NAT and IPv6 unique-local addresses. |
| `allow_host_api` | bool | true | Allow the KohakuTerrarium servers on this machine (API, multi-node, MCP). |
| `secrets` | dict | `{}` | Secret names, each to `{env: VAR_NAME, origins: [...]}` (a non-empty list of `scheme://host[:port]`), for `type` actions; typed only into those origins, values redacted from results. |
| `nav_timeout_s` | float | 30 | Navigation timeout in seconds. |
| `action_timeout_s` | float | 5 | Per-action timeout in seconds; an action of `browser_act` counts as hanging after 60 s, or three times (this + 10 s) when longer. |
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
  and private addresses are open unless turned off; the ports of
  KohakuTerrarium's own servers on this machine are open unless `allow_host_api`
  is off or a sandbox without `host_api: allow` is on; link-local addresses (cloud metadata included) are always
  refused.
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
