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

1. After every answer and at the end of a turn, the compact manager compares
   the size of the next request with `threshold * max_tokens`. The size is what
   the provider counted for the last request plus an estimate of what was added
   since, or an estimate of everything when the history was changed. A request
   larger than the window, and one that the provider refused for its length,
   waits for a compaction.
2. If it is due, it emits a `compact_start` activity event and spawns a
   background `asyncio.Task`.
3. The task:
   - snapshots the compact zone,
   - runs the summariser LLM: the `compact_model` of the creature, else
     the model for compaction in Settings, else the creature's own model.
     A chosen model that fails is replaced by the creature's own once,
     and the end of the compaction names both. Text over the window of
     the chosen model is summarised in parts. The answer may take up to
     four times the size of the summary where the model allows it, since
     reasoning counts as output; a summary of a chosen model that is cut
     off all the same counts as failed. It is written in the language of
     the conversation,
   - produces a summary that preserves decisions, file paths, error
     strings, and other high-signal tokens verbatim.
4. Meanwhile the controller keeps processing events: tools run,
   sub-agents spawn, the user can keep typing.
5. When the summary is ready, the manager checks that the conversation
   object and captured prefix still match, then **synchronously** splices
   the new summary in front of the current live zone. It does not wait for
   the current controller turn to end. A changed prefix aborts the attempt
   instead of overwriting newer history.
6. The manager emits `compact_complete`. The session records it behind all events that
   were queued before, and then the conversation as it is now. Completion reports the
   in-memory result, not a guarantee that persistence has finished.

### Asked from the cache, or from the text

The creature's own model can write the summary in two ways. `from_cache.py` asks for it
behind the messages and the tool list of the last request, byte for byte, because a
provider's cache only holds from the beginning. The message names the last one to
summarize, what the user said last in that part, and the first ones that stay. The other
way sends the older part as text to a fresh conversation, which no cache knows.

`cheaper_from_cache` takes the first way when all of this holds; otherwise the text goes out:

- the last request went to this model, and its cache is still there: for the time the
  provider promises, five minutes where it names none,
- the provider reported cached tokens for it, and the conversation still begins with it,
- request and summary fit into the window,
- it costs less at the listed prices. Without a known price a cached token counts as half.

An answer that calls a tool, is cut off, is too long or has no sections of a summary is not
used, and the text goes out then. After that, or when the cache did not have the
conversation, this model is asked from the text until the creature starts anew.

### The one while idle

`core/compact/idle/` begins the same compaction with another aim. Four things differ:

- **The moment.** `moment.py` counts back from the end of the cache: time for two tries at a
  request of that size, 15 s between them and 15 s to spare. One try takes a second for each
  8,000 tokens, or as long as the model took to begin its last answer, whichever is longer.
  It is at least 60 s and at most a fifth of the life of the cache. For 20k, 200k and 800k
  tokens that is 60, 60 and 60 s in a cache of five minutes, 60, 80 and 230 s in one of an hour.
- **The request.** It is only ever asked from the cache. After a passing failure it is asked once
  more, if the cache is still there then; the text does not go out in its place.
- **The size.** It goes down to half of the tokens from which on the setting applies, and
  the summary takes at most a sixteenth of the conversation: both are paid for. Where the
  prompt, the tools and the summary alone take that much, a quarter of the setting is kept
  of the latest messages.
- **The end.** A failure is told in its row and not as an error, since nobody waits for it.

## Invariants preserved

- **Validated mid-turn splice.** The prefix check and splice have no
  intervening `await`. The live tail can contain tool calls whose results
  are still pending; their announcements are retained for those results.
- **Live zone never shrinks during compaction.** New turns accrete
  onto the live zone while the summary is in flight; the splice
  accounts for that.
- **Summaries stack.** The next compaction writes one summary from the
  previous summary and the newer messages, and is told to carry every fact
  over and how many words it has. A check without a model then compares the
  two: facts of the previous summary with an exact value (number, code,
  date, address, path, quoted code) that the new one lacks go behind it word
  for word, under `### Carried Over`. The list takes at most a quarter of the
  room of a summary, and newer text holds over it. A value that the first
  summary after it leaves out is not covered; notes are for those.
- **The user's own words stay.** Behind the summary stand the user's messages and
  answers to questions word for word, under `### What The User Wrote`. The newest
  come first when the room is short: it is as large as that of the carried facts,
  and a message of more than 2,000 characters keeps its beginning and its end.
  Later rounds take the list along.
- **What the summarizer reads.** A tool result of more than 500 characters is
  shortened to its beginning and its end, and named with its tool and file or
  command. Behind the messages stands that the
  conversation goes on, with the beginning of what the same turn says next, so
  that an answered question is not called open.
- **One that came to nothing is not repeated at once.** The next automatic one
  waits for the cooldown, twice as long after each further failure and ten
  minutes at most. `/compact` and a request refused for its length do not wait.
- **Opt-out per creature.** `compact.enabled: false` disables automatic
  triggers while leaving the explicit `/compact` command available.

## Editing or rerunning after a compaction

A user who edits or reruns a message that stands behind a summary keeps that
summary, so the request begins with the same text as before the edit. The rule
is chronological: every summary in front of the message must match one
`compact_complete` record, by round, text and source, and that record must be
older than the message. The messages up to the edited one are then taken from
the conversation as it is.

In every other case the framework takes the messages from the session, as they stood
when the message was first sent: the message itself went into a summary, the
record is missing or not unique, or the message is on another branch. A summary
that contains the edited message is never kept.

## Cancellation and terminal events

When an output router is configured, every dispatched attempt emits
`compact_start` followed by one terminal: `compact_complete` or
`compact_skipped`. Cancellation before the task first runs still emits
`compact_skipped` and lets the next one begin. Once `compact_complete` has been emitted, cancellation or a flush
failure must not emit a second terminal or relabel the applied summary as
skipped. The task remains active through its post-completion work.

`CompactManager.cancel()` cancels and waits for the task it observed. Its
cleanup leaves a successor alone. It does not roll back an
already-applied summary.

The `round` field is a successful-compaction ordinal, not a unique attempt
ID: skipped attempts do not increment the counter, so a retry can use the
same number. The one-terminal rule applies per dispatched attempt. A
conversation too short to compact dispatches none and emits nothing. When KT
is killed during a compaction, the log has a `compact_start` without an end;
the conversation is as before it, and the history page says
`compacting: false`.

## Where it lives in the code

- `src/kohakuterrarium/core/compact/manager.py`: `CompactManager`,
  which decides when, and `round.py` beside it: one compaction from start to
  end. The README there has the life of one in a table. `idle/` watches for the
  moment before the cache runs out and works out whether it is cheaper.
- `src/kohakuterrarium/core/agent/assembly.py`: `_init_compact_manager()` wires
  the manager into the agent on `start()`.
- `src/kohakuterrarium/core/controller/controller.py`: notes the size
  that the provider counted for each request.
- `src/kohakuterrarium/builtins/user_commands/compact.py`: `/compact`
  for manual trigger.

## See also

- [History and compaction](../modules/history-and-compaction.md): the
  conceptual picture.
- [`compact` in reference/configuration.md](../../reference/configuration.md):
  per-creature config knobs.
