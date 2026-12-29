---
name: group_send
description: 'Send one message to one creature. Use it to hand over a task, ask or answer. Not for what several should hear - use send_channel.'
category: builtin
tags: [group]
---

# group_send

Delivers a one-shot message to a single creature.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| to | string | yes | Target creature name or id |
| message | string | yes | Body to send |

## Behavior

- No other creature sees it. It starts a turn of one that is idle; what comes while it
  works is read together.
- The receiver is told to answer with `group_send`; that starts your next turn.
- `held_for` or `team_comes_back` in the result: the receiver is away, and gets it when it
  is back. Do not send it again.
- Also reaches the names that `group_status` lists outside the group.

## Reference

A message to a creature on a machine that is away waits, however long (`held_for`), and
so does one to a team that is just being resumed (`team_comes_back`). You are told if the
receiver is gone by then.
