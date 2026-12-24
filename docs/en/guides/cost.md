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
| Tokens and estimated cost of an open session | The session's Settings → **Cost**, or **Status** → **Usage** | In full screen (`ctrl+t`): Settings (`alt+5`) → **Cost** | |
| Tokens and estimated cost by model, since KT started | **Lab** → **Open stats** → **Tokens** | | |
| Tokens per turn of a saved session | **History** → **View** → **Cost** | | |
| What is left of a Codex or Grok subscription | Settings → **Providers** | | |
| A cheaper model | [Models and keys](models-and-keys.md) | `/model` | `kt model default <name>` |
| A cheaper model for compaction | Settings → **Models** → **Model for compaction** | In full screen: Settings → **Model for compaction** | |
| Who writes the session summaries | Settings → **Behaviour** → **Advanced** → **Session summaries** | | |
| Stop a creature at a limit | The session's Settings → **Tools & Plugins** → **Plugins** → `budget` | `/plugin` → `budget` | [`budget`](../reference/builtin-plugins.md#budget) under `plugins:` |

## How the cost is worked out

KT works out the price of every request when it is made, from one table of prices taken from the makers' own
price pages. The web page shows the rates of each model with the day they were read. The table knows the
cached price, the price of writing to a cache, the higher rates of very long requests and the faster service
tiers. An endpoint that reports the dollars itself, such as OpenRouter, is believed instead.

- **A subscription** (Codex, Grok, Kimi Code, GLM Coding, OpenCode Go) shows *part of your subscription*, with
  what the same tokens would cost by API beside it. That amount is not charged.
- **A model without a known price** is named as such, with its tokens. They are in no amount.
- **Older sessions**, recorded without a cost, are estimated from their tokens.

KT has no page that adds up all sessions. Ask a [Gems](gems.md), or an outside agent that manages this
KT: it can tell what was used today and in the last days, by session, creature and model, and what is
left of a Codex or Grok subscription.

Sub-agents are counted: in the totals, and in a row of their own. Compactions are counted at the price of the
model that wrote them. Pictures, videos and the one-line session summaries are not in the amounts. The bill of your provider is what counts.

A provider of your own that a flat plan pays for: add `subscription: true` to its entry under `backends:` in
[`llm_profiles.yaml`](../reference/configuration.md).

## What spends tokens

- **Every turn** sends the conversation so far. A long conversation costs more per turn than a short one.
- **Sub-agents** and **spawned creatures** have conversations of their own.
- **Compaction** asks a model for a summary when the context fills up.
- **Session summaries**, the one line in History, take one short call after the first turn, every few
  turns, and after a compaction. With **First prompt**, **Compaction summary** or **Off** there is no call.
- **[Gems](gems.md)** wake by themselves at least once a day, and **triggers** start turns without you.

## Spend less

- Give helpers a cheaper model: `model` on a [sub-agent](sub-agents.md#override-prompts-limits-or-models),
  **Model for compaction** for [compaction](sessions.md#compaction) of every creature.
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
