---
title: Sub-agent
summary: Nested creatures spawned by a parent for bounded tasks, with their own context and a subset of tools.
tags:
  - concepts
  - module
  - sub-agent
---

# Sub-agent

## What it is

A **sub-agent** is a nested creature spawned by a parent for a bounded
task. It has its own LLM conversation, its own tools (usually a subset
of the parent's), and its own (small) context. When it finishes, it
returns a condensed result and disappears.

The slides summary: *actually also a tool*. From the parent
controller's point of view, calling a sub-agent looks exactly like
calling any other tool.

## Why it exists

Context windows are finite. A real task ("explore this repo and tell
me how auth works") can involve hundreds of file reads. Doing that
exploration in the parent's conversation blows the budget for the main
work. Doing it in a sub-agent usually spends a separate budget and returns
just the summary.

That budget is configurable. Sub-agents can have their own
multi-axis runtime budget (turns, tool calls, and optionally walltime),
let them run unbounded, or make them share the same legacy iteration
budget as the parent. The builtin inspection helpers are only reminded to
finish, every 12 model calls and every 40 tool calls. They do not opt into
automatic compaction. Service presets retain their separate defaults. Partial
reports name gaps.

A second reason: **specialisation**. A `critic` sub-agent prompted
specifically for review decisions will outperform a general agent
doing review as a side task. Sub-agents let you wire a specialist into
a generalist workflow without rewriting the generalist.

## How we define it

A sub-agent is a creature config + a parent registry. When spawned:

- it inherits the parent's LLM and tool format,
- it is given a subset of tools (the `tools` list in its sub-agent config),
- it asks its model and runs its tools the way a creature does, until an answer
  has no more calls,
- it may have its own unified `budget` plugin options (`turn_budget`, `tool_call_budget`, optional `walltime_budget`),
- it can additionally inherit the parent's legacy iteration budget, get its own
  `budget_allocation`, or run without a shared budget at all,
- its result reaches the parent like that of a tool: within the turn when the
  parent waits for it, otherwise as a `tool_complete` event.

A sub-agent runs to completion and returns once. The user reads the parent's
answer; the web UI's sub-agent panel shows the sub-agent's own conversation.

A running sub-agent takes messages: the web UI's sub-agent panel sends
them, and the sub-agent reads them before its next model call.

## How we implement it

`SubAgentManager` (`modules/subagent/manager.py`) spawns `SubAgent`s
(`modules/subagent/base.py`) as `asyncio.Task`s, tracks them by
job id, and delivers completions as `TriggerEvent`s.

A sub-agent is a tool of its parent and cannot spawn sub-agents itself;
nested collaboration belongs to the terrarium graph. The parent can stop one with
`stop_task` and the user from the interface: its open tool calls are stopped, and the
result holds what it said so far. Runtime budgets are enforced by
the unified `budget` plugin, configured through `plugins[].options` with axes
such as `turn_budget`, `tool_call_budget`, and optional `walltime_budget`.
Auto-compaction is enabled separately with the `auto-compact` pack (which expands
to `compact.auto`). Shared legacy iteration budgets are resolved at spawn time:
`budget_allocation` wins, otherwise `budget_inherit: true` reuses the parent's
budget object if one exists.

Builtin task helpers: `explore` and `critic`; `fork` is there by default and
starts from a snapshot of the parent's context. Service presets: `summarize`,
`memory_read`, and `memory_write`. kt-biome creatures expose the two task
helpers. Unavailable builtin names in older configs produce warnings and
are skipped rather than preventing startup.

## What you can therefore do

- **Investigate / review.** Lightweight helpers answer bounded questions or
  assess supplied artifacts. The parent owns planning and decisions; graph
  creatures own substantial implementation or research assignments.
- **Vertical-inside-horizontal.** A terrarium creature that itself
  uses sub-agents, mixing axes of multi-agent.

## Don't be bounded

Sub-agents are optional. A creature with tools alone is fine for
most short tasks. And because "sub-agent" is conceptually "a tool
whose implementation happens to be an entire agent," the distinction
can blur: a tool could spawn an agent in Python, and from the LLM's
point of view that is indistinguishable from a sub-agent call.

## See also

- [Tool](tool.md): the "also a tool" framing.
- [Multi-agent overview](../multi-agent/README.md): vertical (sub-agents) vs horizontal (terrariums).
- [Sub-agent guide](../../guides/sub-agents.md): configuring builtin/inline sub-agents, budgets, and runtime plugins.
- [Sub-agents in reference/builtins.md](../../reference/builtins.md): the kit bag.
