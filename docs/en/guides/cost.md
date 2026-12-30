---
title: Cost
summary: See what a session spends, what uses tokens without being asked, and how to spend less or stop a creature at a limit.
tags:
  - guides
  - cost
  - usage
---

# Cost

What a creature costs is what its model provider charges for tokens, pictures and videos. This page is for seeing
what was spent, knowing what spends it, and setting limits.

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Tokens and estimated cost of an open session | The session's Settings → **Cost**, or **Status** → **Usage** | In full screen (`ctrl+t`): Settings (`alt+5`) → **Cost** | |
| Tokens and estimated cost by model, since KT started | **Lab** → **Open stats** → **Tokens** | | |
| Tokens per turn of a saved session | **History** → **View** → **Cost** | | |
| What was used since you were last here, by session | The line at the foot of the **Lab** | | |
| What all sessions used in the last days | | `/usage` | `kt usage`, `kt usage 30` |
| What a [Gems](gems.md) used, with the sessions it started | Its page, below its name | `/usage` | |
| What is left of a Codex, Grok or Claude Code subscription | Settings → **Providers** | `/usage` | `kt usage` |
| A cheaper model | [Models and keys](models-and-keys.md) | `/model` | `kt model default <name>` |
| A cheaper model for compaction | Settings → **Models** → **Model for compaction** | In full screen: Settings → **Model for compaction** | |
| Summarize a long conversation before the cache runs out | Settings → **Models** → **Compact while idle** | In full screen: Settings → **Compact while idle** | `kt config compaction set when_idle on` |
| Who writes the session summaries | Settings → **Behaviour** → **Advanced** → **Session summaries** | | |
| Stop a creature at a limit | The session's Settings → **Tools & Plugins** → **Plugins** → `budget` | `/plugin` → `budget` | [`budget`](../reference/builtin-plugins.md#budget) under `plugins:` |

## How the cost is worked out

KT works out the price of every request when it is made, from one table of prices taken from the makers' own
price pages. The web page shows the rates of each model with the day they were read. The table knows the
cached price, the price of writing to a cache, the higher rates of very long requests and the faster service
tiers. An endpoint that reports the dollars itself, such as OpenRouter, is believed instead.

- **A subscription** (Codex, Grok, Kimi Code, GLM Coding, OpenCode Go) shows *part of your subscription*, with
  what the same tokens would cost by API beside it. That amount is not charged.
- **A model without a known price** is named as such, with its tokens. They are in no amount until you
  [give its price](#give-a-model-its-price).
- **Older sessions**, recorded without a cost, are estimated from their tokens.

`kt usage` adds up all sessions of the last days, by day, model, purpose, creature and session. A [Gems](gems.md),
or an outside agent that manages this KT, tells you the same when you ask. What [raising creatures](raising-creatures.md)
in Studio used is one line, **Studio**.

Sub-agents, side conversations (`/btw`), session summaries and web searches by a model are counted: in the totals, and in a row of their own, with `/btw` in one apart from the sub-agents. So are creatures that left the session: **Status** lists them under the creatures, folded, with what each used; one click opens its conversation.
Pictures and videos are counted as such, by number, model and size: at the price per picture or per second of the
maker's list, or by the tokens the service reports for a picture. One without a price is named as not priced. The
embeddings of the history search are counted by their tokens when a service makes them; a model on this computer costs
nothing.
Compactions are counted at the price of the model that wrote them. So are requests that broke off or were stopped, as
far as the provider told their tokens: Anthropic tells the input at the start, OpenAI-style services and Codex tell
everything only at the end. What a provider did not tell is not in the amounts. The bill of your provider is what
counts.

### Give a model its price

For a model of your own server, one KT has no price for, or one you pay another price for: Settings → **Models** →
the model → **All settings** → **Price**. In ktui it is in **edit** of the model under `/config`, and in
[`llm_profiles.yaml`](../reference/configuration.md) it is the `price:` of a preset:

```yaml
presets:
  big-one:
    provider: my-server
    model: big-one-70b
    price: { input: 0.4, output: 1.2, cached: 0.1 }
```

The numbers are dollars for a million tokens. Input and output are needed; where the price of cached input or of
writing to the cache is missing, that costs what input costs. For a free model give 0. Your price holds wherever KT
counts money: in the session, in `kt usage` and for [limits](#stop-at-a-limit). A model with a price of yours is
marked *your price*. In saved sessions and in `kt usage`, answers recorded without a price get yours too; a running
session and a limit count with it from then on. What was already worked out stays. A model that a subscription pays for still counts for no limit.

A provider of your own that a flat plan pays for: add `subscription: true` to its entry under `backends:` in
[`llm_profiles.yaml`](../reference/configuration.md).

## What spends tokens

- **Every turn** sends the conversation so far. A long conversation costs more per turn than a short one.
- **Sub-agents** and **spawned creatures** have conversations of their own.
- **A web search** with the Codex or DeepSeek backend is one request to that model.
- **A picture or a video** is charged by itself, beside the conversation. A video costs by its seconds.

Without being asked:

| What | When | How often at most |
|---|---|---|
| **[Gems](gems.md)** | They wake at the times of their rhythm, at a time they chose, and for news of sessions | The rhythm, plus `calm_wakes_per_hour` (6) for news |
| **Timers and schedules** | At their times | Once per time; an interval counts from the end of the last turn |
| **[Drives](goal.md)** with a goal, unless `autonomy=manual` | When their last turn ends, and no creature or background job it gave work to still works | One turn after another; after two that got nothing done the pause grows from a minute to an hour |
| **[Creatures wired in a circle](terrariums.md#creatures-wired-in-a-circle)** | At every turn end of the other | Until one has nothing to say; from the third round on both are told of the circle |
| **Compaction** | When the context fills up | Once in 30 seconds; after failures the pause grows to 10 minutes |
| **[Compact while idle](sessions.md#compact-while-idle)**, off at first | A few minutes at most before the provider's cache of a long conversation runs out | Once in each idle time, and only if that is cheaper than coming back to all of it |
| **Session summaries**, the one line in History | After the first turn, every 5 turns, and after a compaction | One short call each. With **First prompt**, **Compaction summary** or **Off** there is none. A [worker](laboratory.md) follows the choice of its host |
| **Tries after a fault** of the model's service | While it is away | The number of tries of the creature's settings, with growing pauses |

## Spend less

- Give helpers a cheaper model: `model` on a [sub-agent](sub-agents.md#override-prompts-limits-or-models),
  **Model for compaction** for [compaction](sessions.md#compaction) of every creature.
- Choose a lower reasoning effort, a variation of the model.
- Start a new session for a new task, or use `/compact` in a long one.

## Stop at a limit

The `budget` plugin counts model calls, tool calls, seconds of model time and US dollars. At the first number the
creature is told to finish; at the second it is stopped:

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      cost_budget: {soft: 4.0, hard: 5.0}
```

`cost_budget` is what the creature may cost with everything it starts: its sub-agents, your `/btw` questions, its
compactions, and the creatures it spawned with those they spawned, also on another machine and also after the session is
opened again. At the second number the turns of all of them end, and the creature with the limit says once what was
spent, by itself and by the others, with the names of those who spent the most. **Go on with $5.00 more** below that
line allows as much again, and everybody takes up where they were; `alt+m` does it in ktui, `/more` in the other
terminals and in chat apps. In the chat of a spawned creature a line says whose limit it waits for; `/more` there, or
the button of its goal, raises that limit, also on another machine. While that machine is not connected, KT says so and
changes nothing. A `/btw` that the limit stops says the same in its own window; the button there, or `/btw --more`, allows more and takes up the
question that is still open. In a chat app the creature names
the limit where you wrote to it, and its answer comes there after `/more`. What a removed creature cost still counts.

Tokens of a model without a known price, and those a subscription pays for, are not counted. KT says so at the start of
the session, in the plugin's settings and in its panel; a click there leads to where you
[give the price](#give-a-model-its-price). Requests that are under way when the limit is reached are still
paid, one for each creature at work, so the amount can be a little above it. Creatures on another machine hear of what
the others spent every few seconds; while the machines do not reach each other, they count with what they last heard, and
stop with the next request once they do again.

A creature run by a program of its own (see [external creatures](external-creatures.md)) does a whole turn before KT
looks at the limit again, so one long turn can go well beyond it. The plugin's settings and its panel say so.

A creature that you add yourself has a count of its own, and in a forked session every count begins at zero. A
[bud](become-two.md) that you make begins at zero too, with the same limit for itself: two creatures can then spend twice
as much. One that a creature makes is its child, and counts for it. A limit for everything is set at the provider, for
example a monthly limit on the key.

## See also

- [`budget`](../reference/builtin-plugins.md#budget): every option.
- [Models and keys](models-and-keys.md): change the model.
