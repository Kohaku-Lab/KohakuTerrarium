---
title: Cost
summary: See what a session spends, what uses tokens without being asked, and how to spend less or stop a creature at a limit.
tags:
  - guides
  - cost
  - usage
---

# Cost

What a creature costs is what its model provider charges for the tokens. This page is for seeing
what was spent, knowing what spends it, and setting limits.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Tokens and estimated cost of an open session | The session's Settings → **Cost** | In full screen (`ctrl+t`): Settings (`alt+5`) → **Cost** | |
| Tokens per turn of a saved session | **History** → **View** → **Cost** | | |
| What is left of a Codex or Grok subscription | Settings → **Account** | | |
| A cheaper model | [Models and keys](models-and-keys.md) | `/model` | `kt model default <name>` |
| Who writes the session summaries | Settings → **Creature runtime** → **Session summaries** | | |
| Stop a creature at a limit | The session's Settings → **Tools & Plugins** → **Plugins** → `budget` | `/plugin` → `budget` | [`budget`](../reference/builtin-plugins.md#budget) under `plugins:` |

## How the estimate is made

KT multiplies the tokens by the list price of the model, where it knows one. Cached input counts at the
cached price. A model without a known price shows no amount, and a subscription is not charged by
the token at all, so the bill of your provider is what counts.
KT has no page that lists prices; your provider has them.

On the web page the token totals include the sub-agents; the estimate covers only the conversations listed.

## What spends tokens

- **Every turn** sends the conversation so far. A long conversation costs more per turn than a short one.
- **Sub-agents** and **spawned creatures** have conversations of their own.
- **Compaction** asks a model for a summary when the context fills up.
- **Session summaries**, the one line in History, take one short call after the first turn, every few
  turns, and after a compaction. With **First prompt**, **Compaction summary** or **Off** there is no call.
- **[Gems](gems.md)** wake by themselves at least once a day, and **triggers** start turns without you.

## Spend less

- Give helpers a cheaper model: `model` on a [sub-agent](sub-agents.md#override-prompts-limits-or-models),
  `compact_model` for [compaction](sessions.md#compaction).
- Choose a lower reasoning effort, a variation of the model.
- Start a new session for a new task, or use `/compact` in a long one.

## Stop at a limit

The `budget` plugin counts model calls, tool calls and seconds of model time, not money. At the first number the
creature is told to finish; at the second it is stopped:

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
```

A limit on the money itself is set at the provider, for example a monthly limit on the key.

## See also

- [`budget`](../reference/builtin-plugins.md#budget): every option.
- [Models and keys](models-and-keys.md): change the model.
