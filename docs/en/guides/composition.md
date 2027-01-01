---
title: Flows in Python
summary: "Put creatures and functions together like a formula: one after the other, at once, else, again, for every item, until it is good, with typed answers, time limits and a record of what each step cost."
tags:
  - guides
  - python
  - composition
---

# Flows in Python

Write the way work goes from creature to creature as one line of Python:

```python
from kohakuterrarium.compose import factory

creature = factory("@kt-biome/creatures/general", io="headless")
find = creature.returns(list[str])
check = (lambda file: f"Find the mistakes in {file}.") >> creature

report = find >> check.each(limit=8) >> "\n\n".join | (lambda task: "Nothing was checked.")
print(await report("List the Python files in src/."))
```

`>>` is then, `&` at once, `|` else, `*` again. Creatures and your own functions are steps alike, an answer can be a
typed object, and a run tells what each step did and cost. Everything returns a `BaseRunnable` you can keep
composing.

Concept primer: [composition algebra](../concepts/python-native/composition-algebra.md), [agent as a Python object](../concepts/python-native/agent-as-python-object.md).

Use this guide when you want a loop outside the creature: writer ↔ reviewer until approved, parallel ensembles, cheap-to-expensive fallback chains. For horizontal multi-agent systems with shared channels, use a [Terrarium](terrariums.md).

## Operators

| Op | Meaning |
|---|---|
| `a >> b` | Sequence: `b(a(x))`. Auto-flattens. A dict on the right side becomes a `Router`. |
| `a & b` | Parallel: run both concurrently, return a **tuple** of results. On the first failure the surviving siblings are cancelled and awaited before the exception propagates. |
| `a \| b` | Fallback: if `a` raises, run `b` with the original input. If `b` also fails, `a`'s exception is chained as `__cause__`. |
| `a * N` | Retry: up to `N` attempts on exception (immediate, no delay). |

Precedence follows Python's operators: `*` binds tightest, then `>>`,
then `&`, then `|`. So `a >> b & c` is `(a >> b) & c`, and
`a & b | c` is `(a & b) | c`. Parenthesize when in doubt.

Combinators and methods:

- `Pure(fn)` / `pure(fn)`: wrap a plain sync or async callable.
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`: like `* N`
  but with exponential backoff: sleep `backoff` seconds after the first
  failure, doubling per attempt, capped at `max_backoff`.
- `.map(fn)`: post-transform output (`self >> pure(fn)`).
- `.contramap(fn)`: pre-transform input (`pure(fn) >> self`).
- `.fails_when(pred)`: raise `ValueError` when the predicate matches
  the output (composes with `|`).
- `.each(limit=None)`: run once for every item of a list, at most
  `limit` at a time; returns a list in the same order.
- `.until(done, limit=None)`: repeat, each output being the next input,
  until `done(output)` is true. After `limit` rounds it raises
  `NotDoneError`, whose `last` is the last output.
- `first(a, b, ...)`: ask all at the same time, take the first answer
  and stop the others.
- `.within(seconds)`: raise `TurnTimeoutError` and stop the work when it
  takes longer. The time a person takes to answer a question does not count.
- `.returns(type)`: read a creature's answer as a pydantic model or another
  type instead of text.
- `.trace(x)` / `.stream(x)`: run and also get the record of every step, at
  the end or while it happens.
- `pipeline.iterate(initial_input)`: async iterator that feeds each
  output back in as the next input; `it.feed(value)` overrides the
  next input.

## `agent`, `factory` and `step`

Two of them make a creature for the pipeline; all but `config` go by keyword:

<!-- kt-docs: not run: the arguments, not a call -->
```python
await agent(config, engine=None, pwd=None, llm=None, io="none")   # -> AgentRunnable
factory(config, engine=None, pwd=None, llm=None, io="none")       # -> AgentFactory
```

- `config`: an `AgentConfig`, a filesystem path, or an
  `@pkg/creatures/<name>` reference.
- `engine`: a shared `Terrarium` to spawn into. When omitted, each
  wrapper stands up a private engine that is torn down with the
  runnable; pass a shared engine to amortize startup across many
  compose agents (closing the runnable then only removes its creature,
  never your engine).
- `pwd`: working directory for the creature (no global chdir).
- `llm`: profile name, `LLMProfile`, or provider instance; the same
  grammar as `Agent.build` / `Terrarium.add_creature`.
- `io`: `"none"` (default) leaves out the config's input, `"headless"`
  also its printing, `"config"` runs both.

`agent(...)` is **persistent**: starts immediately, conversation
accumulates across calls, must be closed (use `async with`).
`factory(...)` is **per-call**: a fresh agent for each invocation, no
state carry-over, no lifecycle to manage.

```python
from kohakuterrarium.compose import agent, factory

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    r1 = await swe("Read the repo.")
    r2 = await swe("Now fix the auth bug.")   # same conversation

coder = factory("@kt-biome/creatures/swe")
r1 = await coder("Task 1")                    # fresh agent
r2 = await coder("Task 2")                    # another fresh agent
```

Construction is strict: a bad path raises `ConfigNotFoundError`, an
uninstalled package raises `PackageNotInstalledError`, and a bad `llm`
selector raises `LLMNotConfiguredError`, at `agent()` / first
`factory` call time, not as an empty reply later.

The third, `step(creature)`, takes a creature that already lives in a
terrarium. It keeps its conversation, its session and its place there; the
pipeline only decides when it is asked:

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.compose import step

async with Terrarium(session_dir="sessions") as engine:
    await engine.apply_recipe("@kt-biome/terrariums/swe_team")
    draft = step(engine["swe"]) >> step(engine["reviewer"])
    print(await draft("Fix the off-by-one in pagination.py."))
```

Both creatures of this team are in one session, which you can open again in
the web page, in ktui or with `kt resume`. The pipeline itself is not saved:
run again, it starts from its first step.

A step is one turn of its creature. The next step does not wait for work the
creature left running in the background.

## Writer ↔ reviewer loop

Repeat a two-agent pipeline until the reviewer approves:

```python
import asyncio
from kohakuterrarium.compose import agent
from kohakuterrarium.core.config.types import AgentConfig

def make(name, prompt):
    return AgentConfig(name=name, system_prompt=prompt)

async def main():
    async with await agent(make("writer", "You are a writer.")) as writer, \
               await agent(make("reviewer", "Strict reviewer. Say APPROVED when good.")) as reviewer:

        pipeline = writer >> (lambda text: f"Review this:\n{text}") >> reviewer
        done = pipeline.until(lambda feedback: "APPROVED" in feedback, limit=5)
        print(await done("Write a haiku about coding."))

asyncio.run(main())
```

`.until()` feeds the output back in as the next input. When you want to do more in each round, `.iterate()` gives the same rounds to an `async for`:

```python
from kohakuterrarium.compose import factory

writer = factory(make("writer", "You are a writer."))
reviewer = factory(make("reviewer", "Strict reviewer. Say APPROVED when good."))

async for feedback in (writer >> reviewer).iterate("Write a haiku about coding."):
    print(f"Reviewer: {feedback[:120]}")
    if "APPROVED" in feedback:
        break
```

## Every item of a list

```python
from pydantic import BaseModel
from kohakuterrarium.compose import factory

class Files(BaseModel):
    names: list[str]

def ask(what):
    return lambda text: f"{what}\n\n{text}"

creature = factory("@kt-biome/creatures/general", io="headless")

find = ask("Which files should be checked?") >> creature.returns(Files) >> (lambda found: found.names)
check = ask("Find the mistakes in this file.") >> creature
short = ask("Sum this up in three points.") >> creature

audit = find >> check.within(300).each(limit=8) >> "\n\n".join >> short
print(await audit("src/"))
```

The first creature answers with a list, eight at a time look at one file each,
and the last one reads all their answers. When one item fails, the others are
stopped and the whole step fails; `(check | (lambda name: "not checked")).each()`
goes on without it. `(check * 2).each()` tries again only what failed.

`.returns()` tells the creature which form its answer needs. An answer that does
not fit goes back to the same creature with the reason, three answers at most
(`tries=`). Besides models it takes types such as `list[str]` or
`Literal["bug", "wish"]`, which suits a router.

## Parallel ensemble with pick-best

Run three agents in parallel, keep the longest answer:

```python
from kohakuterrarium.compose import factory

fast = factory(make("fast", "Answer concisely."))
deep = factory(make("deep", "Answer thoroughly."))
creative = factory(make("creative", "Answer imaginatively."))

ensemble = (fast & deep & creative) >> (lambda results: max(results, key=len))
best = await ensemble("What is recursion?")
```

All three run concurrently, so you pay the max latency, not the sum.
The product result is a tuple, in branch order. If one branch raises,
the others are cancelled (and awaited) before the exception propagates,
so no detached agents keep burning LLM turns.

When any good answer will do, ask two models (names from `kt model list`) and take the first one:

```python
from kohakuterrarium.compose import first

config = make("brief", "Answer in one sentence.")
quick = first(factory(config, llm="anthropic/claude-haiku-5.5"), factory(config, llm="openai/gpt-6-luna"))
answer = await quick("What is recursion?")
```

## Retry + fallback chain

Try the expensive expert twice, then fall back to the cheap generalist:

```python
expert = factory(make("expert", "Explain in depth."), llm="anthropic/claude-opus-5.6")
generalist = factory(make("generalist", "Explain simply."), llm="anthropic/claude-haiku-5.5")

safe = (expert * 2) | generalist
result = await safe("Explain JSON-RPC.")
```

With backoff between attempts:

```python
safe = expert.retry(3, backoff=2.0, max_backoff=30.0) | generalist
```

Combine with an error-predicate fallback:

```python
cheap = fast.fails_when(lambda r: len(r) < 50)
pipeline = cheap | deep            # if fast returns < 50 chars, try deep
```

When the whole chain fails, the exception you catch carries the
primary failure as `__cause__`, so debugging keeps the original error.

## Routing

A dict on the RHS of `>>` becomes a `Router`:

```python
from typing import Literal

from kohakuterrarium.compose import pure

kind = ask("Code, math or prose?") >> creature.returns(Literal["code", "math", "prose"])

async def classify(task):
    return await kind(task), task

router = pure(classify) >> {
    "code": factory(make("coder", "You write code.")),
    "math": factory(make("solver", "You solve problems step by step.")),
    "_default": generalist,       # optional catch-all
}
print(await router("Write a function that reverses a string."))
```

The router keys on the upstream output: a 2-tuple `(key, payload)`
routes `payload` to the branch named `key`; any other value is used as
both the key and the payload. With no matching branch and no
`_default`, it raises `KeyError`.

## See what happened

```python
trace = await audit.trace("src/")
print(trace.value, trace.tokens)
print(trace)                       # one line for each step

for at in trace.steps:             # functions and creatures, in the order they began
    print(at.name, at.input, at.output, at.error, at.turns)
```

`trace` does not raise when the pipeline fails: `trace.ok` is false,
`trace.error` says why, `trace.value` raises it, and every step up to there is in
the record. `at.turns` holds the `TurnResult` of each turn, with its tools,
pictures and tokens.

`stream` yields the same while it runs, in the events of `run_stream`:

```python
from kohakuterrarium import TextChunk
from kohakuterrarium.compose import FlowEnded, StepEvent

async for event in audit.stream("src/"):
    match event:
        case StepEvent(at, TextChunk(text)):
            print(at.name, text)
        case FlowEnded(trace):
            print(trace.value)
```

Creatures that work at the same time speak in between one another, and two runs
of one creature have the same `at.name`. Every event of one run has the same `at`
object, the one in `trace.steps`: compare it with `is` to tell the runs apart.
`at.input` is what that run was given.

Wrap it in `contextlib.aclosing` when you leave the loop early, so that the
creatures stop at once.

## What the next creature reads

- **Text** stays as it is. **Several answers** (a tuple of `&`, a list of
  `.each()`) become paragraphs. **Models, dataclasses and dicts** become JSON.
  Your own functions get the value itself, so one that builds text from a list
  joins it first, as `"\n\n".join` does above.
- **Slash commands** work only in what you hand in yourself: `await swe("/clear")`
  clears the conversation. The same letters written by an earlier step are text.

## When a person stops a creature

`creature.agent.interrupt()`, which is what a stop button calls, stops the whole
pipeline with `FlowStoppedError`. No `|` takes over and no `*` tries again, and creatures
working beside it stop too.

## Mixing agents and functions

Plain callables auto-wrap with `Pure`:

```python
from pathlib import Path

async def save_review(text):
    Path("review.md").write_text(text, encoding="utf-8")
    return text

pipeline = (
    writer
    >> str.strip                      # plain callable on the output
    >> (lambda t: f"Review:\n{t}")    # lambda
    >> reviewer
    >> save_review                    # your own async function
)
print(await pipeline("Write a haiku about coding."))
```

Sync and async callables both work; async is awaited automatically.

## When to use terrariums instead

Pick a terrarium when:

- Creatures need to run *continuously* and react to messages on their own schedule.
- You need hot-plug creatures or external observability.
- Multiple creatures share a workspace (memory, channels) and need `Environment` isolation.

Pick composition when:

- Your application is the orchestrator and you call agents on demand.
- The pipeline is short-lived (request-scoped, not long-running).
- You want native Python control flow (`for`, `if`, `try`, `gather`).

The two mix well: `step()` uses creatures of a running terrarium, and
`engine=` lets `agent()` / `factory()` add theirs to the same engine.

## Troubleshooting

- **Persistent `agent()` raises on re-use after close.** It's an async
  context manager; keep all calls inside `async with`.
- **Pipeline returns a tuple unexpectedly.** You used `&` somewhere;
  the result is a tuple. Add `>> (lambda results: ...)` to collapse.
- **`each() needs a list of items`.** The step before it returned text or a
  model. Use `.returns(list[str])`, or pick the list out with a function.
- **Retry doesn't retry.** `* N` triggers on exceptions, and an agent
  step raises `TurnError` when its turn fails. Use
  `.fails_when(pred)` to convert a bad-looking success into an
  exception.
- **Type mismatch between steps.** Each step's output is the next
  step's input. Insert a `pure` function (or lambda) to adapt.

## See also

- [Programmatic Usage](programmatic-usage.md): the underlying `Agent` / `Terrarium` / `Creature` API.
- [Concepts / composition algebra](../concepts/python-native/composition-algebra.md): design rationale.
- [Reference / Python API](../reference/python.md#compose): exports and operator signatures.
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code): `review_loop.py`, `ensemble_voting.py`, `debate_arena.py`, `smart_router.py`, `pipeline_transforms.py`, `terrarium_flow.py`.
