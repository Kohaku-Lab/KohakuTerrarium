---
title: Prompt aggregation
summary: What the framework injects into a turn, in what order, and under what condition.
tags:
  - concepts
  - impl-notes
  - prompt
---

# Prompt aggregation

## The problem this solves

An agent's "system prompt" is not one string, and it is not even one payload.
Two things reach the model every turn:

1. the assembled system prompt, and
2. the native tool schemas, which the provider carries separately.

For a 20-callable creature the schemas are the larger half. Any accounting that
looks only at the prompt is measuring the smaller one.

The framework owns both. What it injects is everything the creature author
cannot know: how dispatch works, what a background job means, which channels
exist right now, how arriving messages are tagged. The creature owns who it is.

## The governing rule

**Every framework section is gated, and a block whose subject does not exist is
not emitted.** An inapplicable block is worse than a missing one, because it
teaches the model something false — call syntax for a creature using native
function calling, or channel etiquette for a creature with no channels.

## Options considered

- **Hand-written prompts.** Fragile; breaks whenever a tool is added.
- **Always-full documentation.** Complete but unaffordable — tool docs alone ran
  to tens of kilotokens.
- **Load-on-demand.** Ship names and descriptions, let the agent pull the rest
  through `info`. This is the industry's progressive-disclosure pattern, and it
  is what `standard` mode does.
- **Per-tool choice.** The trade-off is not the same for every tool: a tool with
  three interacting policy flags is worth inlining, a file reader is not.

## What we actually do

### Three tiers, selected per creature and per tool

`tool_doc_mode` picks the default; a `tools:` entry may override it.

| Mode | Description | Usage tier | Parameter schema |
| --- | --- | --- | --- |
| `brief` | yes | no | present, prose stripped; first use gated on `info` |
| `standard` *(default)* | yes | no | present, full |
| `full` | yes | **inlined** | present, full |

The tiers map onto the documentation files themselves. Each file in
`builtin_skills/` splits at `## Reference`: everything above is the **usage**
tier that `full` inlines, everything below is reachable only through `info`, in
every mode.

```yaml
tool_doc_mode: standard          # creature default

tools:
  - { name: read,       type: builtin }
  - { name: multi_edit, type: builtin, doc_mode: full }
```

### Section order and gating

`prompt/aggregator.py:prompt_sections` emits these in a fixed order, so
provider-side prompt caching sees a stable prefix:

| # | Section | Emitted when |
| --- | --- | --- |
| 1 | Creature base prompt | always |
| 2 | `## Presenting your answer` | a plugin returns a `presentation_contribution()` |
| 3 | `## Execution model` | `include_hints_in_prompt` and a visible tool or sub-agent; see below |
| 4 | `## Untrusted content` | `include_hints_in_prompt` |
| 5 | `## Available Functions` | `tool_format != "native"` |
| 6 | `## Function Documentation` | any tool resolves to `full` |
| 7 | `## Tool guidance` | some tool returns a `prompt_contribution()` |
| 8 | Plugin contributions | a registered plugin returns content |
| 9 | `## Skills` | the skill registry is non-empty |
| 10 | `## Calling functions` | `tool_format != "native"` |
| 11 | `## Output format` | `include_hints_in_prompt` and `tool_format != "native"` |
| 12 | The working folder and the system, one line | `include_hints_in_prompt` and a visible tool that works in a folder; the folder is left out when the base prompt names it, the system when the tools work at another place |
| 13 | The other place | the tools of the creature work on another computer |
| 14 | `## The graph` | the creature can call `group_add_node`, or as 15 |
| 15 | `## Working with the group` | the creature shares its graph with others, or has channels or wires |
| 16 | `## Your place in the group` | as 15: its name, channels and output wires |
| 17 | `## Your team` | the creature shares its graph with others |

The order goes from the general to the special: who the creature is, how it answers,
what holds for every call, what it can do, and last what belongs to this session. That part
differs from session to session, so the text before it stays the same for the cache of a
provider.

Each thing is said once, where it is needed: what holds for every call in the sections,
what one call needs at the tool, the rare case below `## Reference`.

Sections 14 to 17 are rendered by `terrarium/runtime_prompt.py` into a
sentinel-bounded block and composed again on every topology change, so they cannot
go stale. `## The graph` says what a group is, a graph of equals and not a tree, and when
to use a message, a channel or an output wire. A creature alone has it when it can spawn
others, since it decides about a team before it has one; a creature that can spawn none
costs zero bytes while it is alone. The moment a creature is wired, the other three
appear beside it. They do not repeat what the descriptions of the group tools say, and
what changes with each channel or wire stands in a section of its own, so that such a
change is told without the rest.

### Changes during a conversation

A provider caches a conversation from its beginning: tools, system prompt, then
messages. Once a request has gone out, KT therefore keeps the system prompt, the
pins and the tool list of that request as they are. Before each request
`core/agent/prompt/` compares what the model was told with what holds now, section
by section, asks the plugins for their `get_prompt_content`, and puts the difference beside the newest message, as text the user does
not see:

- a new or changed section in full, a section that ended or is as before in one line;
- a tool that is off, hidden or gone in one line. Its schema stays in the list, and a
  call to it does not run;
- a tool whose schema changed with the arguments that differ;
- a new tool as an addition where the provider takes one: Anthropic's own API with
  Claude Opus 4.8, Sonnet 5.5, Haiku 5.5, Fable 5 and later, and OpenAI's Responses
  WebSocket with GPT-5.4 and later. If it refuses the request all the same, KT sends it
  again at once with the tool in the tool list, and until KT ends it does so for this
  provider and model from the start.

Several changes before a request make one addition, and a change that was taken back
makes none.

The system prompt is built anew, and the additions leave the context, after a
compaction or a clear, for `update_system_prompt(..., replace=True)`, for another model
or provider, for a new tool that the provider cannot add, for a changed tool that runs at the provider, for a changed pin with a
picture, and when there are changes to tell after a rest longer than the provider keeps
its cache (`llm/cache_lifetime.py`: 5 minutes or 1 hour for Claude, 30 minutes or 12
hours for GPT-5.6 and later, 24 hours for earlier GPT models and where the provider
states nothing). A resumed session goes on with the prompt it was saved with.
`agent.get_system_prompt()` and `/system_prompt` give what holds now;
`agent.prompt_changes()` names the parts that the sent prompt does not have yet.

### Schema construction

`core/tools/schemas.py` states framework semantics once rather than per tool:

- `run_in_background` appears only on tools declaring `supports_background`.
  Mid-flight promotion (`core/agent/tools/dispatch.py`) covers a direct call that turns
  out to be slow, and a command that was started for the background: that one is
  promoted once it has started, so the model reads its first output.
- Sub-agent context isolation is explained in `## Execution model`, not inside
  every `task` parameter.
- A tool `description` is capped at 160 characters and carries a "Not for …"
  clause wherever a confusable sibling exists. It is the always-loaded tier and
  the field the model routes on.

### Framework hints

Six canonical, overrideable blocks in `prompt/framework_hints.py`:
`framework.execution_model`, `framework.call_syntax`, `framework.output_model`,
`framework.untrusted_content`, `framework.group_model`,
`framework.group_growth`. Package-level `framework_hints:` in `kohaku.yaml`
merge under creature-level `framework_hint_overrides`; an empty string omits a
block entirely.

An override replaces a block's text but not its gate: the block still appears
only when its subject exists. One of `framework.group_model` stands for `## The graph` and
`## Working with the group` together. `## Execution model` is built from parts, each
kept only while its subject is visible (after plugin visibility, missing
renderers and turned-off tools):

| Part | Kept when |
| --- | --- |
| Tool results arrive in the next invocation | always (while the section exists) |
| Write a call and nothing beside it | `tool_format != "native"` |
| Sub-agents run in the background by default | a visible sub-agent |
| Tools that accept `run_in_background` | a visible tool declaring `supports_background` |
| Background work reports once; say what was started, do not poll or duplicate it | either of the two above |
| Servers, watchers and daemons may never finish; start them in the background | a visible background-capable tool |
| Sub-agent calls are context-isolated | a visible sub-agent |

A `framework.execution_model` override is literal text. It replaces all of
these parts and is not split by the part gates.

Call-syntax examples are **generated** from the active format definition rather
than written by hand, so they cannot drift from what the parser accepts.

## Invariants preserved

- **The sent beginning stays.** What was sent once goes out byte for byte again until
  the prompt is built anew (`tests/integration/creature/test_sent_prompt.py`).
- **Deterministic.** Same config plus registry plus plugin set yields a
  byte-stable prompt.
- **No duplication across payloads.** Anything the provider already carries as
  schema is not repeated in prose.
- **Gates are two-way.** Each section's presence *and* absence is asserted in
  `tests/unit/prompt/test_aggregator.py`.
- **Budgeted.** `tests/integration/creature/test_prompt_budget.py` fails the build if the
  framework payload for the reference creature exceeds its target.
- **Documentation cannot drift.** `tests/unit/test_tool_doc_shape.py` asserts
  each tool's class description equals its file's, and that every schema-backed
  tool has a doc file and vice versa.

## Where it lives in the code

- `src/kohakuterrarium/prompt/aggregator.py` — the composition function.
- `src/kohakuterrarium/prompt/framework_hints.py` — the canonical blocks.
- `src/kohakuterrarium/prompt/tool_contributions.py` — `## Tool guidance`.
- `src/kohakuterrarium/core/tools/schemas.py` — native schema construction.
- `src/kohakuterrarium/modules/tool/doc_mode.py` — tier resolution.
- `src/kohakuterrarium/terrarium/runtime_prompt.py` — the live graph block.
- `src/kohakuterrarium/builtin_skills/` — the tiered documentation corpus.

## See also

- [Plugin](../modules/plugin.md): contributing a prompt section at runtime.
- [Tool](../modules/tool.md): how tool documentation is registered.
- [tool_doc_mode, tool_format, include_* in reference/configuration.md](../../reference/configuration.md)
