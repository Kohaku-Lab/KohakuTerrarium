---
title: Sub-agents
summary: Configure bounded inspection helpers, service presets, custom sub-agents, and budgets.
tags:
  - guides
  - sub-agent
  - budget
---

# Sub-agents

Sub-agents are private vertical delegation inside a creature. `explore` and
`critic` start with their own prompt and the supplied task, not the parent's
conversation. The default-on `fork` helper instead inherits a detached snapshot
of the parent's effective context. Lightweight helpers inspect; graph creatures
own substantial delegated work. The parent retains planning and decisions.

## Where to set it

| To do | Web page, desktop app | ktui | Files |
|---|---|---|---|
| Give a creature sub-agents | **Studio** → the creature → **What it is made of** → **Sub-agents** | | `subagents:` in its config |
| Choose their model, prompt and limits | | | The entry under `subagents:` |
| Give every creature that works in a project a sub-agent | | | [`.kt/subagents/NAME.md`](#sub-agents-of-a-project) in the project |
| See them all, switch one off for a creature | **Settings** of the conversation → **Tools & Plugins** → **Sub-agents** | Settings → Tools; `/module disable NAME` | |
| Watch or stop a running one | Its block in the chat | Work (`alt+3`) | |

## Files named in a task

A sub-agent is told the working folder of its parent, once, below its task. When
the task names a file that is not there as written, such as `bar.py`, but fits a
file the parent read, edited or was shown, KT adds one line with the full path:

```
[Known files with these names: bar.py = src/deep/bar.py]
```

The sub-agent's block in the chat shows the line too, and a message you type to
a running sub-agent gets one the same way. `group_send` and
`group_add_node` do the same; a creature in another folder or on another machine
is told whose folder the files are in, with absolute paths.

## When one is stopped

You can stop one in the interface; the creature does it with `stop_task`. Its open
tool calls are stopped with it, and the creature is told who stopped it and reads
what the sub-agent had said so far. When the model does not answer, a sub-agent
waits and tries again like its creature, and goes on with the creature's new model
when you choose another one. After KT was killed, the session holds what a
sub-agent had done until at most 15 seconds before; the run counts as stopped.
However you open the session again, in the app or with `kt resume`, the creature
is told which tools and sub-agents were cut off.

## Builtin task helpers

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore:** answer a bounded workspace question. Supply the question, search
  scope, and existing findings. Returns an answer, file evidence, and coverage
  limits. Not implementation, planning, or an unnecessary extra hop for a known file.
- **critic:** independently review a specified change, artifact, or proposal.
  Supply the target, requirements, scope, and a diff for change reviews. Returns
  evidence-backed findings and coverage. No fixing, broad audits, or test suites.

Both use only `read`, `glob`, `grep`, and `tree`. There is no shell access: the
parent supplies command output or diffs when needed. `can_modify: false` alone
is not a sandbox for custom tools; the builtin tool selection excludes writers
and shell execution. Policies for additional capabilities belong in plugins.

### Defaults

| Setting | Both helpers |
| --- | --- |
| Reminder to finish | every 12 model calls and every 40 tool calls |
| `max_turns`, whole-run `timeout` | None |
| Automatic compaction | Not enabled by the preset |

`explore` follows the per-sub-agent model mapping and otherwise uses the parent.
`critic` explicitly inherits the parent's model unless overridden in its entry.
A fast tool-capable profile can be selected for exploration without forcing a
weaker model on independent review.

At a reminder the helper is asked to finish with a report of what it has. Nothing
stops it; `stop_task` or the interface does. To cap a run, give the entry
`max_turns`, `timeout`, or a budget with a hard limit: at the hard limit the plugin
blocks tools but allows text reporting, and reaching `max_turns` reports failure
with the collected text retained.

Partial or blocked reports must name missing
context, unchecked scope, and the next useful check. Runtime success means the
agent returned normally, not that its findings establish complete coverage.

### Override prompts, limits or models

Every field given on the entry replaces that field of the preset; the rest stays.

```yaml
subagents:
  - name: explore
    type: builtin
    max_turns: 18
    timeout: 900
    model: my-fast-profile
    plugins:
      - name: budget
        options:
          turn_budget: [10, 16]
          tool_call_budget: [30, 50]
```

```yaml
subagents:
  - name: critic
    type: builtin
    extra_prompt: "End with PASS or FAIL."   # added after the preset's text
  - name: explore
    type: builtin
    system_prompt: "Answer from the tests only."   # or prompt_file: replaces it
    tools: [glob, grep, read]
```

`kt doctor <creature>` names a field that means nothing.

The `plugins` list replaces the preset's list. With both a hard model-call budget and `max_turns`, keep
a reporting allowance between them. `timeout` limits
the whole run, without the time the run waits for a person's answer. The budget plugin's current `walltime_budget` measures time around LLM
calls, not total elapsed time including tools; do not use it as a whole-run timer.

## Context forks and `/btw`

Every creature registers the builtin `fork` helper by default, even with no
`subagents:` list. It answers a bounded side task using a snapshot of the
parent's current effective branch. This does **not** change `explore` or `critic`:
continue supplying self-contained questions and evidence to those fresh-context
helpers.

`fork` has only `read`, `glob`, `grep`, and `tree`: no writes, shell, graph
coordination, or recursive delegation. It inherits the parent's model but must
use an isolated provider instance. A provider without a working `fork()` that
returns a distinct instance is rejected; KT never silently reuses the parent's
provider. The preset has the same reminders as `explore`, no automatic
compaction, and no shared parent iteration budget. Inherited tool inventories are background, not
capabilities granted to the child.

Like every sub-agent, a context fork [follows the parent's policies](#the-parents-policies).

Disable the builtin and user side conversations at the creature level:

```yaml
fork_enabled: false
```

An explicit `subagents:` entry named `fork` overrides the implicit preset when
forks are enabled. For example, to override its timeout:

```yaml
fork_enabled: true                 # default; can be omitted
subagents:
  - name: fork
    type: builtin
    timeout: 300
```

### Ask without interrupting the main task

```text
/btw What does the error we just saw mean?
/btw --continue Which file should I inspect next?
/btw --more
/btw --open
/btw --stop
```

The last four go on with the newest side conversation. A plain `/btw` lists all of them
with an ID each; put the ID behind the command (`/btw --open agent_fork_1a2b3c4d`) to
mean an older one.

`/btw` is a user-facing side conversation, not a new parent turn. Neither its
question nor its answer becomes parent LLM input, and completion does not wake
the parent controller. It can run while the parent is busy. A follow-up continues
the side transcript, not a fresh snapshot of the parent's latest conversation;
wait for completion or stop the side run before continuing it. What it costs counts
for the creature, in a row of its own in `kt usage`, and towards its
[money limit](cost.md#stop-at-a-limit). When that limit stops a question, `--more`,
or the button in its window, allows more and takes the same question up again.

With session persistence enabled, the transcript is saved under the same
sub-agent run and job ID, with source provenance and an inherited-message count.
You can reopen and continue it after restoring the session. The visible side
transcript hides the inherited parent prefix; hiding is a presentation boundary,
not redaction from the saved context. `/btw --stop` stops the side job, not the
parent. With `fork_enabled: false`, `/btw` returns a disabled error.

The web side-conversation panel shows the same “KohakUwUing…” indicator as main
chat, and the button to stop it, while that side run is active, including follow-ups. Display names start
with a short label from the side question instead of the internal job ID. For
persisted Studio sessions, the existing session-summary settings also refine
side titles in the background using only the side exchanges, never the inherited
parent history. Disabling summaries keeps the initial label; reopening and
follow-ups preserve the title. Job IDs remain available for command addressing.

The controller can also call `fork` as a normal sub-agent; that result follows
normal controller result routing. This is distinct from user-audience `/btw`.
The existing **`/fork` command is unchanged**: it copies a session into a separate
`.kohakutr` file, rather than starting a context-aware side task.

For programmatic snapshots, see [`Agent.capture_context()`](../reference/python.md#context-snapshots).

## Service presets

`summarize`, `memory_read`, and `memory_write` remain available with their
existing service-specific behavior. They are not automatically added to
kt-biome's general creature. Their existing budget defaults are 40/60 model
calls and 75/100 tool calls, with the `auto-compact` plugin pack selected.

## Migration from older configurations

`worker`, `plan`, `research`, `coordinator`, and `response` are no longer builtin
sub-agents.
Unknown or removed builtin entries produce a warning naming the entry and are
skipped, including in strict startup. Valid entries still register and the
creature remains runnable. Updating KT before kt-biome therefore does not brick
an older creature configuration.

Update kt-biome or remove stale entries. Keep planning with the parent, assign
substantial work to graph creatures, or declare a custom sub-agent if an
application specifically needs one. Python imports from removed builtin preset
modules must be migrated; this compatibility behavior covers config loading.

## Custom sub-agents

Custom configurations remain supported; the small builtin roster does not
restrict the runtime's general capabilities.

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    description: Map dependency edges without editing files
    system_prompt: |
      Map the requested import relationships. Return file evidence and gaps.
    tools: [glob, grep, read, tree]
    can_modify: false
    max_turns: 14
    timeout: 600
    plugins:
      - name: budget
        options:
          turn_budget: [8, 12]
          tool_call_budget: [24, 40]
```

Inline entries support `SubAgentConfig` fields such as prompts, tools,
models, plugins, compaction, `max_turns`, and `timeout`. Runtime budget
axes live under the budget plugin's `options`, not directly on `SubAgentConfig`.
Use module-backed configs when an application needs shared Python definitions.

## Sub-agents of a project

A project can keep sub-agents in its folder. Every creature that works there has them, without a
change to its config. Each is a file `.kt/subagents/NAME.md`:

```markdown
---
description: Reviews a change for security. Use it before a release.
tools: [read, grep, glob]
---
You review the change you are given. Name file and line of every finding.
```

| Setting | |
|---|---|
| `description` | needed: what it does and when to use it. The creature chooses by it |
| `name` | otherwise the name of the file; letters, digits, `_` and `-` |
| `tools` | otherwise `read`, `glob`, `grep` and `tree`. It gets those that the creature has too |
| `model` | the name of a model in KT; otherwise the model of the creature |
| `max_turns`, `timeout` | limits, otherwise none |
| `can_modify` | whether the creature is told that it changes files; otherwise the tools decide |

- The folders from the root of the repository to the working folder count, the nearest one first.
- A new or changed file counts from the next request to the model, also in a running conversation.
  When a creature moves to another folder, it gets the sub-agents of that one.
- A sub-agent of the creature's own config goes before one of the project with the same name.
- A file that cannot be used is left out; the creature and you are told why.
- Such a file runs no code of its own, and the [policies of the parent](#the-parents-policies) hold
  as for every sub-agent.

`project_subagents: false` in a config leaves them out. The plugin `project_agents` of
[kt-biome](https://github.com/Kohaku-Lab/kt-biome) also reads the agents that a project keeps for
Claude Code (`.claude/agents`) and Codex (`.codex/agents`); its creature `general` has it on.

## The parent's policies

Every sub-agent follows the authorization policies its parent runs: builtin and
custom ones, context forks and `/btw`, and those that plugins or slash commands
start. The builtin `sandbox` and `permgate` are such policies.
They are checked live, for each tool call, after the sub-agent's own plugins have
seen it; the sub-agent's own plugins still apply and can only add limits. Parent
budgets, context hooks and lifecycle hooks are not shared.

With `permgate` on the parent:

- The question appears where the parent's own questions appear and names the
  sub-agent: `Allow it to write notes.md? (sub-agent worker)`.
- "Always allow" holds for the whole session: a tool allowed on the parent's question
  is not asked about in a sub-agent, and the other way round.
- A background sub-agent waits for the answer while the parent goes on. Without
  an answer it waits until `timeout_s` passes (the call is then denied) or until
  the job is stopped; its own `timeout` stands still while a question of the run
  is open. Where nobody can answer (`kt run --task`, a script without a UI) the
  `timeout` keeps running and ends the wait; set `timeout_s` or an `allowlist`
  there.
- `permgate` in `default_plugins` stays with the parent; sub-agents follow it
  there and get no copy of their own. A `permgate` in a sub-agent's own `plugins:`
  has nobody to ask: it refuses every tool it gates, and the log says so when the
  sub-agent starts. Set it on the parent instead.

If the parent's policies or their options change while a question is open, that
call is blocked and can be tried again. Custom plugins opt in with
`inherit_fork_policy = True`; see
[authorization policies for sub-agents](../reference/plugin-hooks.md#authorization-policies-for-sub-agents).
These are authorization checks for known tools, not an OS sandbox for arbitrary
custom tool code.

## Parent budgets and compaction

Budget plugins are instantiated per run. Their model/tool accounting is separate
from the optional legacy parent iteration pool. At runtime, `budget_allocation`
selects an isolated legacy allocation; otherwise `budget_inherit: true` can
reuse the parent's iteration pool. A shared pool can stop a child earlier than
its own limits. For builtin overrides, use the supported `plugins`, `max_turns`,
and `timeout` options rather than assuming every config field is overlaid.

For custom agents requiring longer contexts, opt into compaction explicitly:

```yaml
subagents:
  - name: document_reader
    type: custom
    system_prompt: "Read the supplied documents and report evidence and uncertainty."
    tools: [read, grep]
    default_plugins: [auto-compact]
    compact:
      max_tokens: 120000
      threshold: 0.75
      keep_recent_turns: 4
    max_turns: 30
    timeout: 900
    plugins:
      - name: budget
        options:
          turn_budget: [20, 28]
          tool_call_budget: [40, 60]
```

The `auto-compact` pack selects `compact.auto`; a `compact` block configures the
manager. The three inspection presets do not select either by default. Prefer a
smaller question or a graph creature over silently extending a lightweight run.
