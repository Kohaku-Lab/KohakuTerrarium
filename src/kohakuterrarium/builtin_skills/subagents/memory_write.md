---
name: memory_write
description: "Write facts into the agent's memory folder for later sessions. Dispatch it to save facts worth keeping. Not for files the user should see - use write."
category: subagent
tags: [memory]
---

# memory_write

Writes facts into files of the agent's memory folder, where `memory_read` finds them.

## Task shape

Give the fact and why it will matter later. Notes without context are not
findable.

## Returns

Confirmation of what was stored.

## Limits

- Writes only for the agent itself; what the user should receive is another file.
