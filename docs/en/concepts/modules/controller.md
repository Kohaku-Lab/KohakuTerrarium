---
title: Controller
summary: The reasoning loop that streams from the LLM, parses tool calls, and dispatches feedback.
tags:
  - concepts
  - module
  - controller
---

# Controller

## What it is

The **controller** is the reasoning loop of a creature. It pulls events
off a queue, asks the LLM to respond, dispatches the tool and
sub-agent calls that come back, collects the results, and decides
whether to loop.

It is *not* "the brain." The brain is the LLM. The controller is the
thin code that makes the LLM actually do work over time.

## Why it exists

The LLM is stateless: you feed it messages, it produces more messages.
An agent is stateful: it has tools running, sub-agents spawned, events
arriving, turns accumulating. Something has to bridge the two.

Without a controller, a creature would either collapse into a single
LLM round-trip (chat bot) or require bespoke glue for each agent
design. The controller is *the* piece that makes "LLM + loop + tools"
into a reusable substrate instead of glue.

## How we define it

The controller's contract, reduced:

```
loop:
    events = collect from queue (batch stackable, break on non-stackable)
    context = build turn input from events
    stream = LLM.chat(messages + context)
    for chunk in stream:
        output text chunks
        dispatch parsed tool / sub-agent / framework-command blocks
    wait for direct-mode tools and sub-agents
    feed their results back as new events
    loop or break
```

Some design choices worth naming:

- **One turn at a time.** Only one LLM turn runs per creature.
  Triggers fire freely, but they enqueue rather than interrupt.
- **Stackable batching.** Bursts of similar events (for example two
  tools completing in the same tick) merge into one turn.
- **Messages while it works.** Whatever arrives during a turn (a user
  message, a direct or channel message, a trigger, a finished background
  job) joins that turn after the running tools return, in the order it
  arrived. Results of finished background jobs come first, as a message of
  their own, apart from what the user and others wrote. For a user message the model also reads a short note that its
  current tasks still stand. Several messages of the user that it reads
  together, here or at the start of a turn, are numbered, with the word that
  they were sent separately and all count. After "Send now" it reads which
  request was cut off. The chat, the history and exports show only what the
  user typed. An awaited `agent.run(...)` keeps a turn of its own, and
  only its own sender's later events wait behind it.
- **A valid history whatever the model writes.** A call without an id or with
  an id that was used before gets a new one, an unusable name is cleaned, and a
  call whose arguments are not a JSON object is answered with an error instead of
  running without them. An empty answer is not sent back. What an answer had said
  before a stop stays in the conversation. What is sent of a session that an older
  version saved with such calls is made valid the same way; the file stays as it is.
- **Tools beside each other.** Native calls, the default, start together
  when the answer is complete. With a text format each starts as soon as its
  block closes, while the LLM goes on writing. See
  [impl-notes/stream-parser](../impl-notes/stream-parser.md).
- **Pluggable seams.** Tool calls can be rewritten before the executor
  sees them, assistant text can be rewritten after the LLM finishes, and
  the controller-command namespace itself is extensible.

## How we implement it

Two parts share the work. `Loop` (`core/loop/host.py`) holds the queue, the
turn and the calls, and says what comes next. `Controller`
(`core/controller/controller.py`) does one request: it sends the conversation,
parses the LLM's output stream, and makes the message of the answer. It knows
the creature's `Registry` (tools), `SubAgentManager`, `Executor`, and
`OutputRouter`.

The controller also has a command registry. Built-ins (`info`, `jobs`,
`read_job`, `wait`) are always present; packages and plugins can add more,
and creatures with procedural skills get a `skill` controller command wired
in automatically.

Key invariants:

- One turn runs from "collect" to "break" before the next one opens.
- Non-stackable events (errors, priority signals) break the current
  batch and get their own turn.
- The controller never calls tools directly; it hands them to the
  `Executor` which spawns `asyncio.Task`s.
- Provider-native tools are declared to the LLM but filtered out of
  executor execution.
- If a `post_llm_call` plugin rewrites the final assistant message, the
  visible text is updated and an audit-style activity event is emitted.

## What you can therefore do

- **Swap LLM mid-session.** The `/model` user command or the
  `switch_model` API swaps the LLM provider in place. The controller
  does not care which provider it is talking to.
- **Dynamic system prompt.** `update_system_prompt(...)` appends or
  replaces the prompt from the next request on. In a conversation that is under
  way the model reads added text beside its newest message, and the prompt itself
  has it after the next compaction, so the provider's prompt cache stays valid. A
  replacement builds the prompt anew at once: the old text is gone, and so is the cache
  (see [prompt aggregation](../impl-notes/prompt-aggregation.md)).
- **Regenerate a turn.** `regenerate_last_response()` tells the
  controller to rerun the last LLM call with current state. What came
  before that answer in the turn stays, in the conversation and on the new
  branch of the log: earlier answers with their tools, messages that joined,
  and results that background jobs delivered.
- **Inject events from anywhere.** Because everything flows through the
  event queue, a plugin, a tool, or external Python code can call
  `agent.inject_event(...)` and the controller will process it in
  order.

## Don't be bounded

A controller-less creature is nonsensical: you cannot have an agent
without a loop. But the loop's *shape* is negotiable. Plugin hooks
(`pre_llm_call`, `post_llm_call`, `pre_tool_execute`, …) let you rewrite
every step of the loop from outside, without touching the controller
class. See [plugin](plugin.md).

## See also

- [Composing an agent](../foundations/composing-an-agent.md): where the controller sits.
- [impl-notes/stream-parser](../impl-notes/stream-parser.md): when the tools of an answer start.
- [impl-notes/prompt-aggregation](../impl-notes/prompt-aggregation.md): what prompt the controller is driving.
- [Agent and Controller in reference/python.md](../../reference/python.md): signatures.
