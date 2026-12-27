---
title: Stream parser
summary: State-machine parsing of LLM output into text, tool calls, sub-agent dispatches, and framework commands.
tags:
  - concepts
  - impl-notes
  - parser
---

# Stream parser

## The problem this solves

An answer of the LLM may hold several tool calls, and text around them.
When does the framework start running a tool?

That depends on the `tool_format`:

- **native** (the default): the framework reads the calls from the
  provider when the answer is complete. All of them start together then.
- **bracket and XML**: the calls stand in the text. Each starts the moment
  its block closes and runs beside the rest of the answer; when the LLM
  stops, some tools are already done.

In every format the tools of one answer run in parallel, except those
that are not concurrency-safe (`bash`, `edit`, `write`): they keep their
order. Nothing starts on partial input.

## Options considered

- **Dispatch when the answer is complete.** What native calls do. An
  answer that breaks off has started no tool, so it can be asked for
  again without doing anything twice.
- **Speculative dispatch.** Start a tool while its call is still being
  written; cancel if it turns out to be incomplete. Too error-prone.
- **Deterministic state-machine dispatch at block close.** What the text
  formats do. Start the tool exactly when its textual block finishes
  parsing; never on partial input.

## What we actually do

With native calls the text goes to the output as it arrives. When the
answer is complete, the controller takes its calls from the provider and
makes a `ToolCallEvent` or `SubAgentCallEvent` of each.

With a text format the output stream from the LLM is fed chunk-by-chunk
into a parser state machine. The parser tracks three kinds of nested
block:

- **Tool calls**: in bracket `[/bash]@@command=ls\n[bash/]`; in XML `<bash command="ls"></bash>`.
- **Sub-agent dispatches**: same format family, using the agent tag.
- **Framework commands**: `info`, `jobs`, `wait` (and, in the parser's DEFAULT_COMMANDS set, `read_job`). These share the same bracket/XML framing as tool calls. See the formats section of [modules/tool](../modules/tool.md) and [modules/plugin](../modules/plugin.md) for how the format is configured.

When a block closes, the parser emits an event on its output
generator. From here on both ways are the same. The events are handled
like this:

- `TextEvent` → stream to output.
- `ToolCallEvent` → `Executor.submit_from_event(event, is_direct=True)`
  → `asyncio.create_task(tool.execute(...))`. Returns immediately.
- `SubAgentCallEvent` → similar, via `SubAgentManager.spawn`.
- `CommandEvent` → execute inline (read a job's output, load docs, etc.);
  these are fast and deterministic.

Once the answer is complete and its calls have started, the turn waits
for the `direct` ones and gives all their results back to the LLM with
the next request.

## Invariants preserved

- **Exactly one dispatch per complete call.** Partial calls never
  run.
- **Multiple tools in one turn run in parallel.** `gather` over their
  tasks, not a sequence. Calls of tools that are not concurrency-safe (`bash`,
  `edit`, `write`) keep the order they have in the answer.
- **LLM streaming is not blocked on tool execution.** With a text format
  the LLM keeps talking and the tools run beside it.
- **Background tools do not hold the turn open.** A tool marked
  background returns its job id as a placeholder; the controller moves
  on; the result is delivered as a later event.

## Where it lives in the code

- `src/kohakuterrarium/parsing/`: the parser state machine and the
  tool-call formats.
- `src/kohakuterrarium/core/controller/controller.py`: consumes parser events.
- `src/kohakuterrarium/core/jobs/executor.py`: wraps tool runs as tasks.
- `src/kohakuterrarium/core/agent/tools/dispatch.py`: submit-from-event path
  that ties parser output to executor.

## See also

- [Composing an agent](../foundations/composing-an-agent.md): the
  turn-level picture that this page zooms into.
- [Tool](../modules/tool.md): execution modes (direct / background /
  stateful).
