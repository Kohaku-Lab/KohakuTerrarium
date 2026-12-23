---
name: memory_read
description: 'Find what the agent wrote down in its memory folder. Dispatch it to recall facts from earlier sessions. Not for searching files - use grep.'
category: subagent
tags: [memory]
---

# memory_read

Searches the files in the agent's memory folder for what answers a question.

## Task shape

State what you are trying to recall and roughly when it happened.

## Returns

Relevant recalled passages, or an explicit statement that nothing matched.

## Limits

- Reads only that folder, not the notes of the `memory` tool or the conversation.
