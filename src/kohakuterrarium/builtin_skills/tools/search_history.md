---
name: search_history
description: 'Search what this session said and did before, with the events around each hit. Use it when an earlier detail left your context. Not for files - use grep.'
category: builtin
tags: [memory, search]
---

# search_history

Searches the recorded events of this session and shows each hit between its
neighbours.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| query | string | conditional | What to look for; give this or anchor |
| anchor | string | conditional | Event of an earlier result to read around |
| types | array | no | Only these event types |
| tool | string | no | Only this tool or sub-agent |
| rounds | string | no | `7`, `5-9`, `5-` or `-9` |
| before | integer | no | Events before, up to 10 (default 1, anchor 3) |
| after | integer | no | Events after, likewise |
| full | boolean | no | Tool events in full, not as one line |
| offset | integer | no | Continue a long anchored event here |
| scope | string | no | Anchor only: `selected` (default) or `raw` |
| k | integer | no | Maximum results (default 5) |
| mode | string | no | `auto` (default), `fts`, `semantic`, `hybrid` |
| agent | string | no | Only this agent |

## Behavior

- Keywords match every word first, then any. Quotes keep words together.
- A tool event is one line: tool, main argument, status, size, matching text.
- `auto` and `hybrid` fall back to keywords (`fts`) without a working model;
  `semantic` reports an error.

## Limits

- Only the current branch is searched. A notice tells when indexing is unfinished.

## Reference

Event types: `user` is typed or injected input, `text` is what the assistant
said, `trigger` is an automatic input, `channel` is a message from a channel or
another creature, `subagent` is a task given to a sub-agent or its answer.

Earlier searches and their results are never hits. A part of a Chinese,
Japanese or Korean sentence is found without separate words.

A round is one turn of the conversation. Results name their round.

Anchors belong to the running process and may expire (the newest 2048 are
kept). Reading around an anchor returns up to 10 events on each side, 900
characters of each; the anchored event is always shown in full text, a
neighbouring tool event only with `full`. To continue a long event, pass its
anchor and `next_offset` as `offset` with `before` and `after` 0, and keep the
same scope.

- `scope: selected` (default) follows the branch that was current when the
  anchor was made. Neighbors of unknown origin are skipped with a notice.
- `scope: raw` reads the recorded neighbors of the same agent, other branches
  included, with their turn and branch numbers.

Each direction looks at no more than 256 recorded events.
`has_before=unknown` or `has_after=unknown` means the end was not reached
within that.

Indexing runs in the background and keeps its progress. A search waits up to
30 seconds for it, then answers from what is indexed and says so.

The first 50,000 characters of a tool result are searched. Read the rest
through its anchor.
