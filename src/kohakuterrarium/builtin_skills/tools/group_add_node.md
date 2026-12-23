---
name: group_add_node
description: 'Spawn a creature into your group, with an optional first task. Use it when work needs its own inbox and session.'
category: builtin
tags: [group]
---

# group_add_node

Adds a creature to your graph as your child: it and what it spawns are your team.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| config_path | string | yes | Creature folder or `@pkg/creatures/<name>` |
| name | string | no | Runtime name; defaults to the config's |
| task | string | no | First message, sent once it runs and is on its channels |
| channels | array | no | Existing channels it listens and sends on |
| generations | integer | no | Generations it may spawn itself; 0 for none, never more than your own allow |
| llm | string | no | Model selector; defaults to the config's model, else yours |
| pwd | string | no | Working directory; defaults to yours |

## Behavior

- Its plain text does not reach you. Ask it in the task to answer with
  `group_send`, or spawn it without a task, wire its output to you with
  `group_wire` and dispatch with `group_send`.
- It takes your approval, sandbox and other plugin policies, and is never
  privileged.
- Refused when no generation is left, when your line holds its maximum of
  creatures, or when the group is full. Removing a finished member makes room.
- The result says how many creatures your line holds and how many
  generations the new one may still grow.

## Reference

`spawn:` in a creature's config sets the limits: `generations` (default 2) is
what each child of a privileged creature starts with, `total` (default 20) is
how many creatures may live below the topmost creature of a line. Both take a
number or `unlimited`. Each further generation gets one less. A child's own
config and the `generations` argument can only lower what it is given.
