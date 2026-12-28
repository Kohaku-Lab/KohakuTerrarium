---
title: Programmatic usage
summary: Drive Agent, Terrarium, and Creature from your own Python code, with typed turns, strict errors, and engine-owned sessions.
tags:
  - guides
  - python
  - embedding
---

# Programmatic Usage

Put a creature, or a team that grows while it runs, into your own program: a script, a web service, a bot, a batch
over a thousand files. A running agent is an async Python object that you ask, stream, watch, stop and give your own
functions as tools.

1. **Typed turns.** `run()` returns a `TurnResult` (status, text, tool
   calls, usage, duration); `run_stream()` yields typed events live.
2. **Strict errors.** Programmatic constructors and turns **raise**
   typed `kt.errors.*` exceptions instead of degrading silently:
   a dead provider is an exception, not a clean empty reply.
3. **Engine-owned sessions.** Persistence is a keyword argument
   (`session=`, `Terrarium(session_dir=...)`), not a ceremony.

Exact signatures: [reference/python](../reference/python.md).

## Entry points

| Surface | Use when |
|---|---|
| `Agent` | One agent, no engine features. `await Agent.build(...)` then `run` / `run_stream`. |
| `Terrarium` | The runtime engine. Per-creature working dirs, session files, channels, hot-plug, events. Use it as soon as you run more than one agent, or one agent you want persisted. |
| `Creature` | A running agent inside the engine: `run`, `run_stream`, `attach`, `get_status`. Returned by `add_creature` / `with_creature`. |
| `Studio` | The management facade above the engine (catalog, saved sessions, editors). See [the Studio guide](studio.md). |
| `compose` | Request-scoped pipelines (`>>`, `&`, `\|`, `*`); see [Flows in Python](composition.md). |

Top-level imports: `from kohakuterrarium import Agent, Terrarium,
Creature, TurnResult, TextChunk, Activity, TurnEnded, SessionReader,
tool, errors, validate`.

## One agent, one turn

```python
import asyncio
from kohakuterrarium import Agent, TextChunk, TurnEnded

async def main():
    agent = await Agent.build("@kt-biome/creatures/general", io="headless")
    await agent.start()
    try:
        # Buffered: one TurnResult with status / text / usage.
        result = await agent.run("What is a terrarium?", timeout=300)
        print(result.text)
        if result.usage:
            print(f"[{result.usage.get('total_tokens', '?')} tokens]")

        # Streamed: typed events as they happen.
        async for event in agent.run_stream("How would you build one?"):
            if isinstance(event, TextChunk):
                print(event.text, end="", flush=True)
            elif isinstance(event, TurnEnded):
                print(f"\n[turn status: {event.result.status}]")
    finally:
        await agent.stop()

asyncio.run(main())
```

(Full script: [`examples/code/programmatic_chat.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/programmatic_chat.py).)

`Agent.build` accepts a config folder path, an `@pkg/...` package
reference, or an already-loaded `AgentConfig`. It returns an agent that
is **not started**: `async with agent:` starts it and stops it at the end,
or pair `await agent.start()` with `await agent.stop()` yourself.

`agent.run_forever()` is the autonomous main loop (input module
+ triggers drive the agent until the input exits); it's what `kt run`
uses. Scripts almost always want `run` / `run_stream` instead.

## Concurrent requests and cancellation

Concurrent `run()`, `run_event()`, and `run_stream()` requests on one agent
run in FIFO order as separate turns, each with its own result capture.
They share the agent's conversation history. Ordinary interactive input and
background completions retain their existing coalescing behavior.

Cancelling the calling task withdraws only its request. A queued request
never runs; an active request interrupts its controller and foreground jobs.
Cancellation is re-raised after cleanup. Explicit background jobs remain
independent. Request cancellation does not discard unrelated queued Drive
deliveries or report a human stop; `agent.interrupt()` retains that role.

Active timeout/cancellation waits up to ten additional seconds for cleanup.
If a provider or output sink takes longer, the agent remains busy until it
actually finishes; later requests continue waiting. Already performed side
effects and accepted session writes are not rolled back.

Close an owned stream explicitly when stopping iteration early. Closing an
observer from `creature.attach()` only detaches that observer.

```python
from contextlib import aclosing

from kohakuterrarium import Activity

agent = await Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()

async with aclosing(agent.run_stream("Inspect the project.")) as events:
    async for event in events:
        if isinstance(event, Activity) and event.kind == "tool_start":
            break  # aclosing withdraws this stream's request
```

## What raises, and when

The programmatic surface is strict by default:

- **Construction** (`Agent.build`, `engine.add_creature`) raises
  `kt.errors.ConfigNotFoundError` for a missing config or uninstalled
  package, `LLMNotConfiguredError` for an unresolvable model or none at all, and
  errors for unknown tools / broken plugins. Interactive frontends pass
  `strict=False` to degrade instead.
- **Turns** raise `TurnError` on failure and `TurnTimeoutError` on
  timeout. `timeout=` includes time waiting in the queue. Expiry removes
  that request if it has not started, or interrupts its active turn and
  foreground jobs. Pass `raise_on_error=False` to
  always get the `TurnResult` back and branch on `result.status`
  (`"ok"` / `"error"` / `"timeout"` / `"interrupted"` / `"stopped"`) yourself;
  that is the right shape for batch jobs.
- `run_stream` reports provider errors as
  `Activity(kind="processing_error")` events and in the final
  `TurnEnded(result)`.

```python
from kohakuterrarium import errors

try:
    result = await agent.run("Grade this submission.", timeout=1800)
except errors.TurnTimeoutError:
    print("over budget; turn was interrupted")
except errors.TurnError as e:
    print(f"turn failed: {e}")
```

Validate a setup before a long run with
[`kt.validate`](../reference/python.md#validate): `validate.config`,
`validate.llm`, `validate.creature` (full dry-run build), and
`await validate.ping` (one real round-trip). `kt doctor` is the CLI
equivalent.

## Bring your own tools, plugins, and LLM

`@kt.tool` turns a plain function into an agent tool: schema from the
type hints, description from the docstring. Sync functions run in a
thread; async functions are awaited.

```python
import kohakuterrarium as kt
from kohakuterrarium.modules.plugin.base import BasePlugin

@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    return f"{item}: 3 in stock"

class Trace(BasePlugin):
    name = "trace"

    async def post_tool_execute(self, result, **kwargs):
        print("done:", kwargs["tool_name"])

agent = await kt.Agent.build(
    "@kt-biome/creatures/general",
    llm="default",                 # your default model, or a name; a typo raises here
    tools=[check_stock],           # instances, in the initial prompt
    plugins=[Trace()],
)
```

After construction you can extend a live agent; the model knows of each
change from its next request on:

```python
from kohakuterrarium.builtins.plugins.budget.plugin import BudgetPlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig

@kt.tool
def order(item: str) -> str:
    """Order one more unit of an item."""
    return f"{item}: ordered"

agent.add_tool(order)
await agent.add_plugin(BudgetPlugin(turn_budget=[40, 60]))     # on_load fires even post-start
agent.add_subagent(SubAgentConfig(
    name="buyer",
    description="Compare the suppliers of an item.",
    system_prompt="Compare the suppliers and answer in one table.",
    tools=["web_search"],
))
```

`llm=` accepts four shapes everywhere (`Agent.build`,
`engine.add_creature`, `compose.agent`):

- `None`: resolve from the config;
- a selector string: profile / preset name,
  `provider/model[@variations]`, or `default` for your default model;
- an `LLMProfile` instance;
- a provider instance, e.g. `ScriptedLLM` for tests.

`io=` selects how much of the config's I/O boots: `"config"` (as
declared), `"none"` (input suppressed), or `"headless"` (input
suppressed AND default output silenced; the batch default, so N
concurrent agents don't interleave on your console). Use `"headless"`
in a script that prints `result.text` itself. In a recipe,
`"config"` leaves out the inputs that read the terminal.

## The engine: `Terrarium`

One engine per process hosts every creature; a solo agent is a
1-creature graph. Reach for the engine when you want per-creature
working directories, session files, channels, or runtime topology.

### The canonical batch pattern

One shared engine, one creature per work folder, each with its own
`pwd` and session file
([`examples/code/batch_grading.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/batch_grading.py)):

```python
import asyncio
from pathlib import Path

from kohakuterrarium import Terrarium

PROMPT = "Grade this submission."

async def grade_one(engine, folder, gate):
    async with gate:
        creature = await engine.add_creature(
            "@kt-biome/creatures/general",
            llm="default",
            pwd=folder,                                   # no global os.chdir
            session=folder / "scoring_session.kohakutr",  # resumable later
            io="headless",
        )
        try:
            return folder.name, await creature.run(
                PROMPT, timeout=1800, raise_on_error=False
            )
        finally:
            await engine.remove_creature(creature)

async def main():
    folders = [one for one in Path("submissions").glob("*") if one.is_dir()]
    gate = asyncio.Semaphore(8)
    async with Terrarium() as engine:
        results = await asyncio.gather(*(grade_one(engine, d, gate) for d in folders))
    for name, r in results:
        print(name, r.status, r.duration_s, (r.usage or {}).get("total_tokens"))

asyncio.run(main())
```

### Recipes

```python
from kohakuterrarium import Terrarium

async with await Terrarium.from_recipe(
    "@kt-biome/terrariums/swe_team", io="headless"
) as engine:
    swe = engine["swe"]
    result = await swe.run("Fix the off-by-one in pagination.py")
    print(result.text)
```

A recipe describes "add these creatures, declare these channels, wire
these listen/send edges". `from_recipe` lands every creature in one
graph and starts them; `io="headless"` keeps their own output off the
console. Add `session=` (or build the engine with `session_dir=`) to
persist the whole graph, and `llm=` to choose the model of all members.

### Hot-plug and topology

Topology changes at runtime. Cross-graph `connect()` auto-merges two
graphs (environments union, session stores merge); `disconnect()` /
`remove_creature()` may auto-split. All graph channels are broadcast:
every listener receives every send.

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")

    result = await engine.connect(a, b, channel="a_to_b")
    # result.delta_kind == "merge": one graph, one environment

    d = await engine.disconnect(a, b, channel="a_to_b")
    # d.delta_kind == "split": two graphs again, history copied to each
```

(Full script: [`examples/code/terrarium_hotplug.py`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/code/terrarium_hotplug.py).)

The engine exposes public accessors for a graph's live state, with no
private-dict poking:

```python
from kohakuterrarium.core.channel import ChannelMessage

graph_id = engine.list_graphs()[0].graph_id
env = engine.environment(graph_id)          # live Environment
tasks = engine.channel(graph_id, "tasks")   # live broadcast channel or None
if tasks is not None:
    await tasks.send(ChannelMessage(sender="user", content="Fix the bug"))
```

### Observing engine events

The engine bus carries **structure** events (creatures added / started
/ stopped, topology changes, channel messages, wiring); per-creature
text and tool activity flow through the turn surface instead
(`run_stream` / `attach`).

```python
from kohakuterrarium import EventFilter, EventKind

async def watch(engine):
    async for ev in engine.subscribe(
        EventFilter(kinds={EventKind.TOPOLOGY_CHANGED, EventKind.CREATURE_STARTED})
    ):
        print(ev.kind.value, ev.creature_id, ev.payload)
```

The subscriber registers at the `subscribe()` call itself, so events
emitted before the first `await` are buffered; the
subscribe-then-trigger pattern can't lose its first event.
`engine.shutdown()` terminates live subscribers.

## `Creature`: the running handle

`Creature` mirrors the agent's turn surface and adds engine context:

- `await creature.run(content, timeout=..., raise_on_error=...)` → `TurnResult`
- `creature.run_stream(content)` → typed events
- `creature.attach()`: **non-destructive observer**: an async context
  manager streaming every typed event the creature emits, including
  out-of-band turns (triggers, channel messages). Multi-consumer; the
  default output and session store keep receiving everything.
- `await creature.chat(message)`: text-only sugar; prefer the typed
  drivers in new code.
- `creature.status`: `"not_started"` / `"idle"` / `"busy"` /
  `"stopped"` / `"error"`; `creature.get_status()` returns the full dict.

```python
async def listen(creature):
    async with creature.attach() as stream:
        async for ev in stream:
            print(ev)          # tool starts, text, errors: everything
```

## Behind your own web service

`kt serve` is the server with KT's own page. To put a team behind a page or an API of your
own, start the engine with your service and give each visitor a team:

```python
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from kohakuterrarium import Terrarium, TextChunk

@asynccontextmanager
async def lifespan(app):
    async with Terrarium() as engine:        # one engine for the whole service
        app.state.engine = engine
        yield

app = FastAPI(lifespan=lifespan)

@app.websocket("/team")
async def talk(socket: WebSocket):
    await socket.accept()
    engine = socket.app.state.engine
    graph = await engine.apply_recipe("@shop/terrariums/counter", io="headless")
    team = [engine[cid] for cid in graph.creature_ids]
    clerk = next(member for member in team if member.name == "clerk")
    tasks = {asyncio.create_task(show(member, socket)) for member in team}
    try:
        async for text in socket.iter_text():
            tasks.add(asyncio.create_task(clerk.run(text, raise_on_error=False)))
    finally:
        for task in tasks:
            task.cancel()
        for member in team:
            await engine.remove_creature(member)

async def show(member, socket):
    async with member.attach() as events:    # also what another creature woke it for
        async for event in events:
            if isinstance(event, TextChunk):
                await socket.send_json({"who": member.name, "text": event.text})
```

`examples/code/team_web_service.py` is this service with its page, ready to run.

- **Names.** The same recipe twice in one engine gives `clerk` and then an id like
  `clerk_2`, so `engine["clerk"]` is only the first. Take the members from
  `graph.creature_ids`, or keep the handles that `add_creature` returned.
- **When a turn is over.** `attach()` hears the activities `processing_start` and
  `processing_end` around each turn, and `processing_error` for a failed one.
  `TurnEnded` comes only from `run_stream()`, which streams your own request alone.
- **One event loop.** The engine and its creatures run in the loop that started them. A
  handler in another thread (Flask, a job queue) uses
  `asyncio.run_coroutine_threadsafe(creature.run(text), loop).result()`; `asyncio.run()`
  there raises `WrongLoopError`.
- **More than one process.** Each worker process of a web server would have an engine of
  its own: run one, or send a visitor always to the same.
- **Who may talk.** KT asks nobody who they are here. The login is that of your service, and
  a creature with `bash` works as the user your service runs as.
- **Stopping.** A page that stays open keeps uvicorn waiting; start it with
  `--timeout-graceful-shutdown 5`.

## Sessions from code

The engine owns persistence; a keyword argument turns it on:

```python
# Autosession: every graph gets runs/<graph_id>.kohakutr automatically.
engine = Terrarium(session_dir="runs/")

# Or per creature: exact file, True (default dir), False (off), or a store.
for student in (42, 43):
    await engine.add_creature("@kt-biome/creatures/general",
                              session=f"runs/student-{student}.kohakutr")
await engine.shutdown()        # one engine at a time has a session file open

# Later: resume into a fresh engine, or into a running one.
engine2 = await Terrarium.resume("runs/student-42.kohakutr")
graph_id = await engine2.adopt_session("runs/student-43.kohakutr")
```

`engine.shutdown()` closes every store it minted. Read a finished file
with `SessionReader` (meta, events, reassembled turns, search); see
[Sessions](sessions.md).

## Testing your integration

Inject a `ScriptedLLM` directly, with no monkeypatching:

```python
import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM

agent = await kt.Agent.build(
    "@kt-biome/creatures/general", llm=ScriptedLLM(["Hello!"]), io="headless"
)
await agent.start()
result = await agent.run("hi")
assert result.text == "Hello!"
assert agent.llm.call_count == 1
await agent.stop()
```

`engine.add_creature(path, llm=ScriptedLLM([...]))` works the same way.

## Stopping cleanly

- `Agent`: use `async with`, or pair `start()` / `stop()` in `try/finally`.
- `Terrarium`: use `async with`; `shutdown()` runs on exit, stops every
  creature, and closes every session store the engine minted.
- `agent.interrupt()` / `creature.agent.interrupt()` cancels the active
  turn from any asyncio task (non-blocking).

## Troubleshooting

- **`await agent.run_forever()` never returns.** It's the autonomous
  main loop; it exits when the input module closes or a termination
  condition fires. Use `run` / `run_stream` for one-shot interactions.
- **`TurnError: turn failed` on the first call.** The provider call
  failed. Check `kt.validate.llm("<selector>")` and
  `await kt.validate.ping(...)` before blaming your code.
- **A hot-plugged creature never sees messages.** Use
  `engine.connect(sender, receiver, channel=...)`; `add_creature`
  alone gives it a singleton graph with no inbound channels.
- **Two `run()` calls on the same agent at once.** Turns serialize on
  the agent's processing lock; the second `run` waits for the first.
  For parallelism, use multiple creatures (the batch pattern).
- **The answer appears twice.** The config's stdout output prints it and
  so does your `print(result.text)`. Pass `io="headless"`.
- **Console noise from N concurrent agents.** Pass `io="headless"` so
  the config's default stdout output is silenced; consume text via
  `run` / `run_stream` / the session store.

- **`TypeError: 'coroutine' object does not support the asynchronous context
  manager protocol`.** An `await` is missing: `async with await
  Terrarium.from_recipe(...)`, `agent = await Agent.build(...)`.
- **`object async_generator can't be used in 'await' expression`.** `run_stream`
  is read with `async for`, `run` with `await`.

## See also

- [Flows in Python](composition.md): request-scoped pipelines.
- [Sessions](sessions.md): persistence, resume, `SessionReader`.
- [Packages](packages.md): `@pkg/...` refs and `packages.ensure`.
- [Reference / Python API](../reference/python.md): exact signatures.
- [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code): runnable scripts for
  each pattern (`batch_grading.py` is the canonical batch job).
