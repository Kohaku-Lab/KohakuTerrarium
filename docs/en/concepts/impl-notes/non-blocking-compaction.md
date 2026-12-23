---
title: Non-blocking compaction
summary: How the controller keeps running while the summariser rebuilds a compacted conversation in the background.
tags:
  - concepts
  - impl-notes
  - compaction
---

# Non-blocking compaction

## The problem this solves

A creature that runs for hours accumulates conversation. Eventually
the prompt exceeds the model's context budget. The standard fix is
compaction: summarise old turns into a condensed note, keep recent
turns raw. But compaction is itself an LLM call: if the controller
is blocked while the summariser works, an ambient agent freezes for
tens of seconds while 50 k tokens get rewritten.

For a coding-agent-style creature that is tolerable. For a
monitoring or conversational creature it is a product defect.

## Options considered

- **Synchronous pause.** Stop the controller, summarise, resume.
  Simple, but produces long freezes.
- **Hand off to a separate agent.** Overkill for what is essentially
  "rewrite the old turns into a paragraph."
- **Background task + atomic splice.** Summarise in parallel with the
  controller; apply the result in a synchronous splice once its captured
  prefix has been validated. This is what the framework does.

## What we actually do

The conversation is split conceptually into two zones:

```
  [ ----- compact zone ----- ][ --- live zone (keep_recent_turns) --- ]
           eligible                            raw, never summarised
```

Flow:

1. After every turn, the compact manager checks
   `prompt_tokens >= threshold * max_tokens`.
2. If yes, it emits a `compact_start` activity event and spawns a
   background `asyncio.Task`.
3. The task:
   - snapshots the compact zone,
   - runs the summariser LLM (the main controller's LLM, or a
     dedicated cheaper `compact_model` if configured),
   - produces a summary that preserves decisions, file paths, error
     strings, and other high-signal tokens verbatim.
4. Meanwhile the controller keeps processing events: tools run,
   sub-agents spawn, the user can keep typing.
5. When the summary is ready, the manager checks that the conversation
   object and captured prefix still match, then **synchronously** splices
   the new summary in front of the current live zone. It does not wait for
   the current controller turn to end. A changed prefix aborts the attempt
   instead of overwriting newer history.
6. The manager emits `compact_complete`, flushes queued session events,
   and persists the compacted checkpoint. Completion reports the in-memory
   result, not a guarantee that persistence has finished.

## Invariants preserved

- **Validated mid-turn splice.** The prefix check and splice have no
  intervening `await`. The live tail can contain tool calls whose results
  are still pending; their announcements are retained for those results.
- **Live zone never shrinks during compaction.** New turns accrete
  onto the live zone while the summary is in flight; the splice
  accounts for that.
- **Summaries stack.** The next compaction produces a summary that
  includes the previous summary, so history degrades gracefully rather
  than getting lost.
- **Opt-out per creature.** `compact.enabled: false` disables automatic
  triggers while leaving the explicit `/compact` command available.

## Cancellation and terminal events

When an output router is configured, every dispatched attempt emits
`compact_start` followed by one terminal: `compact_complete` or
`compact_skipped`. Cancellation before the task first runs still emits
`compact_skipped` and releases that task's single-flight
lease. Once `compact_complete` has been emitted, cancellation or a flush
failure must not emit a second terminal or relabel the applied summary as
skipped. The task remains active through its post-completion work.

`CompactManager.cancel()` cancels and waits for the task it observed. Its
cleanup cannot release a successor task's lease. It does not roll back an
already-applied summary or promise to finish an interrupted checkpoint.

The `round` field is a successful-compaction ordinal, not a unique attempt
ID: skipped attempts do not increment the counter, so a retry can use the
same number. The one-terminal rule applies per dispatched attempt. A
`too_short` pre-check can report `compact_skipped` without dispatching a
new task or emitting `compact_start`.

## Where it lives in the code

- `src/kohakuterrarium/core/compact/manager.py`: `CompactManager` with the
  start/pending/done state machine.
- `src/kohakuterrarium/core/agent/assembly.py`: `_init_compact_manager()` wires
  the manager into the agent on `start()`.
- `src/kohakuterrarium/core/controller/controller.py`: the post-turn hook that
  asks the manager to consider compaction.
- `src/kohakuterrarium/builtins/user_commands/compact.py`: `/compact`
  for manual trigger.

## See also

- [History and compaction](../modules/history-and-compaction.md): the
  conceptual picture.
- [`compact` in reference/configuration.md](../../reference/configuration.md):
  per-creature config knobs.
