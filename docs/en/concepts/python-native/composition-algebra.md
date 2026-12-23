---
title: Compose algebra
summary: Four operators and a set of combinators that treat agents and async callables as composable units.
tags:
  - concepts
  - python
  - composition
---

# Composition algebra

## What it is

Once agents are Python values, you want to stitch them together. The
**compose algebra** is a small set of operators and combinators that
treat agents (and any async callable) as composable units:

- `a >> b`: sequence (output of `a` becomes input of `b`)
- `a & b`: parallel (run both, return the tuple `(result_a, result_b)`)
- `a | b`: fallback (if `a` raises, try `b`)
- `a * N`: retry (up to `N` attempts in all)
- `pipeline.iterate(start)`: run the pipeline again and again, each
  output being the next input, as an `async for` loop you end yourself

Everything else has a name instead of a symbol: `.each()` for every item of a
list, `.until()` for rounds with an end, `first()` for the first good answer,
`.within()` for a time limit, `.returns()` for an answer with a fixed form, and
`.trace()` / `.stream()` to see what each step did.

Everything returns a `BaseRunnable` you can keep composing.

## Why it exists

The controller inside a creature is a loop. But sometimes you want a
loop *outside* the creature: writer ↔ reviewer iterating to
approval, parallel ensemble picking the best answer, retry-with-
fallback across providers. Doing this with bare `asyncio.gather` and
`try/except` works but clutters your call sites.

The operators are ergonomic sugar over asyncio. They do not introduce
a new execution model. They just make "compose two agents" read like
"add two numbers."

## How we define it

`BaseRunnable.run(input) -> Any` (async) is the protocol. Anything
that implements it is composable.

The operators:

- `__rshift__` wraps the pair in `Sequence` (auto-flattens nested
  sequences; a dict right-hand side becomes a `Router`).
- `__and__` wraps in `Product`; `run(x)` awaits `asyncio.gather` over
  all branches, broadcasting `x` as input; the first failure cancels
  the other branches.
- `__or__` wraps in `Fallback`; on exception, falls through.
- `__mul__` wraps in `Retry`; runs up to N times until no exception.

An agent step raises when its turn fails: a provider error (after the
provider's own retries), a turn ended by a plugin, a paused creature.
Half an answer is not passed on. Cancelling a pipeline stops the model
call under way. A person who stops a creature stops the pipeline: that is
not a failure for `|` or `*` to answer.

What a step hands on is text for the next creature, never a command: several
answers become paragraphs, data becomes JSON, and a leading `/` means nothing.

Plus combinators:

- `Pure(fn)`: wraps a sync or async callable; it receives the input.
- `Router(routes)`: input `(key, payload)` runs the branch named `key`
  with `payload`; any other input is both.
- `.map(fn)`: transforms the output.
- `.contramap(fn)`: transforms the input.
- `.fails_when(pred)`: raise if predicate matches; useful with `|`.

Agent factories:

- `agent(config)`: persistent agent wrapped in a runnable. Conversation
  context accumulates across calls.
- `factory(config)`: per-call agent. A fresh agent spawns for each
  invocation; no persistent state.
- `step(creature)`: a creature that already lives in a terrarium. It keeps
  its conversation and session; the pipeline only decides whose turn it is.

Pipelines are not translated into channels. A channel is broadcast, and each
listener decides what to do with it, so it cannot say "wait for both" or
"if that fails, ask the other one".

## How we implement it

`compose/core.py` holds the base protocol and combinator classes.
`compose/agent.py` wraps agents into runnables, `compose/form.py` reads
answers as types, and `compose/record.py` keeps the record of a run.

The agent-factory wrappers handle the lifecycle boilerplate: they
start / stop the underlying creature on enter/exit, and drive one turn
of `Creature.run` per call.

## A real example

```python
import asyncio
from kohakuterrarium.compose import agent, factory
from kohakuterrarium.core.config.load import load_agent_config

def make_agent(name, prompt):
    c = load_agent_config("@kt-biome/creatures/general")
    c.name, c.system_prompt, c.tools, c.subagents = name, prompt, [], []
    return c

async def main():
    async with await agent(make_agent("writer", "You are a writer.")) as writer, \
               await agent(make_agent("reviewer", "You are a strict reviewer. Say APPROVED if good.")) as reviewer:

        pipeline = writer >> (lambda text: f"Review this:\n{text}") >> reviewer

        async for feedback in pipeline.iterate("Write a haiku about coding"):
            print(f"Reviewer: {feedback[:100]}")
            if "APPROVED" in feedback:
                break

    fast = factory(make_agent("fast", "Answer concisely."))
    deep = factory(make_agent("deep", "Answer thoroughly."))
    safe = (fast & deep) >> (lambda results: max(results, key=len))
    safe_with_retry = (safe * 2) | fast
    print(await safe_with_retry("What is recursion?"))

asyncio.run(main())
```

Two agents, persistent conversations, a feedback loop, a parallel
ensemble with fallback and retry, all in plain Python.

## What you can therefore do

- **Review loops.** `(writer >> reviewer).until(approved, limit=5)`. No new
  orchestration code.
- **Ensembles.** `(fast & deep) >> pick_best` runs two agents in
  parallel and combine results.
- **Fallback chains.** Try a cheap provider; on failure, fall back to
  a stronger one.
- **Retry over transient failures.** Wrap any runnable with `* N`.
- **Work on a list.** `find >> check.each(limit=8) >> report`: every item is
  done, and only the last answer comes back.

## Don't be bounded

Composition algebra is optional. Creature configs plus `Studio`,
`Terrarium`, or direct `Creature.chat()` cover the majority of
embedding use cases. The operators exist for when you *do* want
multi-agent choreography from plain Python without managing a runtime
graph.

Status note: the algebra is useful but still evolving; the exact set
of operators may grow or simplify based on feedback. Prefer it for
internal pipelines, treat production uses as early-stable.

## See also

- [Agent as a Python object](agent-as-python-object.md): the foundation this builds on.
- [Patterns](../patterns.md): uses that mix the algebra with embedded agents.
- [guides/composition.md](../../guides/composition.md): task-oriented usage.
- [kohakuterrarium.compose in reference/python.md](../../reference/python.md): full API.
